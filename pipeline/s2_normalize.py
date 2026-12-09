"""S2 normalize and flag: every distinct raw URL string -> url_clean, url_key, flags, kind, host,
removed_reason.

Works per S1 file (corpus, format, year) on that file's distinct strings, so memory stays small on
large corpora. Output: out/s2_urlmap/<corpus>/<format>/<year>.parquet, rebuilt when the S1 file,
urlnorm.py, common.py or a map file changes. A string found in several years is normalized once per
year; the result is the same, since normalization does not depend on the year.
A string with two or more different URLs joined together gives one row per URL (part 0, 1, ...),
all flagged from_joined; each becomes its own mention in S3, with the joined string's predicted class.
Columns: url_raw, part, url_clean, url_key ('' only for an empty string), flags (';'-joined repairs),
kind (web, other_scheme, email, local_file, local_address, no_host, empty), host (lower case, no www),
removed_reason ('' = kept). A URL is removed only for one of these reasons:
  boilerplate   every reason of common.boilerplate_reason (license, ORCID, funder, publisher ...),
                Creative Commons pages the license rule misses (home, /share-your-work/, /about/, /ns),
                email address (mailto:)
  unreachable   local file (file:///C:/Users/...), local address (localhost, private IP)
The paper's own arXiv page is added in S3, because it needs the paper's ID.
"""
import os
import re
from concurrent.futures import ProcessPoolExecutor
from urllib.parse import urlsplit

import pandas as pd

from . import util as U
from .s1_ingest import mention_files

_C = None
COLS = ["url_raw", "part", "url_clean", "url_key", "flags", "kind", "host", "removed_reason"]
CC_EXTRA = re.compile(r"^(?:https?://)?(?:www\.)?creativecommons\.org(?:/|/share-your-work/.*|/about/.*|/ns.*)?$", re.I)
REMOVED = {"email": "boilerplate: email address", "local_file": "unreachable: local file",
           "local_address": "unreachable: local address"}


def _host(u):
    try:
        h = urlsplit(u).hostname or ""
    except ValueError:
        return ""
    return h.lower().rstrip(".").removeprefix("www.")


def _init(scripts_dir):
    global _C
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import common
    _C = common


def removed_reason(url_clean, kind):
    """Why a URL is removed from the analysis, or ''."""
    if kind in REMOVED:
        return REMOVED[kind]
    if kind == "empty":
        return ""
    try:
        bp = _C.boilerplate_reason(url_clean) or ""
    except Exception:                                          # a rule failing on an odd string
        bp = ""
    if not bp and CC_EXTRA.match(url_clean):
        bp = "license page"
    return "boilerplate: " + bp if bp else ""


def _work(batch):
    import urlnorm as N
    rows = []
    for raw in batch:
        for i, r in enumerate(N.normalize_all(raw)):     # a joined string gives one row per URL
            rows.append((raw, i, r.url_clean, r.url_key, ";".join(r.flags), r.kind, _host(r.url_clean),
                         removed_reason(r.url_clean, r.kind)))
    return rows


def _normalize(strings, scripts_dir, ex):
    size = 20_000
    batches = [strings[i:i + size] for i in range(0, len(strings), size)]
    rows = []
    if ex is None or len(batches) == 1:
        _init(scripts_dir)
        for b in batches:
            rows.extend(_work(b))
    else:
        for r in ex.map(_work, batches):
            rows.extend(r)
    return pd.DataFrame(rows, columns=COLS)


def run(cfg, force=False, workers=None):
    U.common(cfg)
    deps = U.code("urlnorm.py", "pipeline/s2_normalize.py") + [
        os.path.join(cfg["scripts_dir"], f) for f in
        ("common.py", "publisher_hosts.csv", "doi_prefixes.csv", "doi_registration_agency.csv")
        if os.path.exists(os.path.join(cfg["scripts_dir"], f))]
    if not workers:   # CPUs this job may use: SLURM's allocation on Wahab, otherwise the cores of this machine
        workers = int(os.environ.get("SLURM_CPUS_PER_TASK", 0)) or (
            len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1))
    workers = max(1, workers)
    ex = ProcessPoolExecutor(workers, initializer=_init, initargs=(cfg["scripts_dir"],)) if workers > 1 else None
    stats = []
    try:
        for corpus, fmt, year, path in mention_files(cfg):
            dest = U.out(cfg, "s2_urlmap", corpus, fmt, f"{year}.parquet")
            man = U.out(cfg, "_manifests", "s2", corpus, fmt, f"{year}.json")
            fp = U.fingerprint([path], deps, [])
            if not force and U.is_done(man, fp, [dest]):
                m = pd.read_parquet(dest, columns=["url_key", "kind", "removed_reason", "part"])
                status = "unchanged"
            else:
                raws = pd.read_parquet(path, columns=["url_raw"])["url_raw"].unique().tolist()
                m = _normalize(raws, cfg["scripts_dir"], ex)
                m.to_parquet(dest + ".tmp", index=False)
                os.replace(dest + ".tmp", dest)
                U.mark_done(man, fp, {"strings": len(m)})
                status = "normalized"
            row = {"corpus": corpus, "format": fmt, "year": year, "rows (URLs)": len(m),
                   "empty (no key)": int((m["url_key"] == "").sum()),
                   "with a removal reason": int((m["removed_reason"] != "").sum()),
                   "extra URLs from joined strings": int((m["part"] > 0).sum())}
            for k, v in m["kind"].value_counts().items():
                row[f"kind: {k}"] = int(v)
            stats.append(row)
            U.log(f"  S2 {corpus}/{fmt}/{year}: {len(m):,} URLs from distinct strings ({status})")
    finally:
        if ex is not None:
            ex.shutdown()
    export_joined(cfg)
    st = pd.DataFrame(stats).fillna(0)
    st.to_csv(U.out(cfg, "s2_urlmap", "per_file.csv"), index=False)
    if len(st):
        num = [c for c in st.columns if c not in ("corpus", "format", "year")]
        summ = st.groupby(["corpus", "format"])[num].sum().astype("int64")
        summ.to_csv(U.out(cfg, "s2_urlmap", "summary.csv"))
    return st


def load(cfg, corpus, fmt, year):
    return pd.read_parquet(os.path.join(cfg["out_dir"], "s2_urlmap", corpus, fmt, f"{year}.parquet"))


def export_joined(cfg):
    """Mentions whose string held 2+ URLs, one row per URL, in the prediction-file layout, so EnSU
    can classify each URL with its sentence: out/ensu_rerun/<corpus>_<format>_joined_urls.csv
    (columns paper_id, publication_year, url, location, sentences, part, url_raw)."""
    import pyarrow.parquet as pq
    for corpus, fmt, year, path in mention_files(cfg):
        mp = os.path.join(cfg["out_dir"], "s2_urlmap", corpus, fmt, f"{year}.parquet")
        if not os.path.exists(mp):
            continue
        m = pd.read_parquet(mp, columns=["url_raw", "part", "url_clean"])
        multi = m[m["url_raw"].isin(m.loc[m["part"] > 0, "url_raw"])]
        dest = U.out(cfg, "ensu_rerun", f"{corpus}_{fmt}_joined_urls.csv")
        if year == min(y for c, f, y, _ in mention_files(cfg) if c == corpus and f == fmt) and os.path.exists(dest):
            os.remove(dest)
        if multi.empty:
            continue
        have = pq.ParquetFile(path).schema.names
        cols = [c for c in ["doc_id", "url_raw", "location", "preceding_sentence", "target_sentence",
                            "trailing_sentence", "label"] if c in have]
        t = pq.read_table(path, columns=cols, filters=[("url_raw", "in", list(set(multi["url_raw"])))]).to_pandas()
        t = t.merge(multi, on="url_raw").rename(columns={"doc_id": "paper_id", "url_clean": "url",
                                                          "label": "joined_string_pred_label"})
        t.insert(1, "publication_year", year)
        t.to_csv(dest, mode="a", header=not os.path.exists(dest), index=False)
