#!/usr/bin/env python3
"""Copy an Elements activity export into data/source/ with personal details of third parties removed.

Usage:  python3 tools/sanitize_elements_export.py RAW.csv [RAW2.csv ...]

The raw export from Elements carries the names of students and colleagues in reference-letter and
"Service to students" records. This repo is public (and served by GitHub Pages), so the raw file never goes
in it: keep it privately (OneDrive or the media-musings project files) and commit only the output of this
script, which writes data/source/<same file name>.

For those records every column except ID, activity type and the dates is blanked, so
tools/reconcile_elements.py still sees the record (and data/elements_ignore.csv can still name it) without
any name in the repo. Manuscript and grant reviews keep the journal or funder but lose the title of the work reviewed, which
anonymous review keeps confidential. Interview rows are kept whole: reporters and programmes are public.
"""
import csv, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "source")
PRIVATE_TYPES = {"Service to students"}
LETTER = re.compile(r"\breference letter\b|\bletter of (recommendation|support)\b", re.I)
KEEP = {"ID", "Professional activity type"}
# Confidential review: the journal or funder may show, the manuscript or proposal under review may not
REVIEW_TYPES = {"Manuscript reviewing / refereeing", "Grant proposal review"}
REVIEW_BLANK = ("Topic", "URL")


def keep_col(name):
    return name in KEEP or "date" in name.lower()


def private(row):
    if row.get("Professional activity type", "") in PRIVATE_TYPES:
        return True
    return any(LETTER.search(v or "") for v in row.values())


def main(paths):
    if not paths:
        sys.exit(__doc__)
    os.makedirs(OUT, exist_ok=True)
    for p in paths:
        with open(p, encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            fields, rows = rd.fieldnames, list(rd)
        n = m = 0
        for r in rows:
            if r.get("Professional activity type", "") in REVIEW_TYPES:
                m += 1
                for k in fields:
                    if k.split(" OR ")[0].strip() in REVIEW_BLANK:
                        r[k] = ""
            if private(r):
                n += 1
                for k in fields:
                    if not keep_col(k):
                        r[k] = ""
        dest = os.path.join(OUT, os.path.basename(p))
        if os.path.abspath(dest) == os.path.abspath(p):
            print(f"{p}: sanitizing in place", file=sys.stderr)
        with open(dest, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        print(f"{os.path.relpath(dest, ROOT)}: {len(rows)} rows, {n} redacted, {m} review titles removed", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
