#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
STRUDELFORCE — Slim-Snapshot-Builder (Phase A, VS Code-Agent)
=============================================================
Baut den SLIM-SNAPSHOT für den kiwi-secure-Chat-2:

  1. Snapshot-Verzeichnis aus EXAKTER Dateiliste (Gruppen A–F)
  2. captains_log.md gekappt (letzte 30 Einträge)
  3. manifest_slim.json  (Pfad + Größe + SHA-256 je Datei)
  4. Self-extraktenden Injector  →  STRUDELFORCE_SLIM_kiwi.py
  5. PRÜF-SCHLEIFE (Pflicht):
       --list → Dateianzahl
       SHA-256-Verifikation 100 % grün
       Größe < 850.000 Byte (Tripwire > 600 KB Warnung,
       > 850 KB → Hard-Cut-Reihenfolge ①..④)

Aufruf:
  python build_slim_snapshot.py --root /pfad/zum/strudelforce \
      [--out ./slim_build] [--injector STRUDELFORCE_SLIM_kiwi.py]

Falls tools/kiwi/build_smart_injector.py im Projekt existiert, kann das
Manifest dort gefüttert werden; dieses Skript ist der Fallback
(= "build_kiwi_injector.py mit Dateiliste") und erzeugt dasselbe Format.
"""
import argparse, base64, hashlib, io, json, os, re, shutil, sys, zipfile

# ---------------------------------------------------------------------------
# EXAKTE DATEILISTE (Ausgabe A2)
# ---------------------------------------------------------------------------
GROUP_A = [  # Kern-Sim & Logik (ALLES)
    "src/strudelforce.h", "src/game_main.c", "src/game_logic.c",
    "src/engine_core.c", "src/core_sim.h", "src/core_sim_sf.c",
    "src/sf_interfaces.h", "src/sf_mixer.h", "src/level_engine.c",
    "src/level_engine.h", "src/level_data.h", "src/strudel_cleanroom.h",
    "src/strudel_sketch.h", "src/strudel_test_tracks.h", "src/test_suite.c",
    "src/biomes.c", "src/localization.h", "src/win_audio.h",
    "src/cyber_paula.h",
]
GROUP_B = [  # GUI-Referenz (wichtig für GUI-Patch Phase 2)
    "src/gui_main.c",
]
GROUP_C = [  # Python-Oracles (in kiwi das einzige Verifikationsmittel)
    "verify_core_sim.py", "verify_headless.py", "verify_audio_matrix.py",
    "verify_livecode.py",
]
GROUP_D = [  # Doku
    "AGENTS.md", "TODO.md",
    "docs/KIWI_INJECTOR_GUIDE.md", "docs/SLIM_BOOTSTRAP.md",
    "docs/KIWI_PERSISTENCE_GUIDE.md", "docs/KIWI_HANDOFF_WORKFLOW.md",
    "docs/HANDOFF_SMITH.md", "docs/kiwi_level_config_reference.h",
    "docs/ITEMS_LEVELUP.md", "docs/LOCAL_ONLY_TESTS.md",
    "docs/specs/AGENT_1_CORE_GAMEPLAY.md",
]
GROUP_E = [  # Build/Transport (tools/kiwi/* wird dynamisch ergänzt)
    "Makefile", "build_msvc.bat", "BUILD_GUIDE.md", "MANIFEST.json",
]
GROUP_F = [  # neu aus A1 (+ Phase-B-Prompt)
    "src/testapi.h", "src/testapi_filechan.c", "src/main_testapi.c",
    "tests/mcp_test_api.md", "docs/kiwi_phase3/mcp_testapi_spec.md",
    "docs/kiwi_prompt_chat2.txt",
]

# Hard-Cut-Reihenfolge (> 850 KB)
HARD_CUT_ORDER = [
    ("src/gui_main.c", "① gui_main.c gestrichen"),
    ("level_data.h",   "② level_data.h gekürzt (letzte 50 % Zeilen)"),
    ("trunc_docs",     "③ gekappte Doku gestrichen"),
    ("strudel_hdrs",   "④ strudel_*-Header gestrichen"),
]
TRUNC_DOCS = ["docs/HANDOFF_SMITH.md", "docs/ITEMS_LEVELUP.md",
              "docs/LOCAL_ONLY_TESTS.md", "docs/specs/AGENT_1_CORE_GAMEPLAY.md"]
STRUDEL_HDRS = ["src/strudel_cleanroom.h", "src/strudel_sketch.h",
                "src/strudel_test_tracks.h"]

# ---------------------------------------------------------------------------
# Captains-Log-Kappung: letzte 30 Einträge
# ---------------------------------------------------------------------------
def truncate_captains_log(path, n=30):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    lines = text.splitlines()
    starts = [i for i, l in enumerate(lines) if re.match(r"^#{2,3}\s", l)]
    if len(starts) >= 2:
        keep_from = starts[-n] if len(starts) > n else starts[0]
        kept = lines[keep_from:]
        header = ("> GEKAPPT: nur die letzten %d Einträge von %d "
                  "(Slim-Snapshot, Phase A).\n\n"
                  % (min(n, len(starts)), len(starts)))
        return header + "\n".join(kept) + "\n"
    return text[-10000:]  # Fallback: letzte ~10 KB

def collect_tools_kiwi(root):
    out = []
    d = os.path.join(root, "tools", "kiwi")
    if os.path.isdir(d):
        for dirpath, _, files in os.walk(d):
            for fn in sorted(files):
                p = os.path.join(dirpath, fn)
                out.append(os.path.relpath(p, root).replace(os.sep, "/"))
    return out

def build_snapshot(root, outdir, removed=()):
    """Kopiert die exakte Dateiliste nach outdir. Gibt (manifest, missing)."""
    manifest, missing, skipped = [], [], list(removed)
    all_files = (GROUP_A + GROUP_B + GROUP_C + GROUP_D +
                 collect_tools_kiwi(root) + GROUP_F)

    def put(rel, data=None, note=""):
        if rel in skipped:
            return
        src = os.path.join(root, *rel.split("/"))
        dst = os.path.join(outdir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if data is None:
            if not os.path.isfile(src):
                missing.append(rel)
                return
            data = open(src, "rb").read()
        with open(dst, "wb") as f:
            f.write(data)
        entry = {"path": rel, "size": len(data),
                 "sha256": hashlib.sha256(data).hexdigest()}
        if note:
            entry["note"] = note
        manifest.append(entry)

    for rel in all_files:
        put(rel)
    cl = os.path.join(root, "captains_log.md")
    if os.path.isfile(cl) and "captains_log.md" not in skipped:
        put("captains_log.md",
            truncate_captains_log(cl).encode("utf-8"),
            "gekürzt: letzte 30 Einträge")
    return manifest, missing

# ---------------------------------------------------------------------------
# Injector-Template (self-extraktend, SHA-256-Verifikation)
# ---------------------------------------------------------------------------
INJECTOR_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STRUDELFORCE_SLIM_kiwi.py — self-extraktender Slim-Snapshot-Injector.
Erzeugt von build_slim_snapshot.py (Phase A).  NUTZUNG:
  python STRUDELFORCE_SLIM_kiwi.py            # extrahiert + verifiziert
  python STRUDELFORCE_SLIM_kiwi.py <ziel>     # extrahiert nach <ziel>
  python STRUDELFORCE_SLIM_kiwi.py --list     # nur Dateiliste + Größen
  python STRUDELFORCE_SLIM_kiwi.py --verify   # nur SHA-256-Check
"""
import base64, hashlib, io, json, os, sys, zipfile

PAYLOAD = """__PAYLOAD_B64__"""

def _zip():
    return zipfile.ZipFile(io.BytesIO(base64.b64decode(PAYLOAD)))

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    zf = _zip()
    manifest = json.loads(zf.read("manifest_slim.json").decode("utf-8"))
    files = {e["path"]: e for e in manifest["files"]}

    if mode == "--list":
        print("STRUDELFORCE SLIM SNAPSHOT — %d Dateien, %d Byte gesamt"
              % (len(files), sum(e["size"] for e in files.values())))
        for e in manifest["files"]:
            print("  %-48s %8d  %s%s" % (
                e["path"], e["size"], e["sha256"][:12],
                "  [" + e["note"] + "]" if "note" in e else ""))
        return 0

    target = sys.argv[1] if mode not in ("", "--verify") else "."
    ok = fail = 0
    for e in manifest["files"]:
        data = zf.read(e["path"])
        h = hashlib.sha256(data).hexdigest()
        good = (h == e["sha256"] and len(data) == e["size"])
        if mode == "--verify":
            print("%s  %s  %s" % ("OK  " if good else "FAIL",
                                  e["sha256"][:16], e["path"]))
            ok += 1 if good else 0; fail += 0 if good else 1
            continue
        dst = os.path.join(target, e["path"])
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        print("%s  %s  %s" % ("OK  " if good else "FAIL",
                              e["sha256"][:16], e["path"]))
        ok += 1 if good else 0; fail += 0 if good else 1
    print("Verifikation: %d OK, %d FAIL" % (ok, fail))
    return 0 if fail == 0 else 2

if __name__ == "__main__":
    sys.exit(main())
'''

def make_injector(outdir, injector_path, manifest_entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as z:
        mf = {"schema": "strudelforce_slim_manifest", "version": "1.0",
              "files": manifest_entries}
        z.writestr("manifest_slim.json",
                   json.dumps(mf, indent=1, ensure_ascii=False))
        for e in manifest_entries:
            z.writestr(e["path"],
                       open(os.path.join(outdir, *e["path"].split("/")),
                            "rb").read())
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    code = INJECTOR_TEMPLATE.replace("__PAYLOAD_B64__", b64)
    with open(injector_path, "w", encoding="utf-8") as f:
        f.write(code)
    return os.path.getsize(injector_path)

def run_checkloop(injector_path, expected_count, warn=600_000,
                  hard=850_000):
    import subprocess
    print("\n=== PRÜF-SCHLEIFE (A3) ===")
    r = subprocess.run([sys.executable, injector_path, "--list"],
                       capture_output=True, text=True)
    first = r.stdout.splitlines()[0] if r.stdout else ""
    m = re.search(r"(\d+) Dateien", first)
    n = int(m.group(1)) if m else -1
    print("1) --list → %d Dateien (erwartet %d): %s"
          % (n, expected_count, "OK" if n == expected_count else "MISMATCH"))
    r = subprocess.run([sys.executable, injector_path, "--verify"],
                       capture_output=True, text=True)
    mv = re.search(r"Verifikation: (\d+) OK, (\d+) FAIL", r.stdout)
    ok_n = int(mv.group(1)) if mv else 0
    fail_n = int(mv.group(2)) if mv else 999
    green = (fail_n == 0 and ok_n > 0)
    print("2) SHA-256-Verifikation: %s (%d OK, %d FAIL)"
          % ("100 % GRÜN" if green else "FEHLER!", ok_n, fail_n))
    size = os.path.getsize(injector_path)
    print("3) wc -c → %d Byte" % size)
    if size > hard:
        print("   HARD-LIMIT überschritten (> %d) → Hard-Cut nötig!" % hard)
        return False, size
    if size > warn:
        print("   TRIPWIRE: > %d Byte → Warnung melden!" % warn)
    else:
        print("   unter Tripwire (%d) — OK" % warn)
    return True, size

def rebuild(args, outdir, removed, cut_level_data):
    shutil.rmtree(outdir, ignore_errors=True)
    os.makedirs(outdir)
    manifest, missing = build_snapshot(args.root, outdir, removed)
    if cut_level_data:
        p = os.path.join(args.root, "src", "level_data.h")
        if os.path.isfile(p):
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
            half = "\n".join(lines[:len(lines) // 2]) + \
                   "\n/* SLIM-CUT: restliche Levels entfernt (Hard-Cut ②) */\n"
            data = half.encode("utf-8")
            open(os.path.join(outdir, "src", "level_data.h"),
                 "wb").write(data)
            manifest = [e for e in manifest if e["path"] != "src/level_data.h"]
            manifest.append({"path": "src/level_data.h", "size": len(data),
                             "sha256": hashlib.sha256(data).hexdigest(),
                             "note": "Hard-Cut ②: 50 % gekürzt"})
    return manifest, missing

# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True,
                    help="Projekt-Root von STRUDELFORCE")
    ap.add_argument("--out", default="./slim_build")
    ap.add_argument("--injector", default="STRUDELFORCE_SLIM_kiwi.py")
    args = ap.parse_args()

    outdir = os.path.join(args.out, "snapshot")
    os.makedirs(outdir, exist_ok=True)
    removed = set()
    cut_level_data = False
    manifest, missing = build_snapshot(args.root, outdir)

    inj = os.path.join(args.out, args.injector)
    size = make_injector(outdir, inj, manifest)
    ok, size = run_checkloop(inj, len(manifest))

    # Hard-Cut-Schleife:  ① gui_main.c  ② level_data.h 50 % kürzen
    # ③ gekappte Doku streichen  ④ strudel_*-Header streichen
    step = 0
    while not ok and step < len(HARD_CUT_ORDER):
        cut, msg = HARD_CUT_ORDER[step]
        step += 1
        print("\nHARD-CUT %s" % msg)
        if cut == "src/gui_main.c":
            removed.add("src/gui_main.c")
        elif cut == "level_data.h":
            cut_level_data = True
        elif cut == "trunc_docs":
            removed.update(TRUNC_DOCS)
        elif cut == "strudel_hdrs":
            removed.update(STRUDEL_HDRS)
        manifest, missing = rebuild(args, outdir, removed, cut_level_data)
        size = make_injector(outdir, inj, manifest)
        ok, size = run_checkloop(inj, len(manifest))

    with open(os.path.join(args.out, "manifest_slim.json"), "w",
              encoding="utf-8") as f:
        json.dump({"schema": "strudelforce_slim_manifest", "version": "1.0",
                   "files": manifest}, f, indent=1, ensure_ascii=False)

    print("\n=== ERGEBNIS ===")
    print("Injector:  %s  (%d Byte)" % (inj, size))
    print("Manifest:  %s" % os.path.join(args.out, "manifest_slim.json"))
    if missing:
        print("FEHLEND im Projekt-Root (nicht gepackt!):")
        for m in missing:
            print("  - %s" % m)
    print("OK" if ok else "NICHT OK — Größe immer noch > 850 KB")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
