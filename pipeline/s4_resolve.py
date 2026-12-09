"""S4 class resolution across papers (step 4c): document-URL pairs -> one row per unique URL.

Runs once per scope, each into its own folder, so the results stay apart:
  out/s4_urls/merged/   final result: all formats merged (S3 merge rule), each paper counted once
  out/s4_urls/<format>/ check only: the same vote on one format's own pairs (xml, md, ...)
  out/s4_urls/compare/  majority type per URL in each scope, side by side (2+ scopes)
Each scope folder: urls/part-*.parquet (read the folder with pd.read_parquet), urls_flagged.csv,
summary.csv. Parts split the URLs by a hash of url_key, so large corpora fit in memory.

A URL found in n papers has n class predictions (one per paper). Only kept pairs are used (removed
URLs are left out). The vote is on type (dataset / software / project / general); the provider
(author-provided / third-party) stays per paper. Both rules are computed, so either can be used:

  Rule A (all four types)          majority_type_A, k_A, agreement_A, p_A, q_A, oads_A
  Rule B (OADS predictions only)   n_oads = papers that predicted dataset, software or project
                                   majority_type_B = most frequent of those ('general' if n_oads = 0)
                                   k_B, agreement_B = k_B / n_oads, p_B, q_B
                                   pct_papers_oads = percentage of the URL's papers that predicted OADS
                                   oads_B_<t> = pct_papers_oads >= t, for each t in type_vote.oads_thresholds
  p = P(X <= k), X ~ Binomial(n, a), a = EnSU's measured type accuracy; q = Benjamini-Hochberg over
  all URLs of the scope with n >= 2.
  flag (rule B): low agreement (q_B < alpha), tie between OADS types with n_oads >= tie_min_papers,
                 author-provided in many papers.
url_clean = the most frequent written form, picked per year and then across years.
Same-author papers should count once; that needs author metadata (stage S5) and is not applied yet.
"""
import glob
import os
import shutil
import zlib

import numpy as np
import pandas as pd
from scipy.stats import binom

from . import util as U
from .s3_merge import scopes as list_scopes

TYPES = ["dataset", "software", "project", "general"]
OADS_TYPES = ["dataset", "software", "project"]
N_PARTS = 16
PROV_COLS = ["n_dataset_author", "n_dataset_third_party", "n_software_author", "n_software_third_party"]
COUNT_COLS = [f"n_{t}" for t in TYPES] + ["n_author", "n_third_party"] + PROV_COLS
CLASS_OF = {("dataset", "author"): "Author-provided dataset", ("dataset", "third-party"): "Third-party dataset",
            ("software", "author"): "Author-provided software", ("software", "third-party"): "Third-party software",
            ("project", None): "Project", ("general", None): "General URL"}


def bh(p):
    """Benjamini-Hochberg adjusted p-values (q-values)."""
    p = np.asarray(p, float)
    n = len(p)
    if n == 0:
        return p
    o = np.argsort(p)
    q = p[o] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[o] = np.minimum(q, 1)
    return out


def _part_of(keys):
    return np.fromiter((zlib.crc32(k.encode()) % N_PARTS for k in keys), np.int16, len(keys))


def _scope_files(cfg, scope):
    sub = "merged" if scope == "merged" else os.path.join("by_format", scope)
    return sorted(glob.glob(os.path.join(cfg["out_dir"], "s3_doc_urls", "*", sub, "*.parquet")))


def _year_agg(path):
    """One S3 pair file -> counts per url_key (kept pairs only)."""
    p = pd.read_parquet(path, columns=["corpus", "year", "url_key", "url_clean", "type", "provider", "kind", "kept"])
    p = p[p["kept"]]
    if p.empty:
        return None
    g = p.groupby("url_key", sort=False)
    a = pd.crosstab(p["url_key"], p["type"]).reindex(columns=TYPES, fill_value=0).add_prefix("n_")
    a["n_author"] = (p["provider"] == "author").groupby(p["url_key"]).sum()
    a["n_third_party"] = (p["provider"] == "third-party").groupby(p["url_key"]).sum()
    for t in ("dataset", "software"):
        for pv, name in (("author", "author"), ("third-party", "third_party")):
            a[f"n_{t}_{name}"] = ((p["type"] == t) & (p["provider"] == pv)).groupby(p["url_key"]).sum()
    a = a.reindex(columns=COUNT_COLS, fill_value=0).astype("int32")
    a["first_year"] = a["last_year"] = np.int16(p["year"].iloc[0])
    a["kind"] = g["kind"].first()
    a["corpora"] = p["corpus"].iloc[0]
    c = p.groupby(["url_key", "url_clean"], sort=False).size().reset_index(name="url_clean_n")
    c = c.sort_values(["url_key", "url_clean_n"], ascending=[True, False]).drop_duplicates("url_key")
    a = a.join(c.set_index("url_key"))
    return a.reset_index()


def _vote(counts, types, a):
    arr = counts[types].to_numpy()
    n = arr.sum(axis=1)
    srt = np.sort(arr, axis=1)
    k = srt[:, -1]
    maj = np.array(types)[arr.argmax(axis=1)]
    agree = np.where(n > 0, k / np.maximum(n, 1), np.nan).round(4)
    p = np.where(n > 0, binom.cdf(k, n, a), 1.0)
    second = srt[:, -2]
    return maj, k, agree, p, n, (k == second) & (n >= 2)


def _resolve_part(df, tv):
    """Combined counts of one part -> URL rows without q-values and flags."""
    u = df.groupby("url_key", sort=False)[COUNT_COLS].sum()
    g = df.groupby("url_key", sort=False)
    u["first_year"] = g["first_year"].min()
    u["last_year"] = g["last_year"].max()
    u["kind"] = g["kind"].first()
    u["corpora"] = g["corpora"].agg(lambda s: ";".join(sorted(set(";".join(s).split(";")))))
    top = df.sort_values("url_clean_n", ascending=False).drop_duplicates("url_key").set_index("url_key")
    u["url_clean"] = top["url_clean"]
    counts = u.rename(columns={f"n_{t}": t for t in TYPES})
    u["n_papers"] = counts[TYPES].sum(axis=1)
    maj, k, agree, p, _, tie_a = _vote(counts, TYPES, tv["accuracy"])
    u["majority_type_A"], u["k_A"], u["agreement_A"], u["p_A"] = maj, k, agree, p
    u["oads_A"] = (maj != "general") & ~(tie_a & (counts["general"].to_numpy() == k))
    maj, k, agree, p, n_oads, tie_b = _vote(counts, OADS_TYPES, tv["accuracy"])
    u["n_oads"] = n_oads
    u["majority_type_B"] = np.where(n_oads > 0, maj, "general")
    u["k_B"], u["agreement_B"], u["p_B"] = k, agree, p
    u["pct_papers_oads"] = (100 * n_oads / u["n_papers"]).round(2)
    for t in tv.get("oads_thresholds", [10]):
        u[f"oads_B_{t}"] = u["pct_papers_oads"] >= (t if t > 0 else 1e-9)
    u["_tie_b"] = tie_b & (n_oads >= tv.get("tie_min_papers", 3))
    return u.reset_index()


def _final_class(u, tv):
    """Final URL-level class by majority vote, and needs_check for hand labeling.
    final_type      the type predicted in the most papers (rule A); ties keep rule A's choice and are flagged
    final_provider  for dataset / software: author-provided or third-party, whichever more of the papers
                    that predicted final_type said (tie -> third-party, flagged)
    final_class     type + provider ('Third-party software', 'Project', 'General URL')
    needs_check     tie between the top two types; low agreement (q_A < alpha); final type General URL but
                    at least oads_check_pct % of papers (and 2+) predicted OADS; author-provided in many
                    papers; tie between author-provided and third-party. URLs in one paper are not flagged."""
    ft = u["majority_type_A"].to_numpy()
    na = np.where(ft == "dataset", u["n_dataset_author"], np.where(ft == "software", u["n_software_author"], 0))
    nt = np.where(ft == "dataset", u["n_dataset_third_party"], np.where(ft == "software", u["n_software_third_party"], 0))
    has_prov = np.isin(ft, ["dataset", "software"])
    prov = np.where(~has_prov, None, np.where(na > nt, "author", "third-party"))
    u["final_type"] = ft
    u["final_provider"] = prov
    u["final_class"] = [CLASS_OF[(t, p if t in ("dataset", "software") else None)] for t, p in zip(ft, prov)]
    counts = u[[f"n_{t}" for t in TYPES]].to_numpy()
    srt = np.sort(counts, axis=1)
    multi = (u["n_papers"] >= 2).to_numpy()
    reasons = {
        "tie between types": multi & (srt[:, -1] == srt[:, -2]),
        "low agreement": (u["q_A"] < tv["alpha"]).to_numpy(),
        "General by majority but many papers predict OADS": (ft == "general") & (u["n_oads"] >= 2).to_numpy()
        & (u["pct_papers_oads"] >= tv.get("oads_check_pct", 10)).to_numpy(),
        "author-provided in many papers": (u["n_author"] >= tv["author_provided_many"]).to_numpy(),
        "tie between author-provided and third-party": has_prov & (na == nt) & (na > 0),
    }
    u["needs_check"] = np.logical_or.reduce(list(reasons.values()))
    u["check_reason"] = [";".join(k for k, v in reasons.items() if v[i]) for i in range(len(u))]


def _summarize(parts, tv):
    s = {}
    acc = None
    for f in parts:
        u = pd.read_parquet(f)
        mo = u["n_oads"] >= 2
        multi = u["n_papers"] >= 2
        row = {
            "unique URLs (kept)": len(u),
            "unique URLs in 2+ papers": int(multi.sum()),
            "URLs in 2+ papers with 2+ predicted types": int((multi & ((u[[f"n_{t}" for t in TYPES]] > 0).sum(axis=1) >= 2)).sum()),
            "rule A: OADS-URLs (majority type not general)": int(u["oads_A"].sum()),
        }
        for t in tv.get("oads_thresholds", [10]):
            row[f"rule B: OADS-URLs, at least {t}% of papers predict OADS" if t > 0 else
                "rule B: OADS-URLs, at least one paper predicts OADS"] = int(u[f"oads_B_{t}"].sum())
        row.update({
            "rule B: URLs with 2+ OADS predictions": int(mo.sum()),
            "rule B: of those, all OADS predictions agree on type": int((mo & (u["k_B"] == u["n_oads"])).sum()),
            "flag: low agreement": int(u["flag_reason"].str.contains("low").sum()),
            "flag: tie": int(u["flag_reason"].str.contains("tie").sum()),
            "flag: author-provided in many papers": int(u["flag_reason"].str.contains("author").sum()),
            "final class: General URL": int((u["final_class"] == "General URL").sum()),
            "final class: Third-party dataset": int((u["final_class"] == "Third-party dataset").sum()),
            "final class: Author-provided dataset": int((u["final_class"] == "Author-provided dataset").sum()),
            "final class: Third-party software": int((u["final_class"] == "Third-party software").sum()),
            "final class: Author-provided software": int((u["final_class"] == "Author-provided software").sum()),
            "final class: Project": int((u["final_class"] == "Project").sum()),
            "needs_check: any reason": int(u["needs_check"].sum()),
            "needs_check: tie between types": int(u["check_reason"].str.contains("tie between types").sum()),
            "needs_check: low agreement": int(u["check_reason"].str.contains("low agreement").sum()),
            "needs_check: General by majority but many papers predict OADS": int(u["check_reason"].str.contains("General by majority").sum()),
            "needs_check: author-provided in many papers": int(u["check_reason"].str.contains("author-provided in many").sum()),
            "needs_check: tie between author-provided and third-party": int(u["check_reason"].str.contains("tie between author").sum()),
        })
        acc = row if acc is None else {k: acc[k] + v for k, v in row.items()}
    return acc or s


def run(cfg, force=False):
    tv = cfg["type_vote"]
    base = os.path.join(cfg["out_dir"], "s4_urls")
    done_scopes = []
    for scope in list_scopes(cfg):
        files = _scope_files(cfg, scope)
        if not files:
            continue
        sdir = os.path.join(base, scope)
        udir = os.path.join(sdir, "urls")
        man = U.out(cfg, "_manifests", "s4", f"{scope}.json")
        fp = U.fingerprint(files, U.code("pipeline/s4_resolve.py"), tv)
        if not force and U.is_done(man, fp, [udir]):
            U.log(f"  S4 {scope}: unchanged")
            done_scopes.append(scope)
            continue
        tmp = os.path.join(sdir, "_tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(udir, ignore_errors=True)
        os.makedirs(tmp)
        os.makedirs(udir)
        # 1. per year file: counts per URL, split into parts by hash of url_key
        for i, f in enumerate(files):
            a = _year_agg(f)
            if a is None:
                continue
            part = _part_of(a["url_key"].tolist())
            for b in np.unique(part):
                a[part == b].to_parquet(os.path.join(tmp, f"p{b:02d}_{i:04d}.parquet"), index=False)
        # 2. per part: combine years, vote
        for b in range(N_PARTS):
            fs = sorted(glob.glob(os.path.join(tmp, f"p{b:02d}_*.parquet")))
            if fs:
                _resolve_part(pd.concat([pd.read_parquet(x) for x in fs], ignore_index=True), tv).to_parquet(
                    os.path.join(udir, f"part-{b:02d}.parquet"), index=False)
        shutil.rmtree(tmp)
        # 3. Benjamini-Hochberg over all URLs of the scope, then flags
        parts = sorted(glob.glob(os.path.join(udir, "part-*.parquet")))
        cols = [pd.read_parquet(x, columns=["n_papers", "n_oads", "p_A", "p_B"]) for x in parts]
        allp = pd.concat(cols, ignore_index=True)
        qa, qb = np.ones(len(allp)), np.ones(len(allp))
        ma, mb = (allp["n_papers"] >= 2).to_numpy(), (allp["n_oads"] >= 2).to_numpy()
        qa[ma], qb[mb] = bh(allp["p_A"].to_numpy()[ma]), bh(allp["p_B"].to_numpy()[mb])
        flagged = []
        start = 0
        for x, c in zip(parts, cols):
            u = pd.read_parquet(x)
            n = len(u)
            u["q_A"], u["q_B"] = qa[start:start + n], qb[start:start + n]
            start += n
            low = (u["q_B"] < tv["alpha"]).to_numpy()
            tie = u.pop("_tie_b").to_numpy()
            many = (u["n_author"] >= tv["author_provided_many"]).to_numpy()
            u["flag"] = low | tie | many
            u["flag_reason"] = [";".join(r for r, v in (("low agreement", l), ("tie", t), ("author-provided in many papers", m)) if v)
                                for l, t, m in zip(low, tie, many)]
            _final_class(u, tv)
            u.to_parquet(x, index=False)
            flagged.append(u[u["flag"]])
        fl = pd.concat(flagged, ignore_index=True).sort_values("n_papers", ascending=False)
        fl.to_csv(os.path.join(sdir, "urls_flagged.csv"), index=False)
        nc = pd.concat([pd.read_parquet(x, columns=["url_key", "url_clean", "n_papers"] + [f"n_{t}" for t in TYPES]
                                        + ["final_class", "pct_papers_oads", "check_reason", "needs_check"]) for x in parts])
        nc[nc["needs_check"]].drop(columns="needs_check").sort_values("n_papers", ascending=False).to_csv(
            os.path.join(sdir, "urls_needs_check.csv"), index=False)
        s = _summarize(parts, tv)
        pd.Series(s).to_csv(os.path.join(sdir, "summary.csv"), header=["value"])
        U.log(f"  S4 {scope}: {len(allp):,} unique URLs")
        for k_, v in s.items():
            U.log(f"    {k_}: {v:,}")
        U.mark_done(man, fp)
        done_scopes.append(scope)
    # side by side per part (parts use the same hash in every scope)
    if len(done_scopes) >= 2:
        cdir = os.path.join(base, "compare")
        shutil.rmtree(cdir, ignore_errors=True)
        os.makedirs(cdir)
        cols = ["url_key", "n_papers", "majority_type_A", "majority_type_B", "pct_papers_oads"]
        for b in range(N_PARTS):
            comp = None
            for scope in done_scopes:
                x = os.path.join(base, scope, "urls", f"part-{b:02d}.parquet")
                if os.path.exists(x):
                    t = pd.read_parquet(x, columns=cols).set_index("url_key").add_suffix(f"_{scope}")
                    comp = t if comp is None else comp.join(t, how="outer")
            if comp is not None:
                comp.reset_index().to_parquet(os.path.join(cdir, f"part-{b:02d}.parquet"), index=False)
    return {s: os.path.join(base, s, "urls") for s in done_scopes}


def load(cfg, scope="merged", columns=None):
    return pd.read_parquet(os.path.join(cfg["out_dir"], "s4_urls", scope, "urls"), columns=columns)
