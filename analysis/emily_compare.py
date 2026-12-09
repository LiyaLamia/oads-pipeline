"""Our arXiv results on the same axes as Escamilla et al. (2023), "It's Not Just GitHub" (arXiv:2307.14469).

Emily's setup, reproduced on our data
  corpus    arXiv, April 2007 to December 2021, all preprints (denominator = every arXiv paper, from the snapshot)
  x-axis    publication month (from the arXiv ID)
  URI       each URL counted once per paper (our unit)
  filter    only http/https (schemeless kept); no localhost or private IPs; no arxiv.org, refhub.elsevier.com,
            crossmark.crossref.org; DOI links dropped except Zenodo (10.5281), Dryad (10.5061), figshare (10.6084),
            OSF (10.17605)
  OADS      any of our 5 OADS classes (final class, majority vote across papers); General URL = non-OADS
  GHP       URL on github.com, gitlab.com, sourceforge.net or bitbucket.org (subdomains included), counted as
            OADS whatever the label, as in her paper (GHP 127,529 + non-GHP OADS 258,288 = 385,817 OADS URIs)

Emily's numbers come from the paper text, Table 2, and her published hostname file
(github.com/elescamilla/Extract-URLs, classifier_results/count_oads_non_ghp_hostnames.csv).

Usage:  python emily_compare.py <arxiv.zip> <emily_hosts.csv>
Output: pipeline_out/analysis/emily/ (charts + CSVs)
"""
import glob
import io
import json
import os
import re
import sys
import zipfile

import numpy as np
import pandas as pd
from style import *          # noqa: F401,F403  (OUT, save, colours, SCOPE_NAME)
from paths import OUT as POUT

SNAP, EMILY_HOSTS = sys.argv[1], sys.argv[2]
RECOMPUTE = "--recompute" in sys.argv
D = f"{OUT}/emily"
os.makedirs(D, exist_ok=True)
M0, M1 = pd.Period("2007-04", "M"), pd.Period("2021-12", "M")
SCOPES = {"merged": "merged", "xml": "by_format/xml", "md": "by_format/md"}
GHP = re.compile(r"(^|\.)(github\.com|gitlab\.com|sourceforge\.net|bitbucket\.org)$")
KEEP_DOI = ("10.5281/", "10.5061/", "10.6084/", "10.17605/")
EMILY = dict(oads=385817, ghp=127529, non_ghp_oads=258288, hostnames=50000,
             per_pub={2007: dict(total=0.416, oads=0.111, non_oads=0.306), 2021: dict(total=1.273, oads=0.433, non_oads=0.841)})


def month_of(pid):
    """Publication month from the arXiv ID (new style 0704.0001, old style math/0701001)."""
    m = re.match(r"^(\d{2})(\d{2})\.\d{4,5}", pid) or re.search(r"/(\d{2})(\d{2})\d{3}$", pid)
    if not m:
        return None
    yy, mm = int(m.group(1)), int(m.group(2))
    return f"{1900 + yy if yy >= 91 else 2000 + yy}-{mm:02d}"


def host_of(u):
    h = re.sub(r"^[a-z][a-z0-9+.-]*://", "", u.lower()).split("/")[0].split("?")[0]
    return h.split("@")[-1].split(":")[0]


def emily_keep(u):
    """True if Emily's filter keeps the URL."""
    s = u.lower()
    m = re.match(r"^([a-z][a-z0-9+.-]*)://", s)
    if m and m.group(1) not in ("http", "https"):
        return False
    h = host_of(s)
    if h in ("localhost",) or re.match(r"^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)", h):
        return False
    if h.endswith("arxiv.org") or h in ("refhub.elsevier.com", "crossmark.crossref.org"):
        return False
    if re.sub(r"^www\.", "", h) in ("doi.org", "dx.doi.org"):
        path = s.split(h, 1)[1].lstrip("/")
        return path.startswith(KEEP_DOI)
    return True


# ---- 1. denominators: every arXiv paper per month, from the snapshot ----
den_csv = f"{D}/arxiv_papers_per_month.csv"
if not os.path.exists(den_csv):
    zf = zipfile.ZipFile(SNAP)
    name = [n for n in zf.namelist() if n.endswith(".json")][0]
    cnt = {}
    rx = re.compile(r'"id"\s*:\s*"([^"]+)"')
    with zf.open(name) as fh:
        for line in io.TextIOWrapper(fh, encoding="utf-8"):
            m = rx.search(line)
            if m:
                mo = month_of(m.group(1))
                if mo:
                    cnt[mo] = cnt.get(mo, 0) + 1
    pd.Series(cnt, name="papers").rename_axis("month").sort_index().to_csv(den_csv)
den = pd.read_csv(den_csv, index_col="month")["papers"]
den.index = pd.PeriodIndex(den.index, freq="M")
den = den[(den.index >= M0) & (den.index <= M1)]

# ---- 2. our URLs per month, per format, with Emily's filter ----
rows, hosts = [], {}
CACHED = (not RECOMPUTE) and os.path.exists(f"{D}/monthly_by_format.csv") and all(os.path.exists(f"{D}/our_non_ghp_oads_hosts_{sc}.csv") for sc in SCOPES)
for scope, sub in ({} if CACHED else SCOPES).items():
    fc = pd.concat(pd.read_parquet(f, columns=["url_key", "final_class"])
                   for f in glob.glob(f"{POUT}/s4_urls/{scope}/urls/*.parquet")).drop_duplicates("url_key").set_index("url_key")["final_class"]
    hc = {}
    for f in sorted(glob.glob(f"{POUT}/s3_doc_urls/arxiv/{sub}/*.parquet")):
        yr = int(re.search(r"(\d{4})", os.path.basename(f)).group(1))
        if yr < 2006 or yr > 2022:
            continue
        t = pd.read_parquet(f, columns=["doc_id", "url_key", "url_clean", "kept"])
        t = t[t.kept]
        t["month"] = t.doc_id.map(month_of)
        t = t[t.month.notna()]
        t["month"] = pd.PeriodIndex(t.month, freq="M")
        t = t[(t.month >= M0) & (t.month <= M1)]
        if t.empty:
            continue
        t["emily_keep"] = [emily_keep(u) for u in t.url_clean]
        t["host"] = [host_of(u) for u in t.url_clean]
        t["ghp"] = t.host.map(lambda h: bool(GHP.search(h)))
        t["oads_label"] = t.url_key.map(fc).fillna("General URL").ne("General URL")
        for filt, g in [("emily_filter", t[t.emily_keep]), ("no_extra_filter", t)]:
            a = g.assign(oads=g.oads_label | g.ghp, non_ghp_oads=g.oads_label & ~g.ghp, non_oads=~g.oads_label & ~g.ghp)
            s = a.groupby("month").agg(total=("url_key", "size"), oads=("oads", "sum"), ghp=("ghp", "sum"),
                                       non_ghp_oads=("non_ghp_oads", "sum"), non_oads=("non_oads", "sum")).reset_index()
            rows.append(s.assign(scope=scope, filter=filt))
        ng = t[t.emily_keep & t.oads_label & ~t.ghp].host.value_counts()
        for h, n in ng.items():
            hc[h] = hc.get(h, 0) + int(n)
        print(scope, yr, len(t), flush=True)
    hosts[scope] = pd.Series(hc, name="count").sort_values(ascending=False)
    hosts[scope].rename_axis("host").to_csv(f"{D}/our_non_ghp_oads_hosts_{scope}.csv")
    del fc

if CACHED:
    mon = pd.read_csv(f"{D}/monthly_by_format.csv")[["scope", "filter", "month", "total", "oads", "ghp", "non_ghp_oads", "non_oads"]]
    mon["month"] = pd.PeriodIndex(mon.month, freq="M")
    hosts = {sc: pd.read_csv(f"{D}/our_non_ghp_oads_hosts_{sc}.csv", index_col="host")["count"] for sc in SCOPES}
else:
    mon = pd.concat(rows).groupby(["scope", "filter", "month"]).sum().reset_index()
mon["papers"] = mon.month.map(den)
for c in ["total", "oads", "non_oads"]:
    mon[f"{c}_per_pub"] = mon[c] / mon.papers
for c in ["ghp", "non_ghp_oads", "non_oads"]:
    mon[f"{c}_pct"] = 100 * mon[c] / mon.total
mon.assign(month=mon.month.astype(str)).to_csv(f"{D}/monthly_by_format.csv", index=False)
yr = mon.assign(year=mon.month.dt.year).groupby(["scope", "filter", "year"])[["total", "oads", "non_oads", "ghp", "non_ghp_oads", "papers"]].sum()
yr["total_per_pub"], yr["oads_per_pub"], yr["non_oads_per_pub"] = yr.total / yr.papers, yr.oads / yr.papers, yr.non_oads / yr.papers
yr["ghp_pct"] = 100 * yr.ghp / yr.total
yr.round(4).to_csv(f"{D}/yearly_by_format.csv")

# ---- 3. charts: merged only, in the style of Emily's figures ----
E = mon[(mon["filter"] == "emily_filter") & (mon.scope == "merged")].copy()
E["x"] = E.month.dt.to_timestamp()
EC = {"total": "#e45756", "oads": "#f58518", "non_oads": "#4c78a8", "ghp": "#54a24b", "non_ghp_oads": "#f58518"}
NAME = {"total": "Total URLs", "oads": "OADS URLs", "non_oads": "Non-OADS URLs", "ghp": "GHP URLs", "non_ghp_oads": "Non-GHP OADS URLs"}
XL = "Date of submission by month"


def one(title, ylab):
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.set_title(title, fontsize=14, color="#000000")
    ax.set_xlabel(XL, fontsize=13, color="#000000"); ax.set_ylabel(ylab, fontsize=13, color="#000000")
    ax.tick_params(labelsize=12, colors="#000000")
    return fig, ax


fig, ax = one("Ours (XML + MD merged): average URLs per preprint", "Average URL count per preprint")
for c in ["total", "non_oads", "oads"]:
    ax.plot(E.x, E[f"{c}_per_pub"], color=EC[c], lw=1.8, label=NAME[c])
ax.set_ylim(0, None); ax.legend(fontsize=12, loc="upper left")
save(fig, f"{D}/e_fig2_urls_per_preprint.png")

fig, ax = one("Ours (XML + MD merged): percentage of all URLs", "Percentage of all URLs")
for c in ["non_oads", "non_ghp_oads", "ghp"]:
    ax.plot(E.x, E[f"{c}_pct"], color=EC[c], lw=1.8, label=NAME[c])
ax.set_ylim(0, 100); ax.legend(fontsize=12, loc="center right")
save(fig, f"{D}/e_fig3_pct_of_urls.png")

fig, ax = one("Ours (XML + MD merged): GHP and non-GHP OADS URLs", "Total URL count")
for c in ["non_ghp_oads", "ghp"]:
    ax.plot(E.x, E[c], color=EC[c], lw=1.8, label=NAME[c])
ax.set_ylim(0, None); ax.legend(fontsize=12, loc="upper left")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
save(fig, f"{D}/e_fig4_ghp_vs_non_ghp_counts.png")

# hostnames: Emily's published file without GHP hosts (her file lists github.com among non-GHP hosts)
em = pd.read_csv(EMILY_HOSTS, sep=r"\s+", engine="python", usecols=[0, 1], names=["count", "host"], skiprows=1)
em = em.groupby(em.host.str.lower().str.replace(r"^www\.", "", regex=True))["count"].sum()
em = em[~em.index.map(lambda h: bool(GHP.search(h)))].sort_values(ascending=False)
ours = hosts["merged"].groupby(hosts["merged"].index.str.replace(r"^www\.", "", regex=True)).sum().sort_values(ascending=False)
fig, ax = one("Ours (XML + MD merged): hostnames of non-GHP OADS URLs", "Number of hostnames")
step = 50
edges = np.arange(0, ours.max() + step, step)
ax.hist(ours.values, bins=edges, color="#4c78a8", edgecolor="#ffffff", linewidth=0.3)
ax.set_yscale("log"); ax.set_xlabel("Frequency of URLs with the hostname", fontsize=13, color="#000000")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
save(fig, f"{D}/e_fig5_hostname_frequency.png")
bins = [(1, 1, "1"), (2, 5, "2 to 5"), (6, 50, "6 to 50"), (51, 1000, "51 to 1,000"), (1001, 10**9, "> 1,000")]
pd.DataFrame({"bucket": [b[2] for b in bins],
              "Escamilla et al.": [((em >= lo) & (em <= hi)).sum() for lo, hi, _ in bins],
              "Ours (merged)": [((ours >= lo) & (ours <= hi)).sum() for lo, hi, _ in bins]}).to_csv(f"{D}/hostname_frequency_buckets.csv", index=False)

# Table 2 as printed in the paper (the paper prints www.nature.org; her hostname file has www.nature.com)
T2 = [("cds.cern.ch", 4953), ("sciencedirect.com", 3119), ("archive.ics.uci.edu", 2632), ("adsabs.harvard.edu", 2031),
      ("ncbi.nlm.nih.gov", 1998), ("cosmos.esa.int", 1996), ("physics.nist.gov", 1651), ("fermi.gsfc.nasa.gov", 1627),
      ("heasarc.gsfc.nasa.gov", 1500), ("cran.r-project.org", 1446), ("doi.org", 1337), ("w3.org", 1289),
      ("nature.com", 1275), ("archive.stsci.edu", 1243), ("en.wikipedia.org", 1228)]
top = pd.DataFrame(T2, columns=["host", "emily"]).set_index("host")
top["ours"] = [int(ours.get(h, 0)) for h in top.index]
top.to_csv(f"{D}/table2_top15_emily_vs_ours.csv")
both = pd.concat([em.rename("emily"), ours.rename("ours")], axis=1).fillna(0)
common = both[(both.emily > 0) & (both.ours > 0)]
rho = common.rank().corr(method="pearson").iloc[0, 1]
fig, ax = plt.subplots(figsize=(9, 9))
yy = np.arange(len(top))[::-1] * 1.7
ax.barh(yy + 0.33, top.emily, height=0.6, color="#9aa0a6", label="Escamilla et al. (Table 2)")
ax.barh(yy - 0.33, top.ours, height=0.6, color="#4c78a8", label="Ours (XML + MD merged)")
for y_, a, b in zip(yy, top.emily, top.ours):
    ax.annotate(f"{a:,}", (a, y_ + 0.33), xytext=(3, 0), textcoords="offset points", va="center", fontsize=11, color="#000000")
    ax.annotate(f"{b:,}", (b, y_ - 0.33), xytext=(3, 0), textcoords="offset points", va="center", fontsize=11, color="#000000")
ax.set_yticks(yy, top.index, fontsize=13, color="#000000"); ax.grid(axis="y", visible=False)
ax.tick_params(axis="x", labelsize=12, colors="#000000"); ax.set_xlim(0, max(top.emily.max(), top.ours.max()) * 1.15)
ax.set_xlabel("Non-GHP OADS URLs on the host", fontsize=13, color="#000000")
ax.legend(fontsize=12, loc="lower right")
fig.subplots_adjust(left=0.27)
save(fig, f"{D}/e_table2_top15.png")
fig, ax = plt.subplots(figsize=(7, 6.4))
ax.scatter(common.emily, common.ours, s=9, alpha=0.35, color="#4c78a8", edgecolor="none")
lim = [0.7, max(common.emily.max(), common.ours.max()) * 1.5]
ax.plot(lim, lim, color="#000000", lw=1, ls="--")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
ax.tick_params(labelsize=12, colors="#000000")
ax.set_xlabel("Escamilla et al.: URLs on the host", fontsize=13, color="#000000")
ax.set_ylabel("Ours (merged): URLs on the host", fontsize=13, color="#000000")
ax.set_title(f"{len(common):,} hosts in both; Spearman ρ = {rho:.2f}", fontsize=14, color="#000000")
save(fig, f"{D}/e_hosts_correlation.png")

# ---- 4. headline numbers ----
S = mon[mon["filter"] == "emily_filter"].groupby("scope")[["total", "oads", "ghp", "non_ghp_oads"]].sum()
summ = pd.DataFrame({"Escamilla et al.": [EMILY["oads"], EMILY["ghp"], EMILY["non_ghp_oads"], round(100 * EMILY["ghp"] / EMILY["oads"], 1), EMILY["hostnames"]]},
                    index=["OADS URLs", "GHP URLs", "Non-GHP OADS URLs", "GHP % of OADS URLs", "Hostnames of non-GHP OADS URLs"])
for sc in SCOPES:
    summ[f"Ours ({sc})"] = [int(S.loc[sc, "oads"]), int(S.loc[sc, "ghp"]), int(S.loc[sc, "non_ghp_oads"]),
                            round(100 * S.loc[sc, "ghp"] / S.loc[sc, "oads"], 1), len(hosts[sc])]
summ.to_csv(f"{D}/headline_numbers.csv")
# hostname totals after the same cleaning on both sides (www. joined, GHP hosts removed)
json.dump({"spearman_hosts": round(float(rho), 3), "hosts_in_both": int(len(common)),
           "emily_hostnames_clean": int(len(em)), "our_hostnames_clean": int(len(ours))}, open(f"{D}/correlation.json", "w"))
print(summ.to_string()); print("Spearman rho (hosts in both):", round(rho, 3), len(common))
print(yr.loc[(slice(None), "emily_filter", [2007, 2021]), ["total_per_pub", "oads_per_pub", "non_oads_per_pub", "ghp_pct"]].round(3).to_string())
