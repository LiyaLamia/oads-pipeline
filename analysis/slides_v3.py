"""Clearer replacement charts (Lamia's feedback, 2026-11-12 evening):
 - RQ1.2 split for XML + MD merged only, by period (the per-format version goes to the appendix)
 - RQ1.5: in how many papers does each unique OADS-URL appear (bands 1, 2-4, 5-9, 10-99, 100+)
 - Which disciplines increased the practice: lines over the years, one panel per discipline
 - Where citation links come from: by format only (no location split)"""
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/deck"
LY = LAST_YEAR

# ---------- RQ1.2: merged only, by period ----------
dec = pd.read_csv(f"{OUT}/rq1_2/table_decomposition.csv")
PER = [(2000, 2010), (2010, 2020), (2013, 2023), (2000, 2023)]
for v, vn in [("all", "All URLs"), ("nocite", "Excluding citation links")]:
    s = dec[(dec.scope == "merged") & (dec.version == vn) & (dec.location == "all locations")]
    s = s.set_index(["from_year", "to_year"]).loc[PER]
    fig, ax = plt.subplots(figsize=(12, 5.0))
    y = np.arange(len(PER))[::-1]
    ax.barh(y + 0.19, s.delta_log_O, height=0.34, color="#2a78d6", label="Δ log O  (OADS-URLs per paper)")
    ax.barh(y - 0.19, -s.delta_log_G, height=0.34, color="#eb6834", label="− Δ log G  (General URLs per paper)")
    ax.scatter(s.delta_log_odds, y, marker="D", s=55, color=INK, zorder=3, label="Δ log-odds of the OADS-URL fraction = Δ log O − Δ log G")
    right = max(s.delta_log_O.max(), (-s.delta_log_G).max(), s.delta_log_odds.max(), 0)
    left = min(s.delta_log_O.min(), (-s.delta_log_G).min(), s.delta_log_odds.min(), 0)
    ax.set_xlim(left - 0.08 * (right - left), right + 0.55 * (right - left))
    for yy, (_, r) in zip(y, s.iterrows()):
        ax.annotate(f"OADS-URL fraction {r.pct_from:.1f}% → {r.pct_to:.1f}%", (right, yy), xytext=(12, 0), textcoords="offset points",
                    va="center", fontsize=11, color=INK2)
    ax.axvline(0, color=AXIS, lw=1)
    ax.set_yticks(y, [f"{a} → {b}" for a, b in PER], fontsize=12); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Change in log over the period", fontsize=12)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.16), ncol=2, fontsize=11)
    fig.subplots_adjust(bottom=0.3, left=0.12)
    save(fig, f"{D}/v3_rq12_periods_{v}.png")

# ---------- RQ1.5: papers per unique OADS-URL, in bands ----------
u = pd.read_parquet(f"{OUT}/rq1_5/unique_oads_urls.parquet", columns=["scope", "cls", "n_papers"])
bands = [(1, 1, "1 paper"), (2, 4, "2–4 papers"), (5, 9, "5–9 papers"), (10, 99, "10–99 papers"), (100, 10**9, "100+ papers")]
BC = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
u["band"] = pd.cut(u.n_papers, [0, 1, 4, 9, 99, 10**9], labels=[b[2] for b in bands])
t = u.groupby(["scope", "cls", "band"], observed=False).size().unstack("band").fillna(0)
tp = t.div(t.sum(1), axis=0) * 100
tp.round(2).reset_index().to_csv(f"{D}/v3_rq15_bands.csv", index=False)
t.reset_index().to_csv(f"{D}/v3_rq15_bands_counts.csv", index=False)
fig, axes = plt.subplots(1, 3, figsize=(16, 5.0), sharey=True)
for ax, sc in zip(axes, ["merged", "xml", "md"]):
    d = tp.loc[sc].reindex(OADS[::-1])
    left = np.zeros(len(d))
    for (lo, hi, lab), col in zip(bands, BC):
        ax.barh(range(len(d)), d[lab], left=left, color=col, height=0.66, label=lab, edgecolor="#fcfcfb", linewidth=0.6)
        for i, (l_, v_) in enumerate(zip(left, d[lab])):
            if v_ >= 9:
                ax.annotate(f"{v_:.0f}%", (l_ + v_ / 2, i), ha="center", va="center", fontsize=11,
                            color=INK if col in ("#cde2fb", "#86b6ef") else "#ffffff", gid="inbar")
        left += d[lab].values
    ax.set_xlim(0, 100); ax.set_title(SCOPE_NAME[sc], fontsize=13); ax.grid(axis="y", visible=False)
    ax.set_xlabel("% of the class's unique OADS-URLs", fontsize=11.5)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}%"))
axes[0].set_yticks(range(len(OADS)), OADS[::-1], fontsize=12)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, [f"appears in {x}" for x in l], loc="upper center", ncol=5, bbox_to_anchor=(0.5, 0.06), fontsize=11.5)
fig.subplots_adjust(bottom=0.25, wspace=0.12)
save(fig, f"{D}/v3_rq15_bands.png")

# ---------- which disciplines increased the practice: lines over the years ----------
from paths import SCRIPTS, META
fm = pd.read_csv(SCRIPTS + "/field_map.csv")
ac = pd.read_csv(META + "/arxiv_paper_counts.csv")
ac["field"] = ac.archive.map(dict(zip(fm.archive, fm.field)))
docs = pd.read_parquet(f"{OUT}/docs.parquet")
docs["any_oads"] = docs[[c for c in docs.columns if c.startswith("has_")]].any(axis=1)
FIELDS = ["Computer Science", "Statistics", "Quantitative Biology", "Astrophysics, Gravitation and Cosmology",
          "Electrical Engineering and Systems Science", "Economics and Finance", "General and Applied Physics",
          "Quantum Physics", "High Energy and Nuclear Physics", "Condensed Matter and Materials Physics", "Mathematics"]
NICE = {"Astrophysics, Gravitation and Cosmology": "Astrophysics, Gravitation & Cosmology",
        "Electrical Engineering and Systems Science": "Electrical Eng. & Systems Sci.",
        "Condensed Matter and Materials Physics": "Condensed Matter & Materials Physics",
        "High Energy and Nuclear Physics": "High Energy & Nuclear Physics"}
rows = []
for lv, order in [("field", FIELDS), ("group", GROUPS)]:
    N = ac.groupby(["year", lv]).papers.sum().rename("papers")
    g = docs[docs.year.between(1996, LY)].groupby(["scope", "year", lv]).agg(oads=("n_oads", "sum"), with_oads=("any_oads", "sum")).reset_index()
    g = g.merge(N.reset_index(), on=["year", lv], how="inner")
    g["pct_papers"] = 100 * g.with_oads / g.papers
    g["per_paper"] = g.oads / g.papers
    g = g[g.papers >= 200]
    g.rename(columns={lv: "discipline"}).assign(level=lv).to_csv(f"{D}/v3_practice_lines_{lv}.csv", index=False)
    for meas, ylab, fmtv in [("pct_papers", "% of all arXiv papers with ≥ 1 OADS-URL", lambda x: f"{x:.0f}%"),
                             ("per_paper", "OADS-URLs per arXiv paper", lambda x: f"{x:.2f}")]:
        ncol = 6 if lv == "field" else 4
        nrow = int(np.ceil(len(order) / ncol))
        fig, axes = plt.subplots(nrow, ncol, figsize=(21, 3.3 * nrow + 1.0) if lv == "field" else (14, 8.4), sharex=True, sharey=True)
        top = g[g.discipline.isin(order) if "discipline" in g else g[lv].isin(order)][meas].max() if False else g[g[lv].isin(order)][meas].max()
        for ax, dname in zip(axes.flat, order):
            for sc in ["merged", "xml", "md"]:
                h_ = g[(g.scope == sc) & (g[lv] == dname)].sort_values("year")
                st = dict(SCOPE_STYLE[sc]); st["lw"] = 2.4 if sc == "merged" else 1.3
                ax.plot(h_.year, h_[meas], label=SCOPE_NAME[sc], **st)
            m = g[(g.scope == "merged") & (g[lv] == dname)].set_index("year")[meas]
            y0 = 2010 if 2010 in m.index else int(m.index.min())
            ax.set_title(f"{NICE.get(dname, dname)}".replace("Astrophysics, Gravitation & Cosmology", "Astrophysics, Grav. & Cosm.").replace("Condensed Matter & Materials Physics", "Condensed Matter & Mat. Phys."), fontsize=14 if lv == "group" else 12)
            ax.annotate(f"{fmtv(m.loc[y0])} ({y0}) → {fmtv(m.loc[LY])} ({LY})", (0.03, 0.93), xycoords="axes fraction", va="top",
                        fontsize=12 if lv == "group" else 10.5, color=INK2)
            if meas == "pct_papers":
                ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:g}%"))
            ax.set_xlim(1996, LY + 1)
            ax.set_xticks([2000, 2010, 2020])
            ax.tick_params(labelbottom=True, labelsize=12)   # year labels on every panel, not only the bottom row
        for ax in axes.flat[len(order):]:
            ax.axis("off")
        axes[0, 0].set_ylim(0, top * 1.22)
        for ax in axes[:, 0]:
            ax.set_ylabel(ylab if nrow == 1 else "", fontsize=11)
        for ax in axes[-1, :]:
            ax.set_xlabel("Publication year", fontsize=12)
        fig.text(0.005, 0.5, ylab, rotation=90, va="center", fontsize=12, color=INK2)
        h, l = axes[0, 0].get_legend_handles_labels()
        fig.legend(h, l, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.0), fontsize=12)
        fig.subplots_adjust(top=0.86 if lv == "group" else 0.84, left=0.07 if lv == "group" else 0.05, hspace=0.45)
        save(fig, f"{D}/v3_practice_{meas}_{lv}.png")

# ---------- where citation links come from, by format only ----------
cc = pd.read_csv(f"{OUT}/cite_context/cite_context_all_years.csv")
s = cc.groupby("format")[["cite", "url_in_sentence", "id_only", "neither", "md_link_text_url", "text_then_paren_url",
                          "visible_arxiv_id", "visible_doi", "visible_url_only"]].sum()
fig, axes = plt.subplots(1, 2, figsize=(15, 4.2), gridspec_kw={"width_ratios": [1, 1]})
ax = axes[0]
cat = [("url_in_sentence", "URL appears in the sentence", "#2a78d6"),
       ("id_only", "URL not in the sentence; its DOI / arXiv ID is", "#eda100"),
       ("neither", "neither the URL nor its DOI / arXiv ID in the sentence", "#c3c2b7")]
rows_ = [("XML", "xml"), ("MD", "md")]
yy = np.arange(len(rows_))[::-1]
left = np.zeros(len(rows_))
for k, lab, col in cat:
    v = np.array([100 * s.loc[f, k] / s.loc[f, "cite"] for _, f in rows_])
    ax.barh(yy, v, left=left, color=col, height=0.55, label=lab, edgecolor="#fcfcfb")
    for yv, lv_, vv in zip(yy, left, v):
        if vv >= 6:
            ax.annotate(f"{vv:.0f}%", (lv_ + vv / 2, yv), ha="center", va="center", fontsize=12,
                        color="#ffffff" if col == "#2a78d6" else INK, gid="inbar")
    left += v
ax.set_yticks(yy, [r[0] for r in rows_], fontsize=13); ax.set_xlim(0, 100); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_title("XML and MD", fontsize=13)
ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.2), fontsize=11, ncol=1)
ax.set_xlabel("% of citation-link mentions", fontsize=11.5)
ax = axes[1]
cat2 = [("text_then_paren_url", "link text, then (URL)", "#1baf7a"), ("md_link_text_url", "[link text](URL)", "#6250d6"), ("visible_url_only", "URL alone, no link text", "#c3c2b7")]
v1 = [100 * s.loc["md", k] / s.loc["md", "cite"] for k, _, _ in cat2]
left = 0
for (k, lab, col), vv in zip(cat2, v1):
    ax.barh([0], [vv], left=[left], color=col, height=0.45, label=lab, edgecolor="#fcfcfb")
    if vv >= 6:
        ax.annotate(f"{vv:.0f}%", (left + vv / 2, 0), ha="center", va="center", fontsize=12, color="#ffffff", gid="inbar")
    left += vv
ax.set_yticks([0], ["MD"], fontsize=13); ax.set_xlim(0, 100); ax.set_ylim(-0.7, 0.7); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_title("MD only: how the URL is written in the sentence", fontsize=13)
_a, _d = 100*s.loc['md','visible_arxiv_id']/s.loc['md','cite'], 100*s.loc['md','visible_doi']/s.loc['md','cite']
ax.annotate(f"40 characters before the URL contain an arXiv ID {_a:.0f}%, a DOI {_d:.0f}%, neither {100-_a-_d:.0f}%",
            (0.0, -0.55), xycoords=("axes fraction", "data"), fontsize=11, color=INK2)
ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.2), fontsize=11, ncol=1)
ax.set_xlabel("% of MD citation-link mentions", fontsize=11.5)
fig.subplots_adjust(bottom=0.36, wspace=0.25)
save(fig, f"{D}/v3_cite_where_from.png")
print("ok")
