"""
12 - Discipline mapping for every paper. Standalone: runs on any computer with internet.

Two discipline schemes, both kept in the output:

  arXiv taxonomy (primary; chosen by the authors, checked by arXiv moderators)
      group (8)    Computer Science, Mathematics, Physics, Statistics, ...
      archive      cs, math, astro-ph, cond-mat, hep-th, ...
      category     cs.CL, astro-ph.GA, cond-mat.mtrl-sci, ...   (about 155)
    Source: the arXiv metadata snapshot (Kaggle "arXiv Dataset", Cornell University).
    Papers missing from the snapshot are looked up in the arXiv API.

  OpenAlex topics (secondary; assigned by OpenAlex's classifier, same scheme for every source)
      domain (4) > field (26) > subfield (about 250) > topic (about 4,500)
    Lookup by the arXiv DOI (10.48550/arXiv.<id>), 100 papers per request.
    OpenAlex bills requests against a daily budget that refills at midnight UTC: without a key about
    1,000 requests/day (~100,000 papers); with a FREE key (openalex.org -> settings/api) about
    10,000/day, enough for the whole run in one day. When the budget runs out the script saves its
    progress, writes paper_disciplines.csv with what is done, and stops; rerun the same command later.

Steps (default: all, in order; each one resumes where it stopped):
  arxiv     read the snapshot -> work/arxiv_meta.csv (our papers) + arxiv_paper_counts.csv (all arXiv)
  arxivapi  papers not in the snapshot -> arXiv API
  openalex  OpenAlex lookup -> work/openalex.csv
  combine   -> paper_disciplines.csv, mapping_report.txt

Usage
  pip install pandas requests
  python 12_discipline_mapping.py --ids paper_ids.csv --snapshot arxiv.zip --mailto you@odu.edu
  python 12_discipline_mapping.py --ids paper_ids.csv --snapshot arxiv.zip --mailto you@odu.edu --step openalex

  --ids        CSV with paper_id[,year], or the xml-classification folder (reads paper_id from every CSV)
  --snapshot   arxiv.zip from Kaggle, or the unzipped arxiv-metadata-oai-snapshot.json
  --mailto     your email (OpenAlex polite pool, arXiv API User-Agent)
  --api-key    free OpenAlex API key (strongly recommended)
  --out        output folder (default: disciplines/)

Outputs (in --out):
  paper_disciplines.csv    one row per paper: arXiv primary category / archive / group (+ names),
                           all categories, cross-listing flags, OpenAlex domain / field / subfield / topic,
                           and where each value came from
  arxiv_paper_counts.csv   ALL arXiv papers per year x group x archive x category (denominators,
                           including papers with no URLs)
  mapping_report.txt       coverage of each step
"""
import argparse
import csv
import glob
import io
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))

# pre-2007 archives that arXiv later folded into current categories
LEGACY = {
    "alg-geom": "math.AG", "funct-an": "math.FA", "q-alg": "math.QA", "dg-ga": "math.DG",
    "cmp-lg": "cs.CL", "adap-org": "nlin.AO", "chao-dyn": "nlin.CD", "comp-gas": "nlin.CG",
    "patt-sol": "nlin.PS", "solv-int": "nlin.SI", "mtrl-th": "cond-mat.mtrl-sci",
    "supr-con": "cond-mat.supr-con", "acc-phys": "physics.acc-ph", "ao-sci": "physics.ao-ph",
    "atom-ph": "physics.atom-ph", "bayes-an": "physics.data-an", "chem-ph": "physics.chem-ph",
    "plasm-ph": "physics.plasm-ph",
}
OPENALEX = "https://api.openalex.org/works"
ARXIV_API = "https://export.arxiv.org/api/query"
BATCH = 100          # OpenAlex allows up to 100 values in one OR filter
PER_PAGE = 100       # OpenAlex maximum
MAX_WAIT = 600       # a 429 asking to wait longer than this = daily budget used up -> stop, resume later


class BudgetExhausted(Exception):
    pass


# ---------- helpers ----------
def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def year_from_id(arxiv_id):
    """0704.0001 -> 2007 ; hep-th/9901001 -> 1999 (first-submission year)."""
    yy = int(arxiv_id.split("/")[-1][:2])
    return 1900 + yy if yy >= 90 else 2000 + yy


def normalize_category(cat):
    cat = cat.strip()
    return LEGACY.get(cat, cat)


def load_taxonomy():
    tax = pd.read_csv(os.path.join(HERE, "arxiv_taxonomy.csv"), dtype=str).set_index("category")
    return tax


def describe(cat, tax):
    """category -> (category, category_name, archive, archive_name, group)."""
    cat = normalize_category(cat)
    if cat in tax.index:
        r = tax.loc[cat]
        return cat, r.category_name, r.archive, r.archive_name, r.group
    archive = cat.split(".")[0]
    rows = tax[tax["archive"] == archive]
    if len(rows):
        r = rows.iloc[0]
        return cat, f"{cat} (not in taxonomy table)", archive, r.archive_name, r.group
    return cat, f"{cat} (not in taxonomy table)", archive, "unknown", "unknown"


def read_ids(path):
    if os.path.isdir(path):
        ids = set()
        for f in sorted(glob.glob(os.path.join(path, "*.csv"))):
            ids |= set(pd.read_csv(f, usecols=["paper_id"], dtype=str)["paper_id"].dropna().str.strip())
            log(f"  ids from {os.path.basename(f)}: {len(ids):,}")
        return sorted(ids)
    return sorted(pd.read_csv(path, dtype=str)["paper_id"].dropna().str.strip().unique())


def append_rows(path, fields, rows):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)


def done_ids(path, col="paper_id"):
    if not os.path.exists(path):
        return set()
    return set(pd.read_csv(path, usecols=[col], dtype=str)[col])


def session_for(mailto):
    s = requests.Session()
    s.headers["User-Agent"] = f"OADS-discipline-mapping/1.0 (Old Dominion University; mailto:{mailto})"
    return s


def get(session, url, params, tries=6):
    """GET with backoff on 429 / 5xx / network errors."""
    for attempt in range(tries):
        try:
            r = session.get(url, params=params, timeout=60)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503, 504):
                try:
                    wait = int(float(r.headers.get("Retry-After", 0) or 0))
                except ValueError:
                    wait = 0
                if r.status_code == 429 and wait > MAX_WAIT:
                    raise BudgetExhausted(wait)
                wait = wait or min(300, 10 * 2 ** attempt)
                log(f"  HTTP {r.status_code}, waiting {wait}s")
                time.sleep(wait)
                continue
            log(f"  HTTP {r.status_code}: {r.text[:200]}")
            return r
        except requests.exceptions.RequestException as e:
            wait = min(300, 10 * 2 ** attempt)
            log(f"  {type(e).__name__}, waiting {wait}s")
            time.sleep(wait)
    raise SystemExit("Too many failures; rerun the same command later to resume.")


# ---------- step 1: arXiv snapshot ----------
META_FIELDS = ["paper_id", "categories", "primary_raw", "title", "source"]


def open_snapshot(path):
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        name = next(n for n in z.namelist() if n.endswith(".json"))
        return io.TextIOWrapper(z.open(name), encoding="utf-8")
    return open(path, encoding="utf-8")


def step_arxiv(ids, args, work):
    meta_path = os.path.join(work, "arxiv_meta.csv")
    counts_path = os.path.join(args.out, "arxiv_paper_counts.csv")
    if os.path.exists(meta_path) and os.path.exists(counts_path):
        log("arxiv: already done (delete work/arxiv_meta.csv to redo)")
        return
    if not args.snapshot:
        raise SystemExit("--snapshot is required for the arxiv step")
    tax = load_taxonomy()
    want = set(ids)
    counts = Counter()
    rows, n = [], 0
    log(f"arxiv: reading {args.snapshot}")
    with open_snapshot(args.snapshot) as f:
        for line in f:
            rec = json.loads(line)
            pid = rec["id"].strip()
            cats = rec.get("categories", "").split()
            if not cats:
                continue
            n += 1
            cat, _, archive, _, group = describe(cats[0], tax)
            counts[(year_from_id(pid), group, archive, cat)] += 1
            if pid in want:
                rows.append({"paper_id": pid, "categories": " ".join(cats), "primary_raw": cats[0],
                             "title": " ".join(rec.get("title", "").split()), "source": "arxiv snapshot"})
            if n % 500000 == 0:
                log(f"  {n:,} records, {len(rows):,} of our papers")
    pd.DataFrame(rows, columns=META_FIELDS).to_csv(meta_path, index=False)
    pd.DataFrame([{"year": y, "group": g, "archive": a, "category": c, "papers": k}
                  for (y, g, a, c), k in sorted(counts.items())]).to_csv(counts_path, index=False)
    log(f"arxiv: {n:,} arXiv papers in snapshot; {len(rows):,} of {len(want):,} of our papers found")


# ---------- step 2: arXiv API for papers missing from the snapshot ----------
ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def parse_arxiv_atom(text):
    out = []
    root = ET.fromstring(text)
    for e in root.findall("a:entry", ATOM):
        eid = e.findtext("a:id", default="", namespaces=ATOM)
        m = re.search(r"arxiv\.org/abs/(.+?)(v\d+)?$", eid)
        if not m:
            continue
        prim = e.find("arxiv:primary_category", ATOM)
        cats = [c.get("term") for c in e.findall("a:category", ATOM)]
        primary = prim.get("term") if prim is not None else (cats[0] if cats else "")
        others = [c for c in cats if c != primary]
        out.append({"paper_id": m.group(1), "categories": " ".join([primary] + others),
                    "primary_raw": primary,
                    "title": " ".join(e.findtext("a:title", default="", namespaces=ATOM).split()),
                    "source": "arxiv api"})
    return out


def step_arxivapi(ids, args, work):
    meta_path = os.path.join(work, "arxiv_meta.csv")
    tried_path = os.path.join(work, "arxivapi_tried.csv")
    have = done_ids(meta_path) | done_ids(tried_path)
    todo = [i for i in ids if i not in have]
    log(f"arxivapi: {len(todo):,} papers not in the snapshot")
    s = session_for(args.mailto)
    for k in range(0, len(todo), 100):
        batch = todo[k:k + 100]
        r = get(s, ARXIV_API, {"id_list": ",".join(batch), "max_results": len(batch)})
        found = parse_arxiv_atom(r.text) if r.status_code == 200 else []
        append_rows(meta_path, META_FIELDS, found)
        append_rows(tried_path, ["paper_id"], [{"paper_id": i} for i in batch])
        log(f"  {min(k + 100, len(todo)):,}/{len(todo):,}, found {len(found)}")
        time.sleep(3)                                # arXiv asks for 1 request per 3 seconds


# ---------- step 3: OpenAlex ----------
OA_FIELDS = ["paper_id", "openalex_id", "match", "oa_domain", "oa_field", "oa_subfield", "oa_topic",
             "oa_topic_score", "oa_topics_top3", "oa_publication_year"]


def oa_row(pid, work, match):
    t = work.get("primary_topic") or {}
    name = lambda k: (t.get(k) or {}).get("display_name", "")
    top3 = "; ".join(f"{x.get('display_name')} ({x.get('score', 0):.2f})" for x in (work.get("topics") or [])[:3])
    return {"paper_id": pid, "openalex_id": work.get("id", ""), "match": match,
            "oa_domain": name("domain"), "oa_field": name("field"), "oa_subfield": name("subfield"),
            "oa_topic": t.get("display_name", ""), "oa_topic_score": t.get("score", ""),
            "oa_topics_top3": top3, "oa_publication_year": work.get("publication_year", "")}


def oa_params(args, extra):
    p = {"select": "id,doi,publication_year,primary_topic,topics", "per-page": PER_PAGE, **extra}
    if args.mailto:
        p["mailto"] = args.mailto
    if args.api_key:
        p["api_key"] = args.api_key
    return p


def step_openalex(ids, args, work):
    path = os.path.join(work, "openalex.csv")
    todo = [i for i in ids if i not in done_ids(path)]
    log(f"openalex: {len(todo):,} papers to look up ({len(ids) - len(todo):,} already done)")
    s = session_for(args.mailto)
    t0 = time.time()
    for k in range(0, len(todo), BATCH):
        batch = todo[k:k + BATCH]
        dois = {f"10.48550/arxiv.{i}".lower(): i for i in batch}
        results, page, ok = [], 1, False
        while True:                      # a second page only if one DOI matched several works
            r = get(s, OPENALEX, oa_params(args, {"filter": "doi:" + "|".join(dois), "page": page}))
            if r.status_code != 200:
                break
            ok = True
            got = r.json().get("results", [])
            results += got
            if len(got) < PER_PAGE:
                break
            page += 1
        rows, seen = [], set()
        if ok:
            for w in results:
                d = (w.get("doi") or "").lower().replace("https://doi.org/", "")
                if d in dois and dois[d] not in seen:
                    rows.append(oa_row(dois[d], w, "arxiv doi"))
                    seen.add(dois[d])
        rows += [{"paper_id": i, "match": "not found"} for i in batch if i not in seen]
        append_rows(path, OA_FIELDS, rows)
        if (k // BATCH) % 100 == 0:
            rate = (k + len(batch)) / (time.time() - t0)
            log(f"  {k + len(batch):,}/{len(todo):,}  ({rate:.0f} papers/s, "
                f"about {(len(todo) - k) / rate / 3600:.1f} h left)")
        time.sleep(args.delay)

    if args.title_fallback:
        step_openalex_titles(args, work, s)


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", str(t).lower()).strip()


def step_openalex_titles(args, work, s):
    """Second chance for 'not found': exact (normalized) title match within +-1 year."""
    path = os.path.join(work, "openalex.csv")
    oa = pd.read_csv(path, dtype=str)
    missing = oa[oa["match"] == "not found"]["paper_id"]
    tried_path = os.path.join(work, "openalex_title_tried.csv")
    missing = [i for i in missing if i not in done_ids(tried_path)]
    meta = pd.read_csv(os.path.join(work, "arxiv_meta.csv"), dtype=str).set_index("paper_id")["title"]
    log(f"openalex title fallback: {len(missing):,} papers")
    for n, pid in enumerate(missing, 1):
        title = meta.get(pid, "")
        hit = None
        if isinstance(title, str) and len(title) > 15:
            y = year_from_id(pid)
            q = re.sub(r"[,|:]", " ", title)[:250]
            r = get(s, OPENALEX, oa_params(args, {"filter": f"title.search:{q},publication_year:{y - 1}-{y + 2}",
                                                   "per-page": 5}))
            if r.status_code == 200:
                for w in r.json().get("results", []):
                    if norm_title(w.get("display_name", w.get("title", ""))) == norm_title(title):
                        hit = w
                        break
        if hit:
            append_rows(path, OA_FIELDS, [oa_row(pid, hit, "title")])
        append_rows(tried_path, ["paper_id"], [{"paper_id": pid}])
        if n % 1000 == 0:
            log(f"  {n:,}/{len(missing):,}")
        time.sleep(args.delay)


# ---------- step 4: combine ----------
def step_combine(ids, args, work):
    tax = load_taxonomy()
    base = pd.DataFrame({"paper_id": ids})
    base["year"] = base["paper_id"].map(year_from_id)

    meta = pd.read_csv(os.path.join(work, "arxiv_meta.csv"), dtype=str).drop_duplicates("paper_id", keep="first")
    d = meta["primary_raw"].map(lambda c: describe(c, tax))
    meta["arxiv_category"], meta["arxiv_category_name"], meta["arxiv_archive"], \
        meta["arxiv_archive_name"], meta["arxiv_group"] = zip(*d)
    cats = meta["categories"].str.split().map(lambda cs: [describe(c, tax) for c in cs])
    meta["arxiv_all_categories"] = cats.map(lambda cs: " ".join(dict.fromkeys(c[0] for c in cs)))
    meta["n_categories"] = cats.map(lambda cs: len(dict.fromkeys(c[0] for c in cs)))
    meta["cross_listed_other_group"] = cats.map(lambda cs: len({c[4] for c in cs}) > 1)
    meta["arxiv_source"] = meta["source"]
    keep = ["paper_id", "arxiv_group", "arxiv_archive", "arxiv_archive_name", "arxiv_category",
            "arxiv_category_name", "arxiv_all_categories", "n_categories", "cross_listed_other_group",
            "arxiv_source"]
    out = base.merge(meta[keep], on="paper_id", how="left")

    # papers arXiv could not resolve: old-style IDs still name their archive
    miss = out["arxiv_group"].isna()
    old = out.loc[miss, "paper_id"].str.extract(r"^([a-zA-Z\-]+(?:\.[A-Za-z\-]+)?)/\d{7}$")[0]
    for i, prefix in old.dropna().items():
        cat, cname, arch, aname, grp = describe(prefix, tax)
        out.loc[i, ["arxiv_category", "arxiv_category_name", "arxiv_archive", "arxiv_archive_name",
                    "arxiv_group", "arxiv_source"]] = [cat, cname, arch, aname, grp, "old-style id"]
    out["arxiv_source"] = out["arxiv_source"].fillna("not found")
    out["cross_listed_other_group"] = out["cross_listed_other_group"].fillna(False).astype(bool)
    out["n_categories"] = out["n_categories"].fillna(1).astype(int)
    out.loc[out["arxiv_all_categories"].isna(), "arxiv_all_categories"] = out["arxiv_category"]
    for c in ["arxiv_group", "arxiv_archive", "arxiv_archive_name", "arxiv_category", "arxiv_category_name"]:
        out[c] = out[c].fillna("unknown")

    oa_path = os.path.join(work, "openalex.csv")
    if os.path.exists(oa_path):
        oa = pd.read_csv(oa_path, dtype=str)
        oa["rank"] = oa["match"].map({"arxiv doi": 0, "title": 1, "not found": 2})
        oa = oa.sort_values("rank").drop_duplicates("paper_id").drop(columns="rank")
        out = out.merge(oa, on="paper_id", how="left")
        out["match"] = out["match"].fillna("not looked up")
        out = out.rename(columns={"match": "openalex_match"})
        for c in ["oa_domain", "oa_field", "oa_subfield", "oa_topic"]:
            out[c] = out[c].fillna("unknown")

    path = os.path.join(args.out, "paper_disciplines.csv")
    out.to_csv(path, index=False)

    lines = [f"Papers: {len(out):,}", "", "arXiv taxonomy source:"]
    lines += [f"  {k}: {v:,} ({v / len(out) * 100:.2f}%)" for k, v in out["arxiv_source"].value_counts().items()]
    lines += ["", "arXiv group:"]
    lines += [f"  {k}: {v:,} ({v / len(out) * 100:.2f}%)" for k, v in out["arxiv_group"].value_counts().items()]
    lines += ["", f"Cross-listed in another group: {out['cross_listed_other_group'].eq(True).mean() * 100:.2f}%"]
    unk = out.loc[out["arxiv_category_name"].str.contains("not in taxonomy", na=False), "arxiv_category"]
    if len(unk):
        lines += ["", "Categories not in arxiv_taxonomy.csv (add them):"]
        lines += [f"  {k}: {v:,}" for k, v in unk.value_counts().items()]
    if "openalex_match" in out:
        lines += ["", "OpenAlex match:"]
        lines += [f"  {k}: {v:,} ({v / len(out) * 100:.2f}%)" for k, v in out["openalex_match"].value_counts().items()]
        lines += ["", "OpenAlex match rate by year (arXiv DOI or title):"]
        rate = out.assign(ok=out["openalex_match"].isin(["arxiv doi", "title"])).groupby("year")["ok"].mean() * 100
        lines += [f"  {y}: {v:.1f}%" for y, v in rate.items()]
    report = "\n".join(lines)
    with open(os.path.join(args.out, "mapping_report.txt"), "w") as f:
        f.write(report + "\n")
    log(f"combine: wrote {path}\n{report}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", required=True)
    ap.add_argument("--snapshot")
    ap.add_argument("--mailto", default="")
    ap.add_argument("--api-key", default=os.environ.get("OPENALEX_API_KEY", ""),
                    help="OpenAlex API key; by default read from the environment variable OPENALEX_API_KEY "
                         "(safer: a key on the command line is visible to other users and in logs)")
    ap.add_argument("--out", default="disciplines")
    ap.add_argument("--step", choices=["all", "arxiv", "arxivapi", "openalex", "combine"], default="all")
    ap.add_argument("--skip-openalex", action="store_true")
    ap.add_argument("--title-fallback", action="store_true",
                    help="OpenAlex: try an exact title match for papers the DOI lookup missed "
                         "(one search request per paper; searches cost 10x more of the daily budget)")
    ap.add_argument("--delay", type=float, default=0.15, help="seconds between OpenAlex requests")
    args = ap.parse_args()
    if not args.mailto:
        print("Tip: pass --mailto your@email (arXiv User-Agent).", file=sys.stderr)
    if not args.api_key and args.step in ("all", "openalex") and not args.skip_openalex:
        print("Tip: without --api-key OpenAlex allows only about 100,000 papers per day; a free key "
              "(openalex.org -> settings/api) covers the whole run in one day.", file=sys.stderr)

    work = os.path.join(args.out, "work")
    os.makedirs(work, exist_ok=True)
    ids = read_ids(args.ids)
    log(f"{len(ids):,} paper IDs")

    steps = ["arxiv", "arxivapi", "openalex", "combine"] if args.step == "all" else [args.step]
    if args.skip_openalex and "openalex" in steps:
        steps.remove("openalex")
    for st in steps:
        try:
            {"arxiv": step_arxiv, "arxivapi": step_arxivapi, "openalex": step_openalex,
             "combine": step_combine}[st](ids, args, work)
        except BudgetExhausted as e:
            hours = e.args[0] / 3600
            log(f"OpenAlex daily budget used up (it refills at midnight UTC, in about {hours:.1f} h). "
                "Progress is saved.")
            if not args.api_key:
                log("Get a free API key (openalex.org -> account -> settings/api) and rerun with "
                    "the key set in OPENALEX_API_KEY: about 10x the daily budget, enough for this whole run.")
            log("Writing paper_disciplines.csv now with what is done; rerun the same command later to finish.")
            step_combine(ids, args, work)
            return


if __name__ == "__main__":
    main()
