#!/usr/bin/env python3
"""Check that David's saved media files and data/media.csv agree.

The link between a saved file and a media.csv row lives in a private list in the
Media folder, not in this public repo:

    <Media>/_catalogue/assets.csv     path,media_csv_id,role,note

  path          file path relative to the Media folder, with forward slashes
                (a path ending in "/" accounts for a whole folder, e.g. the SPIA logo kit)
  media_csv_id  the `id` of the row in data/media.csv; blank = deliberately no row
                (talks, portraits, logos, drafts that never ran); "?" = not decided yet
  role          clip | still | article | prep | talk | event | draft | portrait | brand | cv | catalogue | other
  note          free text

The row ids in media.csv never change (see tools/build_media.py), so the list survives a
reorganisation of the folder: a moved file is found again by its name (--fix rewrites the path).

Checks (exit code 1 if any of the first five finds something):
  1. missing    a path in assets.csv that is not on disk (with the new location if the
                same file name turns up elsewhere)
  2. unlisted   a file in the Media folder that assets.csv does not cover
  3. unknown    a media_csv_id that is not a row in media.csv
  4. catalogue  a clip in _catalogue/catalogue.csv whose media_csv_id disagrees with assets.csv,
                or a video/audio file that catalogue.csv does not list yet
                (run _catalogue/build_catalogue.py)
  5. undecided  rows with media_csv_id "?"
  Report only:  media.csv rows with a saved file, and tv/radio rows without a saved clip
                (listed with --list-rows)

Usage
  python3 tools/check_media_assets.py --media "C:/Users/bieri/OneDrive/Media"
  python3 tools/check_media_assets.py --media ~/OneDrive/Media --fix          # relink moved files
  python3 tools/check_media_assets.py --media ... --csv https://raw.githubusercontent.com/david-bieri/david-bieri.github.io/main/data/media.csv
The Media folder can also be given in the MEDIA_DIR environment variable.
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = "_catalogue/assets.csv"
CATALOGUE = "_catalogue/catalogue.csv"
MANIFEST_COLS = ["path", "media_csv_id", "role", "note"]
AV_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm",
          ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}
IGNORE_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}


def read_media_csv(src: str) -> dict[str, dict]:
    if src.startswith("http"):
        text = urllib.request.urlopen(src, timeout=30).read().decode("utf-8")
    else:
        text = Path(src).read_text(encoding="utf-8")
    return {r["id"]: r for r in csv.DictReader(io.StringIO(text))}


def disk_files(media: Path) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(media):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for f in filenames:
            if f.lower() in IGNORE_NAMES or f.startswith("~$") or f.startswith("."):
                continue
            out.append((Path(dirpath) / f).relative_to(media).as_posix())
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--media", default=os.environ.get("MEDIA_DIR"),
                    help="the OneDrive Media folder (or set MEDIA_DIR)")
    ap.add_argument("--csv", default=str(ROOT / "data" / "media.csv"),
                    help="media.csv path or URL (default: this repo's data/media.csv)")
    ap.add_argument("--fix", action="store_true",
                    help="rewrite moved paths in assets.csv when the file name is found once elsewhere")
    ap.add_argument("--list-rows", action="store_true",
                    help="list the tv/radio rows in media.csv that have no saved clip")
    args = ap.parse_args()
    if not args.media:
        ap.error("give --media <folder> or set MEDIA_DIR")
    media = Path(args.media).expanduser()
    man_path = media / MANIFEST
    if not man_path.exists():
        sys.exit(f"{man_path} not found")

    rows = read_media_csv(args.csv)
    with man_path.open(newline="", encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))
    files = disk_files(media)
    on_disk = set(files)
    by_name = defaultdict(list)
    for p in files:
        by_name[Path(p).name].append(p)

    folders = [m["path"] for m in manifest if m["path"].endswith("/")]
    listed = {m["path"] for m in manifest if not m["path"].endswith("/")}
    problems = 0

    def head(title: str, items: list[str]) -> None:
        nonlocal problems
        if items:
            problems += len(items)
            print(f"\n{title} ({len(items)})")
            for i in items:
                print("  " + i)

    # 1. listed paths not on disk
    missing, fixed, moved = [], 0, set()
    for m in manifest:
        p = m["path"]
        if p.endswith("/"):
            if not (media / p).is_dir():
                missing.append(f"{p}  (folder gone)")
            continue
        if p in on_disk:
            continue
        cands = [c for c in by_name.get(Path(p).name, []) if c not in listed]
        if len(cands) == 1 and args.fix:
            m["path"] = cands[0]
            fixed += 1
            continue
        moved.update(cands)
        hint = f"  -> now at {cands[0]} (--fix relinks it)" if len(cands) == 1 else (
            f"  -> {len(cands)} candidates" if cands else "")
        missing.append(p + hint)
    head("Missing: in assets.csv, not on disk", missing)
    if fixed:
        with man_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=MANIFEST_COLS, extrasaction="ignore",
                               lineterminator="\n")
            w.writeheader()
            w.writerows(manifest)
        print(f"\nRelinked {fixed} moved file(s) in {MANIFEST}")
        listed = {m["path"] for m in manifest if not m["path"].endswith("/")}

    # 2. files not covered
    unlisted = [p for p in files
                if p not in listed and p not in moved and not any(p.startswith(d) for d in folders)]
    head("Unlisted: on disk, not in assets.csv", unlisted)

    # 3. ids not in media.csv
    unknown = [f'{m["path"]}: {m["media_csv_id"]}' for m in manifest
               if m["media_csv_id"] not in ("", "?") and m["media_csv_id"] not in rows]
    head("Unknown id: not a row in media.csv (merged or renamed?)", unknown)

    # 4. catalogue agreement
    cat_issues = []
    cat_path = media / CATALOGUE
    if cat_path.exists():
        with cat_path.open(newline="", encoding="utf-8") as f:
            cat = list(csv.DictReader(f))
        # catalogue.csv's `file` is the path relative to the Media folder (since the
        # 4 Dec 2026 reorganization); a bare file name from an older catalogue still matches.
        man_by_path = {m["path"]: m for m in manifest if not m["path"].endswith("/")}
        man_by_name = {Path(m["path"]).name: m for m in manifest if not m["path"].endswith("/")}
        for c in cat:
            m = man_by_path.get(c["file"]) or man_by_name.get(c["file"])
            if m is None:
                cat_issues.append(f'{c["file"]}: in catalogue.csv, not in assets.csv')
            elif (c.get("media_csv_id") or "") != (m["media_csv_id"] if m["media_csv_id"] != "?" else ""):
                cat_issues.append(f'{c["file"]}: catalogue says {c.get("media_csv_id") or "(none)"}, '
                                  f'assets.csv says {m["media_csv_id"] or "(none)"}')
        known = {c["file"] for c in cat}
        for p in files:
            if (Path(p).suffix.lower() in AV_EXT and not p.startswith("_catalogue/")
                    and p not in known and Path(p).name not in known):
                cat_issues.append(f"{p}: not catalogued yet (run _catalogue/build_catalogue.py)")
    else:
        cat_issues.append(f"{CATALOGUE} not found")
    head("Catalogue", cat_issues)

    # 5. undecided
    head("Undecided: media_csv_id is '?'",
         [f'{m["path"]}  ({m["note"]})' for m in manifest if m["media_csv_id"] == "?"])

    # report
    linked = defaultdict(list)
    for m in manifest:
        if m["media_csv_id"] in rows:
            linked[m["media_csv_id"]].append(m["role"])
    clips = {i for i, roles in linked.items() if "clip" in roles}
    av_rows = [r for r in rows.values() if r["type"] in ("tv", "radio")]
    no_clip = sorted((r for r in av_rows if r["id"] not in clips),
                     key=lambda r: r["date"], reverse=True)
    print(f"\nmedia.csv: {len(rows)} rows; {len(linked)} have a saved file "
          f"({len(clips)} a clip). tv/radio rows without a saved clip: {len(no_clip)} of {len(av_rows)}.")
    if args.list_rows:
        for r in no_clip:
            print(f'  {r["date"]}  {r["id"]:<28} {r["outlet"]}: {r["title"][:70]}')

    print("\nOK" if not problems else f"\n{problems} item(s) to resolve")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
