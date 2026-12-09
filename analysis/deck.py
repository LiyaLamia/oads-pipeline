"""Lamia's deck (oads_findings_cleaned_1.pptx) slides 6-22, redone for XML + MD merged, XML only and MD only.
Same measures and formulas as the deck. Class = final_class (Step 4 majority vote). Two denominators:
'All URLs' (as the deck) and 'Excluding citation links'. Two field levels: deck fields (field_map.csv) and arXiv groups.
Writes PNG charts and a slide spec (deck_spec.json) that deck.js turns into a .pptx."""
import json, os
import numpy as np
import pandas as pd
import matplotlib
from matplotlib.colors import LinearSegmentedColormap
from style import *

D = f"{OUT}/deck"
os.makedirs(D, exist_ok=True)
PARTIAL = LAST_YEAR + 1
SC = ["merged", "xml", "md"]
FIELDS = ["Computer Science", "Astrophysics, Gravitation and Cosmology", "Statistics", "Quantitative Biology",
          "Electrical Engineering and Systems Science", "Economics and Finance", "General and Applied Physics",
          "High Energy and Nuclear Physics", "Mathematics", "Quantum Physics", "Condensed Matter and Materials Physics"]
LEVELS = {"field": ("research field", FIELDS), "group": ("arXiv group", GROUPS)}
VERS = {"all": "All URLs", "nocite": "Excluding citation links"}
SHORTF = {"Electrical Engineering and Systems Science": "Electrical Eng. & Systems Sci.",
          "Astrophysics, Gravitation and Cosmology": "Astrophysics, Gravitation & Cosmology",
          "Condensed Matter and Materials Physics": "Condensed Matter & Materials Physics"}
cells = pd.read_parquet(f"{OUT}/cells.parquet")
docs = pd.read_parquet(f"{OUT}/docs.parquet")
cells = cells[cells.year.between(FIRST_YEAR, PARTIAL)]
docs = docs[docs.year.between(FIRST_YEAR, PARTIAL)].copy()
docs["ap"] = docs.has_author_provided_dataset | docs.has_author_provided_software
docs["tp"] = docs.has_third_party_dataset | docs.has_third_party_software
docs["any_oads"] = docs.ap | docs.tp | docs.has_project
docs["n_urls_nc"] = docs.n_urls - docs.n_cite
docs["n_oads_nc"] = docs.n_oads - docs.n_oads_cite
SPEC = []
fmt = lambda v, d=2: f"{v:,.{d}f}%"


def vcells(v):
    return cells if v == "all" else cells[~cells.cite]


def vdocs(v):
    return docs if v == "all" else docs[docs.n_urls_nc > 0]


def ucol(v):
    return ("n_urls", "n_oads") if v == "all" else ("n_urls_nc", "n_oads_nc")


def slide(**k):
    SPEC.append(k)


def legend_below(fig, axes, ncol=5, y=0.0, extra=None):
    h, l = axes[0].get_legend_handles_labels()
    if extra:
        h, l = h + extra[0], l + extra[1]
    fig.legend(h, l, loc="upper center", ncol=ncol, bbox_to_anchor=(0.5, y), fontsize=10)


def hollow(ax, x, y, col):
    ax.plot(x, y, marker="o", ms=5.5, mfc="#fcfcfb", mec=col, mew=1.4, ls="none")


# ======================= slide 6: distribution of classified URLs =======================
flags = pd.read_parquet(f"{OUT}/url_flags.parquet", columns=["url_key", "citation_link"]).set_index("url_key").citation_link
import glob
ucount = {}            # (scope) -> DataFrame index final_class, columns cite False/True: unique URLs
for s in SC:
    parts = []
    for f in glob.glob(f"{OUT}/../s4_urls/{s}/urls/*.parquet"):
        u = pd.read_parquet(f, columns=["url_key", "final_class"])
        u["cite"] = u.url_key.map(flags).fillna(False).astype(bool)
        parts.append(u.groupby(["final_class", "cite"]).size())
    ucount[s] = pd.concat(parts).groupby(level=[0, 1]).sum().unstack("cite", fill_value=0)
del flags


def ucnt(s, v, cl):
    m = ucount[s].sum(axis=1) if v == "all" else ucount[s].loc[:, False]
    if cl == "Total":
        return int(m.sum())
    if cl.startswith("OADS-URLs"):
        return int(m.drop("General URL", errors="ignore").sum())
    return int(m.get(cl, 0))


ORDER6 = ["General URL"] + OADS
for v, vname in VERS.items():
    c = vcells(v)
    rows = []
    for cl in ORDER6 + ["OADS-URLs (all OADS classes)", "Total"]:
        r = {"Class": cl}
        for s in SC:
            cs = c[c.scope == s]
            tot = cs.pairs.sum(); toto = cs[cs.cls != "General URL"].pairs.sum()
            un = ucnt(s, v, cl)
            if cl == "Total":
                n = tot
            elif cl.startswith("OADS-URLs"):
                n = toto
            else:
                n = cs[cs.cls == cl].pairs.sum()
            r[f"{s}|Count"] = int(n); r[f"{s}|Unique"] = un
            r[f"{s}|Class fraction"] = 100 * n / tot
            r[f"{s}|Class composition"] = (100 * n / toto) if cl not in ("General URL", "Total") else None
        rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(f"{D}/s06_distribution_{v}.csv", index=False)
    m = t.set_index("Class")
    slide(kind="table6", deck="6", title=f"Distribution of Classified URLs (1992–2024) — {vname}",
          subtitle="Class fraction = (URLs in the class / all URLs) × 100;  Class composition of OADS-URLs = (OADS-URLs in the class / all OADS-URLs) × 100",
          table=t.where(t.notna(), None).to_dict("records"),
          notes=[f"OADS-URL fraction = **{fmt(m.loc['OADS-URLs (all OADS classes)','merged|Class fraction'])}** merged, "
                 f"**{fmt(m.loc['OADS-URLs (all OADS classes)','xml|Class fraction'])}** XML, "
                 f"**{fmt(m.loc['OADS-URLs (all OADS classes)','md|Class fraction'])}** MD.",
                 "Count = document–URL pairs (one URL in one paper). Unique = one URL across all papers; with the majority-vote "
                 "class each unique URL has one class, so the class rows add up to the OADS and Total rows."
                 + (" Citation links (links to other scholarly papers) left out." if v == "nocite" else "")])


# ======================= slide 7: Fraction of All URLs that are OADS-URLs, by year =======================
def yearly_ratio(df, ncol, ocol, by=("scope", "year")):
    g = df[df[ncol] > 0].groupby(list(by))
    t = g[[ncol, ocol]].sum()
    t["papers"] = g.size()
    t["pct"] = 100 * t[ocol] / t[ncol]
    return t.reset_index()


for v, vname in VERS.items():
    ncol, ocol = ucol(v)
    t = yearly_ratio(docs, ncol, ocol)
    t.to_csv(f"{D}/s07_fraction_by_year_{v}.csv", index=False)
    fig, ax = plt.subplots(figsize=(11, 5.4))
    ends = []
    for s in SC:
        g = t[(t.scope == s) & (t.papers >= MIN_PAPERS) & (t[ncol] >= 1000)]
        f_, p_ = g[g.year <= LAST_YEAR], g[g.year == PARTIAL]
        ax.plot(f_.year, f_.pct, label=SCOPE_NAME[s], **SCOPE_STYLE[s])
        hollow(ax, p_.year, p_.pct, SCOPE_STYLE[s]["color"])
        ends.append((float(f_.pct.iloc[-1]), s))
    ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 3); ax.set_ylim(bottom=0); pct_axis(ax)
    end_labels(ax, ends, LAST_YEAR, lambda x: f"{x:.2f}%")
    ax.set_xlabel("Publication year (arXiv first submission)"); ax.set_ylabel("OADS-URL fraction (%)")
    legend_below(fig, [ax], ncol=4, y=0.02, extra=([plt.Line2D([], [], marker="o", mfc="#fcfcfb", mec=MUTED, ls="none")],
                                                   ["2024 (partial year)"]))
    fig.subplots_adjust(bottom=0.2)
    save(fig, f"{D}/s07_{v}.png")
    pk = {s: t[(t.scope == s) & (t.year.between(1996, LAST_YEAR))].set_index("year").pct for s in SC}
    notes = []
    for s in SC:
        y = int(pk[s].idxmax())
        notes.append(f"{SCOPE_NAME[s]}: peaks at **{fmt(pk[s].max())}** in {y}; **{fmt(pk[s].loc[LAST_YEAR])}** in {LAST_YEAR}.")
    notes.append("Years with under 1,000 URLs left out. 2024 is a partial year (hollow marker)."
                 + (" Citation links left out of the URL count." if v == "nocite" else " Citation links included, as in the earlier deck."))
    slide(kind="chart", deck="7", title=f"OADS-URL fraction, by year — {vname}",
          subtitle="OADS-URL fraction = (OADS-URLs (y) / all URLs (y)) × 100", image=f"{D}/s07_{v}.png", notes=notes,
          layout="side")


# ======================= slide 8: Fraction of OADS-URLs for each class, by year =======================
comp = cells[cells.cls.isin(OADS)].groupby(["scope", "year", "cls"]).pairs.sum().unstack("cls")[OADS].fillna(0)
tot8 = comp.sum(axis=1)
sh8 = comp.div(tot8, axis=0) * 100
sh8.reset_index().to_csv(f"{D}/s08_class_fraction_by_year.csv", index=False)
fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), sharey=True)
for ax, s in zip(axes, SC):
    d8 = sh8.loc[s][(tot8.loc[s] >= 100).values]
    d8 = d8[d8.index >= 1995]
    for c_ in OADS:
        f_, p_ = d8[d8.index <= LAST_YEAR], d8[d8.index == PARTIAL]
        ax.plot(f_.index, f_[c_], color=CLASS_COLOR[c_], lw=2, label=c_)
        hollow(ax, p_.index, p_[c_], CLASS_COLOR[c_])
    ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("Publication year"); pct_axis(ax); ax.set_ylim(0, 65)
axes[0].set_ylabel("Class composition of OADS-URLs (%)")
legend_below(fig, axes, ncol=5, y=0.04)
fig.subplots_adjust(bottom=0.24)
save(fig, f"{D}/s08.png")
n8 = []
for s in SC:
    a = sh8.loc[s]
    n8.append(f"{SCOPE_NAME[s]}: author-provided software **{fmt(a.loc[2010,'Author-provided software'])}** (2010) → "
              f"**{fmt(a.loc[LAST_YEAR,'Author-provided software'])}** ({LAST_YEAR}); third-party software "
              f"{fmt(a.loc[2010,'Third-party software'])} → {fmt(a.loc[LAST_YEAR,'Third-party software'])}.")
n8.append("Same in both denominators: citation links are under 1% of OADS-URLs. Years with under 100 OADS-URLs left out.")
slide(kind="chart", deck="8", title="Class composition of OADS-URLs, by year",
      subtitle="Class composition of OADS-URLs = (OADS-URLs in the class (y) / all OADS-URLs (y)) × 100; the five classes add up to 100% each year",
      image=f"{D}/s08.png", notes=n8, layout="below")


# ======================= slides 9 and 10: papers =======================
def paper_pct(b, cols):
    g = b.groupby(["scope", "year"])
    t = g[cols].mean().mul(100)
    t["papers"] = g.size()
    return t.reset_index()


P9 = [("any_oads", "Any OADS-URL", "#2a78d6", "-"), ("ap", "Author-provided dataset/software", "#e34948", "-"),
      ("tp", "Third-party dataset/software", "#6250d6", "--")]
for v, vname in VERS.items():
    b = vdocs(v)
    t = paper_pct(b, [k for k, *_ in P9])
    t.to_csv(f"{D}/s09_papers_{v}.csv", index=False)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), sharey=True)
    for ax, s in zip(axes, SC):
        g = t[(t.scope == s) & (t.papers >= 1000)]
        ends = []
        for k, lab, col, ls in P9:
            f_, p_ = g[g.year <= LAST_YEAR], g[g.year == PARTIAL]
            ax.plot(f_.year, f_[k], color=col, ls=ls, lw=2, label=lab)
            hollow(ax, p_.year, p_[k], col)
            ends.append((float(f_[k].iloc[-1]), k))
        ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("Publication year"); pct_axis(ax)
        ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 4)
    axes[0].set_ylim(0, t[t.papers >= 1000][[k for k, *_ in P9]].max().max() * 1.08)
    for ax, s in zip(axes, SC):
        g = t[(t.scope == s) & (t.year == LAST_YEAR)]
        end_labels(ax, [(float(g[k].iloc[0]), k) for k, *_ in P9], LAST_YEAR, lambda x: f"{x:.1f}%")
    axes[0].set_ylabel("% of papers with URLs")
    legend_below(fig, axes, ncol=3, y=0.04)
    fig.subplots_adjust(bottom=0.24)
    save(fig, f"{D}/s09_{v}.png")
    n9 = []
    for s in SC:
        g = t[(t.scope == s) & (t.year <= LAST_YEAR) & (t.papers >= 1000)].set_index("year")
        cross = next((y for y in g.index if (g.loc[y:, "ap"] > g.loc[y:, "tp"]).all() and y > g.index.min()), None)
        n9.append(f"{SCOPE_NAME[s]}: author-provided **{fmt(g.ap.loc[LAST_YEAR])}**, third-party **{fmt(g.tp.loc[LAST_YEAR])}** in "
                  f"{LAST_YEAR}; author-provided passes third-party in **{cross}**.")
    n9.append("Papers = documents with ≥ 1 URL" + (" that is not a citation link." if v == "nocite" else "."))
    slide(kind="chart", deck="9", title=f"Papers with OADS-URLs, by year — {vname}",
          subtitle="% of papers = (Papers with ≥ 1 URL of the kind (y) / Papers with ≥ 1 URL (y)) × 100; author-provided = author-provided dataset or software URL",
          image=f"{D}/s09_{v}.png", notes=n9, layout="below")

    b = b.copy()
    b["sw_only"] = b.has_author_provided_software & ~b.has_author_provided_dataset
    b["ds_only"] = b.has_author_provided_dataset & ~b.has_author_provided_software
    b["both"] = b.has_author_provided_dataset & b.has_author_provided_software
    t = paper_pct(b, ["sw_only", "ds_only", "both"])
    t.to_csv(f"{D}/s10_sharing_{v}.csv", index=False)
    P10 = [("sw_only", "Software only", "#e87ba4"), ("ds_only", "Dataset only", "#eda100"), ("both", "Both", "#008300")]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), sharey=True)
    for ax, s in zip(axes, SC):
        g = t[(t.scope == s) & (t.papers >= 1000)]
        for k, lab, col in P10:
            f_, p_ = g[g.year <= LAST_YEAR], g[g.year == PARTIAL]
            ax.plot(f_.year, f_[k], color=col, lw=2, label=lab)
            hollow(ax, p_.year, p_[k], col)
        ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("Publication year"); pct_axis(ax)
        ax.set_xlim(FIRST_YEAR - 0.5, PARTIAL + 4)
    axes[0].set_ylim(0, t[t.papers >= 1000][["sw_only", "ds_only", "both"]].max().max() * 1.08)
    for ax, s in zip(axes, SC):
        g = t[(t.scope == s) & (t.year == LAST_YEAR)]
        end_labels(ax, [(float(g[k].iloc[0]), k) for k, *_ in P10], LAST_YEAR, lambda x: f"{x:.1f}%")
    axes[0].set_ylabel("% of papers with URLs")
    legend_below(fig, axes, ncol=3, y=0.04)
    fig.subplots_adjust(bottom=0.24)
    save(fig, f"{D}/s10_{v}.png")
    t23 = t[t.year == LAST_YEAR].set_index("scope")
    slide(kind="chart", deck="10", title=f"Papers with author-provided datasets vs software, by year — {vname}",
          subtitle="Papers with an author-provided dataset URL only, software URL only, or both, as % of papers with URLs"
                   + (" (URLs that are not citation links)" if v == "nocite" else ""),
          image=f"{D}/s10_{v}.png", layout="below",
          notes=[f"{LAST_YEAR}, software only / dataset only / both: " + "; ".join(
              f"{SCOPE_NAME[s]} **{fmt(t23.loc[s,'sw_only'])}** / {fmt(t23.loc[s,'ds_only'])} / {fmt(t23.loc[s,'both'])}" for s in SC)])

# ======================= slide 11: location =======================
loc = cells.groupby(["scope", "cls"])[["pairs", "body_pairs", "ref_pairs"]].sum()
locn = cells[~cells.cite].groupby(["scope", "cls"])[["pairs", "body_pairs", "ref_pairs"]].sum()
rows = []
for cl in OADS:
    r = {"Class": cl}
    for s in SC:
        o = loc.loc[s].loc[OADS]
        r[f"{s}|Body"] = int(o.loc[cl, "body_pairs"]); r[f"{s}|Body %"] = 100 * o.loc[cl, "body_pairs"] / o.body_pairs.sum()
        r[f"{s}|References"] = int(o.loc[cl, "ref_pairs"]); r[f"{s}|References %"] = 100 * o.loc[cl, "ref_pairs"] / o.ref_pairs.sum()
    rows.append(r)
r = {"Class": "All OADS-URLs"}
for s in SC:
    o = loc.loc[s].loc[OADS]
    r[f"{s}|Body"] = int(o.body_pairs.sum()); r[f"{s}|Body %"] = 100.0
    r[f"{s}|References"] = int(o.ref_pairs.sum()); r[f"{s}|References %"] = 100.0
rows.append(r)
t11 = pd.DataFrame(rows)
t11.to_csv(f"{D}/s11_location.csv", index=False)
n11 = []
for name, L in [("All URLs", loc), ("Excluding citation links", locn)]:
    parts = []
    for s in SC:
        a = L.loc[s]
        ob, orf = a.loc[OADS].body_pairs.sum(), a.loc[OADS].ref_pairs.sum()
        parts.append(f"{SCOPE_NAME[s]} **{fmt(100*ob/a.body_pairs.sum())}** of body URLs vs {fmt(100*orf/a.ref_pairs.sum())} of reference URLs")
    n11.append(f"{name}: " + "; ".join(parts) + " are OADS-URLs.")
n11.append("A pair found in both the body and the references counts in both. Footnote URLs are counted in Body (as in the earlier deck).")
slide(kind="table11", deck="11", title="OADS-URLs by document location (1992–2024)",
      subtitle="% = class composition of OADS-URLs within the location = (OADS-URLs in the class in the location / all OADS-URLs in the location) × 100",
      table=t11.to_dict("records"), notes=n11)

# ======================= slides 12-14: by field (bars) =======================
for lv, (lvname, order) in LEVELS.items():
    # slide 12: OADS-URL count by field, stacked by class (version-independent apart from <1%)
    cc = cells[cells[lv].isin(order) & cells.cls.isin(OADS)].groupby(["scope", lv, "cls"]).pairs.sum().unstack("cls")[OADS].fillna(0)
    cc.reset_index().to_csv(f"{D}/s12_count_{lv}.csv", index=False)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True)
    ordr = cc.loc["merged"].sum(1).sort_values().index.tolist()
    for ax, s in zip(axes, SC):
        d_ = cc.loc[s].reindex(ordr).fillna(0)
        left = np.zeros(len(d_))
        for c_ in OADS:
            ax.barh(range(len(d_)), d_[c_], left=left, color=CLASS_COLOR[c_], height=0.72, label=c_, edgecolor="#fcfcfb", linewidth=0.5)
            left += d_[c_].values
        tt = d_.sum(1)
        for i, (n, f) in enumerate(zip(tt, 100 * tt / tt.sum())):
            ax.annotate(f"{n/1000:,.0f}k ({f:.1f}%)", (n, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8, color=INK2)
        ax.set_xlim(0, tt.max() * 1.45)
        ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("OADS-URLs (document–URL pairs)")
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x/1000:g}k"))
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(range(len(ordr)), [SHORTF.get(x, x) for x in ordr], fontsize=9)
    legend_below(fig, axes, ncol=5, y=0.04)
    fig.subplots_adjust(bottom=0.22)
    save(fig, f"{D}/s12_{lv}.png")
    m12 = cc.loc["merged"].sum(1); x12 = cc.loc["xml"].sum(1)
    top = m12.idxmax()
    slide(kind="chart", deck="12", title=f"OADS-URL count by {lvname} (1992–2024)",
          subtitle=f"Label = count (field composition of OADS-URLs) = (OADS-URLs in the {lvname} / all OADS-URLs) × 100",
          image=f"{D}/s12_{lv}.png", layout="below",
          notes=[f"{top}: **{fmt(100*m12[top]/m12.sum())}** of OADS-URLs merged, {fmt(100*x12[top]/x12.sum())} XML. "
                 "Counts follow field size. Same in both denominators (citation links are under 1% of OADS-URLs)."])

    for v, vname in VERS.items():
        c = vcells(v)
        c = c[c[lv].isin(order)]
        # slide 13: Fraction of All URLs per class, stacked, by field
        f13 = c.groupby(["scope", lv, "cls"]).pairs.sum().unstack("cls").fillna(0)
        f13 = f13.div(f13.sum(1), axis=0)[OADS] * 100
        f13.reset_index().to_csv(f"{D}/s13_fraction_{lv}_{v}.csv", index=False)
        ordr = f13.loc["merged"].sum(1).sort_values().index.tolist()
        fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True, sharex=True)
        for ax, s in zip(axes, SC):
            d_ = f13.loc[s].reindex(ordr).fillna(0)
            left = np.zeros(len(d_))
            for c_ in OADS:
                ax.barh(range(len(d_)), d_[c_], left=left, color=CLASS_COLOR[c_], height=0.72, label=c_, edgecolor="#fcfcfb", linewidth=0.5)
                left += d_[c_].values
            for i, n in enumerate(d_.sum(1)):
                ax.annotate(f"{n:.1f}%", (n, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8, color=INK2)
            ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("OADS-URL fraction (%), split into class fractions"); ax.grid(axis="y", visible=False)
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}%"))
        axes[0].set_xlim(0, f13.sum(1).max() * 1.18)
        axes[0].set_yticks(range(len(ordr)), [SHORTF.get(x, x) for x in ordr], fontsize=9)
        legend_below(fig, axes, ncol=5, y=0.04)
        fig.subplots_adjust(bottom=0.22)
        save(fig, f"{D}/s13_{lv}_{v}.png")
        tm = f13.loc["merged"].sum(1).sort_values(ascending=False); tx = f13.loc["xml"].sum(1)
        slide(kind="chart", deck="13", title=f"OADS-URL fraction, by {lvname} (1992–2024) — {vname}",
              subtitle=f"Class fraction = (URLs in the class / all URLs in the {lvname}) × 100; bar length = OADS-URL fraction (the five class fractions together)",
              image=f"{D}/s13_{lv}_{v}.png", layout="below",
              notes=["Highest (merged): " + ", ".join(f"{k} **{fmt(x)}**" for k, x in tm.head(3).items())
                     + "; XML: " + ", ".join(f"{k} {fmt(tx[k])}" for k in tm.head(3).index) + "."])
        # slide 14: OADS-URLs per paper by field
        ncol, ocol = ucol(v)
        b = docs[(docs[ncol] > 0) & docs[lv].isin(order)]
        pp = b.groupby(["scope", lv])[[ocol]].sum().join(b.groupby(["scope", lv]).size().rename("papers"))
        pp["per_paper"] = pp[ocol] / pp.papers
        pp.reset_index().to_csv(f"{D}/s14_per_paper_{lv}_{v}.csv", index=False)
        ordr = pp.loc["merged"].per_paper.sort_values().index.tolist()
        fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True, sharex=True)
        for ax, s in zip(axes, SC):
            d_ = pp.loc[s].per_paper.reindex(ordr)
            ax.barh(range(len(d_)), d_, color=SCOPE_STYLE[s]["color"], height=0.72)
            for i, n in enumerate(d_):
                ax.annotate(f"{n:.2f}", (n, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8, color=INK2)
            ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("OADS-URLs per paper with URLs"); ax.grid(axis="y", visible=False)
        axes[0].set_xlim(0, pp.per_paper.max() * 1.18)
        axes[0].set_yticks(range(len(ordr)), [SHORTF.get(x, x) for x in ordr], fontsize=9)
        fig.subplots_adjust(bottom=0.14)
        save(fig, f"{D}/s14_{lv}_{v}.png")
        tm = pp.loc["merged"].per_paper.sort_values(ascending=False)
        slide(kind="chart", deck="14", title=f"OADS-URLs per paper, by {lvname} (1992–2024) — {vname}",
              subtitle=f"OADS-URLs per paper = OADS-URL count in {lvname} / papers with URLs in {lvname}"
                       + (" (papers with ≥ 1 URL that is not a citation link)" if v == "nocite" else ""),
              image=f"{D}/s14_{lv}_{v}.png", layout="below",
              notes=["Most per paper (merged): " + ", ".join(f"{k} **{x:.2f}**" for k, x in tm.head(3).items()) + "."])

# ======================= slides 15-20: by field and year =======================
BLUES = LinearSegmentedColormap.from_list("b", ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
YEARS = list(range(FIRST_YEAR, PARTIAL + 1))


def heat3(mats, order, label, path, vmax, fmtc, note_txt):
    fig, axes = plt.subplots(1, 3, figsize=(17, 0.36 * len(order) + 2.2), sharey=True)
    for ax, s in zip(axes, SC):
        m = mats[s].reindex(index=order, columns=YEARS)
        im = ax.imshow(m.values, aspect="auto", cmap=BLUES, vmin=0, vmax=vmax, interpolation="nearest")
        ax.set_title(SCOPE_NAME[s], fontsize=12)
        ax.set_xticks(range(0, len(YEARS), 4), [str(y) for y in YEARS[::4]], fontsize=8.5, rotation=0)
        ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_facecolor("#ffffff")
    axes[0].set_yticks(range(len(order)), [SHORTF.get(x, x) for x in order], fontsize=9)
    cb = fig.colorbar(im, ax=axes, fraction=0.015, pad=0.01)
    cb.set_label(label, fontsize=9); cb.ax.tick_params(labelsize=8)
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(fmtc))
    fig.text(0.01, 0.0, note_txt, fontsize=8, color=MUTED)
    save(fig, path)


for lv, (lvname, order) in LEVELS.items():
    # slide 15 / 16: which fields the OADS-URLs come from (each year adds to 100%)
    c = cells[cells.cls.isin(OADS) & cells[lv].isin(order)]
    fy = c.groupby(["scope", "year", lv]).pairs.sum().unstack(lv).fillna(0)
    fyt = fy.sum(1)
    fys = fy.div(fyt, axis=0) * 100
    fys.reset_index().to_csv(f"{D}/s15_fields_of_oads_{lv}.csv", index=False)
    ordr = fys.loc["merged"].loc[LAST_YEAR].sort_values(ascending=False).index.tolist()
    FCOL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948", "#86b6ef", "#c3c2b7", "#52514e"]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True)
    for ax, s in zip(axes, SC):
        d_ = fys.loc[s][(fyt.loc[s] >= 100).values]
        d_ = d_[(d_.index >= 1996) & (d_.index <= LAST_YEAR)][ordr]
        ax.stackplot(d_.index, d_.T.values, colors=FCOL[:len(ordr)], labels=[SHORTF.get(x, x) for x in ordr], edgecolor="#fcfcfb", linewidth=0.4)
        ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlabel("Publication year"); ax.set_ylim(0, 100); ax.set_xlim(1996, LAST_YEAR)
        pct_axis(ax)
    axes[0].set_ylabel("% of OADS-URLs from the discipline")
    legend_below(fig, axes, ncol=4 if lv == "field" else 4, y=0.06)
    fig.subplots_adjust(bottom=0.3 if lv == "field" else 0.26)
    save(fig, f"{D}/s15_{lv}.png")
    m = fys.loc["merged"]; x = fys.loc["xml"]
    top = ordr[0]
    slide(kind="chart", deck="15", title=f"Which {lvname}s the OADS-URLs come from (1996–{LAST_YEAR})",
          subtitle=f"% = (OADS-URLs from the {lvname} in year y / all OADS-URLs in year y) × 100; each year adds up to 100%",
          image=f"{D}/s15_{lv}.png", layout="below",
          notes=[f"{top}: merged **{fmt(m.loc[2000, top])}** (2000) → **{fmt(m.loc[LAST_YEAR, top])}** ({LAST_YEAR}); "
                 f"XML {fmt(x.loc[2000, top])} → {fmt(x.loc[LAST_YEAR, top])}."])
    mats = {s: fys.loc[s][(fyt.loc[s] >= 50).values].T for s in SC}
    heat3(mats, ordr, "Field composition of OADS-URLs (%)", f"{D}/s16_{lv}.png", float(np.nanmax([np.nanmax(mm.values) for mm in mats.values()])),
          lambda v_, _: f"{v_:g}%", "Blank = years with under 50 OADS-URLs.")
    slide(kind="chart", deck="16", title=f"Which {lvname}s the OADS-URLs come from, by year",
          subtitle=f"Cell = field composition of OADS-URLs = (OADS-URLs in the {lvname} (y) / all OADS-URLs (y)) × 100",
          image=f"{D}/s16_{lv}.png", layout="below", notes=[f"Rows in the order of {LAST_YEAR} (merged), largest first."])

    for v, vname in VERS.items():
        c = vcells(v)
        c = c[c[lv].isin(order)]
        a = c.groupby(["scope", lv, "year"]).pairs.sum()
        o = c[c.cls.isin(OADS)].groupby(["scope", lv, "year"]).pairs.sum().reindex(a.index, fill_value=0)
        fr = (100 * o / a).where(a >= MIN_URLS)
        pd.DataFrame({"urls": a, "oads_urls": o, "fraction": fr}).reset_index().to_csv(f"{D}/s17_fraction_{lv}_{v}.csv", index=False)
        rorder = (o.groupby(level=[0, 1]).sum() / a.groupby(level=[0, 1]).sum()).loc["merged"].sort_values(ascending=False).index.tolist()
        mats = {s: fr.loc[s].unstack("year") for s in SC}
        heat3(mats, rorder, "OADS-URL fraction (%)", f"{D}/s17_{lv}_{v}.png",
              float(np.nanpercentile(np.concatenate([mm.values.ravel() for mm in mats.values()]), 99)),
              lambda v_, _: f"{v_:g}%", f"Blank = under {MIN_URLS} URLs. Rows: highest to lowest overall OADS-URL fraction (merged). Colors capped at the 99th percentile.")
        mm = mats["merged"]
        slide(kind="chart", deck="17", title=f"OADS-URLs by {lvname} and year — {vname}",
              subtitle=f"Cell = OADS-URL fraction = (OADS-URLs / all URLs) × 100 ({lvname}, year)", image=f"{D}/s17_{lv}_{v}.png", layout="below",
              notes=["Merged, 2015 → " + str(LAST_YEAR) + ": " + "; ".join(
                  f"{SHORTF.get(k, k)} **{fmt(mm.loc[k, 2015])}** → **{fmt(mm.loc[k, LAST_YEAR])}**" for k in rorder[:3] if not np.isnan(mm.loc[k, 2015])) + "."])
        ncol, ocol = ucol(v)
        b = docs[(docs[ncol] > 0) & docs[lv].isin(order)]
        g = b.groupby(["scope", lv, "year"])
        pp = g[ocol].sum() / g.size()
        pp = pp.where(g.size() >= MIN_PAPERS)
        pp.rename("per_paper").reset_index().to_csv(f"{D}/s18_per_paper_{lv}_{v}.csv", index=False)
        mats = {s: pp.loc[s].unstack("year") for s in SC}
        heat3(mats, rorder, "OADS-URLs per paper with URLs", f"{D}/s18_{lv}_{v}.png",
              float(np.nanpercentile(np.concatenate([mm.values.ravel() for mm in mats.values()]), 99)),
              lambda v_, _: f"{v_:.1f}", f"Blank = under {MIN_PAPERS} papers. Same rows as the previous heatmap. Colors capped at the 99th percentile.")
        mm = mats["merged"]
        slide(kind="chart", deck="18", title=f"OADS-URLs per paper, by {lvname} and year — {vname}",
              subtitle=f"Cell = OADS-URLs per paper with URLs ({lvname}, year)", image=f"{D}/s18_{lv}_{v}.png", layout="below",
              notes=["Merged, 2010 → " + str(LAST_YEAR) + ": " + "; ".join(
                  f"{SHORTF.get(k, k)} **{mm.loc[k, 2010]:.2f}** → **{mm.loc[k, LAST_YEAR]:.2f}**" for k in rorder[:3] if not np.isnan(mm.loc[k, 2010])) + "."])
        for key, dk, nm in [("ap", "19", "author-provided"), ("tp", "20", "third-party")]:
            pp = (g[key].mean() * 100).where(g.size() >= MIN_PAPERS)
            pp.rename("pct_papers").reset_index().to_csv(f"{D}/s{dk}_{key}_{lv}_{v}.csv", index=False)
            mats = {s: pp.loc[s].unstack("year") for s in SC}
            if key == "ap":
                vmax_ap = float(np.nanmax(np.concatenate([(g["ap"].mean() * 100).where(g.size() >= MIN_PAPERS).values,
                                                          (g["tp"].mean() * 100).where(g.size() >= MIN_PAPERS).values])))
            heat3(mats, rorder, f"% of papers with ≥ 1 {nm} D/S URL", f"{D}/s{dk}_{lv}_{v}.png", vmax_ap, lambda v_, _: f"{v_:g}%",
                  f"Blank = under {MIN_PAPERS} papers. Same rows and the same color scale on the author-provided and third-party slides.")
            mm = mats["merged"]
            top3 = mm[LAST_YEAR].sort_values(ascending=False).head(3)
            slide(kind="chart", deck=dk, title=f"Papers with {nm} OADS-URLs, by {lvname} and year — {vname}",
                  subtitle=f"Cell = % of papers with URLs that have ≥ 1 {nm} dataset/software URL ({lvname}, year)",
                  image=f"{D}/s{dk}_{lv}_{v}.png", layout="below",
                  notes=[f"{LAST_YEAR} (merged): " + ", ".join(f"{SHORTF.get(k, k)} **{fmt(x)}**" for k, x in top3.items()) + "."])

# ======================= slides 21-22: hosting =======================
host = pd.read_parquet(f"{OUT}/rq1_4/oads_url_hosting.parquet", columns=["url_clean", "service_type", "mapped_by"])
o = pd.read_parquet(f"{OUT}/oads.parquet", columns=["scope", "year", "url_clean", "cls"]).merge(host, on="url_clean", how="left")
st = o.groupby(["scope", "service_type"]).size().unstack("scope")[SC].fillna(0)
stp = st.div(st.sum(), axis=1) * 100
stp = stp.sort_values("merged", ascending=False)
stp.round(2).reset_index().to_csv(f"{D}/s21_service_types.csv", index=False)
unm = o.groupby("scope").apply(lambda g: 100 * (g.mapped_by == "not mapped").mean())
slide(kind="table21", deck="21", title="OADS-URLs by hosting service type (1992–2024)",
      subtitle="% = (Service type count / Total OADS-URL count) × 100; each URL counted once per paper; service types from domain_map.csv and doi_prefixes.csv",
      table=[{"Service type": k, **{s: float(stp.loc[k, s]) for s in SC}} for k in stp.index],
      notes=[f"Not mapped by the curated lists (shown as \"Other website\"): merged **{fmt(unm['merged'])}**, XML {fmt(unm['xml'])}, MD {fmt(unm['md'])}.",
             "Rule: typed by what the platform is, not by what it holds (data vs software comes from the class label)."])
top7 = stp.index[:7].tolist()
o["stype"] = np.where(o.service_type.isin(top7), o.service_type, "All other types")
sc = o.groupby(["scope", "cls", "stype"]).size().unstack("stype").fillna(0)
sc = sc.div(sc.sum(1), axis=0) * 100
SO = top7 + ["All other types"]
SCOL = dict(zip(SO, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#c3c2b7"]))
fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), sharey=True)
for ax, s in zip(axes, SC):
    d_ = sc.loc[s].reindex(OADS[::-1])[SO].fillna(0)
    left = np.zeros(len(d_))
    for t_ in SO:
        ax.barh(range(len(d_)), d_[t_], left=left, color=SCOL[t_], height=0.7, label=t_, edgecolor="#fcfcfb", linewidth=0.5)
        left += d_[t_].values
    ax.set_title(SCOPE_NAME[s], fontsize=12); ax.set_xlim(0, 100); ax.set_xlabel("% of the class's URLs"); ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}%"))
axes[0].set_yticks(range(len(OADS)), OADS[::-1], fontsize=9.5)
legend_below(fig, axes, ncol=4, y=0.06)
fig.subplots_adjust(bottom=0.3)
save(fig, f"{D}/s22.png")
sc.round(2).reset_index().to_csv(f"{D}/s22_service_types_by_class.csv", index=False)
slide(kind="chart", deck="22", title="Where OADS-URLs point: hosting services",
      subtitle="% of each class's URLs by service type, mapped from the URL's host (service types on the previous slide)",
      image=f"{D}/s22.png", layout="below",
      notes=["Code hosting holds " + ", ".join(f"{SCOPE_NAME[s]} **{fmt(sc.loc[(s, 'Author-provided software'), 'Code hosting'])}**" for s in SC)
             + " of author-provided software URLs."])

json.dump(SPEC, open(f"{D}/deck_spec.json", "w"), indent=1, default=float)
print(len(SPEC), "slides")
