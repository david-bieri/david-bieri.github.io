#!/usr/bin/env python3
"""Write data/publications.bib from assets/data/publications.js, for import into Elements (and anywhere else
that takes BibTeX: ORCID, Zotero, Overleaf).

Usage:  python3 tools/export_publications_bib.py [--all] [--out FILE]

publications.js stays the source of truth for the site; this file is generated from it, so never edit
data/publications.bib by hand. Work in progress (kind "progress") is left out unless --all is given.

In Elements: Menu -> Import Scholarly & Creative Works -> choose the .bib -> BibTeX. When Elements reports a
match (most DOI'd articles are already there from Web of Science, Scopus or RePEc), choose "supplement
existing" rather than "import as new". The chapters, the book and the working papers are the entries
Elements' own searches tend to miss.

Venue strings in publications.js are formatted for reading, so journal, volume, issue, pages, editors
and publisher are parsed out of them; anything the parser can't place stays whole in `note`.
Author order puts David first and the "with ..." names after; check co-authored entries before relying on
the order (Elements matches DOI'd entries on the DOI, not the author list). Needs Node to read the JS file.
"""
import argparse, json, os, re, subprocess, sys, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "data", "publications.js")
ME = "Bieri, David"


def load():
    js = "global.window={};require(process.argv[1]);process.stdout.write(JSON.stringify(window.PUBS))"
    try:
        out = subprocess.run(["node", "-e", js, SRC], check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        sys.exit("Node is needed to read assets/data/publications.js.")
    return json.loads(out)


def tex(s):
    s = s or ""
    for a, b in [("\\", "\\textbackslash{}"), ("&", "\\&"), ("%", "\\%"), ("$", "\\$"), ("#", "\\#"), ("_", "\\_")]:
        s = s.replace(a, b)
    return s.replace("–", "--").replace("—", "---")


def authors(p):
    w = (p.get("authors") or "").strip()
    if not w:
        return ME
    w = re.sub(r"^with\s+", "", w)
    names = [n.strip() for n in re.split(r",\s*|\s+and\s+", w) if n.strip()]
    return " and ".join([ME] + names)


def key(p, used):
    first = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", p["title"]).encode("ascii", "ignore").decode().lower().split(" ")[0]) or "x"
    words = [w for w in re.findall(r"[a-z]+", unicodedata.normalize("NFKD", p["title"]).encode("ascii", "ignore").decode().lower())
             if w not in {"a", "an", "the", "on", "of", "and", "in", "for", "to"}]
    k = f"bieri{p['year']}{(words or [first])[0]}"
    base, n = k, 2
    while k in used:
        k = f"{base}{n}"; n += 1
    used.add(k)
    return k


def parse_article(v):
    np = re.match(r"^(?P<journal>.+?),\s*(?P<pages>\d+[–-]\d+)$", v)   # no volume: "Journal, inaugural issue, 44–73"
    if np:
        return {"journal": np["journal"], "pages": np["pages"]}
    m = re.match(r"^(?P<journal>.+?),?\s+(?P<vol>\d+)(?:\((?P<num>[^)]+)\))?(?:,\s*(?P<pages>\d+[–-]\d+))?(?P<rest>.*)$", v)
    if not m:
        return {"journal": v}
    f = {"journal": m["journal"].rstrip(","), "volume": m["vol"]}
    if m["num"]:
        f["number"] = m["num"]
    if m["pages"]:
        f["pages"] = m["pages"]
    rest = m["rest"].strip(" .,")
    if rest:
        f["note"] = rest
    return f


def parse_chapter(v):
    m = re.match(r"^In (?P<eds>.+?) \(eds?\.\),\s*(?P<rest>.+)$", v)
    if not m:
        return {"booktitle": v}
    f = {"editor": " and ".join(e.strip() for e in re.split(r",\s*|\s+and\s+", m["eds"]) if e.strip())}
    rest, notes = m["rest"], []
    # "Place: Publisher" after a full stop that does not end an initial ("Ronald L. Martin", "Charles C. Thomas")
    pm = None
    for c in re.finditer(r"(?<! [A-Z])[.?]\s+([A-Z][^.:?]*?):\s*(.+)$", rest):
        pm = c
        break
    pre = rest
    if pm:
        pre = rest[:pm.start() + (1 if rest[pm.start()] == "?" else 0)]
        f["address"] = pm.group(1).strip()
        pub = re.match(r"^(.+?)(?:,\s*|\s+(?=\()|$)(.*)$", pm.group(2))
        f["publisher"] = pub.group(1).strip(" .")
        if pub.group(2).strip(" .)"):
            notes.append(pub.group(2).strip(" ."))
    pg = re.search(r",\s*(\d+[–-]\d+)(?=\.|$)", pre)
    if pg:
        f["booktitle"] = pre[:pg.start()].strip()
        f["pages"] = pg.group(1)
        tail = pre[pg.end():].strip(" .")
        if tail:
            notes.insert(0, tail)
    else:
        f["booktitle"] = pre.strip(" .")
    if notes:
        f["note"] = ". ".join(notes)
    return f


def entry(p, k):
    kind, v = p["kind"], p.get("venue", "")
    f = {"author": authors(p), "title": p["title"], "year": str(p["year"])}
    if kind == "article":
        typ = "article"; f.update(parse_article(v))
    elif kind == "chapter":
        typ = "incollection"; f.update(parse_chapter(v))
    elif kind == "book":
        typ = "book"
        bm = re.match(r"^([^:]+):\s*([^,]+)(?:,\s*(.*))?$", v)
        if bm:
            f["address"], f["publisher"] = bm.group(1), bm.group(2)
            if bm.group(3):
                f["note"] = bm.group(3)
        else:
            f["note"] = v
        if p.get("note"):
            f["note"] = (f.get("note", "") + ". " + p["note"]).strip(". ")
    elif kind == "working":
        typ = "techreport" if re.search(r"Paper|EconWPA|Monograph", v) else "unpublished"
        if typ == "techreport":
            f["institution"] = v
        else:
            f["note"] = v
    else:
        typ = "unpublished"; f["note"] = v
    if p.get("doi"):
        f["doi"] = p["doi"]
    url = p.get("url", "")
    if url and not url.startswith("http"):
        url = "https://www.david-bieri.com/" + url
    if url and not (p.get("doi") and p["doi"] in url):
        f["url"] = url
    if p.get("note") and kind != "book":
        f["note"] = (f.get("note", "") + ". " + p["note"]).strip(". ") if f.get("note") else p["note"]
    lines = [f"@{typ}{{{k},"] + [f"  {n} = {{{tex(x)}}}," for n, x in f.items() if x] + ["}"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all", action="store_true", help="include work in progress")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "publications.bib"))
    a = ap.parse_args()
    pubs = [p for p in load() if a.all or p["kind"] != "progress"]
    pubs.sort(key=lambda p: (-int(p["year"]), p["kind"], p["title"]))
    used = set()
    head = ("% Generated by tools/export_publications_bib.py from assets/data/publications.js. Do not edit by hand.\n"
            "% Import into Elements: Menu -> Import Scholarly & Creative Works -> BibTeX; on a match choose 'supplement existing'.\n\n")
    body = "\n\n".join(entry(p, key(p, used)) for p in pubs)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(head + body + "\n")
    print(f"Wrote {os.path.relpath(a.out, ROOT)}: {len(pubs)} entries.", file=sys.stderr)


if __name__ == "__main__":
    main()
