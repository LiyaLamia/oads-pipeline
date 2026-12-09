"""S3 merge formats: mentions -> document-URL pairs (the doc_urls table), one file per corpus and year.

Steps for each corpus and year:
 1. join mentions with the S2 url_map; drop empty strings (nothing left after cleaning) and
    out-of-period mentions (before the Web; URL to a service before it launched), counted in quality.csv
 2. per format, group mentions by (doc_id, url_key): mention count, locations, within-paper class
    (majority vote; ties go to the class seen in the body, then footnote, then references)
 3. truncated-prefix merge between formats (optional)
 4. merge formats with the configured rule; the merged mention count is the maximum over formats,
    not the sum; the class comes from the first format in format_priority that found the pair
Removed URLs are not dropped here: 'removed_reason' says why a pair is removed from the analysis
(boilerplate: ... / unreachable: ...; '' = kept), so every removal can be counted and reported.
The paper's own arXiv page (the arXiv stamp read as a link) gets 'boilerplate: own arXiv page'.
Outputs (out/s3_doc_urls/<corpus>/):
  by_format/<format>/<year>.parquet  step 4b per format: one row per paper and URL, class by within-paper vote
  merged/<year>.parquet              step 4a: formats merged; class from format_priority; label_<format>
                                     columns and formats_disagree_type / formats_disagree_class
  documents/<year>.parquet           one row per document
  prefix_merges/<year>.csv           truncated keys merged into the full key (check by hand)
  ../quality.csv                     per corpus/year: exclusions, pairs per rule, merges
"""
import os
import re

import numpy as np
import pandas as pd

from . import util as U
from .s1_ingest import mention_files
from .s2_normalize import load as load_urlmap

RULES = ["best_single", "union", "union_valid", "agreement"]
TYPE_OF = {k: v[1] for k, v in U.LABELS.items()}


def _launch_years(C, hosts):
    """Launch year of the service a host belongs to (common.SERVICE_LAUNCH_YEAR), or NaN."""
    m = hosts.map(C.SERVICE_LAUNCH_YEAR)
    reg = hosts.str.extract(r"([^.]+\.[^.]+)$")[0]
    return m.fillna(reg.map(C.SERVICE_LAUNCH_YEAR))


LOC_NAMES = sorted(U.LOCATION_RANK, key=U.LOCATION_RANK.get)


def _loc_string(mask):
    """Bit mask of locations -> 'main_text;references'."""
    names = {m: ";".join(n for i, n in enumerate(LOC_NAMES) if m & (1 << i)) for m in range(1 << len(LOC_NAMES))}
    return mask.map(names)


def _or_mask(df, keys, col):
    """Bitwise OR of an int mask column within groups (vectorized)."""
    res = None
    for i in range(8):
        b = 1 << i
        bit = (df[col].to_numpy() & b) > 0
        if not bit.any():
            continue
        part = pd.Series(bit, index=df.index).groupby([df[k] for k in keys], sort=False).max().astype("int16") * b
        res = part if res is None else res.add(part, fill_value=0)
    if res is None:                                   # no bits set (empty table)
        res = df.groupby([df[k] for k in keys], sort=False).size() * 0
    return res.astype("int16")


def _top(df, keys, col):
    """Most frequent value of col within groups (ties: first in sort order)."""
    c = df.groupby(keys + [col], sort=False).size().reset_index(name="_n")
    c = c.sort_values(keys + ["_n", col], ascending=[True] * len(keys) + [False, True])
    return c.drop_duplicates(keys).set_index(keys)[col]


def _pairs_one_format(m, suspect):
    """Mentions of one format -> one row per (doc_id, url_key)."""
    keys = ["doc_id", "url_key"]
    rank = m["location"].map(U.LOCATION_RANK).astype("int8")
    fl = m["flags"].fillna("")
    sus = np.zeros(len(m), bool)
    for f in suspect:
        sus |= fl.str.contains(rf"(?:^|;){re.escape(f)}(?:;|$)", regex=True).to_numpy()
    m = m.assign(loc_rank=rank, loc_bit=np.left_shift(1, rank.to_numpy().astype("int16")).astype("int16"), suspect=sus,
                 from_joined=fl.str.contains(r"(?:^|;)from_joined(?:;|$)", regex=True).to_numpy())
    # within-paper class: most mentions, then best location, then label name (deterministic)
    lab = (m.groupby(keys + ["label"], sort=False)
             .agg(cnt=("label", "size"), best=("loc_rank", "min")).reset_index()
             .sort_values(keys + ["cnt", "best", "label"], ascending=[True, True, False, True, True]))
    top = lab.drop_duplicates(keys).set_index(keys)["label"]
    n_labels = lab.groupby(keys, sort=False).size().rename("n_labels")
    g = m.groupby(keys, sort=False)
    p = pd.DataFrame({"n_mentions": g.size()})
    p["loc_mask"] = m.drop_duplicates(keys + ["loc_bit"]).groupby(keys, sort=False)["loc_bit"].sum().astype("int16")
    p["url_clean"] = _top(m, keys, "url_clean")
    p["suspect"] = g["suspect"].all()
    p["from_joined"] = g["from_joined"].all()          # every mention came from a joined string
    p["removed_reason"] = g["removed_reason"].first()
    p["kind"] = g["kind"].first()
    if "p_max" in m:
        p["p_max_mean"] = g["p_max"].mean().astype("float32")
    p["label"] = top
    p["n_labels"] = n_labels
    return p.reset_index()


JUNK_EXTRA = re.compile(r"^(?:[(\[,;]|\.?\d{1,4}$|\.doi$|\.?(?:retrieved|accessed|visited|viewed|available|wos:))", re.I)
FILE_EXT = re.compile(r"^\.(?:s?html?|pdf|php|aspx?|jsp|cgi|txt|csv|tsv|zip|gz|tgz|tar|bz2|xml|json|png|jpe?g|gif|"
                      r"e?ps|tex|bib|py|ipynb|md|rst|dat|fits?|h5|hdf5|mat|nc|xlsx?|docx?|pptx?)\b", re.I)
ID_DOT = re.compile(r"^\.\d{4,5}(?:v\d+)?$")          # rest of an arXiv ID: 'abs/1104' + '.1528v1'
PUNCT_START = re.compile(r"^[/\-_]?[.,]")               # '.2018.5', '.ArXiv:1801.02765', '/.Accessed', '-.2009'


def _decide(short, long_, n_short, n_long):
    """Which form of one URL to keep in the truncated-URL merge -> ('short'|'long', reason).
    extra = the text the longer form has beyond the shorter one.
      cut off (keep long): an unclosed '(' in the shorter form ('10.1016/0021-9797(83'); extra starts
        with ')' ; a file extension; the rest of an arXiv ID; digits after - / _ ( = . : ; a path with '/'
      junk (keep short): extra starts with '.' or ',' (also after / - _), a bracket, a footnote number,
        'Retrieved', 'wos:' ...
      dot + digits only ('.1', '.28', '.126': part of an ID or a page number) and anything else
        (letters: 'e-isbn', '-VU8'): the form more papers in the corpus cite; equal counts -> short for
        dot + digits, long otherwise.
    Paper counts are not used for cut-off forms, because one cut-off form ('10.1016/s0260-8774(03')
    is shared by many different URLs and so looks frequent."""
    extra = long_[len(short):]
    if re.search(r"(?:doi|arxiv|isbn|issn|pmid|urn):", extra, re.I) and not re.search(r"(?:doi|arxiv|isbn|issn|pmid|urn):", short, re.I):
        return "short", "junk"                          # another identifier stuck on: '...3132doi:10.1016/...'
    if short.count("(") > short.count(")") or extra.startswith(")"):
        return "long", "cut off"
    if FILE_EXT.match(extra) or (ID_DOT.match(extra) and re.search(r"(?:abs|pdf)/\d{4}$", short)):
        return "long", "cut off"
    if re.fullmatch(r"\.\d+(?:[.,]\d+)*", extra):
        if n_short != n_long:
            return ("short" if n_short > n_long else "long"), "paper count"
        return "short", "dot digits, equal counts"
    if re.fullmatch(r"\d{1,4}", extra):
        return ("long", "cut off") if short and short[-1] in "-/_(=.:" else ("short", "junk")
    if PUNCT_START.match(extra) or JUNK_EXTRA.match(extra):
        return "short", "junk"
    if "/" in extra:
        return "long", "cut off"
    if n_short != n_long:
        return ("short" if n_short > n_long else "long"), "paper count"
    return "long", "equal counts"


def _prefix_merge(per_fmt, fmts):
    """In one paper, a key found only in format X that is a strict prefix of a key found only in
    format Y (and has a path) is the same URL. The two are merged into one key, chosen by _decide
    (cut off -> longer form; junk stuck to the URL -> shorter form; unclear -> the form more papers
    cite). The merged pair takes that key and its written form in both formats."""
    if len(fmts) < 2:
        return per_fmt, 0
    keys = ["doc_id", "url_key"]
    idx = {f: pd.MultiIndex.from_frame(per_fmt[f][keys]) for f in fmts}
    found = []
    for x in fmts:
        others = [idx[y] for y in fmts if y != x]
        in_other = np.zeros(len(per_fmt[x]), bool)
        for o in others:
            in_other |= idx[x].isin(o)
        only_x = per_fmt[x].loc[~in_other, keys]
        only_x = only_x[only_x["url_key"].str.contains(r"\)/.", regex=True)]   # must have a path
        if only_x.empty:
            continue
        for y in fmts:
            if y == x:
                continue
            only_y = per_fmt[y].loc[~idx[y].isin(idx[x]), keys]
            j = only_x.merge(only_y, on="doc_id", suffixes=("_a", "_b"))
            if j.empty:
                continue
            a, b = j["url_key_a"].to_numpy(), j["url_key_b"].to_numpy()
            ok = np.fromiter((len(bb) > len(aa) and bb.startswith(aa) for aa, bb in zip(a, b)), bool, len(j))
            j = j[ok]
            j = j[~j.duplicated(["doc_id", "url_key_a"], keep=False)]     # only an unambiguous match
            j = j[~j.duplicated(["doc_id", "url_key_b"], keep=False)]
            found.append(j.rename(columns={"url_key_a": "short_key", "url_key_b": "long_key"})
                          .assign(short_in=x, long_in=y))
    if not found:
        _prefix_merge.last = None
        return per_fmt, 0
    r = pd.concat(found, ignore_index=True).drop_duplicates(["doc_id", "short_key", "long_key"])
    freq = _key_freq(list(r["short_key"]) + list(r["long_key"]))
    r["n_papers_short"] = r["short_key"].map(freq)
    r["n_papers_long"] = r["long_key"].map(freq)
    dec = [_decide(sk, lk, ns, nl) for sk, lk, ns, nl in
           zip(r["short_key"], r["long_key"], r["n_papers_short"], r["n_papers_long"])]
    r["kept"] = [d[0] for d in dec]
    r["decided_by"] = [d[1] for d in dec]
    _prefix_merge.last = r
    # renames: (format, doc, key in that format) -> (key, written form) from the other format
    clean_of = {f: per_fmt[f].set_index(keys)["url_clean"] for f in fmts}
    ren = []
    for row in r.itertuples(index=False):
        if row.kept == "long":
            ren.append((row.short_in, row.doc_id, row.short_key, row.long_key, row.long_in))
        else:
            ren.append((row.long_in, row.doc_id, row.long_key, row.short_key, row.short_in))
    ren = pd.DataFrame(ren, columns=["fmt", "doc_id", "from_key", "to_key", "to_fmt"])
    amb = ren.duplicated(["fmt", "doc_id", "from_key"], keep=False)   # one key pulled two ways: leave it
    ren = ren[~amb]
    n = 0
    for x in fmts:
        rx = ren[ren["fmt"] == x]
        if rx.empty:
            continue
        df = per_fmt[x]
        mp = rx.set_index(["doc_id", "from_key"])
        hit_idx = pd.MultiIndex.from_frame(df[keys])
        new_key = mp["to_key"].reindex(hit_idx).to_numpy()
        hit = pd.notna(new_key)
        n += int(hit.sum())
        tf = mp["to_fmt"].reindex(hit_idx).to_numpy()
        new_clean = df["url_clean"].to_numpy().copy()
        for i in np.flatnonzero(hit):
            new_clean[i] = clean_of[tf[i]].get((df["doc_id"].iat[i], new_key[i]), new_clean[i])
        df = df.assign(url_key=np.where(hit, new_key, df["url_key"].to_numpy()), url_clean=new_clean, _renamed=hit)
        # a renamed key may now collide with a key the same format already had for that paper
        dup = df.duplicated(keys, keep=False)
        if dup.any():
            d = df[dup]
            g = d.groupby(keys, sort=False)
            agg = d.sort_values("_renamed").drop_duplicates(keys).set_index(keys)
            agg["n_mentions"] = g["n_mentions"].sum()
            agg["loc_mask"] = _or_mask(d, keys, "loc_mask")
            agg["suspect"] = g["suspect"].all()
            agg["from_joined"] = g["from_joined"].all()
            df = pd.concat([df[~dup], agg.reset_index()], ignore_index=True)
        per_fmt[x] = df.drop(columns="_renamed")
    return per_fmt, n


def _combine(per_fmt, docs_by_fmt, fmts):
    """All formats in one table, one row per (doc_id, url_key), with what each rule needs."""
    keys = ["doc_id", "url_key"]
    bits = {f: 1 << i for i, f in enumerate(fmts)}
    allp = pd.concat([per_fmt[f].assign(fbit=np.int16(bits[f]), prio=np.int8(i)) for i, f in enumerate(fmts)],
                     ignore_index=True)
    g = allp.groupby(keys, sort=False)
    merged = allp.sort_values("prio", kind="stable").drop_duplicates(keys).set_index(keys)
    merged = merged.drop(columns=["fbit", "prio"])
    merged["n_mentions"] = g["n_mentions"].max()                   # max over formats, not the sum
    merged["loc_mask"] = _or_mask(allp, keys, "loc_mask")
    merged["found_bits"] = g["fbit"].sum().astype("int16")
    merged["suspect"] = g["suspect"].all()
    merged["from_joined"] = g["from_joined"].all()
    for f in fmts:
        merged[f"label_{f}"] = per_fmt[f].set_index(keys)["label"].reindex(merged.index)
    docs = pd.concat([pd.Series(np.int16(bits[f]), index=pd.Index(list(docs_by_fmt[f]), name="doc_id")) for f in fmts])
    doc_bits = docs.groupby(level=0).sum()
    merged["doc_bits"] = doc_bits.reindex(merged.index.get_level_values(0)).to_numpy().astype("int16")
    merged = merged.reset_index()
    names = {m: ";".join(f for f in fmts if m & bits[f]) for m in range(1 << len(fmts))}
    merged["found_in"] = merged["found_bits"].map(names)
    merged["locations"] = _loc_string(merged["loc_mask"])
    return merged, bits


def _popcount(a):
    a = np.asarray(a, dtype=np.int64)
    return sum(((a >> i) & 1) for i in range(8))


def _keep(merged, rule, fmts, bits):
    nf = _popcount(merged["found_bits"])
    nd = _popcount(merged["doc_bits"])
    if rule == "union":
        return np.ones(len(merged), bool)
    if rule == "best_single":                       # first format in priority that has the paper
        db = merged["doc_bits"].to_numpy()
        best = np.zeros(len(merged), dtype=np.int64)
        for f in reversed(fmts):
            best = np.where(db & bits[f], bits[f], best)
        return (merged["found_bits"].to_numpy() & best) > 0
    if rule == "agreement":
        return nf >= nd
    if rule == "union_valid":
        return (nf >= 2) | (nd <= 1) | ~merged["suspect"].to_numpy()
    raise ValueError(f"unknown merge_rule {rule}")


SELF = re.compile(r"^org,arxiv\)/(?:abs|pdf)/(.+?)(?:v\d+)?(?:\.pdf)?$")


def _self_link(pairs):
    """True when the URL is the paper's own arXiv page (the arXiv identifier stamped on every PDF,
    read as a link). Kept as a flag, not dropped, so results can be shown with and without it."""
    ids = pairs["url_key"].str.extract(SELF)[0]
    own = pairs["doc_id"].str.lower().str.replace(r"v\d+$", "", regex=True)
    return (ids == own).fillna(False).to_numpy()


def _disagree(cols):
    """True where at least two formats have a value and the values differ (vectorized)."""
    out = np.zeros(len(cols[0]), bool)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            a, b = cols[i], cols[j]
            out |= (a.notna() & b.notna() & (a != b)).to_numpy()
    return out


def _finish(pairs, corpus, year):
    """Add corpus, year, class parts, self link and the kept flag to a pair table."""
    info = pairs["label"].map(U.LABELS)
    pairs.insert(0, "corpus", corpus)
    pairs.insert(2, "year", np.int16(year))
    pairs["cls"] = info.str[0]
    pairs["type"] = info.str[1]
    pairs["provider"] = info.str[2]
    pairs["oads"] = pairs["type"] != "general"
    pairs["self_link"] = _self_link(pairs)
    own = pairs["self_link"] & (pairs["removed_reason"] == "")
    pairs.loc[own, "removed_reason"] = "boilerplate: own arXiv page"
    pairs["kept"] = pairs["removed_reason"] == ""
    return pairs


MAX_ROWS_PER_CHUNK = 600_000       # mentions per chunk; a year is split by paper so memory stays small
N_FREQ_PARTS = 16
_FREQ_DIR = None


def _freq_part(k):
    import zlib
    return zlib.crc32(k.encode()) % N_FREQ_PARTS


def build_key_freq(cfg, files, force=False):
    """Number of papers each url_key appears in, over all years and formats (a paper counted once
    per format). Used to choose between two forms of one URL in the truncated-URL merge: the form
    other papers also cite is the right one. Output: out/s3_doc_urls/_key_freq/part-XX.parquet."""
    import glob
    import shutil
    global _FREQ_DIR
    out_dir = os.path.join(cfg["out_dir"], "s3_doc_urls", "_key_freq")
    man = U.out(cfg, "_manifests", "s3_key_freq.json")
    inputs = [p for _, _, _, p in files] + [os.path.join(cfg["out_dir"], "s2_urlmap", c, f, f"{y}.parquet") for c, f, y, _ in files]
    fp = U.fingerprint(inputs, U.code("pipeline/s3_merge.py"), [])
    _FREQ_DIR = out_dir
    if not force and U.is_done(man, fp, [out_dir]):
        return
    tmp = out_dir + "_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for i, (corpus, fmt, year, path) in enumerate(files):
        m = pd.read_parquet(path, columns=["doc_id", "url_raw"]).drop_duplicates()
        um = pd.read_parquet(os.path.join(cfg["out_dir"], "s2_urlmap", corpus, fmt, f"{year}.parquet"), columns=["url_raw", "url_key"])
        m = m.merge(um, on="url_raw")[["doc_id", "url_key"]].drop_duplicates()
        vc = m["url_key"].value_counts().rename("n").reset_index()
        vc = vc[vc["url_key"] != ""]
        part = np.fromiter((_freq_part(k) for k in vc["url_key"]), np.int16, len(vc))
        for b in np.unique(part):
            vc[part == b].to_parquet(os.path.join(tmp, f"p{b:02d}_{i:04d}.parquet"), index=False)
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    for b in range(N_FREQ_PARTS):
        fs = glob.glob(os.path.join(tmp, f"p{b:02d}_*.parquet"))
        if fs:
            t = pd.concat([pd.read_parquet(x) for x in fs]).groupby("url_key", as_index=False)["n"].sum()
            t.to_parquet(os.path.join(out_dir, f"part-{b:02d}.parquet"), index=False)
    shutil.rmtree(tmp)
    U.mark_done(man, fp)


def _key_freq(keys):
    """{url_key: n_papers} for the given keys (0 when unknown or no frequency table)."""
    import pyarrow.parquet as pq
    keys = list(set(keys))
    out = dict.fromkeys(keys, 0)
    if not _FREQ_DIR or not keys:
        return out
    by = {}
    for k in keys:
        by.setdefault(_freq_part(k), []).append(k)
    for b, ks in by.items():
        f = os.path.join(_FREQ_DIR, f"part-{b:02d}.parquet")
        if os.path.exists(f):
            t = pq.read_table(f, filters=[("url_key", "in", ks)]).to_pandas()
            out.update(zip(t["url_key"], t["n"]))
    return out


def _process(C, corpus, year, fmts, frames, suspect, rule, q):
    """One chunk of papers of one year: mentions per format -> (by_format, pairs, docs, prefix list).
    Every step works within a paper, so chunks of papers give the same result as the whole year."""
    per_fmt, docs_by_fmt = {}, {}
    for f in fmts:
        m = frames[f]
        docs_by_fmt[f] = set(m["doc_id"])
        q[f"{f}_mentions"] += len(m)
        q[f"{f}_extra_urls_from_joined"] += int((m["part"] > 0).sum())
        nokey = m["url_key"].fillna("") == ""
        launch = _launch_years(C, m["host"].fillna(""))
        early = (year < C.WEB_START_YEAR) & ~nokey
        anach = launch.notna() & (year < launch) & ~nokey & ~early
        q[f"{f}_empty"] += int(nokey.sum())
        q[f"{f}_before_web"] += int(early.sum())
        q[f"{f}_service_not_launched"] += int(anach.sum())
        per_fmt[f] = _pairs_one_format(m[~nokey & ~early & ~anach], suspect)
        q[f"{f}_pairs"] += len(per_fmt[f])
    by_format = {}
    for f in fmts:                                    # 4b result per format, saved before any merging
        fp_ = per_fmt[f].copy()
        fp_["locations"] = _loc_string(fp_["loc_mask"])
        by_format[f] = _finish(fp_.drop(columns=["loc_mask"]), corpus, year)
    prefix = None
    if q.get("_prefix_on"):
        per_fmt, n = _prefix_merge(per_fmt, fmts)
        q["prefix_merged"] += n
        prefix = getattr(_prefix_merge, "last", None)
    merged, bits = _combine(per_fmt, docs_by_fmt, fmts)
    for r in RULES:                                  # pair counts under every rule, for comparison
        q[f"pairs_{r}"] += int(_keep(merged, r, fmts, bits).sum())
    pairs = merged[_keep(merged, rule, fmts, bits)].drop(columns=["loc_mask", "found_bits", "doc_bits"])
    pairs = _finish(pairs.reset_index(drop=True), corpus, year)
    # 4a: formats that found the pair but disagree on its type (class from format_priority either way)
    pairs["formats_disagree_type"] = _disagree([pairs[f"label_{f}"].map(TYPE_OF) for f in fmts])
    pairs["formats_disagree_class"] = _disagree([pairs[f"label_{f}"] for f in fmts])
    docs = pd.DataFrame({"doc_id": sorted(set().union(*docs_by_fmt.values()))})
    for f in fmts:
        docs[f"in_{f}"] = docs["doc_id"].isin(docs_by_fmt[f])
    g = pairs.groupby("doc_id")
    docs = docs.set_index("doc_id").join(pd.DataFrame({
        "n_urls": g.size(), "n_oads_urls": g["oads"].sum(),
        "n_urls_kept": pairs["kept"].groupby(pairs["doc_id"]).sum(),
        "n_oads_urls_kept": (pairs["kept"] & pairs["oads"]).groupby(pairs["doc_id"]).sum()})).fillna(0).reset_index()
    docs.insert(0, "corpus", corpus)
    docs.insert(2, "year", np.int16(year))
    q["pairs_formats_disagree_type"] += int(pairs["formats_disagree_type"].sum())
    q["pairs"] += len(pairs)
    q["oads_pairs"] += int(pairs["oads"].sum())
    q["pairs_kept"] += int(pairs["kept"].sum())
    q["oads_pairs_kept"] += int((pairs["kept"] & pairs["oads"]).sum())
    q["docs"] += len(docs)
    q["docs_with_kept_pairs"] += int((docs["n_urls_kept"] > 0).sum())
    q["docs_with_pairs"] += int((docs["n_urls"] > 0).sum())
    return by_format, pairs, docs, prefix


def run(cfg, force=False):
    import glob
    import json
    import zlib
    import pyarrow.parquet as pq
    C = U.common(cfg)
    rule = cfg["merge_rule"]
    if rule not in RULES:
        raise ValueError(f"merge_rule must be one of {RULES}")
    suspect = set(cfg.get("suspect_flags", []))
    qrows = []
    by_cy = {}
    files = mention_files(cfg)
    for corpus, fmt, year, path in files:
        by_cy.setdefault((corpus, year), {})[fmt] = path
    if cfg.get("truncated_prefix_merge", True) and len({f for _, f, _, _ in files}) > 1:
        U.log("  S3: counting papers per URL for the truncated-URL merge")
        build_key_freq(cfg, files, force)
    for (corpus, year), paths in sorted(by_cy.items()):
        fmts = [f for f in cfg["format_priority"] if f in paths] + [f for f in paths if f not in cfg["format_priority"]]
        dirs = {"merged": U.out(cfg, "s3_doc_urls", corpus, "merged"),
                "documents": U.out(cfg, "s3_doc_urls", corpus, "documents"),
                **{f: U.out(cfg, "s3_doc_urls", corpus, "by_format", f) for f in fmts}}
        man = U.out(cfg, "_manifests", "s3", corpus, f"{year}.json")
        settings = [rule, cfg["format_priority"], sorted(suspect), cfg.get("truncated_prefix_merge", True)]
        maps = {f: os.path.join(cfg["out_dir"], "s2_urlmap", corpus, f, f"{year}.parquet") for f in fmts}
        fp = U.fingerprint(list(paths.values()) + list(maps.values()), U.code("pipeline/s3_merge.py"), settings)
        outs_prev = []
        if os.path.exists(man):
            with open(man) as fh:
                outs_prev = json.load(fh).get("outputs", [])
        if not force and outs_prev and U.is_done(man, fp, outs_prev):
            with open(man) as fh:
                qrows.append(json.load(fh)["quality"])
            U.log(f"  S3 {corpus}/{year}: unchanged")
            continue
        for d in dirs.values():                       # remove this year's old outputs
            for old in glob.glob(os.path.join(d, f"{year}.parquet")) + glob.glob(os.path.join(d, f"{year}-p*.parquet")):
                os.remove(old)
        frames = {}
        for f in fmts:
            have = pq.ParquetFile(paths[f]).schema.names
            m = pd.read_parquet(paths[f], columns=[c for c in ["doc_id", "location", "url_raw", "label", "p_max"] if c in have])
            m["location"] = m["location"].astype("category")       # small; back to text per chunk
            m["label"] = m["label"].astype("category")
            frames[f] = m
        total = sum(len(x) for x in frames.values())
        k_chunks = max(1, -(-total // MAX_ROWS_PER_CHUNK))
        if k_chunks > 1:
            for f in fmts:
                frames[f]["_chunk"] = [zlib.crc32(d.encode()) % k_chunks for d in frames[f]["doc_id"]]
        q = {"corpus": corpus, "year": year, "formats": ";".join(fmts), "chunks": k_chunks}
        for f in fmts:
            for c in ("mentions", "extra_urls_from_joined", "empty", "before_web", "service_not_launched", "pairs"):
                q[f"{f}_{c}"] = 0
        for c in ["prefix_merged", "pairs_formats_disagree_type", "pairs", "oads_pairs", "pairs_kept",
                  "oads_pairs_kept", "docs", "docs_with_kept_pairs", "docs_with_pairs"] + [f"pairs_{r}" for r in RULES]:
            q[c] = 0
        q["_prefix_on"] = cfg.get("truncated_prefix_merge", True)
        outputs, prefixes = [], []
        for k in range(k_chunks):
            sub = {}
            for f in fmts:                             # join the URL map chunk by chunk (memory)
                m = frames[f][frames[f]["_chunk"] == k].drop(columns="_chunk") if k_chunks > 1 else frames[f]
                um = load_urlmap(cfg, corpus, f, year)
                um = um[um["url_raw"].isin(m["url_raw"].unique())].set_index("url_raw")
                m = m.join(um[["part", "url_clean", "url_key", "flags", "kind", "host", "removed_reason"]], on="url_raw")
                del um
                m["location"] = m["location"].astype(str)
                m["label"] = m["label"].astype(str)
                sub[f] = m.drop(columns=["url_raw"])
            by_format, pairs, docs, prefix = _process(C, corpus, year, fmts, sub, suspect, rule, q)
            name = f"{year}-p{k}.parquet"
            for f in fmts:
                by_format[f].to_parquet(os.path.join(dirs[f], name), index=False)
                outputs.append(os.path.join(dirs[f], name))
            pairs.to_parquet(os.path.join(dirs["merged"], name), index=False)
            docs.to_parquet(os.path.join(dirs["documents"], name), index=False)
            outputs += [os.path.join(dirs["merged"], name), os.path.join(dirs["documents"], name)]
            if prefix is not None:
                prefixes.append(prefix)
            del by_format, pairs, docs, sub
        del frames
        q.pop("_prefix_on")
        if prefixes:                                   # audit list: check these by hand
            pd.concat(prefixes).assign(year=year).to_csv(
                U.out(cfg, "s3_doc_urls", corpus, "prefix_merges", f"{year}.csv"), index=False)
        U.mark_done(man, fp, {"quality": q, "outputs": outputs})
        qrows.append(q)
        U.log(f"  S3 {corpus}/{year}: {q['pairs']:,} document-URL pairs ({rule}), {q['oads_pairs']:,} OADS"
              + (f", {k_chunks} chunks" if k_chunks > 1 else ""))
    qual = pd.DataFrame(qrows)
    qual.to_csv(U.out(cfg, "s3_doc_urls", "quality.csv"), index=False)
    return qual


def scopes(cfg, corpus=None):
    """Available pair tables: 'merged' and one per format found in S3 outputs."""
    base = os.path.join(cfg["out_dir"], "s3_doc_urls")
    found = set()
    for c in (os.listdir(base) if os.path.isdir(base) else []):
        if corpus and c != corpus:
            continue
        bf = os.path.join(base, c, "by_format")
        if os.path.isdir(bf):
            found |= set(os.listdir(bf))
    return ["merged"] + sorted(found)


def load(cfg, corpus=None, columns=None, scope="merged"):
    """Pair table of one scope: 'merged' (all formats, merge rule applied) or a format name
    ('xml', 'md'): that format's own pairs before merging."""
    base = os.path.join(cfg["out_dir"], "s3_doc_urls")
    frames = []
    for c in sorted(os.listdir(base)):
        d = os.path.join(base, c, "merged" if scope == "merged" else os.path.join("by_format", scope))
        if not os.path.isdir(d) or (corpus and c != corpus):
            continue
        for n in sorted(os.listdir(d)):
            if n.endswith(".parquet"):
                frames.append(pd.read_parquet(os.path.join(d, n), columns=columns))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
