"""RQ1.3: percentage of papers with author-provided vs third-party OADS-URLs, by year, arXiv group and format.
Paper = document with >= 1 URL in that version. A paper "has author-provided OADS-URLs" when >= 1 of its
document-URL pairs has final_class Author-provided dataset or Author-provided software (third-party likewise).
Two versions of the denominator: papers with >= 1 URL; papers with >= 1 URL that is not a citation link.
Project is neither author-provided nor third-party and is not used here."""
import itertools, os
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/rq1_3"
os.makedirs(D, exist_ok=True)
PARTIAL = LAST_YEAR + 1
AP_C, TP_C = "#e34948", "#6250d6"          # provider colors (validated pair)
docs = pd.read_parquet(f"{OUT}/docs.parquet")
docs = docs[docs.year.between(FIRST_YEAR, PARTIAL)].copy()
docs["ap"] = docs.has_author_provided_dataset | docs.has_author_provided_software
docs["tp"] = docs.has_third_party_dataset | docs.has_third_party_software
VERS = {"all": "All URLs", "nocite": "Excluding citation links"}
IND = {"ap": "author-provided OADS-URL", "tp": "third-party OADS-URL",
       "has_author_provided_dataset": "Author-provided dataset", "has_author_provided_software": "Author-provided software",
       "has_third_party_dataset": "Third-party dataset", "has_third_party_software": "Third-party software"}


def base(v):
    return docs if v == "all" else docs[docs.n_urls - docs.n_cite > 0]


def wilson(k, n):
    p = k / n
    z = 1.96
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


rows = []
for v in VERS:
    b = base(v)
    for by in (["scope", "year"], ["scope", "group", "year"]):
        g = b.groupby(by)
        agg = g[list(IND)].sum()
        agg["papers"] = g.size()
        for ind in IND:
            t = agg[["papers"]].copy()
            t["papers_with"] = agg[ind]
            t["pct"] = 100 * t.papers_with / t.papers
            lo, hi = wilson(t.papers_with, t.papers)
            t["ci_low"], t["ci_high"] = 100 * lo, 100 * hi
            t = t.reset_index()
            if "group" not in t:
                t["group"] = "All groups"
            t["indicator"], t["version"] = IND[ind], VERS[v]
            rows.append(t)
tab = pd.concat(rows)
tab["reported"] = tab.papers >= MIN_PAPERS
tab = tab[["version", "scope", "group", "year", "indicator", "papers", "papers_with", "pct", "ci_low", "ci_high", "reported"]]
tab.round(3).to_csv(f"{D}/pct_papers_by_year.csv", index=False)


def crossing(t_ap, t_tp):
    """first full year from which author-provided stays above third-party through LAST_YEAR"""
    a = t_ap.set_index("year").pct
    c = t_tp.set_index("year").pct
    yrs = [y for y in a.index if y <= LAST_YEAR and y in c.index]
    above = [a[y] > c[y] for y in yrs]
    for i, y in enumerate(yrs):
        if all(above[i:]):
            return y if i > 0 else None
    return None


cross = []
for (ver, scope, group), g in tab[tab.reported].groupby(["version", "scope", "group"]):
    ap, tp = g[g.indicator == IND["ap"]], g[g.indicator == IND["tp"]]
    y = crossing(ap, tp)
    l23 = lambda t: float(t[t.year == LAST_YEAR].pct.iloc[0]) if (t.year == LAST_YEAR).any() else np.nan
    cross.append(dict(version=ver, scope=scope, group=group, crossing_year=y,
                      pct_author_provided_2023=l23(ap), pct_third_party_2023=l23(tp)))
cross = pd.DataFrame(cross)
cross.round(2).to_csv(f"{D}/table_crossing_year.csv", index=False)


def lines(ax, t, specs, label=True):
    ends = []
    for ind, col, ls in specs:
        g = t[(t.indicator == ind) & t.reported]
        full, part = g[g.year <= LAST_YEAR], g[g.year > LAST_YEAR]
        ax.plot(full.year, full.pct, color=col, lw=2, ls=ls, label=ind if label else None)
        ax.fill_between(full.year, full.ci_low, full.ci_high, color=col, alpha=0.12, lw=0)
        ax.plot(part.year, part.pct, marker="o", ms=5, mfc="#fcfcfb", mec=col, mew=1.4, ls="none")
        if len(full):
            ends.append((float(full.pct.iloc[-1]), col))
    return ends


# ---- figure 6: author-provided vs third-party, rows = version, columns = format ----
fig, axes = plt.subplots(2, 3, figsize=(16, 8.6), sharex=True)
for i, ver in enumerate(VERS.values()):
    for j, scope in enumerate(["merged", "xml", "md"]):
        ax = axes[i, j]
        t = tab[(tab.version == ver) & (tab.scope == scope) & (tab.group == "All groups")]
        ends = lines(ax, t, [(IND["ap"], AP_C, "-"), (IND["tp"], TP_C, "--")], label=(i == 0 and j == 0))
        ax.set_ylim(0, tab[(tab.group == "All groups") & tab.indicator.isin([IND["ap"], IND["tp"]])].pct.max() * 1.08)
        pct_axis(ax); ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 3)
        end_labels(ax, ends, LAST_YEAR, lambda v: f"{v:.1f}%")
        cy = cross[(cross.version == ver) & (cross.scope == scope) & (cross.group == "All groups")].crossing_year.iloc[0]
        if pd.notna(cy):
            ax.axvline(cy, color=MUTED, lw=0.8, ls=":")
            ax.annotate(f"author-provided passes\nthird-party: {int(cy)}", (cy, ax.get_ylim()[1] * 0.97), xytext=(-6, 0),
                        textcoords="offset points", ha="right", va="top", fontsize=8, color=INK2)
        if i == 0:
            ax.set_title(SCOPE_NAME[scope], fontsize=11.5)
        if j == 0:
            ax.set_ylabel(f"Percentage of papers\n({ver.lower().replace('urls', 'URLs')} denominator)")
        if i == 1:
            ax.set_xlabel("Year (arXiv first submission)")
h, l = axes[0, 0].get_legend_handles_labels()
h.append(plt.Line2D([], [], marker="o", mfc="#fcfcfb", mec=MUTED, ls="none")); l.append("2024 (partial year)")
fig.legend(h, ["Papers with ≥ 1 author-provided OADS-URL", "Papers with ≥ 1 third-party OADS-URL", l[2]],
           loc="upper center", ncol=3, bbox_to_anchor=(0.5, 0.965))
fig.suptitle("Percentage of papers with author-provided vs third-party OADS-URLs, by year (arXiv)",
             fontweight="bold", color=INK, y=1.0)
note(fig, "Top row: papers = documents with ≥ 1 URL. Bottom row: papers = documents with ≥ 1 URL that is not a citation "
          "link. Bands: 95% Wilson intervals, sampling error only.\n")
fig.subplots_adjust(top=0.86, bottom=0.1)
save(fig, f"{D}/fig6_author_provided_vs_third_party.png")

# ---- figure 7: dataset vs software, four classes, by format (citation-link-free denominator) ----
for v7 in ["all", "nocite"]:
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.9), sharey=True)
    specs = [(IND[k], CLASS_COLOR[IND[k]], ls) for k, ls in
             [("has_author_provided_dataset", "-"), ("has_author_provided_software", "-"),
              ("has_third_party_dataset", "--"), ("has_third_party_software", "--")]]
    for j, scope in enumerate(["merged", "xml", "md"]):
        ax = axes[j]
        t = tab[(tab.version == VERS[v7]) & (tab.scope == scope) & (tab.group == "All groups")]
        ends = lines(ax, t, specs, label=(j == 0))
        pct_axis(ax); ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 3)
        ax.set_title(SCOPE_NAME[scope], fontsize=11.5); ax.set_xlabel("Year (arXiv first submission)")
    axes[0].set_ylim(0, tab[(tab.version == VERS[v7]) & (tab.group == "All groups") & tab.reported
                            & tab.indicator.isin([s[0] for s in specs])].ci_high.clip(upper=60).max() * 1.03)
    for j, scope in enumerate(["merged", "xml", "md"]):
        t = tab[(tab.version == VERS[v7]) & (tab.scope == scope) & (tab.group == "All groups") & tab.reported
                & (tab.year == LAST_YEAR)]
        end_labels(axes[j], [(float(t[t.indicator == s[0]].pct.iloc[0]), s[1]) for s in specs], LAST_YEAR, lambda v: f"{v:.1f}%")
    axes[0].set_ylabel("Percentage of papers")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, [f"Papers with ≥ 1 {x.lower()} OADS-URL" for x in l], loc="upper center", ncol=4,
               bbox_to_anchor=(0.5, 1.03), fontsize=9.5)
    note(fig, ("Papers = documents with ≥ 1 URL." if v7 == "all" else "Papers = documents with ≥ 1 URL that is not a citation link.") + " Bands: 95% Wilson intervals, sampling error only. "
              "A paper can count in several classes.\n")
    fig.subplots_adjust(bottom=0.17)
    save(fig, f"{D}/fig7_dataset_vs_software_{v7}.png")

# ---- figure 8: author-provided vs third-party per arXiv group (merged), one figure per version ----
for v, ver in VERS.items():
    fig, axes = plt.subplots(2, 4, figsize=(16, 7.6), sharex=True, sharey=True)
    tg = tab[(tab.version == ver) & (tab.scope == "merged")]
    for ax, gname in zip(axes.flat, GROUPS):
        t = tg[tg.group == gname]
        lines(ax, t, [(IND["ap"], AP_C, "-"), (IND["tp"], TP_C, "--")], label=(gname == GROUPS[0]))
        cy = cross[(cross.version == ver) & (cross.scope == "merged") & (cross.group == gname)].crossing_year
        ax.set_title(SHORT.get(gname, gname), fontsize=10.5)
        if len(cy) and pd.notna(cy.iloc[0]):
            ax.axvline(cy.iloc[0], color=MUTED, lw=0.8, ls=":")
            ax.annotate(f"crossing {int(cy.iloc[0])}", (cy.iloc[0], 0.97), xycoords=("data", "axes fraction"),
                        xytext=(-4, 0), textcoords="offset points", ha="right", va="top", fontsize=8, color=INK2)
        pct_axis(ax)
    axes[0, 0].set_ylim(0, tg[tg.reported & tg.group.isin(GROUPS) & tg.indicator.isin([IND["ap"], IND["tp"]])].pct.max() * 1.05)
    for ax in axes[:, 0]:
        ax.set_ylabel("Percentage of papers")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, ["Papers with ≥ 1 author-provided OADS-URL", "Papers with ≥ 1 third-party OADS-URL"],
               loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.97))
    fig.suptitle(f"Percentage of papers with author-provided vs third-party OADS-URLs, by arXiv group — {ver} "
                 "(XML + MD merged)", fontweight="bold", color=INK, y=1.0)
    note(fig, f"Papers = documents with ≥ 1 URL{'' if v == 'all' else ' that is not a citation link'}. Crossing = first year "
              f"from which author-provided stays above third-party through {LAST_YEAR}. All panels share one y-axis scale. "
              f"Years with < {MIN_PAPERS} papers not shown.\n")
    fig.subplots_adjust(top=0.86, bottom=0.1)
    save(fig, f"{D}/fig8_by_group_{v}.png")

pd.set_option("display.width", 220)
print(cross.round(1).to_string())
