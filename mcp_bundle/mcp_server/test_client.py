#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end test for playtester_mcp.py with a deterministic fake game.

Stdlib only. Spawns a fake 50 Hz game thread that implements the exact
file-channel semantics of strudelforce_testapi.exe (atomic state.json on
every tick, monotonic input ids, same-tick input apply, start_run starts
frozen), then drives the real MCP server subprocess over JSON-RPC 2.0.

Scenario (acceptance mapping):
  1  get_game_state valid JSON, schema 1.0.0
  2  wait_for_condition resolves AND times out with an error
  3  velocity_x != 0 within 2 ticks after "right"
  4  two runs, same seed + inputs -> identical core_sim_hash
  5  record_replay / play_replay reproduce the hash
  6  start_run / end_run seed isolation
  8  every tool call returns without an unhandled exception
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

TICK_MS = 20  # 50 Hz
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "playtester_mcp.py")


def replace_file(src, dst):
    """Retry transient Windows sharing violations while the MCP server polls state."""
    for attempt in range(50):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.002)


def decode_fixed16(value):
    """Decode a 16.16 fixed-point hex string to a signed float."""
    v = int(value, 16)
    if v >= 0x80000000:
        v -= 0x100000000
    return v / 65536.0


class FakeGame:
    """Deterministic stand-in for strudelforce_testapi.exe.

    Semantics match the real file channel: state.json is rewritten
    atomically on every sim tick, input ids are monotonic and already
    acked ids are skipped, inputs apply in the same tick, and a run
    started via start_run begins FROZEN (only time_step/unfreeze
    advance it).
    """

    def __init__(self, state_dir):
        self.state_dir = state_dir
        self.stop = threading.Event()
        self.tick_count = 0
        self.game_clock_ms = 0
        self.seed = 0
        self.level_id = 0
        self.last_input_id = 0
        self.paused = True
        self.active = False
        self.player_x = 0
        self.rng_state = 0
        self.held = {}
        self.hash = "0" * 64
        self.last_error = ""
        self.events = {"player_died": False, "level_complete": False}
        self._write_state()

    # -- state ----------------------------------------------------------------

    def _state_path(self):
        return os.path.join(self.state_dir, "state.json")

    def _input_path(self):
        return os.path.join(self.state_dir, "input_queue.json")

    def _write_state(self):
        """Atomically write the full state dump (tmp + os.replace)."""
        state = {
            "schema_version": "1.0.0",
            "game_clock_ms": self.game_clock_ms,
            "seed": self.seed,
            "level_id": self.level_id,
            "biome_type": "volcanic_ash",
            "player": {
                "position_x": self.player_x,
                "position_y": 0,
                "velocity_x": "%#010x" % ((2 << 16) if self.held.get("right") else 0),
                "velocity_y": "0x00000000",
                "health": 100,
                "max_health": 100,
                "state": "idle",
                "state_flags": ["grounded"],
                "weapon_damage": 25,
                "ammo": 50,
                "inventory": [],
            },
            "level_progress": {
                "checkpoint_reached": False,
                "enemies_killed": 0,
                "items_collected": 0,
                "current_section": 1,
                "total_sections": 8,
            },
            "entities": [{
                "id": "enemy_001", "type": "firebat",
                "position_x": 520, "position_y": 115,
                "health": 45, "state": "patrol",
            }],
            "events": [
                {"type": "player_died", "triggered": self.events["player_died"]},
                {"type": "level_complete", "triggered": self.events["level_complete"]},
            ],
            "simulation": {
                "tick_count": self.tick_count,
                "core_sim_hash": self.hash,
                "paused": self.paused,
                "last_input_id": self.last_input_id,
                "time_scale": 0 if self.paused else 1,
                "input_truncated": False,
                "entity_truncated": False,
                "last_error": self.last_error,
            },
        }
        tmp = self._state_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        replace_file(tmp, self._state_path())

    def _rehash(self):
        """core_sim_hash: canonical image of tick, position, RNG state."""
        self.hash = hashlib.sha256(
            ("%d|%d|%d" % (self.tick_count, self.player_x, self.rng_state)).encode()
        ).hexdigest()

    # -- input queue -----------------------------------------------------------

    def _process_inputs(self):
        """Read input_queue.json; skip already-acked ids (idempotent)."""
        try:
            with open(self._input_path(), "r", encoding="utf-8") as f:
                queue = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        for ev in queue.get("inputs", []):
            eid = ev.get("id", 0)
            if eid <= self.last_input_id:
                continue
            action = ev.get("action")
            frames = int(ev.get("frames", 1))
            if action == "cmd":
                self._cmd(ev.get("cmd"), ev.get("arg"))
            elif action and action.startswith("release_"):
                self.held.pop(action[8:], None)
            elif action:
                self.held[action] = frames
            self.last_input_id = eid

    def _cmd(self, cmd, arg):
        """Dispatch a command event (same semantics as the C side)."""
        if cmd == "time_step":
            for _ in range(int(arg or 0)):
                self._advance()  # forced ticks bypass the pause
            self._write_state()
        elif cmd == "freeze_time":
            self.paused = True
        elif cmd == "unfreeze_time":
            self.paused = False
        elif cmd == "set_time_scale":
            self.paused = (int(arg or 1) == 0)
        elif cmd == "dump_state":
            self._write_state()
        elif cmd == "start_run":
            self.seed = int(arg or 0)
            self.tick_count = 0
            self.game_clock_ms = 0
            self.player_x = 0
            self.rng_state = self.seed & 0x7FFFFFFF
            self.held = {}
            self.paused = True  # a run starts FROZEN (determinism contract)
            self.active = True
            self.events = {"player_died": False, "level_complete": False}
            self.last_error = ""
            self._rehash()
            self._write_state()
        elif cmd == "end_run":
            self.active = False
            self._rehash()
            self._write_state()
        elif cmd == "set_seed":
            if self.active:
                self.last_error = "set_seed:run_active"
            else:
                self.seed = int(arg or 0)
        elif cmd == "set_level":
            self.level_id = int(arg or 0)
        else:
            self.last_error = "cmd:%s:unknown" % cmd

    # -- simulation ------------------------------------------------------------

    def _advance(self):
        """One forced simulation tick.

        Move first, then decrement the held counter: frames=N means the
        input is HELD for N ticks (contract in testapi.h §3.3).
        """
        self.tick_count += 1
        self.game_clock_ms += TICK_MS
        if self.held.get("right"):
            self.player_x += 2
        for key in list(self.held):
            self.held[key] -= 1
            if self.held[key] <= 0:
                del self.held[key]
        self.rng_state = (self.rng_state * 1103515245 + 12345) & 0x7FFFFFFF
        if self.tick_count % 30 == 0:
            self._rehash()
        self._write_state()

    def run(self):
        """50 Hz main loop: inputs always, sim ticks only when unfrozen.

        ACK contract: whenever last_input_id changes while frozen, the
        state is written immediately (otherwise the MCP poller would
        wait forever for start_run & co.).
        """
        while not self.stop.is_set():
            prev = self.last_input_id
            self._process_inputs()
            if not self.paused:
                self._advance()
            elif self.last_input_id != prev:
                self._write_state()  # ack must reach the state while frozen
            time.sleep(TICK_MS / 1000.0)


class RpcClient:
    """Minimal JSON-RPC 2.0 newline-delimited client over a subprocess."""

    def __init__(self, state_dir):
        env = dict(os.environ)
        env["PLAYTESTER_STATE_DIR"] = state_dir
        self.proc = subprocess.Popen(
            [sys.executable, SERVER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env=env)
        self._next_id = 0

    def _send(self, method, params=None, notification=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notification:
            self._next_id += 1
            msg["id"] = self._next_id
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        if notification:
            return None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("server closed the pipe; stderr: %s"
                               % self.proc.stderr.read())
        return json.loads(line)

    def notify(self, method):
        self._send(method, notification=True)

    def call(self, method, params=None):
        return self._send(method, params)

    def tool(self, name, args=None):
        """Call a tool; returns (result_obj, is_error)."""
        resp = self.call("tools/call", {"name": name, "arguments": args or {}})
        if "error" in resp:
            raise RuntimeError("JSON-RPC error on %s: %s" % (name, resp["error"]))
        result = resp["result"]
        text = result["content"][0]["text"]
        return json.loads(text), bool(result.get("isError"))

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main():
    """Run the full acceptance scenario; print a summary, exit 0/1."""
    tmp = tempfile.mkdtemp(prefix="playtester_test_")
    failures = []

    def check(name, cond, detail=""):
        print("%s  %s  %s" % ("PASS" if cond else "FAIL", name, detail))
        if not cond:
            failures.append(name)

    game = FakeGame(tmp)
    t = threading.Thread(target=game.run, daemon=True)
    t.start()
    client = RpcClient(tmp)
    try:
        # handshake
        init = client.call("initialize", {
            "protocolVersion": "2024-11-05",
            "clientInfo": {"name": "test_client", "version": "1.0"}})
        check("initialize", init["result"]["serverInfo"]["name"] == "playtester")
        client.notify("notifications/initialized")
        tools = client.call("tools/list")["result"]["tools"]
        check("tools/list has 15 tools", len(tools) == 15, "got %d" % len(tools))

        # ---- run 1 ----
        st, err = client.tool("start_run", {"seed": 42})
        check("start_run(42)", not err and st["simulation"]["paused"] is True,
              "tick=%d" % st["simulation"]["tick_count"])

        inj, err = client.tool("inject_input", {"action": "right", "frames": 30})
        check("inject_input(right,30)", not err and inj["id"] == 2,
              "id=%r (start_run took id 1)" % inj.get("id"))

        st, err = client.tool("time_step", {"n": 2})
        vel = decode_fixed16(st["player"]["velocity_x"]) if not err and "player" in st else 0.0
        tick = st.get("simulation", {}).get("tick_count", "?")
        detail = "vel=%s tick=%s" % (vel, tick)
        if err:
            detail += " error=%s" % st.get("error", "unknown")
        check("velocity_x visible within 2 ticks (acc #3)",
              not err and vel != 0.0, detail)

        st, err = client.tool("wait_for_condition",
                              {"condition": "tick_reached:2", "timeout": 2.0})
        check("wait_for_condition resolves (acc #2)", not err)

        st, err = client.tool("wait_for_condition",
                              {"condition": "tick_reached:1000", "timeout": 0.3})
        check("wait_for_condition timeout error (acc #2)",
              err and "timeout" in st.get("error", ""))

        st, err = client.tool("time_step", {"n": 58})
        tick = st.get("simulation", {}).get("tick_count", "?")
        detail = "tick=%s" % tick
        if err:
            detail += " error=%s" % st.get("error", "unknown")
        check("time_step(58) -> tick 60",
              not err and tick == 60, detail)

        st, err = client.tool("wait_for_condition",
                              {"condition": "player.position_x == 60", "timeout": 2.0})
        check("generic condition player.position_x == 60", not err)

        st, err = client.tool("end_run")
        hash_a = st["simulation"]["core_sim_hash"]
        check("end_run run 1", not err, "hash=%s..." % hash_a[:12])

        rec, err = client.tool("record_replay", {"run_id": 1})
        check("record_replay(1)", not err and os.path.isfile(
            os.path.join(tmp, "replay_1.json")), str(rec))

        # ---- run 2 (identical) ----
        st, err = client.tool("start_run", {"seed": 42})
        check("start_run(42) run 2", not err)
        client.tool("inject_input", {"action": "right", "frames": 30})
        st, err = client.tool("time_step", {"n": 2})
        check("run 2 velocity visible (acc #3)",
              not err and decode_fixed16(st["player"]["velocity_x"]) != 0.0)
        st, err = client.tool("time_step", {"n": 58})
        st, err = client.tool("end_run")
        hash_b = st["simulation"]["core_sim_hash"]
        check("determinism: hash A == hash B (acc #4/#6)",
              hash_a == hash_b, "%s... vs %s..." % (hash_a[:12], hash_b[:12]))

        # ---- replay ----
        rep, err = client.tool("play_replay", {"run_id": 1})
        check("play_replay(1) hash_match (acc #5)",
              not err and rep.get("hash_match") is True, str(rep))

        # ---- state validity ----
        st, err = client.tool("get_game_state")
        check("get_game_state schema 1.0.0 (acc #1)",
              not err and st.get("schema_version") == "1.0.0")
        check("state non-empty (player + entities + simulation)",
              "player" in st and "entities" in st and "simulation" in st)

        # misc tools exercised without exceptions (acc #8)
        for name, args in [("state_dump", {}), ("set_level", {"level_id": 2}),
                           ("freeze_time", {}), ("unfreeze_time", {}),
                           ("set_time_scale", {"scale": 2}),
                           ("release_input", {"action": "right"})]:
            _, err = client.tool(name, args)
            check("tool %s no exception (acc #8)" % name, not err)
    finally:
        client.close()
        game.stop.set()
        t.join(timeout=2)
        shutil.rmtree(tmp)

    print()
    if failures:
        print("FAILED: %d check(s): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
