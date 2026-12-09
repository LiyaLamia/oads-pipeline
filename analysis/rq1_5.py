"""RQ1.5 (URL level only; no resource matching yet): frequency, concentration and most-cited OADS-URLs.
Unique OADS-URL = one url_key whose final_class is an OADS class. n_papers = papers citing it.
Two URLs for the same resource (e.g. a GitHub repo root and a file inside it) count as two unique URLs here."""
import os
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/rq1_5"
os.makedirs(D, exist_ok=True)
o = pd.read_parquet(f"{OUT}/oads.parquet", columns=["scope", "doc_id", "year", "group", "url_key", "url_clean", "cls"])
o = o[o.year.between(FIRST_YEAR, LAST_YEAR)]
u = o.groupby(["scope", "url_key"]).agg(cls=("cls", "first"), n_papers=("doc_id", "nunique"), first_year=("year", "min"),
                                         last_year=("year", "max"), url=("url_clean", lambda s: s.value_counts().index[0]),
                                         n_groups=("group", "nunique")).reset_index()
u.to_parquet(f"{D}/unique_oads_urls.parquet", index=False)

# ---- frequency ----
fr = u.groupby(["scope", "cls", "n_papers"]).size().rename("unique_urls").reset_index()
fr.to_csv(f"{D}/frequency_unique_urls_by_n_papers.csv", index=False)
one = u.groupby(["scope", "cls"]).agg(unique_urls=("url_key", "size"), pct_cited_by_one_paper=("n_papers", lambda s: 100 * (s == 1).mean()),
                                      pct_cited_by_10_plus=("n_papers", lambda s: 100 * (s >= 10).mean()),
                                      max_papers=("n_papers", "max")).reset_index()
one.round(2).to_csv(f"{D}/table_cited_by_one_paper.csv", index=False)
fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), sharey=True)
for ax, s in zip(axes, ["merged", "xml", "md"]):
    for c in OADS:
        g = fr[(fr.scope == s) & (fr.cls == c)]
        ax.plot(g.n_papers, g.unique_urls, marker="o", ms=3, lw=0, color=CLASS_COLOR[c], label=c, alpha=0.8)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_title(SCOPE_NAME[s], fontsize=11.5); ax.set_xlabel("Papers citing the URL (log scale)")
axes[0].set_ylabel("Number of unique OADS-URLs (log scale)")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.03), fontsize=9.5)
fig.suptitle("Number of unique OADS-URLs cited by 1, 2, 3, … papers (arXiv, 1992–2023)", y=1.1, fontweight="bold", color=INK)
note(fig, "URL level: a resource cited through two different URLs counts twice (resource matching not done yet).\n")
fig.subplots_adjust(bottom=0.17)
save(fig, f"{D}/fig15_frequency.png")

# ---- concentration: percentage of third-party OADS-URL links going to the top 1% of third-party OADS-URLs, by year ----
tp = o[o.cls.str.startswith("Third-party")]
rows = []
for (s, y), g in tp.groupby(["scope", "year"]):
    cnt = g.groupby("url_key").size().sort_values(ascending=False)
    k = max(1, int(np.ceil(len(cnt) * 0.01)))
    rows.append(dict(scope=s, year=y, links=len(g), unique_urls=len(cnt), top1pct_urls=k,
                     pct_links_to_top1pct=100 * cnt.iloc[:k].sum() / len(g)))
cc = pd.DataFrame(rows)
cc.round(3).to_csv(f"{D}/concentration_by_year.csv", index=False)
fig, ax = plt.subplots(figsize=(10, 4.8))
ends = []
for s in ["merged", "xml", "md"]:
    g = cc[(cc.scope == s) & (cc.unique_urls >= 100)]
    ax.plot(g.year, g.pct_links_to_top1pct, label=SCOPE_NAME[s], **SCOPE_STYLE[s])
    ends.append((float(g.pct_links_to_top1pct.iloc[-1]), s))
pct_axis(ax); ax.set_ylim(bottom=0); ax.set_xlim(right=LAST_YEAR + 3); ax.legend()
end_labels(ax, ends, LAST_YEAR, lambda v: f"{v:.1f}%")
ax.set_xlabel("Year (arXiv first submission)"); ax.set_ylabel("Percentage of third-party\nOADS-URL links")
ax.set_title("Percentage of third-party OADS-URL links that go to the top 1% of third-party OADS-URLs, by year")
note(fig, "Link = document–URL pair. Top 1% = the most-cited 1% of that year's unique third-party OADS-URLs. Years with < 100 "
          "unique third-party OADS-URLs not shown. URL level (no resource matching).\n")
fig.subplots_adjust(bottom=0.2)
save(fig, f"{D}/fig16_concentration.png")

# ---- most-cited OADS-URLs (merged): overall top 20 third-party; per arXiv group and period top 10 ----
# top 20 counts papers through 2024 (a total over all years; the partial year only adds its papers)
oa = pd.read_parquet(f"{OUT}/oads.parquet", columns=["scope", "doc_id", "year", "group", "url_key", "url_clean", "cls"])
oa = oa[(oa.scope == "merged") & oa.year.between(FIRST_YEAR, LAST_YEAR + 1) & oa.cls.str.startswith("Third-party")]
m = oa.groupby("url_key").agg(cls=("cls", "first"), n_papers=("doc_id", "nunique"), first_year=("year", "min"),
                              last_year=("year", "max"), url=("url_clean", lambda s: s.value_counts().index[0]),
                              n_groups=("group", "nunique")).reset_index()
top = m.nlargest(20, "n_papers")
top.to_csv(f"{D}/top20_third_party_merged.csv", index=False)
fig, ax = plt.subplots(figsize=(9, 7.2))
yy = np.arange(len(top))[::-1]
ax.barh(yy, top.n_papers, color=[CLASS_COLOR[c] for c in top.cls], height=0.7)
for y_, n in zip(yy, top.n_papers):
    ax.annotate(f"{n:,}", (n, y_), xytext=(5, 0), textcoords="offset points", va="center", fontsize=12, color="#000000")
lab = [(x if len(x) < 60 else x[:57] + "…") + ("  (truncated URL)" if "." not in x.split("//")[-1] else "") for x in top.url]
ax.set_yticks(yy, lab, fontsize=13, color="#000000"); ax.grid(axis="y", visible=False)
ax.tick_params(axis="x", labelsize=12, colors="#000000")
ax.set_xlim(0, top.n_papers.max() * 1.12)
ax.set_xlabel("Papers containing the URL (1992 to 2024)", fontsize=13, color="#000000")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=CLASS_COLOR[c], label=c) for c in ["Third-party dataset", "Third-party software"]], loc="lower right", fontsize=13)
ax.set_title("20 most-cited third-party OADS-URLs (merged)", fontsize=14, color="#000000")
fig.subplots_adjust(bottom=0.1)
save(fig, f"{D}/fig17_top20_third_party.png")

o2 = o[o.scope == "merged"].copy()
o2["period"] = pd.cut(o2.year, [0, 2009, 2017, 2100], labels=["before 2010", "2010–2017", "after 2017"])
tg = o2[o2.cls.str.startswith("Third-party")].groupby(["group", "period", "url_key", "cls"], observed=True).doc_id.nunique().rename("n_papers").reset_index()
tg = tg.sort_values("n_papers", ascending=False).groupby(["group", "period"], observed=True).head(10)
tg = tg.merge(m[["url_key", "url"]], on="url_key", how="left")
tg.sort_values(["group", "period", "n_papers"], ascending=[True, True, False]).to_csv(f"{D}/top10_third_party_by_group_period.csv", index=False)

pd.set_option("display.width", 220)
print(one.round(1).to_string())
print(cc[cc.year.isin([2005, 2010, 2015, 2020, 2023])].pivot(index="year", columns="scope", values="pct_links_to_top1pct").round(1))
print(top[["url", "cls", "n_papers", "first_year", "n_groups"]].to_string())
