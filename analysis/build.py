"""Build the analysis tables for the preliminary arXiv analysis (RQ1.1-RQ1.5).

Decisions (Lamia, 2026-11-12):
  class of a document-URL pair = final_class (Step 4 majority vote across papers), each format's own vote
      (merged line: merged vote; XML line: XML vote; MD line: MD vote). Paper's own class kept as cls_own.
  citation link = flagged, never removed: common.publisher_info() says publisher 'article or DOI',
      'preprint or index', or a DOI with unknown registrant. Incomplete DOIs (bare http://dx.doi.org/) and
      data-repository DOIs are NOT citation links.
  2024 is kept and marked as a partial year in charts.

Input : pipeline_out/s3_doc_urls/arxiv/{merged,by_format/xml,by_format/md}/*.parquet  (kept pairs only)
        pipeline_out/s4_urls/<scope>/urls/*.parquet                                  (final_class)
        meta/disciplines/paper_disciplines.csv                                         (arXiv group)
Output: pipeline_out/analysis/{cells,docs,oads,url_flags}.parquet
"""
import glob, os, sys
import pandas as pd

from paths import OUT, SCRIPTS, META as _M
sys.path.insert(0, SCRIPTS)
import common  # noqa: E402  (Lamia's script, used unchanged)

META = _M + "/paper_disciplines.csv"
os.makedirs(OUT + "/analysis", exist_ok=True)
SCOPES = {"merged": "merged", "xml": "by_format/xml", "md": "by_format/md"}
OADS = ["Author-provided dataset", "Author-provided software", "Third-party dataset",
        "Third-party software", "Project"]
BARE = {"org,doi)", "org,doi,dx)"}
COLS = ["doc_id", "year", "url_key", "url_clean", "cls", "locations", "kept"]
A = f"{OUT}/analysis"
os.makedirs(A, exist_ok=True)

# ---- per unique URL: citation-link flag (from the merged URL table, which holds every key) ----
fl_path = f"{A}/url_flags.parquet"
if not os.path.exists(fl_path):
    parts = []
    for f in sorted(glob.glob(f"{OUT}/s4_urls/merged/urls/*.parquet")):
        u = pd.read_parquet(f, columns=["url_key", "url_clean"])
        r = u["url_clean"].map(common.publisher_info)
        u["pub_group"], u["pub_kind"] = r.str[1], r.str[2]
        u["citation_link"] = (((u.pub_group == "publisher") & (u.pub_kind == "article or DOI"))
                              | (u.pub_group == "preprint or index")
                              | ((u.pub_group == "DOI, registrant unknown") & (u.pub_kind == "article or DOI")))
        parts.append(u[["url_key", "pub_group", "pub_kind", "citation_link"]])
        print("flags", f[-15:], flush=True)
    pd.concat(parts).to_parquet(fl_path, index=False)
flags = pd.read_parquet(fl_path, columns=["url_key", "citation_link"]).set_index("url_key")["citation_link"]

meta = pd.read_csv(META, usecols=["paper_id", "arxiv_group", "arxiv_archive"], dtype=str).set_index("paper_id")
grp = meta["arxiv_group"]
fmap = pd.read_csv(SCRIPTS + "/field_map.csv", dtype=str)       # Lamia's deck: archive -> field
fld = meta["arxiv_archive"].map(dict(zip(fmap["archive"], fmap["field"]))).fillna("unknown")
cells, docs, oads, missing = [], [], [], {}
for scope, sub in SCOPES.items():
    fc = pd.concat(pd.read_parquet(f, columns=["url_key", "final_class"])
                   for f in glob.glob(f"{OUT}/s4_urls/{scope}/urls/*.parquet")).set_index("url_key")["final_class"]
    missing[scope] = 0
    for f in sorted(glob.glob(f"{OUT}/s3_doc_urls/arxiv/{sub}/*.parquet")):
        d = pd.read_parquet(f, columns=COLS)
        d = d[d["kept"]].drop(columns="kept").rename(columns={"cls": "cls_own"})
        if d.empty:
            continue
        d["cls"] = d["url_key"].map(fc)
        missing[scope] += int(d["cls"].isna().sum())
        d["cls"] = d["cls"].fillna(d["cls_own"])
        d["group"] = d["doc_id"].map(grp).fillna("unknown")
        d["field"] = d["doc_id"].map(fld).fillna("unknown")
        d["body"] = d["locations"].str.contains("main_text|footnote")          # deck: footnotes counted as body
        d["ref"] = d["locations"].str.contains("references", regex=False)
        d["bare"] = d["url_key"].isin(BARE)
        d["cite"] = d["url_key"].map(flags).fillna(False).astype(bool)
        c = d.groupby(["year", "group", "field", "cls", "cls_own", "cite"]).agg(
            pairs=("doc_id", "size"), body_pairs=("body", "sum"), ref_pairs=("ref", "sum"),
            bare_resolver_pairs=("bare", "sum")).reset_index()
        c["scope"] = scope
        cells.append(c)
        oa = d["cls"].isin(OADS)
        k = pd.DataFrame({"doc_id": d["doc_id"], "n_urls": 1, "n_oads": oa, "n_body_urls": d["body"],
                          "n_body_oads": oa & d["body"], "n_cite": d["cite"], "n_oads_cite": oa & d["cite"],
                          "n_body_cite": d["body"] & d["cite"], "n_body_oads_cite": oa & d["body"] & d["cite"],
                          "n_bare": d["bare"]})
        for cl in OADS:
            k["has_" + cl.lower().replace("-", "_").replace(" ", "_")] = d["cls"] == cl
        k = k.groupby("doc_id").agg({c: ("max" if c.startswith("has_") else "sum") for c in k.columns if c != "doc_id"})
        k = k.reset_index()
        k["year"] = k["doc_id"].map(d.groupby("doc_id")["year"].first())
        k["group"] = k["doc_id"].map(grp).fillna("unknown")
        k["field"] = k["doc_id"].map(fld).fillna("unknown")
        k["scope"] = scope
        docs.append(k)
        o = d[oa][["doc_id", "year", "group", "field", "url_key", "url_clean", "cls", "cls_own", "locations", "cite"]].copy()
        o["scope"] = scope
        oads.append(o)
    print(scope, "done; pairs without a final_class (own class used):", missing[scope], flush=True)

cells = pd.concat(cells).groupby(["scope", "year", "group", "field", "cls", "cls_own", "cite"], as_index=False).sum()
docs = pd.concat(docs)
assert not docs.duplicated(["scope", "doc_id"]).any(), "a document appears in two chunk files"
oads = pd.concat(oads)
cells.to_parquet(f"{A}/cells.parquet", index=False)
docs.to_parquet(f"{A}/docs.parquet", index=False)
oads.to_parquet(f"{A}/oads.parquet", index=False)
pd.Series(missing, name="pairs_without_final_class").to_csv(f"{A}/pairs_without_final_class.csv")
print(cells.groupby("scope")["pairs"].sum())
print(cells.groupby(["scope", "cite"])["pairs"].sum().unstack())
print(docs.groupby("scope").size())
