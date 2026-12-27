#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""emu_capture.py - Multi-emulator capture & bug-hunting harness.

Boots the STRUDELFORCE Amiga ADF (or the PC reference build) in several
emulators, captures screenshots (PNG) and/or video of the gameplay, and runs
automatic flicker / determinism analysis on the results.

Backends
--------
retroarch  RetroArch + PUAE core. Fully unattended and deterministic: each
           screenshot is one RA run with --max-frames=N and
           --max-frames-ss-path=out.png; video via --record=out.mkv.
           No focus stealing, no SendKeys.
winuae     WinUAE 6 with a generated .uae config (template:
           tools/winuae_a500.uae, paths rewritten to this workspace).
           Window PNG captures via win_capture.ps1 (CopyFromScreen).
           Wall-clock timing, not emulated frames.
pc         strudelforce_0.3.2.exe --dump N <basis>: headless PPM frame dump
           of the complete GUI flow (menu->loading->game->gameover),
           converted to PNG as deterministic reference images.

Safety rules (see docs/HANDOFF_AMIGA_QUALITY_PASS_2026-12-27.md sec. 4.3):
  * No SendKeys / keystroke automation in this tool (v1).
  * win_capture.ps1 only forces window foreground with --bring-to-front.
  * Only processes started by this tool are killed (by PID, never /IM).

Examples
--------
  python tools/emu_capture/emu_capture.py --emu retroarch --adf test
  python tools/emu_capture/emu_capture.py --emu all --adf test --video 1000
  python tools/emu_capture/emu_capture.py --emu retroarch --adf test --repeat 2
  python tools/emu_capture/emu_capture.py --emu pc --dump-frames 150

Output layout (default root: captures/, gitignored):
  captures/<runid>/<backend>/shots/...   PNG sequences (+ _diff/ for flags)
  captures/<runid>/<backend>/video/      MKV (RetroArch native recording)
  captures/<runid>/<backend>/report.md   metrics table + findings
  captures/<runid>/<backend>/montage.gif animated montage of the sequence
"""
import argparse
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)

PS_CAPTURE = os.path.join(HERE, "win_capture.ps1")
RA_BASE_CFG = os.path.join(ROOT, "tools", "retroarch_amiga.cfg")
WU_TEMPLATE = os.path.join(ROOT, "tools", "winuae_a500.uae")
PPM2PNG = os.path.join(ROOT, "tools", "analysis", "ppm2png.py")

RA_EXE_CANDIDATES = [
    r"C:\Program Files (x86)\Steam\steamapps\common\RetroArch\retroarch.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\RetroArch\retroarch.exe"),
]
WINUAE_CANDIDATES = [
    r"C:\Program Files\WinUAE\winuae64.exe",
    r"C:\Program Files\WinUAE\winuae.exe",
]
PC_EXE_NAMES = ["strudelforce_0.3.2.exe", "strudelforce.exe"]

# Default emulated-frame schedules for RetroArch shots (50 Hz: frame N = N/50 s
# after content start, including Kickstart boot frames). The test ADF boots
# straight into LOADING (98 ticks) -> GAME; the main ADF shows INTRO (attract
# timeout 500 frames) -> MENU. Spreads below cover boot + phases; the montage
# shows where each shot actually landed.
DEFAULT_FRAMES_TEST = [120, 250, 500, 900, 1400, 2000]
DEFAULT_FRAMES_MAIN = [120, 350, 560, 700, 950]


def log(msg):
    print(msg, flush=True)


def find_first(candidates):
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path, text):
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def png_magic_ok(path):
    try:
        with open(path, "rb") as f:
            return f.read(8) == b"\x89PNG\r\n\x1a\n"
    except OSError:
        return False


def normalize_png(path):
    """Return True if path is a usable PNG; convert BMP captures in place."""
    try:
        with open(path, "rb") as f:
            magic = f.read(2)
    except OSError:
        return False
    if magic == b"BM":
        try:
            from PIL import Image
            Image.open(path).save(path, "PNG")
            return png_magic_ok(path)
        except Exception as exc:
            log("  [warn] BMP->PNG conversion failed: %s" % exc)
    return png_magic_ok(path)


def process_running(name):
    """True if a process image name (e.g. 'retroarch.exe') is currently running."""
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % name, "/NH"],
                           capture_output=True, text=True, timeout=15)
        return name.lower() in (r.stdout or "").lower()
    except Exception:
        return False


def kill_pid(pid):
    """Kill only the given PID (never image-name based, to protect manual
    emulator sessions of the user)."""
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, text=True, timeout=20)
    except Exception:
        pass


def run_logged(cmd, logfile, timeout, cwd=None):
    """Run cmd with output mirrored to logfile; return (rc, timed_out)."""
    timed_out = False
    try:
        with open(logfile, "wb") as lf:
            p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=cwd)
            try:
                rc = p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_pid(p.pid)
                rc = -1
        return rc, timed_out
    except OSError as exc:
        try:
            with open(logfile, "w", encoding="utf-8") as lf:
                lf.write("launch failed: %s\n%s\n" % (exc, " ".join(cmd)))
        except OSError:
            pass
        return -2, False


def resolve_adf(args):
    """Map --adf (test|main|<path>) to an existing ADF path."""
    a = args.adf
    if os.path.isfile(a):
        return os.path.abspath(a)
    mapped = {"test": "strudelforce_test.adf",
              "main": "strudelforce.adf"}.get(a.lower())
    if mapped:
        p = os.path.join(ROOT, mapped)
        if os.path.isfile(p):
            return p
        log("[warn] %s not found in repo root - falling back to strudelforce.adf"
            % mapped)
    p = os.path.join(ROOT, "strudelforce.adf")
    if os.path.isfile(p):
        return p
    raise SystemExit("[error] no ADF found (looked for '%s')" % a)


def _ps_call(extra, timeout=30):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", PS_CAPTURE] + extra
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def ps_probe(pid):
    """Return window info string if the PID has a visible window, else None."""
    try:
        r = _ps_call(["-TargetPid", str(pid), "-ProbeOnly"], timeout=20)
        if r.returncode == 0 and "PROBE_OK" in (r.stdout or ""):
            return r.stdout.strip()
    except Exception:
        pass
    return None


def ps_capture(pid, outdir, name, bring_front=False):
    """Capture one window screenshot; returns combined stdout/stderr text."""
    try:
        extra = ["-TargetPid", str(pid), "-OutDir", outdir, "-Name", name]
        if bring_front:
            extra.append("-BringToFront")
        r = _ps_call(extra, timeout=60)
        return (r.stdout or "") + (r.stderr or "")
    except Exception as exc:
        return "PS_ERROR %s" % exc


def backend_retroarch(args, run_dir, adf):
    """RetroArch/PUAE backend: unattended per-frame screenshots + MKV video."""
    import frame_analyze as fa
    out = ensure_dir(os.path.join(run_dir, "retroarch"))
    logdir = ensure_dir(os.path.join(out, "log"))
    cfgdir = ensure_dir(os.path.join(out, "cfg"))
    shots_root = ensure_dir(os.path.join(out, "shots"))
    ra_exe = args.ra_exe or find_first(RA_EXE_CANDIDATES)
    if not ra_exe:
        raise SystemExit("[error] RetroArch not found (pass --ra-exe)")
    core = args.core
    if not core:
        cand = os.path.join(os.path.dirname(ra_exe), "cores", "puae_libretro.dll")
        if os.path.isfile(cand):
            core = cand
        else:
            raise SystemExit("[error] PUAE core not found next to RetroArch "
                             "(pass --core)")
    base_adf = os.path.basename(adf).lower()
    frames = ([int(x) for x in args.frames.split(",") if x.strip()]
              if args.frames else
              (DEFAULT_FRAMES_TEST if "test" in base_adf else DEFAULT_FRAMES_MAIN))
    base_cfg = read_text(RA_BASE_CFG) if os.path.isfile(RA_BASE_CFG) else ""
    info = {"status": "ok", "frames": frames, "report": None, "gif": None}
    log("[retroarch] exe=%s core=%s frames=%s" % (ra_exe, core, frames))

    reps = list(range(1, max(1, args.repeat) + 1))
    for rep in reps:
        rep_dir = ensure_dir(os.path.join(shots_root, "run%d" % rep))
        cfg = os.path.join(cfgdir, "ra_run%d.cfg" % rep)
        write_text(cfg, base_cfg + "\n" + "\n".join([
            'video_fullscreen = "false"',
            'audio_enable = "%s"' % ("true" if args.audio else "false"),
            'threaded_data_runloop_enable = "true"',
            'video_threaded = "false"',
            'screenshot_directory = "%s"' % rep_dir.replace("\\", "/"),
            'recording_output_directory = "%s"' % out.replace("\\", "/"),
        ]) + "\n")
        for f in frames:
            png = os.path.join(rep_dir, "f%05d.png" % f)
            logf = os.path.join(logdir, "ra_f%05d_run%d.log" % (f, rep))
            cmd = [ra_exe, "-L", core, adf, "--appendconfig", cfg,
                   "--max-frames", str(f), "--max-frames-ss",
                   "--max-frames-ss-path", png]
            log("[retroarch] frame %d (rep %d/%d): booting PUAE ..."
                % (f, rep, len(reps)))
            rc, timed_out = run_logged(cmd, logf, args.timeout)
            if timed_out:
                log("  [warn] timeout after %ds - killed (log: %s)"
                    % (args.timeout, logf))
            if os.path.isfile(png):
                normalize_png(png)
                log("  -> %s (%d bytes)" % (png, os.path.getsize(png)))
            else:
                log("  [warn] no screenshot (rc=%s, log: %s)" % (rc, logf))
        if not args.no_analyze:
            rep_report = os.path.join(rep_dir, "report.md")
            rep_gif = os.path.join(rep_dir, "montage.gif")
            res = fa.analyze_dir(rep_dir, report_path=rep_report, gif_path=rep_gif)
            info["report"] = rep_report
            info["gif"] = rep_gif
            info["flags"] = len(res.get("flags", []))

    if args.repeat > 1 and len(reps) > 1:
        cmp_report = os.path.join(shots_root, "determinism.md")
        for rep in reps[1:]:
            fa.compare_dirs(os.path.join(shots_root, "run1"),
                            os.path.join(shots_root, "run%d" % rep),
                            report_path=cmp_report, append=(rep > 2))
        info["determinism"] = cmp_report

    if args.video_frames and args.video_frames > 0:
        vidir = ensure_dir(os.path.join(out, "video"))
        vpath = os.path.join(vidir, "gameplay_%df.mkv" % args.video_frames)
        cfgv = os.path.join(cfgdir, "ra_video.cfg")
        write_text(cfgv, base_cfg + "\n" + "\n".join([
            'video_fullscreen = "false"',
            'audio_enable = "%s"' % ("false" if args.mute else "true"),
            'threaded_data_runloop_enable = "true"',
            'recording_output_directory = "%s"' % vidir.replace("\\", "/"),
        ]) + "\n")
        tmax = int(args.video_frames / 50.0 * 4) + 240
        cmd = [ra_exe, "-L", core, adf, "--appendconfig", cfgv,
               "--max-frames", str(args.video_frames), "--record", vpath,
               # libx264 needs even dimensions; PUAE output here is 360x287
               # (odd height -> 0-byte mkv without an explicit size).
               "--size", "720x576"]
        log("[retroarch] video run: %d emulated frames (~%d s) ..."
            % (args.video_frames, args.video_frames // 50))
        rc, timed_out = run_logged(cmd, os.path.join(logdir, "ra_video.log"), tmax)
        if os.path.isfile(vpath) and os.path.getsize(vpath) > 10000:
            info["video"] = vpath
            log("  -> %s (%.1f MB)" % (vpath, os.path.getsize(vpath) / 1e6))
        else:
            log("  [warn] video missing/small (rc=%s, timed_out=%s, log: %s)"
                % (rc, timed_out, os.path.join(logdir, "ra_video.log")))
    return info


def backend_winuae(args, run_dir, adf):
    """WinUAE backend: generated .uae config + timed window captures."""
    import frame_analyze as fa
    out = ensure_dir(os.path.join(run_dir, "winuae"))
    shots = ensure_dir(os.path.join(out, "shots"))
    wu = args.winuae_exe or find_first(WINUAE_CANDIDATES)
    if not wu:
        raise SystemExit("[error] WinUAE not found (pass --winuae-exe)")
    if process_running("winuae64.exe") and not args.force:
        raise SystemExit("[error] WinUAE already running - close it or pass "
                         "--force (this tool only kills its own PID)")
    info = {"status": "ok", "report": None, "gif": None}

    # --- generate config from template (paths -> this workspace) ---
    if not os.path.isfile(WU_TEMPLATE):
        raise SystemExit("[error] template missing: %s" % WU_TEMPLATE)
    tpl = read_text(WU_TEMPLATE)
    ks = os.path.join(ROOT, "Kickstart", "kick34005.A500")
    if not os.path.isfile(ks):
        kdir = os.path.join(ROOT, "Kickstart")
        alts = (sorted(f for f in os.listdir(kdir) if f.lower().endswith(".a500"))
                if os.path.isdir(kdir) else [])
        if not alts:
            raise SystemExit("[error] no A500 Kickstart ROM under %s" % kdir)
        ks = os.path.join(kdir, alts[0])
    tpl = re.sub(r"(?m)^kickstart_rom_file=.*$",
                 lambda m: "kickstart_rom_file=" + ks, tpl)
    tpl = re.sub(r"(?m)^floppy0=.*$", lambda m: "floppy0=" + adf, tpl)
    if args.mute:
        tpl = re.sub(r"(?m)^sound_volume_paula=.*$",
                     lambda m: "sound_volume_paula=100", tpl)
        tpl = re.sub(r"(?m)^sound_volume_master=.*$",
                     lambda m: "sound_volume_master=100", tpl)
    cfg = os.path.join(out, "winuae_capture.uae")
    write_text(cfg, tpl)
    log("[winuae] config: %s" % cfg)

    # --- launch (positional config; -f fallback like tools/start_winuae.bat) ---
    log("[winuae] launch: %s <config>" % wu)
    p = subprocess.Popen([wu, cfg], cwd=ROOT)
    time.sleep(4.0)
    if p.poll() is not None:
        log("[winuae] positional-config launch exited (rc=%s) - retry with -f"
            % p.returncode)
        p = subprocess.Popen([wu, "-f", cfg], cwd=ROOT)
        time.sleep(4.0)
        if p.poll() is not None:
            kill_pid(p.pid)
            raise SystemExit("[error] WinUAE exits immediately (rc=%s) - "
                             "check config: %s" % (p.returncode, cfg))

    # --- wait for the Amiga window ---
    win_info = None
    deadline = time.time() + 60
    while time.time() < deadline:
        win_info = ps_probe(p.pid)
        if win_info:
            break
        if p.poll() is not None:
            break
        time.sleep(1.5)
    if not win_info:
        kill_pid(p.pid)
        raise SystemExit("[error] WinUAE window did not appear within 60s "
                         "(PID %d)" % p.pid)
    log("[winuae] window: %s" % win_info)
    log("[winuae] boot wait %.0fs (Kickstart + startup-sequence + LOADING) ..."
        % args.boot_wait)
    time.sleep(args.boot_wait)

    # --- timed window captures (wall-clock, not emulated frames) ---
    for i in range(args.shots):
        name = "cap%02d" % i
        res = ps_capture(p.pid, shots, name, bring_front=args.bring_to_front)
        lines = (res or "").strip().splitlines()
        log("  [%02d] %s" % (i, lines[-1] if lines else "no output"))
        if i < args.shots - 1:
            time.sleep(args.interval)
    if not args.keep_open:
        kill_pid(p.pid)
        log("[winuae] closed PID %d" % p.pid)

    if not args.no_analyze:
        info["report"] = os.path.join(shots, "report.md")
        info["gif"] = os.path.join(shots, "montage.gif")
        res = fa.analyze_dir(shots, report_path=info["report"], gif_path=info["gif"])
        info["flags"] = len(res.get("flags", []))
        info["shots"] = res.get("frames", 0)
    return info


def backend_pc(args, run_dir):
    """PC reference backend: headless PPM frame dump -> PNG."""
    import frame_analyze as fa
    out = ensure_dir(os.path.join(run_dir, "pc"))
    shots = ensure_dir(os.path.join(out, "shots"))
    ppm_dir = ensure_dir(os.path.join(out, "ppm"))
    exe = args.pc_exe or find_first([os.path.join(ROOT, n) for n in PC_EXE_NAMES])
    if not exe:
        raise SystemExit("[error] strudelforce GUI exe not found in %s" % ROOT)
    # NOTE: the exe parses --dump args token-wise; the basis path must not
    # contain spaces (project root and captures/ never do).
    basis = os.path.join(ppm_dir, "pc")
    cmd = [exe, "--dump", str(args.dump_frames), basis]
    log("[pc] %s --dump %d <basis=%s>" % (os.path.basename(exe),
                                          args.dump_frames, basis))
    rc, timed_out = run_logged(cmd, os.path.join(out, "pc_dump.log"),
                               max(args.timeout, 600), cwd=ROOT)
    ppms = (sorted(f for f in os.listdir(ppm_dir) if f.lower().endswith(".ppm"))
            if os.path.isdir(ppm_dir) else [])
    info = {"status": "ok", "report": None, "gif": None, "ppm": len(ppms)}
    if not ppms:
        info["status"] = ("FAILED: no PPMs produced (rc=%s, timed_out=%s)"
                          % (rc, timed_out))
        return info
    # PPM -> PNG with the pure-python project converter
    import importlib.util
    if not os.path.isfile(PPM2PNG):
        raise SystemExit("[error] converter missing: %s" % PPM2PNG)
    spec = importlib.util.spec_from_file_location("ppm2png", PPM2PNG)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for ppm in ppms:
        src = os.path.join(ppm_dir, ppm)
        dst = os.path.join(shots, os.path.splitext(ppm)[0] + ".png")
        mod.ppm_to_png(src, dst)
    log("[pc] converted %d PPM -> PNG in %s" % (len(ppms), shots))
    if not args.no_analyze:
        info["report"] = os.path.join(shots, "report.md")
        info["gif"] = os.path.join(shots, "montage.gif")
        res = fa.analyze_dir(shots, report_path=info["report"], gif_path=info["gif"])
        info["flags"] = len(res.get("flags", []))
    return info


def main():
    ap = argparse.ArgumentParser(
        description="Multi-emulator capture & bug-hunting harness for STRUDELFORCE.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/emu_capture/emu_capture.py --emu retroarch --adf test\n"
               "  python tools/emu_capture/emu_capture.py --emu all --adf test --video 1000\n"
               "  python tools/emu_capture/emu_capture.py --emu retroarch --adf test --repeat 2\n")
    ap.add_argument("--emu", default="all",
                    help="comma list: retroarch,winuae,pc,all (default: all)")
    ap.add_argument("--adf", default="test",
                    help="'test', 'main' or path to an .adf (default: test)")
    ap.add_argument("--frames", default="",
                    help="comma list of emulated frame numbers for RA shots")
    ap.add_argument("--video", nargs="?", const=1000, type=int, default=0,
                    dest="video_frames", metavar="FRAMES",
                    help="RA: also record an MKV of FRAMES emulated frames "
                         "(default 1000 when flag present)")
    ap.add_argument("--repeat", type=int, default=1,
                    help="RA: repeat every frame K times (determinism check)")
    ap.add_argument("--dump-frames", type=int, default=150,
                    help="PC backend: --dump frame count (default 150)")
    ap.add_argument("--shots", type=int, default=12,
                    help="WinUAE: number of window captures (default 12)")
    ap.add_argument("--interval", type=float, default=1.5,
                    help="WinUAE: seconds between captures (default 1.5)")
    ap.add_argument("--boot-wait", type=float, default=12.0,
                    help="WinUAE: seconds to wait after launch (default 12)")
    ap.add_argument("--timeout", type=int, default=300,
                    help="per-run timeout in seconds (default 300)")
    ap.add_argument("--audio", action="store_true",
                    help="RA shot runs: enable audio (default off)")
    ap.add_argument("--mute", action="store_true",
                    help="mute audio (WinUAE config / RA video)")
    ap.add_argument("--bring-to-front", action="store_true",
                    help="WinUAE captures: force the window to the foreground")
    ap.add_argument("--keep-open", action="store_true",
                    help="WinUAE: do not close it after the captures")
    ap.add_argument("--force", action="store_true",
                    help="run even if an emulator instance is already open")
    ap.add_argument("--no-analyze", action="store_true",
                    help="capture only, skip analysis/GIF/report")
    ap.add_argument("--out", default=os.path.join(ROOT, "captures"),
                    help="output root (default: <repo>/captures)")
    ap.add_argument("--ra-exe", default=None, help="override RetroArch path")
    ap.add_argument("--core", default=None, help="override PUAE core path")
    ap.add_argument("--winuae-exe", default=None, help="override WinUAE path")
    ap.add_argument("--pc-exe", default=None, help="override PC reference exe path")
    args = ap.parse_args()

    runid = time.strftime("%Y%m%d_%H%M%S")
    run_dir = ensure_dir(os.path.join(args.out, runid))
    adf = resolve_adf(args)
    log("[run] id=%s" % runid)
    log("[run] adf=%s" % adf)
    log("[run] out=%s" % run_dir)

    emus = [e.strip().lower() for e in args.emu.split(",") if e.strip()]
    if "all" in emus:
        emus = ["retroarch", "winuae", "pc"]
    seen = set()
    emus = [e for e in emus if not (e in seen or seen.add(e))]

    summary = []
    for emu in emus:
        log("=" * 64)
        log("[run] backend: %s" % emu)
        if (emu == "retroarch" and process_running("retroarch.exe")
                and not args.force):
            log("[skip] RetroArch already running (manual session?) - "
                "--force to override")
            summary.append((emu, {"status": "skipped (RetroArch running)"}))
            continue
        if (emu == "winuae" and process_running("winuae64.exe")
                and not args.force):
            log("[skip] WinUAE already running - --force to override")
            summary.append((emu, {"status": "skipped (WinUAE running)"}))
            continue
        try:
            if emu == "retroarch":
                r = backend_retroarch(args, run_dir, adf)
            elif emu == "winuae":
                r = backend_winuae(args, run_dir, adf)
            elif emu == "pc":
                r = backend_pc(args, run_dir)
            else:
                log("[warn] unknown backend '%s' - skipped" % emu)
                continue
        except SystemExit as exc:
            log("[error] %s" % exc)
            r = {"status": "FAILED: %s" % exc}
        except Exception as exc:
            import traceback
            traceback.print_exc()
            r = {"status": "ERROR: %s" % exc}
        summary.append((emu, r))

    log("=" * 64)
    log("[done] run directory: %s" % run_dir)
    for emu, r in summary:
        log("  %-10s %s" % (emu, r.get("status", "ok")))
        for key in ("video", "report", "gif", "determinism"):
            if r.get(key):
                log("             %-13s %s" % (key + ":", r[key]))
        if r.get("flags"):
            log("             anomalies:    %d (see report.md)" % r["flags"])
    log("[done] eyeball the montage.gif files; report.md lists FLASH/BIGDIFF/"
        "ALT candidates and _diff/ images automatically.")


if __name__ == "__main__":
    main()