"""Regression check: rebuild the already reported numbers from the S1 mentions with the exact rules of
common.py in clean mode (GROBID prefix removed, out-of-period rows dropped, boilerplate rows dropped,
no url_key). If they match, ingest lost
nothing and every later difference comes from the new steps (normalization, merge, vote).
Output: out/regression.csv (expected, got, match) and the same numbers with the new pipeline.
"""
import os

import pandas as pd

from . import util as U
from .s1_ingest import mention_files


def run(cfg):
    r = cfg.get("regression") or {}
    files = mention_files(cfg, r.get("corpus"), r.get("format"))
    if not files:
        U.log("  check: no S1 files for the regression corpus/format, skipped")
        return None
    C = U.common(cfg)
    d = pd.concat([pd.read_parquet(p, columns=["doc_id", "year", "url_raw", "label"]) for *_, p in files],
                  ignore_index=True)
    d["url"] = d["url_raw"].str.replace(C.GROBID_TMP, "", regex=True)
    uniq = pd.Series(d["url"].unique())
    hosts = pd.Series([C.host_of(x) for x in uniq], index=uniq.values)
    host = d["url"].map(hosts)
    launch = host.map(C.SERVICE_LAUNCH_YEAR)
    reg = host[launch.isna()].str.extract(r"([^.]+\.[^.]+)$")[0]
    launch = launch.fillna(reg.map(C.SERVICE_LAUNCH_YEAR))
    drop = (d["year"] < C.WEB_START_YEAR) | (launch.notna() & (d["year"] < launch))
    d = d[~drop]
    # the reported numbers are in clean mode (OADS_CLEAN=1): boilerplate rows dropped
    bp = pd.Series([C.boilerplate_reason(x) for x in uniq], index=uniq.values)
    all_rows = {"papers": d["doc_id"].nunique(), "urls": len(d), "unique_urls": d["url"].nunique(),
                "oads_urls": int((d["label"] != "general-url").sum())}
    d = d[d["url"].map(bp).isna()]
    got = {"papers": d["doc_id"].nunique(), "urls": len(d), "unique_urls": d["url"].nunique(),
           "oads_urls": int((d["label"] != "general-url").sum())}
    exp = r.get("expected") or {}
    rows = []
    for k, v in got.items():
        e = exp.get(k)
        rows.append({"measure": k, "expected": e, "got": v,
                     "match": "" if e in (None, "") else ("yes" if int(e) == v else "NO")})
    for k, v in all_rows.items():
        rows.append({"measure": f"{k} (all rows, boilerplate kept)", "expected": None, "got": v, "match": ""})
    t = pd.DataFrame(rows)
    t.to_csv(U.out(cfg, "regression.csv"), index=False)
    U.log("  Regression check (old rules on the new ingest):")
    for _, x in t.iterrows():
        U.log(f"    {x['measure']:<40} expected {x['expected'] if x['expected'] is not None else '-':>12}  got {x['got']:>12,}  {x['match']}")
    return t
