#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""frame_analyze.py - Flicker / frame-diff / determinism analysis for
captured PNG sequences. Used by emu_capture.py; also standalone:

  python tools/emu_capture/frame_analyze.py <shots_dir> [--report R] [--gif G]
  python tools/emu_capture/frame_analyze.py --compare <dirA> <dirB> [--report R]

Detection heuristics (tuned for the known "Weiss-Flackern" playfield bug):
  FLASH     - near-white pixel ratio spikes above max(2%, 5x median)
  BIGDIFF   - more than 25% of pixels change between two consecutive frames
  ALT       - A/B alternation: frame i differs strongly from i-1 and i+1 while
              i-1 and i+1 are similar to each other (copper-race signature)
Determinism compare: the same scene captured repeatedly (e.g. RetroArch
--max-frames runs) must be pixel-identical; any mismatch is a timing/race
finding and must be investigated (see AGENTS.md "LCG-Determinismus ist
heilig").
"""
import argparse
import os
import sys

WHITE_LEVEL = 200        # min-channel threshold for "near white"
WHITE_RATIO_FLAG = 0.02  # absolute white-ratio that raises a FLASH flag
DIFF_RATIO_FLAG = 0.25   # changed-pixel ratio between frames -> BIGDIFF
DIFF_TOL = 24            # per-channel delta counted as "changed"
MISMATCH_TOL = 8         # compare_dirs: per-channel delta counted as diff


def _load_pngs(dirpath):
    """Load all top-level PNGs of a directory, sorted by name."""
    from PIL import Image
    out = []
    if not os.path.isdir(dirpath):
        return out
    for f in sorted(os.listdir(dirpath)):
        if not f.lower().endswith(".png"):
            continue
        try:
            im = Image.open(os.path.join(dirpath, f)).convert("RGB")
            out.append((f, im))
        except Exception as exc:
            print("[analyze] skip %s (%s)" % (f, exc))
    return out


def _frame_metrics(arr):
    """Mean luminance + near-white pixel ratio of an int16 HxWx3 array."""
    import numpy as np
    white = float(np.all(arr >= WHITE_LEVEL, axis=2).mean())
    return float(arr.mean()), white


def _make_gif(imgs, gif_path, max_montage=40, width=160):
    """Animated montage (downscaled thumbnails, 8 fps) for eyeballing."""
    from PIL import Image
    if not imgs:
        return None
    seq = imgs
    if len(imgs) > max_montage:
        step = (len(imgs) - 1) / float(max_montage - 1)
        idx = sorted(set(int(round(i * step)) for i in range(max_montage)))
        seq = [imgs[i] for i in idx]
    w = width
    h0 = seq[0][1]
    h = max(1, int(round(h0.height * w / float(h0.width))))
    thumbs = [im.resize((w, h), Image.NEAREST) for _, im in seq]
    try:
        thumbs[0].save(gif_path, save_all=True, append_images=thumbs[1:],
                       duration=125, loop=0)
        return gif_path
    except Exception as exc:
        print("[analyze] GIF failed: %s" % exc)
        return None


def analyze_dir(shots_dir, report_path=None, gif_path=None,
                white_ratio_flag=WHITE_RATIO_FLAG, diff_ratio_flag=DIFF_RATIO_FLAG,
                max_montage=40):
    """Analyze a PNG sequence; write report.md + montage.gif; return findings."""
    import numpy as np
    imgs = _load_pngs(shots_dir)
    findings = {"dir": shots_dir, "frames": len(imgs), "flags": [],
                "report": report_path, "gif": None}
    if not imgs:
        print("[analyze] no PNGs in %s" % shots_dir)
        return findings

    rows = []
    whites = []
    diffs = []
    prev = None
    for name, im in imgs:
        arr = np.asarray(im, dtype=np.int16)
        mean, white = _frame_metrics(arr)
        diff_ratio = -1.0
        diff_mean = -1.0
        if prev is not None and arr.shape == prev.shape:
            d = np.abs(arr - prev).max(axis=2)
            diff_ratio = float((d > DIFF_TOL).mean())
            diff_mean = float(d.mean())
        rows.append({"name": name, "size": im.size, "mean": mean,
                     "white": white, "diff_ratio": diff_ratio,
                     "diff_mean": diff_mean, "flags": []})
        whites.append(white)
        if diff_ratio >= 0:
            diffs.append(diff_ratio)
        prev = arr

    med_white = float(np.median(whites)) if whites else 0.0
    med_diff = float(np.median(diffs)) if diffs else 0.0

    # --- flag detection ---
    for i, row in enumerate(rows):
        # FLASH: near-white spike vs. the sequence baseline
        if row["white"] > max(white_ratio_flag, 5.0 * med_white):
            row["flags"].append("FLASH")
        # BIGDIFF: big change to previous frame (only if the sequence is
        # otherwise calm, so busy gameplay does not flag every frame)
        if row["diff_ratio"] > diff_ratio_flag and med_diff < diff_ratio_flag:
            row["flags"].append("BIGDIFF")
        # ALT: A/B alternation signature (copper race candidate)
        if (i >= 1 and i + 1 < len(rows)
                and row["diff_ratio"] > 0.08
                and rows[i - 1]["diff_ratio"] > 0.08):
            a = np.asarray(imgs[i - 1][1], dtype=np.int16)
            b = np.asarray(imgs[i + 1][1], dtype=np.int16)
            if a.shape == b.shape:
                d = np.abs(a - b).max(axis=2)
                if float((d > DIFF_TOL).mean()) < 0.02:
                    row["flags"].append("ALT")
        for kind in row["flags"]:
            findings["flags"].append(
                (row["name"], kind,
                 "white=%.1f%% diff=%.1f%%" % (row["white"] * 100,
                                               max(row["diff_ratio"], 0.0) * 100)))

    # --- diff images for flagged frames (against previous frame) ---
    if findings["flags"]:
        from PIL import Image
        diff_dir = os.path.join(shots_dir, "_diff")
        os.makedirs(diff_dir, exist_ok=True)
        for i, row in enumerate(rows):
            if row["flags"] and i >= 1:
                a = np.asarray(imgs[i - 1][1], dtype=np.int16)
                b = np.asarray(imgs[i][1], dtype=np.int16)
                if a.shape == b.shape:
                    d = np.clip(np.abs(a - b).max(axis=2) * 6, 0, 255).astype("uint8")
                    Image.fromarray(d, mode="L").save(
                        os.path.join(diff_dir, "diff_%s.png" % row["name"]))

    if gif_path:
        findings["gif"] = _make_gif(imgs, gif_path, max_montage=max_montage)
    if report_path:
        _write_report(report_path, rows, med_white, med_diff, findings, shots_dir)
    return findings


def _write_report(path, rows, med_white, med_diff, findings, shots_dir):
    lines = []
    lines.append("# Frame analysis - %s"
                 % os.path.basename(os.path.normpath(shots_dir)))
    lines.append("")
    lines.append("Frames: %d | median white: %.2f%% | median diff: %.2f%%"
                 % (len(rows), med_white * 100, med_diff * 100))
    lines.append("")
    lines.append("| frame | size | mean | white%% | diff%% | diffmean | flags |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in rows:
        lines.append("| %s | %dx%d | %.1f | %.2f | %.2f | %.2f | %s |" % (
            r["name"], r["size"][0], r["size"][1], r["mean"],
            r["white"] * 100, r["diff_ratio"] * 100, r["diff_mean"],
            ",".join(r["flags"]) or "-"))
    lines.append("")
    lines.append("## Findings")
    if findings["flags"]:
        for name, kind, detail in findings["flags"]:
            lines.append("- **%s** `%s`: %s (see `_diff/diff_%s.png`)"
                         % (kind, name, detail, name))
    else:
        lines.append("- No FLASH/BIGDIFF/ALT anomalies detected.")
    lines.append("")
    if findings.get("gif"):
        lines.append("Montage: `%s`" % os.path.basename(findings["gif"]))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def compare_dirs(dir_a, dir_b, report_path=None, append=False):
    """Compare two capture directories by filename; count mismatching pixels.

    Used for the determinism check: the same emulated frame captured in
    separate runs must be pixel-identical (AGENTS.md: LCG determinism is
    sacred). Any mismatch indicates a timing/race dependency.
    """
    import numpy as np
    from PIL import Image
    if not (os.path.isdir(dir_a) and os.path.isdir(dir_b)):
        print("[compare] missing dir: %s / %s" % (dir_a, dir_b))
        return {"pairs": 0, "deterministic": False}
    names = sorted(set(n for n in os.listdir(dir_a) if n.lower().endswith(".png"))
                   & set(n for n in os.listdir(dir_b) if n.lower().endswith(".png")))
    results = []
    for n in names:
        ia = Image.open(os.path.join(dir_a, n)).convert("RGB")
        ib = Image.open(os.path.join(dir_b, n)).convert("RGB")
        if ia.size != ib.size:
            results.append((n, -1.0, "%s vs %s" % (ia.size, ib.size)))
            continue
        a = np.asarray(ia, dtype=np.int16)
        b = np.asarray(ib, dtype=np.int16)
        ratio = float(np.any(np.abs(a - b) > MISMATCH_TOL, axis=2).mean())
        results.append((n, ratio, ""))
    det = bool(results) and all(r[1] == 0.0 for r in results)
    worst = sorted([r for r in results if r[1] >= 0], key=lambda r: -r[1])[:10]
    text = []
    text.append("## Determinism compare: %s vs %s"
                % (os.path.basename(os.path.normpath(dir_a)),
                   os.path.basename(os.path.normpath(dir_b))))
    text.append("")
    text.append("Compared pairs: %d | verdict: **%s**"
                % (len(results), "PIXEL-IDENTICAL" if det else "NON-DETERMINISTIC"))
    if worst and not det:
        text.append("")
        text.append("| file | mismatched pixels | note |")
        text.append("|---|---|---|")
        for n, ratio, note in worst:
            text.append("| %s | %.4f%% | %s |" % (n, ratio * 100, note))
    block = "\n".join(text) + "\n"
    if report_path:
        mode = "a" if (append and os.path.isfile(report_path)) else "w"
        with open(report_path, mode, encoding="utf-8", newline="\n") as f:
            f.write(("\n" if mode == "a" else "") + block)
    print(block.strip())
    return {"pairs": len(results), "deterministic": det}


def main():
    ap = argparse.ArgumentParser(description="Frame sequence flicker/diff analysis")
    ap.add_argument("shots_dir", nargs="?", default=None)
    ap.add_argument("--compare", nargs=2, metavar=("DIR_A", "DIR_B"), default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--gif", default=None)
    ap.add_argument("--no-gif", action="store_true")
    args = ap.parse_args()
    if args.compare:
        compare_dirs(args.compare[0], args.compare[1], report_path=args.report)
        return
    if not args.shots_dir:
        ap.error("shots_dir or --compare required")
    rep = args.report or os.path.join(args.shots_dir, "report.md")
    gif = args.gif or (None if args.no_gif
                       else os.path.join(args.shots_dir, "montage.gif"))
    f = analyze_dir(args.shots_dir, report_path=rep, gif_path=gif)
    print("[analyze] %d frames, %d flags -> %s" % (f["frames"], len(f["flags"]), rep))
    for name, kind, detail in f["flags"][:20]:
        print("  %s %s: %s" % (kind, name, detail))


if __name__ == "__main__":
    main()