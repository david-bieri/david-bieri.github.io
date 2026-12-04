#!/usr/bin/env python3
"""Compare the Elements professional-activity export with data/media.csv and data/service.csv.

Usage:  python3 tools/reconcile_elements.py [--since YYYY-MM-DD] [--out report.md] [export.csv ...]

With no export files named, every CSV in data/source/ is read and merged by Elements ID (a later file,
by name, wins). Elements is what the eFAR (UDC) reports from, so this is also the CV-vs-eFAR check.

The report has four parts:
  1. In Elements, not in the repo     records to review: add them to media.csv / service.csv, or list
                                      their ID in data/elements_ignore.csv (id,reason) to leave them out
                                      on purpose (reference letters, compliance trainings)
  2. In the repo, not in the export   rows whose Elements ID the export lacks (deleted in Elements, or an
                                      incomplete export)
  3. To add to Elements               hand-added media rows (x- ids) laid out field by field for the
                                      Elements "Interview" form, newest first; --since limits the list
  4. Different dates or links         rows present in both whose date or URL disagree

Read-only: it writes nothing but the report. Don't commit the report: the export carries names of
students and reference-letter recipients that do not belong in this public repo. Once a row from part 3 is entered in Elements, re-export and
replace its x- id in media.csv with the new Elements ID (keep the old id in notes), so the row stops
appearing here.
"""
import argparse, csv, glob, os, re, sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Elements "Medium" values seen in the exports, keyed by media.csv `type`
MEDIUM = {"tv": "TV", "radio": "Radio", "podcast": "Internet", "online": "Internet", "print": "Newspaper"}


def col(row, prefix):
    """Elements merges headers across activity types ("Publication date OR Start date OR ..."): match on the first label."""
    for k, v in row.items():
        if k and k.split(" OR ")[0].strip() == prefix:
            return (v or "").strip()
    return ""


def iso(d):
    d = (d or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(d, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return d


def norm_url(u):
    u = (u or "").strip().rstrip("?/").lower()
    return re.sub(r"^https?://(www\.)?", "", u)


def read_exports(paths):
    recs = {}
    for p in sorted(paths):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("ID", "").strip():
                    recs[r["ID"].strip()] = r
    return recs


def read_repo():
    with open(os.path.join(ROOT, "data", "media.csv"), encoding="utf-8") as f:
        media = list(csv.DictReader(f))
    with open(os.path.join(ROOT, "data", "service.csv"), encoding="utf-8") as f:
        service = list(csv.DictReader(f))
    return media, service


def md(s):
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("exports", nargs="*", help="Elements CSV exports (default: data/source/*.csv)")
    ap.add_argument("--since", default="", help="only list part-3 rows on or after this date (YYYY-MM-DD)")
    ap.add_argument("--out", default="", help="write the report here instead of stdout")
    a = ap.parse_args()

    paths = a.exports or glob.glob(os.path.join(ROOT, "data", "source", "*.csv"))
    if not paths:
        sys.exit("No Elements export found. Export your professional activities from Elements as CSV into data/source/.")
    el = read_exports(paths)
    media, service = read_repo()

    repo_ids = {r["id"]: ("media", r) for r in media}
    repo_ids.update({r["id"]: ("service", r) for r in service})
    merged = set()
    for r in media + service:
        merged.update(re.findall(r"merged duplicate (\d+)", r.get("notes", "") or ""))

    ignore = {}
    ig = os.path.join(ROOT, "data", "elements_ignore.csv")
    if os.path.isfile(ig):
        with open(ig, encoding="utf-8") as f:
            ignore = {r["id"].strip(): r.get("reason", "") for r in csv.DictReader(f)}
    only_el = [(i, r) for i, r in el.items() if i not in repo_ids and i not in merged and i not in ignore]
    only_el.sort(key=lambda t: iso(col(t[1], "Publication date") or col(t[1], "Reporting date 1")), reverse=True)
    only_repo = [(i, src, r) for i, (src, r) in repo_ids.items() if i.isdigit() and i not in el]
    to_add = [r for r in media if not r["id"].isdigit() and r["date"] >= a.since]
    to_add.sort(key=lambda r: r["date"], reverse=True)

    diffs = []
    for r in media:
        e = el.get(r["id"])
        if not e:
            continue
        ed = iso(col(e, "Publication date"))
        if ed and ed != r["date"]:
            diffs.append((r["id"], "date", ed, r["date"], r["outlet"]))
        eu = col(e, "URL")
        if eu and r["url"] and norm_url(eu) != norm_url(r["url"]):
            diffs.append((r["id"], "url", eu, r["url"], r["outlet"]))
    for r in service:
        e = el.get(r["id"])
        if not e:
            continue
        ed = iso(col(e, "Publication date"))
        if ed and r.get("start") and not ed.startswith(r["start"]):
            diffs.append((r["id"], "start", ed, r["start"], r["name"]))

    out = []
    w = out.append
    w("# Elements reconciliation report\n")
    w(f"Generated {datetime.now():%Y-%m-%d %H:%M} from {len(paths)} export file(s): "
      + ", ".join(os.path.basename(p) for p in sorted(paths)) + ".\n")
    w(f"Elements records: {len(el)} · media.csv rows: {len(media)} ({sum(r['id'].isdigit() for r in media)} with an Elements ID) "
      f"· service.csv rows: {len(service)} · merged-away IDs: {len(merged)} · ignored by design: {len(ignore)}.\n")
    w("Differences in parts 1, 2 and 4 are between the repo and Elements, which feeds the eFAR. "
      "Records Elements gets from Banner (courses) and OSP (grants) are not in the activity export and are not checked.\n")

    w(f"\n## 1. In Elements, not in the repo ({len(only_el)})\n")
    if only_el:
        w("| Elements ID | type | date | name / venue | description |\n|---|---|---|---|---|")
        for i, r in only_el:
            d = iso(col(r, "Publication date") or col(r, "Reporting date 1"))
            w(f"| {i} | {md(r.get('Professional activity type'))} | {d} | {md(col(r, 'Venue'))} | {md(col(r, 'Topic'))[:140]} |")
    else:
        w("None.")

    w(f"\n## 2. In the repo, not in the export ({len(only_repo)})\n")
    if only_repo:
        w("| id | file | date | outlet / name |\n|---|---|---|---|")
        for i, src, r in sorted(only_repo):
            w(f"| {i} | {src} | {r.get('date') or r.get('start', '')} | {md(r.get('outlet') or r.get('name'))} |")
    else:
        w("None.")

    since = f" since {a.since}" if a.since else ""
    w(f"\n## 3. To add to Elements{since} ({len(to_add)})\n")
    w("Hand-added media rows that Elements doesn't have. In Elements: Professional activities → + add → Interview. "
      "Field names below are the ones the Elements export uses.\n")
    for r in to_add:
        w(f"### {r['date']} · {r['outlet']}\n")
        w(f"- **Publication date:** {r['date']}")
        w(f"- **Venue / Name of program:** {r['program'] or r['outlet']}")
        w(f"- **Publisher, network, or other information:** {r['outlet']}")
        w(f"- **Topic / Description:** {r['title']}")
        if r.get("interviewer"):
            w(f"- **Interviewer name:** {r['interviewer']}")
        if r.get("url"):
            w(f"- **URL:** {r['url']}")
        w(f"- **Medium:** {MEDIUM.get(r['type'], r['type'])}")
        if r.get("scope"):
            w(f"- **Scope / Geographic scope:** {r['scope']}")
        w(f"- *repo id:* `{r['id']}`\n")
    if not to_add:
        w("None.")

    w(f"\n## 4. Different dates or links ({len(diffs)})\n")
    if diffs:
        w("| id | field | Elements | repo | outlet / name |\n|---|---|---|---|---|")
        for i, f, e, rv, o in diffs:
            w(f"| {i} | {f} | {md(e)} | {md(rv)} | {md(o)} |")
        w("\nThe repo was corrected by hand on 17 Nov in many places (see data/MEDIA_CHANGELOG.md), so a difference "
          "often means Elements is the one to fix.")
    else:
        w("None.")

    text = "\n".join(out) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Wrote {a.out}: {len(only_el)} only in Elements, {len(only_repo)} only in repo, "
              f"{len(to_add)} to add, {len(diffs)} differences.", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
