"""Final report: one readable summary of every stage, out/REPORT.md, plus totals tables.
Reads the pair tables one year file at a time, so it works on large corpora."""
import glob
import numbers
import os
import time

import pandas as pd

from . import util as U


def _read(cfg, *p):
    f = os.path.join(cfg["out_dir"], *p)
    return pd.read_csv(f) if os.path.exists(f) else None


def _md(df):
    cols = list(df.columns)
    fmt = lambda v: f"{v:,}" if isinstance(v, numbers.Integral) and not isinstance(v, bool) else (
        f"{v:,.2f}" if isinstance(v, float) else str(v))
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(fmt(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def _pair_stats(cfg, corpus, sub):
    """Totals over the year files of one pair table (merged or one format)."""
    files = sorted(glob.glob(os.path.join(cfg["out_dir"], "s3_doc_urls", corpus, sub, "*.parquet")))
    tot = {"papers": 0, "urls": 0, "oads_urls": 0, "papers_kept": 0, "urls_kept": 0, "oads_urls_kept": 0}
    removed, kinds, found, ex = [], [], [], []
    agree = {"both": 0, "same_type": 0, "same_class": 0}
    for f in files:
        p = pd.read_parquet(f)
        k = p[p["kept"]]
        tot["papers"] += p["doc_id"].nunique()
        tot["urls"] += len(p)
        tot["oads_urls"] += int(p["oads"].sum())
        tot["papers_kept"] += k["doc_id"].nunique()
        tot["urls_kept"] += len(k)
        tot["oads_urls_kept"] += int(k["oads"].sum())
        r = p[~p["kept"]]
        if len(r):
            removed.append(r.groupby("removed_reason").agg(pairs=("url_key", "size"), predicted_oads=("oads", "sum")))
            ex.append(r.groupby(["removed_reason", "url_clean"]).size().rename("n").reset_index())
        kinds.append(p["kind"].value_counts())
        if "found_in" in p:
            found.append(k["found_in"].value_counts())
            lab = [c for c in p.columns if c.startswith("label_")]
            if len(lab) >= 2:
                b = k[k[lab[0]].notna() & k[lab[1]].notna()]
                agree["both"] += len(b)
                agree["same_class"] += int((b[lab[0]] == b[lab[1]]).sum())
                agree["same_type"] += int((~b["formats_disagree_type"]).sum())
    rem = None
    if removed:
        rem = pd.concat(removed).groupby(level=0).sum().astype("int64").sort_values("pairs", ascending=False)
        e = pd.concat(ex).groupby(["removed_reason", "url_clean"])["n"].sum().reset_index()
        e = e.sort_values("n", ascending=False).groupby("removed_reason").head(2)
        rem["most frequent examples"] = e.groupby("removed_reason")["url_clean"].agg(lambda s: " | ".join(x[:55] for x in s))
        rem = rem.reset_index()
    kd = pd.concat(kinds).groupby(level=0).sum().astype("int64").rename_axis("kind").reset_index(name="pairs") if kinds else None
    fd = pd.concat(found).groupby(level=0).sum().astype("int64").rename_axis("found in").reset_index(name="kept pairs") if found else None
    return tot, rem, kd, fd, agree


def run(cfg):
    L = [f"# OADS pipeline report\n\nRun finished {time.strftime('%Y-%m-%d %H:%M')}. "
         f"Merge rule: `{cfg['merge_rule']}`; format priority: {cfg['format_priority']}. "
         "Units: mention = one URL as extracted from one place; pair = one paper and one URL (`url_key`).\n"]
    q1 = _read(cfg, "s1_mentions", "quality.csv")
    if q1 is not None and len(q1):
        t = q1.groupby(["corpus", "format"])[["rows_read", "bad_label", "bad_location", "empty_url", "rows_used"]].sum().reset_index()
        L += ["## S1 ingest (mentions)\n", _md(t), ""]
    s2 = _read(cfg, "s2_urlmap", "summary.csv")
    if s2 is not None:
        L += ["## S2 normalize (distinct raw strings per year file, summed over years)\n", _md(s2), ""]
    q3 = _read(cfg, "s3_doc_urls", "quality.csv")
    corpora = sorted(q3["corpus"].unique()) if q3 is not None and len(q3) else []
    if corpora:
        num = [c for c in q3.columns if c not in ("corpus", "year", "formats")]
        t = q3.groupby("corpus")[num].sum().astype("int64").T.reset_index().rename(columns={"index": "measure"})
        L += ["## S3 merge formats\n",
              "Mentions per format, exclusions, pairs per format, and `pairs_<rule>` = pairs each merge rule "
              "would keep (all pairs, before removal).\n", _md(t), ""]
        rows, rems = [], []
        for c in corpora:
            subs = ["merged"] + sorted(os.listdir(os.path.join(cfg["out_dir"], "s3_doc_urls", c, "by_format")))
            for sub in subs:
                tot, rem, kd, fd, agree = _pair_stats(cfg, c, sub if sub == "merged" else os.path.join("by_format", sub))
                rows.append({"corpus": c, "scope": sub, **tot})
                if sub == "merged":
                    if rem is not None:
                        rems.append((c, rem))
                    if fd is not None:
                        L += [f"### Kept pairs by format that found them ({c})\n", _md(fd), ""]
                    if agree["both"]:
                        L += [f"Kept pairs found in both formats: {agree['both']:,}. Percentage of these with the same "
                              f"class in both: {100 * agree['same_class'] / agree['both']:.2f}%; with the same type: "
                              f"{100 * agree['same_type'] / agree['both']:.2f}%.\n"]
                    if kd is not None:
                        L += [f"### URL kinds, all merged pairs ({c})\n", _md(kd), ""]
        tot = pd.DataFrame(rows)
        tot.to_csv(U.out(cfg, "totals_by_scope.csv"), index=False)
        L += ["### Totals per scope\n",
              "`merged` = formats merged with the merge rule; a format = that format's own pairs. "
              "papers = papers with at least one URL; urls = pairs; oads_urls = pairs whose within-paper class "
              "is not General URL; *_kept = after removing boilerplate and unreachable URLs. Unique URLs are in S4.\n",
              _md(tot), ""]
        for c, rem in rems:
            rem.to_csv(U.out(cfg, f"removed_by_reason_{c}.csv"), index=False)
            L += [f"### Removed pairs ({c}, merged)\n", _md(rem), ""]
    base4 = os.path.join(cfg["out_dir"], "s4_urls")
    sc = sorted([x for x in os.listdir(base4) if os.path.isdir(os.path.join(base4, x)) and x != "compare"],
                key=lambda x: (x != "merged", x)) if os.path.isdir(base4) else []
    tabs = {x: _read(cfg, "s4_urls", x, "summary.csv") for x in sc}
    tabs = {k: v for k, v in tabs.items() if v is not None}
    if tabs:
        t = None
        for k, v in tabs.items():
            v = v.rename(columns={"Unnamed: 0": "measure", "value": k})
            t = v if t is None else t.merge(v, on="measure", how="outer", sort=False)
        L += ["## S4 class resolution across papers (unique URLs, kept only)\n",
              "`merged` = final result (formats merged, each paper once); a format column = the same vote on that "
              "format's own pairs (check). Per scope: `s4_urls/<scope>/urls/` (parquet parts), "
              "`s4_urls/<scope>/urls_flagged.csv`.\n", _md(t.fillna("")), ""]
    rg = _read(cfg, "regression.csv")
    if rg is not None:
        L += ["## Regression check (old rules on the new ingest, XML)\n", _md(rg.fillna("")), ""]
    path = U.out(cfg, "REPORT.md")
    with open(path, "w") as f:
        f.write("\n".join(L))
    U.log(f"  Report: {path}")
