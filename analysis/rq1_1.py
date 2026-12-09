"""RQ1.1: percentage of URLs that are OADS-URLs, and class composition of OADS-URLs, by year.
Unit: document-URL pair ("URLs"). Papers = documents with >= 1 kept URL.
Two versions: all URLs, and excluding citation links (links to other scholarly papers; kept and flagged)."""
import os
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/rq1_1"
os.makedirs(D, exist_ok=True)
PARTIAL = LAST_YEAR + 1     # 2024
cells = pd.read_parquet(f"{OUT}/cells.parquet")
docs = pd.read_parquet(f"{OUT}/docs.parquet")
cells = cells[cells.year.between(FIRST_YEAR, PARTIAL)]
docs = docs[docs.year.between(FIRST_YEAR, PARTIAL)].copy()
VERS = {"all": ("All URLs", "n_urls", "n_oads"),
        "nocite": ("Excluding citation links", "n_urls_nc", "n_oads_nc")}
docs["n_urls_nc"] = docs.n_urls - docs.n_cite
docs["n_oads_nc"] = docs.n_oads - docs.n_oads_cite


def yearly(df, by, ncol, ocol):
    rows = []
    df = df[df[ncol] > 0]                       # papers = documents with >= 1 URL in this version
    for key, g in df.groupby(by):
        r, lo, hi = ratio_ci(g[ocol], g[ncol])
        rows.append(dict(zip(by, key), papers=len(g), urls=int(g[ncol].sum()), oads_urls=int(g[ocol].sum()),
                         pct=100 * r, ci_low=100 * lo, ci_high=100 * hi))
    t = pd.DataFrame(rows)
    t["reported"] = (t.papers >= MIN_PAPERS) & (t.urls >= MIN_URLS)
    t["partial_year"] = t.year == PARTIAL
    return t


def line_with_partial(ax, g, s, label=True, lw=None, band=False):
    st = dict(SCOPE_STYLE[s])
    if lw:
        st["lw"] = lw
    full, part = g[~g.partial_year], g[g.partial_year]
    ax.plot(full.year, full.pct, label=SCOPE_NAME[s] if label else None, **st)
    if band:
        ax.fill_between(full.year, full.ci_low, full.ci_high, color=st["color"], alpha=0.15, lw=0)
    if len(part):
        ax.plot(part.year, part.pct, marker="o", ms=5, mfc="#fcfcfb", mec=st["color"], mew=1.4, ls="none")


# ---- table: class distribution, both versions ----
tabs = {}
for v, (vname, _, _) in VERS.items():
    c = cells if v == "all" else cells[~cells.cite]
    dist = c[c.year <= LAST_YEAR].groupby(["scope", "cls"]).pairs.sum().unstack("scope")[["merged", "xml", "md"]]
    dist.loc["All URLs"] = dist.sum()
    tabs[(vname, "URLs")] = dist
    tabs[(vname, "percentage of URLs")] = (dist.div(dist.loc["All URLs"], axis=1) * 100).round(2)
pd.concat(tabs, axis=1).to_csv(f"{D}/table_class_distribution_1992_2023.csv")

# ---- figure 1: percentage of URLs that are OADS-URLs by year; two panels (versions) ----
fig, axes = plt.subplots(1, 2, figsize=(15, 5))
allt = []
for ax, (v, (vname, ncol, ocol)) in zip(axes, VERS.items()):
    t = yearly(docs, ["scope", "year"], ncol, ocol)
    t.insert(0, "version", vname)
    allt.append(t)
    ends = []
    for s in ["merged", "xml", "md"]:
        g = t[(t.scope == s) & t.reported]
        line_with_partial(ax, g, s, band=(s == "merged"))
        last = g[~g.partial_year].iloc[-1]
        ends.append([last.pct, f"{last.pct:.1f}%", SCOPE_STYLE[s]["color"]])
    ends.sort()                                  # spread end labels so they never overlap
    ymax = ax.get_ylim()[1]
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + ymax * 0.045)
    for y, txt, col in ends:
        ax.annotate(txt, (LAST_YEAR, y), xytext=(26, 0), textcoords="offset points", fontsize=8.5, color=INK2,
                    va="center")
    ax.set_title(vname, fontsize=11.5)
    ax.set_xlabel("Year (arXiv first submission)")
    pct_axis(ax); ax.set_ylim(bottom=0); ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 3)
axes[0].set_ylabel("OADS-URL fraction (%)")
axes[0].plot([], [], marker="o", mfc="#fcfcfb", mec=MUTED, ls="none", label="2024 (partial year)")
h_, l_ = axes[0].get_legend_handles_labels()
fig.legend(h_, l_, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.99))
fig.suptitle("OADS-URL fraction = (OADS-URLs / all URLs) × 100, by year (arXiv)", fontweight="bold", color=INK, y=1.06)
note(fig, "Citation links = links to other scholarly papers (arXiv, DOI, ADS, publisher article pages); kept in the data, "
          "left out of the right panel only. Panels have different y-axis scales. Band: 95% interval, sampling error only "
          f"(clustered by paper). Years with < {MIN_PAPERS} papers or < {MIN_URLS} URLs not shown. 2024 has 12,875 papers "
          "(partial year).\n")
fig.subplots_adjust(bottom=0.2)
save(fig, f"{D}/fig1_oads_pct_by_year.png")
pd.concat(allt).round(3).to_csv(f"{D}/oads_pct_by_year.csv", index=False)

# ---- figure 2: class composition of OADS-URLs by year, one panel per format ----
comp = cells[cells.cls.isin(OADS)].groupby(["scope", "year", "cls"]).pairs.sum().unstack("cls")[OADS].fillna(0)
tot = comp.sum(axis=1)
share = comp.div(tot, axis=0) * 100
out = share.round(2).reset_index()
out["oads_urls"] = tot.values
out.to_csv(f"{D}/class_composition_by_year.csv", index=False)
fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
for ax, s in zip(axes, ["merged", "xml", "md"]):
    sh = share.loc[s]
    sh = sh[(tot.loc[s] >= MIN_URLS).values]
    bottom = np.zeros(len(sh))
    for c in OADS:
        ax.bar(sh.index, sh[c], bottom=bottom, color=CLASS_COLOR[c], width=0.86, edgecolor="#fcfcfb",
               linewidth=0.6, label=c, hatch=["//" if y == PARTIAL else "" for y in sh.index])
        bottom += sh[c].values
    ax.set_title(SCOPE_NAME[s], fontsize=11.5); ax.set_xlabel("Year"); ax.set_ylim(0, 100); pct_axis(ax)
    ax.grid(axis="x", visible=False)
axes[0].set_ylabel("Class composition of OADS-URLs (%)")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.02), fontsize=9.5)
fig.suptitle("Class composition of OADS-URLs, by year (arXiv)", y=1.09, fontweight="bold", color=INK)
note(fig, f"Unit: OADS-URL document–URL pairs (citation links included; they are under 1% of OADS-URLs). "
          f"Years with < {MIN_URLS} OADS-URLs not shown. Hatched bar = 2024, partial year.\n")
fig.subplots_adjust(bottom=0.17)
save(fig, f"{D}/fig2_class_composition_by_year.png")

# ---- figure 3: percentage of URLs that are OADS-URLs per arXiv group (one figure per version) ----
gt = []
for v, (vname, ncol, ocol) in VERS.items():
    tg = yearly(docs[docs.group.isin(GROUPS)], ["scope", "group", "year"], ncol, ocol)
    tg.insert(0, "version", vname)
    gt.append(tg)
    fig, axes = plt.subplots(2, 4, figsize=(16, 7.4), sharex=True, sharey=True)
    for ax, gname in zip(axes.flat, GROUPS):
        for s in ["merged", "xml", "md"]:
            g = tg[(tg.scope == s) & (tg.group == gname) & tg.reported]
            line_with_partial(ax, g, s, lw=None if s == "merged" else 1.1)
        ax.set_title(SHORT.get(gname, gname), fontsize=10.5)
        pct_axis(ax)
    top = tg[tg.reported & tg.group.isin(GROUPS)].pct.max()
    axes[0, 0].set_ylim(0, top * 1.05)
    axes[0, 0].plot([], [], marker="o", mfc="#fcfcfb", mec=MUTED, ls="none", label="2024 (partial year)")
    axes[0, 0].legend(loc="upper left", fontsize=8)
    for ax in axes[:, 0]:
        ax.set_ylabel("OADS-URL fraction (%)")
    fig.suptitle(f"OADS-URL fraction, by arXiv group and year — {vname}",
                 fontweight="bold", color=INK)
    note(fig, f"All panels share one y-axis scale. Years with < {MIN_PAPERS} papers or < {MIN_URLS} URLs not shown "
              "for a group.\n")
    fig.subplots_adjust(bottom=0.11)
    save(fig, f"{D}/fig3_oads_pct_by_group_{v}.png")
gt = pd.concat(gt)
gt.round(3).to_csv(f"{D}/oads_pct_by_group_year.csv", index=False)

# ---- table: level and change per group (merged), instead of a logistic adoption curve ----
rows = []
for (v, gname), g in gt[(gt.scope == "merged") & gt.reported & ~gt.partial_year].groupby(["version", "group"]):
    g = g.set_index("year")
    r = dict(version=v, group=gname, first_reported_year=int(g.index.min()))
    for y in (2000, 2010, 2015, 2020, 2023):
        r[f"pct_{y}"] = round(g.pct.get(y, np.nan), 2)
    peak = g.pct.idxmax()
    r.update(peak_year=int(peak), peak_pct=round(g.pct.max(), 2))
    rec = g.loc[2010:2023]
    rows.append(r)
pd.DataFrame(rows).to_csv(f"{D}/table_level_and_change_by_group.csv", index=False)

print(pd.concat(tabs, axis=1).to_string())
t = pd.concat(allt)
print(t[t.year.isin([2000, 2005, 2010, 2015, 2020, 2023, 2024])].pivot(index="year", columns=["version", "scope"], values="pct").round(2).to_string())
print(share.loc["merged"].loc[[2000, 2010, 2015, 2020, 2023]].round(1).to_string())
print(pd.DataFrame(rows).to_string())
