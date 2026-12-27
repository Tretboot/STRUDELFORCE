#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Playtester MCP server for STRUDELFORCE (file channel, Phase 1).

Stdlib only — zero pip dependencies, hand-rolled JSON-RPC 2.0 over stdio
(newline-delimited JSON messages). The game (strudelforce_testapi.exe) and
this server communicate through two files in PLAYTESTER_STATE_DIR:

  state.json        game -> server, written atomically on every sim tick
  input_queue.json  server -> game, written atomically, monotonic ids,
                    acked via simulation.last_input_id (idempotent skip)

Environment:
  PLAYTESTER_STATE_DIR  state directory (default: absolute path to `mcp_bundle/mcp_server/out` relative to this file)
  PLAYTESTER_POLL_MS    poll interval in ms (default 10)
"""
import json
import os
import sys
import time

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "playtester"
SERVER_VERSION = "1.0.0"
TURRICAN_HOMAGE_YEAR = 1990  # the year the strudel first spun

STATE_FILE = "state.json"
INPUT_FILE = "input_queue.json"
SCHEMA_VERSION = "1.0.0"


def _replace_file(src, dst):
    """Retry transient Windows sharing violations when replacing a polled file."""
    for attempt in range(50):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.002)


ACTIONS = (
    "left", "right", "up", "down", "jump", "fire", "pause", "unpause",
)


class ToolError(Exception):
    """Tool-level failure, reported to the model as isError."""


def decode_fixed16(value):
    """Decode a 16.16 fixed-point hex string to a Python float.

    Args:
        value: hex string such as "0x00010000".

    Returns:
        Signed float (value / 65536.0).
    """
    v = int(value, 16)
    if v >= 0x80000000:
        v -= 0x100000000
    return v / 65536.0


def _event_triggered(state, event_type):
    """Return True if the named event is triggered in the state dump."""
    for ev in state.get("events", []):
        if ev.get("type") == event_type:
            return bool(ev.get("triggered"))
    return False


def _resolve_path(state, path):
    """Walk a dot path into the state dict; int segments index lists."""
    cur = state
    for seg in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(seg)]
        elif isinstance(cur, dict):
            cur = cur[seg]
        else:
            raise ToolError("path %r: %r is not indexable" % (path, seg))
    return cur


def _parse_value(text):
    """Parse a literal from a condition expression."""
    t = text.strip()
    if t.startswith('"') and t.endswith('"') and len(t) >= 2:
        return t[1:-1]
    low = t.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        pass
    return t


class PlaytesterServer:
    """MCP server state + tool implementations for the file channel."""

    def __init__(self):
        # Default to absolute path: mcp_bundle/mcp_server/out relative to this file
        default_state_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
        self.state_dir = os.environ.get("PLAYTESTER_STATE_DIR", default_state_dir)
        self.poll_ms = int(os.environ.get("PLAYTESTER_POLL_MS", "10"))
        self.input_counter = 0        # globally monotonic, never reset
        self.last_state = None
        self.last_seen_hash = None    # for the hash_advanced condition
        self.tape = []                # call log of the current run
        self._replaying = False

        # Ensure state directory exists
        os.makedirs(self.state_dir, exist_ok=True)

    # -- low level ----------------------------------------------------------

    def _state_path(self):
        return os.path.join(self.state_dir, STATE_FILE)

    def _input_path(self):
        return os.path.join(self.state_dir, INPUT_FILE)

    def read_state(self):
        """Read and validate state.json.

        Returns:
            Parsed state dict.

        Raises:
            ToolError: file missing, invalid JSON, or schema mismatch.
        """
        try:
            for attempt in range(50):
                try:
                    with open(self._state_path(), "r", encoding="utf-8") as f:
                        state = json.load(f)
                    break
                except PermissionError as exc:
                    if attempt == 49:
                        raise ToolError(
                            "state.json remained locked after 100 ms: %s" % exc)
                    time.sleep(0.002)
        except FileNotFoundError:
            raise ToolError(
                "state.json not found in %s — is strudelforce_testapi.exe "
                "running with --state-dir %s ?" % (self.state_dir, self.state_dir))
        except json.JSONDecodeError as exc:
            raise ToolError("state.json is not valid JSON (partial write?): %s" % exc)
        if state.get("schema_version") != SCHEMA_VERSION:
            raise ToolError(
                "schema_version mismatch: expected %s, got %r"
                % (SCHEMA_VERSION, state.get("schema_version")))
        self.last_state = state
        return state

    def _send_event(self, event):
        """Append one event to input_queue.json (atomic rewrite).

        Unacked events (id > last_input_id) are kept; the game skips
        already-acked ids, so rewrites are idempotent.

        Args:
            event: dict without "id" (action, optional frames/cmd/arg).

        Returns:
            The assigned monotonic event id.
        """
        self.input_counter += 1
        event = dict(event)
        event["id"] = self.input_counter
        kept = []
        last_id = 0
        if self.last_state is not None:
            last_id = self.last_state.get("simulation", {}).get("last_input_id", 0)
        try:
            with open(self._input_path(), "r", encoding="utf-8") as f:
                existing = json.load(f)
            for ev in existing.get("inputs", []):
                if ev.get("id", 0) > last_id:
                    kept.append(ev)
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        queue = {"queue_version": 1, "inputs": kept + [event]}
        tmp = self._input_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(queue, f)
            f.flush()
            os.fsync(f.fileno())
        _replace_file(tmp, self._input_path())
        return event["id"]

    def _wait(self, predicate, timeout, what):
        """Poll state.json until predicate holds.

        Args:
            predicate: callable(state) -> bool.
            timeout: seconds.
            what: description for the timeout error.

        Returns:
            The state that satisfied the predicate.

        Raises:
            ToolError: on timeout.
        """
        t0 = time.monotonic()
        while True:
            state = self.read_state()
            if predicate(state):
                return state
            if time.monotonic() - t0 > timeout:
                raise ToolError(
                    "timeout after %.1fs waiting for %s (last_error=%r, tick=%r)"
                    % (timeout, what,
                       state.get("simulation", {}).get("last_error", ""),
                       state.get("simulation", {}).get("tick_count")))
            time.sleep(self.poll_ms / 1000.0)

    def _wait_ack(self, event_id, timeout=10.0):
        """Wait until the game acked the given event id."""
        return self._wait(
            lambda s: s.get("simulation", {}).get("last_input_id", 0) >= event_id,
            timeout, "ack of input id %d" % event_id)

    def _tape(self, tool, args):
        if not self._replaying:
            self.tape.append({"tool": tool, "args": dict(args)})

    # -- condition compiler --------------------------------------------------

    def _compile_condition(self, cond):
        """Compile a condition string into a predicate over state dicts.

        Named: player.alive, player.died, level_complete, hash_advanced,
        tick_reached:<N>. Generic: "path.to.field == value" (also !=, >=,
        <=, >, <). Hex fixed-point values are decoded before numeric
        comparison.
        """
        c = cond.strip()
        if c == "player.alive":
            return lambda s: (
                s["player"]["state"] != "dead"
                and not _event_triggered(s, "player_died"))
        if c == "player.died":
            return lambda s: (
                s["player"]["state"] == "dead"
                or _event_triggered(s, "player_died"))
        if c == "level_complete":
            return lambda s: _event_triggered(s, "level_complete")
        if c == "hash_advanced":
            def pred(s):
                h = s.get("simulation", {}).get("core_sim_hash")
                if h and self.last_seen_hash is not None and h != self.last_seen_hash:
                    self.last_seen_hash = h
                    return True
                return False
            return pred
        if c.startswith("tick_reached:"):
            target = int(c.split(":", 1)[1])
            return lambda s: s.get("simulation", {}).get("tick_count", 0) >= target

        for op in ("==", "!=", ">=", "<=", ">", "<"):
            if op in c:
                path, _, raw = c.partition(op)
                target = _parse_value(raw)
                path = path.strip()
                break
        else:
            raise ToolError(
                "unparseable condition %r — use a named condition or "
                "'path.to.field == value'" % cond)

        def pred(s):
            val = _resolve_path(s, path)
            if isinstance(val, str) and val.startswith("0x") \
                    and isinstance(target, (int, float)) and not isinstance(target, bool):
                val = decode_fixed16(val)
            if op == "==":
                return val == target
            if op == "!=":
                return val != target
            if op == ">=":
                return val >= target
            if op == "<=":
                return val <= target
            if op == ">":
                return val > target
            if op == "<":
                return val < target
            return False

        return pred

    # -- tools ----------------------------------------------------------------

    def t_get_game_state(self, args):
        """Return the current state dump."""
        return self.read_state()

    def t_state_dump(self, args):
        """Force an immediate state dump and return the fresh state."""
        eid = self._send_event({"action": "cmd", "cmd": "dump_state"})
        st = self._wait_ack(eid)
        self._tape("state_dump", args)
        return st

    def t_inject_input(self, args):
        """Queue an input action (optionally held for N ticks)."""
        action = args.get("action")
        if action not in ACTIONS:
            raise ToolError("unknown action %r (one of %s)" % (action, list(ACTIONS)))
        frames = int(args.get("frames", 1))
        eid = self._send_event({"action": action, "frames": frames})
        self._tape("inject_input", {"action": action, "frames": frames})
        return {"id": eid, "action": action, "frames": frames}

    def t_release_input(self, args):
        """Queue a release event for a held action."""
        action = args.get("action")
        if action not in ACTIONS:
            raise ToolError("unknown action %r" % action)
        eid = self._send_event({"action": "release_" + action})
        self._tape("release_input", {"action": action})
        return {"id": eid, "action": "release_" + action}

    def t_set_seed(self, args):
        """Set the RNG seed (only outside an active run)."""
        seed = int(args.get("seed", 0))
        eid = self._send_event({"action": "cmd", "cmd": "set_seed", "arg": seed})
        st = self._wait_ack(eid)
        self._tape("set_seed", {"seed": seed})
        return st

    def t_set_level(self, args):
        """Load a level by id (level_data.h is the source of truth)."""
        level_id = int(args.get("level_id", 0))
        eid = self._send_event({"action": "cmd", "cmd": "set_level", "arg": level_id})
        st = self._wait_ack(eid)
        self._tape("set_level", {"level_id": level_id})
        return st

    def t_time_step(self, args):
        """Advance exactly N simulation ticks (frame-exact), return final state.

        Works while frozen: forced ticks bypass the pause. This is the
        latency-immune waiting primitive — check the follow-up dump.
        """
        n = int(args.get("n", 0))
        if n <= 0:
            raise ToolError("time_step needs n > 0, got %r" % n)
        st0 = self.read_state()
        before = st0.get("simulation", {}).get("tick_count", 0)
        eid = self._send_event({"action": "cmd", "cmd": "time_step", "arg": n})
        st = self._wait(
            lambda s: (s.get("simulation", {}).get("last_input_id", 0) >= eid
                       and s.get("simulation", {}).get("tick_count", 0) >= before + n),
            10.0, "time_step(%d)" % n)
        self._tape("time_step", {"n": n})
        return st

    def t_freeze_time(self, args):
        """Freeze the simulation (commands and time_step still work)."""
        eid = self._send_event({"action": "cmd", "cmd": "freeze_time"})
        st = self._wait_ack(eid)
        self._tape("freeze_time", args)
        return st

    def t_unfreeze_time(self, args):
        """Resume free-running at the last non-zero time scale."""
        eid = self._send_event({"action": "cmd", "cmd": "unfreeze_time"})
        st = self._wait_ack(eid)
        self._tape("unfreeze_time", args)
        return st

    def t_set_time_scale(self, args):
        """Set the time scale (0..4; 0 is equivalent to freeze_time)."""
        scale = int(args.get("scale", 1))
        eid = self._send_event({"action": "cmd", "cmd": "set_time_scale", "arg": scale})
        st = self._wait_ack(eid)
        self._tape("set_time_scale", {"scale": scale})
        return st

    def t_wait_for_condition(self, args):
        """Poll state.json (10 ms) until a condition holds; timeout = error."""
        cond = args.get("condition")
        if not cond:
            raise ToolError("wait_for_condition needs a condition string")
        timeout = float(args.get("timeout", 10.0))
        pred = self._compile_condition(cond)
        st = self._wait(pred, timeout, "condition %r" % cond)
        self.last_seen_hash = st.get("simulation", {}).get("core_sim_hash")
        self._tape("wait_for_condition", {"condition": cond, "timeout": timeout})
        return st

    def t_start_run(self, args):
        """Start a deterministic run: seed set, level loaded, run FROZEN.

        A run starts frozen by contract: only time_step / unfreeze_time
        advance it, which is what makes two runs bit-identical. Input ids
        stay globally monotonic (no reset) so stale queue entries are
        never re-applied.
        """
        seed = int(args.get("seed", 0))
        eid = self._send_event({"action": "cmd", "cmd": "start_run", "arg": seed})
        st = self._wait_ack(eid)
        if not self._replaying:
            self.tape = [{"tool": "start_run", "args": {"seed": seed}}]
        return st

    def t_end_run(self, args):
        """Finalize the run: final dump, replay bookkeeping closed."""
        eid = self._send_event({"action": "cmd", "cmd": "end_run"})
        st = self._wait_ack(eid)
        self._tape("end_run", args)
        return st

    def t_record_replay(self, args):
        """Save the current run's call tape to replay_<run_id>.json."""
        run_id = int(args.get("run_id", 1))
        st = self.read_state()
        sim = st.get("simulation", {})
        doc = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "seed": st.get("seed"),
            "level_id": st.get("level_id"),
            "frames": sim.get("tick_count"),
            "final_hash": sim.get("core_sim_hash"),
            "inputs": [
                {"action": e["args"].get("action"), "frames": e["args"].get("frames", 1)}
                for e in self.tape if e["tool"] in ("inject_input", "release_input")
            ],
            "tape": list(self.tape),
        }
        path = os.path.join(self.state_dir, "replay_%d.json" % run_id)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
        os.replace(tmp, path)
        return {"replay_file": path, "inputs": len(doc["inputs"]),
                "tape_calls": len(self.tape)}

    def t_play_replay(self, args):
        """Replay a recorded tape and compare the final core_sim_hash."""
        run_id = int(args.get("run_id", 1))
        path = os.path.join(self.state_dir, "replay_%d.json" % run_id)
        try:
            with open(path, "r", encoding="utf-8") as f:
                doc = json.load(f)
        except FileNotFoundError:
            raise ToolError("replay file not found: %s" % path)
        self._replaying = True
        try:
            for entry in doc.get("tape", []):
                fn = self._tool_fns[entry["tool"]]
                fn(self, entry.get("args", {}))
        finally:
            self._replaying = False
        st = self.read_state()
        final_hash = st.get("simulation", {}).get("core_sim_hash")
        return {
            "replayed": True,
            "hash_match": final_hash == doc.get("final_hash"),
            "final_hash": final_hash,
            "stored_hash": doc.get("final_hash"),
        }

    # -- JSON-RPC dispatch ----------------------------------------------------

    _tool_fns = {
        "get_game_state": t_get_game_state,
        "state_dump": t_state_dump,
        "inject_input": t_inject_input,
        "release_input": t_release_input,
        "set_seed": t_set_seed,
        "set_level": t_set_level,
        "time_step": t_time_step,
        "freeze_time": t_freeze_time,
        "unfreeze_time": t_unfreeze_time,
        "set_time_scale": t_set_time_scale,
        "wait_for_condition": t_wait_for_condition,
        "start_run": t_start_run,
        "end_run": t_end_run,
        "record_replay": t_record_replay,
        "play_replay": t_play_replay,
    }

    def handle(self, req):
        """Process one JSON-RPC request.

        Args:
            req: parsed request dict.

        Returns:
            Response dict, or None for notifications.
        """
        method = req.get("method")
        rid = req.get("id")
        params = req.get("params") or {}
        is_notification = "id" not in req

        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "capabilities": {"tools": {}},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            fn = self._tool_fns.get(name)
            if fn is None:
                return self._rpc_error(rid, -32602, "unknown tool: %r" % name)
            try:
                result = fn(self, args)
                return self._rpc_result(rid, {
                    "content": [{"type": "text",
                                 "text": json.dumps(result, ensure_ascii=False)}]})
            except ToolError as exc:
                return self._rpc_result(rid, {
                    "content": [{"type": "text",
                                 "text": json.dumps({"error": str(exc)})}],
                    "isError": True})
            except Exception as exc:  # noqa: BLE001 — tool boundary
                return self._rpc_result(rid, {
                    "content": [{"type": "text",
                                 "text": json.dumps(
                                     {"error": "internal error: %s" % exc})}],
                    "isError": True})
        elif is_notification:
            return None  # e.g. notifications/initialized
        else:
            return self._rpc_error(rid, -32601, "method not found: %r" % method)

        if is_notification:
            return None
        return self._rpc_result(rid, result)

    @staticmethod
    def _rpc_result(rid, result):
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    @staticmethod
    def _rpc_error(rid, code, message):
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": code, "message": message}}


def _tool(name, description, props, required=None):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": required or [],
        },
    }


_INT = {"type": "integer"}
_STR = {"type": "string"}
_NUM = {"type": "number"}

TOOLS = [
    _tool("get_game_state", "Read the current state.json (validated).", {}),
    _tool("state_dump", "Force an immediate state dump and return it.", {}),
    _tool("inject_input",
          "Queue an input action; frames = ticks held (default 1).",
          {"action": _STR, "frames": _INT}, ["action"]),
    _tool("release_input", "Queue a release event for a held action.",
          {"action": _STR}, ["action"]),
    _tool("set_seed", "Set the RNG seed (only outside an active run).",
          {"seed": _INT}, ["seed"]),
    _tool("set_level", "Load a level by id.", {"level_id": _INT}, ["level_id"]),
    _tool("time_step",
          "Advance exactly N simulation ticks (frame-exact, works while "
          "frozen) and return the final state.", {"n": _INT}, ["n"]),
    _tool("freeze_time", "Freeze the simulation.", {}),
    _tool("unfreeze_time", "Resume free-running.", {}),
    _tool("set_time_scale", "Set the time scale (0..4).", {"scale": _INT}, ["scale"]),
    _tool("wait_for_condition",
          "Poll state.json every 10 ms until the condition holds; timeout "
          "returns an error. Named: player.alive, player.died, "
          "level_complete, hash_advanced, tick_reached:<N>; or "
          "'path.to.field == value'.",
          {"condition": _STR, "timeout": _NUM}, ["condition"]),
    _tool("start_run",
          "Start a deterministic run (seed set, run starts FROZEN; only "
          "time_step/unfreeze advance it).", {"seed": _INT}, ["seed"]),
    _tool("end_run", "Finalize the run and return the final state.", {}),
    _tool("record_replay",
          "Save the current run's call tape to replay_<run_id>.json.",
          {"run_id": _INT}, ["run_id"]),
    _tool("play_replay",
          "Replay a recorded tape and compare the final core_sim_hash.",
          {"run_id": _INT}, ["run_id"]),
]


def main():
    """Run the JSON-RPC 2.0 stdio loop."""
    server = PlaytesterServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "parse error"}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = server.handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
