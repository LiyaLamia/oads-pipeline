"""Part C of the deck: where citation links come from (whole corpus) and field volume vs practice (Computer Science).
Inputs: cite_context_all_years.csv (all 33 years, MD and XML), examples_10.csv, arXiv snapshot counts, cells.parquet."""
import json
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/deck"
cc = pd.read_csv(f"{OUT}/cite_context/cite_context_all_years.csv")
FC = {"md": "#1baf7a", "xml": "#eb6834"}
FN = {"md": "MD", "xml": "XML"}
spec = []

# C1: citation links as % of kept mentions, by year
y = cc.groupby(["format", "year"])[["kept", "cite"]].sum()
y["pct"] = 100 * y.cite / y.kept
fig, ax = plt.subplots(figsize=(11, 4.8))
ends = []
for f in ["md", "xml"]:
    g = y.loc[f]
    g = g[g.kept >= 1000]
    full, part = g[g.index <= LAST_YEAR], g[g.index > LAST_YEAR]
    ax.plot(full.index, full.pct, color=FC[f], lw=2.2, label=FN[f])
    ax.plot(part.index, part.pct, marker="o", ms=5, mfc="#fcfcfb", mec=FC[f], ls="none")
    ends.append((float(full.pct.iloc[-1]), f))
ax.set_ylim(0, 100); pct_axis(ax); ax.set_xlim(1992, LAST_YEAR + 3)
end_labels(ax, ends, LAST_YEAR, lambda v: f"{v:.1f}%")
ax.set_xlabel("Publication year"); ax.set_ylabel("Citation links as % of kept URL mentions")
ax.legend(loc="center left", bbox_to_anchor=(0.0, 0.55))
fig.subplots_adjust(bottom=0.14)
save(fig, f"{D}/c1_cite_share_by_year.png")
tot = cc.groupby("format")[["kept", "cite"]].sum()
spec.append(dict(title="Citation links: how many of the URLs they are, by year",
                 subtitle="Citation link = link to another scholarly paper (arXiv, DOI, NASA ADS, publisher article page), from common.publisher_info(); kept in the data, only flagged",
                 image=f"{D}/c1_cite_share_by_year.png", layout="side",
                 notes=[f"All years: MD **{100*tot.loc['md','cite']/tot.loc['md','kept']:.1f}%** of {int(tot.loc['md','kept']):,} kept mentions; "
                        f"XML **{100*tot.loc['xml','cite']/tot.loc['xml','kept']:.1f}%** of {int(tot.loc['xml','kept']):,}.",
                        "MD has them in every year; in XML their share grows over time.",
                        "Whole corpus: all 33 years, all papers. Hollow marker: 2024 (partial year)."]))

# C2: where the URL comes from (target sentence) and how MD writes it
s = cc.groupby(["format", "location"])[["cite", "url_in_sentence", "id_only", "neither", "md_link_text_url", "text_then_paren_url",
                                        "visible_arxiv_id", "visible_doi", "ref_like"]].sum()
s = s[s.cite >= 10000]
rows = [("XML, references", ("xml", "references")), ("XML, main text", ("xml", "main_text")),
        ("MD, references", ("md", "references")), ("MD, main text", ("md", "main_text"))]
fig, axes = plt.subplots(1, 2, figsize=(15, 4.6))
ax = axes[0]
cat = [("url_in_sentence", "URL as written is in the target sentence", "#2a78d6"),
       ("id_only", "only the DOI / arXiv ID is in the sentence", "#eda100"),
       ("neither", "neither URL nor DOI / arXiv ID in the sentence", "#c3c2b7")]
yy = np.arange(len(rows))[::-1]
left = np.zeros(len(rows))
for k, lab, col in cat:
    v = np.array([100 * s.loc[i, k] / s.loc[i, "cite"] for _, i in rows])
    ax.barh(yy, v, left=left, color=col, height=0.62, label=lab, edgecolor="#fcfcfb")
    for yv, lv, vv in zip(yy, left, v):
        if vv >= 6:
            ax.annotate(f"{vv:.0f}%", (lv + vv / 2, yv), ha="center", va="center", fontsize=9, color="#ffffff" if col != "#eda100" and col != "#c3c2b7" else INK, gid="inbar")
    left += v
ax.set_yticks(yy, [r[0] for r in rows]); ax.set_xlim(0, 100); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_title("Is the URL in the text the classifier sees?", fontsize=11.5)
ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.22), fontsize=9, ncol=1)
ax.set_xlabel("% of citation-link mentions")
ax = axes[1]
cat2 = [("text_then_paren_url", "written as  text (URL)", "#1baf7a"), ("md_link_text_url", "written as  [text](URL)", "#6250d6")]
rows2 = rows[2:]
yy2 = np.arange(len(rows2))[::-1]
left = np.zeros(len(rows2))
for k, lab, col in cat2:
    v = np.array([100 * s.loc[i, k] / s.loc[i, "cite"] for _, i in rows2])
    ax.barh(yy2, v, left=left, color=col, height=0.5, label=lab, edgecolor="#fcfcfb")
    for yv, lv, vv in zip(yy2, left, v):
        ax.annotate(f"{vv:.0f}%", (lv + vv / 2, yv), ha="center", va="center", fontsize=9, color="#ffffff", gid="inbar")
    left += v
for yv, (_, i) in zip(yy2, rows2):
    ax.annotate(f"next to it: arXiv ID {100*s.loc[i,'visible_arxiv_id']/s.loc[i,'cite']:.0f}%, DOI {100*s.loc[i,'visible_doi']/s.loc[i,'cite']:.0f}%",
                (100, yv), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8.5, color=INK2)
ax.set_yticks(yy2, [r[0] for r in rows2]); ax.set_xlim(0, 100); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_title("How MD writes the citation link", fontsize=11.5)
ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.22), fontsize=9, ncol=2)
ax.set_xlabel("% of MD citation-link mentions")
fig.subplots_adjust(bottom=0.38, wspace=0.45, right=0.86)
save(fig, f"{D}/c2_where_from.png")
spec.append(dict(title="Where citation links come from",
                 subtitle="Whole corpus, all 33 years; the target sentence is the context EnSU classifies",
                 image=f"{D}/c2_where_from.png", layout="below",
                 notes=["XML: in most cases the target sentence is the reference entry; the URL appears in it for only "
                        f"**{100*cc[cc.format=='xml'].url_in_sentence.sum()/cc[cc.format=='xml'].cite.sum():.1f}%**.",
                        "MD: the URL appears in the target sentence. "
                        f"EnSU predicts General URL for **{100*cc[cc.format=='md'].label_general.sum()/cc[cc.format=='md'].cite.sum():.1f}%** (MD) and "
                        f"**{100*cc[cc.format=='xml'].label_general.sum()/cc[cc.format=='xml'].cite.sum():.1f}%** (XML)."]))

# C3: MD location labels
fig, ax = plt.subplots(figsize=(11, 4.4))
lab3 = [("MD, labelled main text", ("md", "main_text")), ("MD, labelled references", ("md", "references")), ("XML, labelled references", ("xml", "references"))]
v = [100 * s.loc[i, "ref_like"] / s.loc[i, "cite"] for _, i in lab3]
n = [int(s.loc[i, "cite"]) for _, i in lab3]
yy = np.arange(len(lab3))[::-1]
ax.barh(yy, v, color=["#1baf7a", "#1baf7a", "#eb6834"], height=0.55)
for yv, vv, nn in zip(yy, v, n):
    ax.annotate(f"{vv:.1f}%  of {nn:,}", (vv, yv), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9.5, color=INK2)
ax.set_yticks(yy, [l[0] for l in lab3]); ax.set_xlim(0, 115); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%" if v <= 100 else ""))
ax.set_xlabel("% of citation-link mentions whose target sentence looks like a reference entry")
fig.subplots_adjust(bottom=0.2, left=0.22)
save(fig, f"{D}/c3_md_location.png")
spec.append(dict(title="MD's location labels: many \"main text\" links sit in the reference list",
                 subtitle="Reference entry = target sentence with ≥ 3 of: et al., a year, volume and page, arXiv/DOI, initials + surname, a journal word (rule, not hand-checked)",
                 image=f"{D}/c3_md_location.png", layout="side",
                 notes=[f"**{v[0]:.1f}%** of MD citation links labelled main text look like reference entries.",
                        "So MD and merged overstate URLs in the body (RQ1.4 location, RQ1.2 body-only).",
                        "XML's GROBID reference strings are parsed (no \"et al.\", no commas), so the rule rarely fires there: low % in XML does not mean body text."]))

# C4: field volume vs practice (Computer Science), merged
from paths import SCRIPTS, META
fm = pd.read_csv(SCRIPTS + "/field_map.csv")
ac = pd.read_csv(META + "/arxiv_paper_counts.csv")
ac["field"] = ac.archive.map(dict(zip(fm.archive, fm.field)))
N = ac[ac.year.between(1996, LAST_YEAR)].groupby(["year", "group"]).papers.sum().unstack().fillna(0)
cells = pd.read_parquet(f"{OUT}/cells.parquet")
O = cells[(cells.scope == "merged") & (cells.cls != "General URL") & cells.year.between(1996, LAST_YEAR)].groupby(["year", "group"]).pairs.sum().unstack().reindex(columns=N.columns).fillna(0)
r10 = (O.loc[2010] / N.loc[2010].replace(0, np.nan)).fillna(O.loc[2010].sum() / N.loc[2010].sum())
cf = N.mul(r10, axis=1)
f = "Computer Science"
share_p = 100 * N[f] / N.sum(1); share_o = 100 * O[f] / O.sum(1); share_cf = 100 * cf[f] / cf.sum(1)
pd.DataFrame({"cs_pct_of_all_arxiv_papers": share_p, "cs_pct_of_oads_urls": share_o, "cs_pct_if_2010_rates": share_cf}).round(2).to_csv(f"{D}/c4_cs_volume_vs_practice.csv")
fig, axes = plt.subplots(1, 2, figsize=(15, 4.9))
ax = axes[0]
for ser, lab, col, ls in [(share_o, "CS as % of OADS-URLs (actual)", "#2a78d6", "-"),
                          (share_cf, "CS as % of OADS-URLs if every arXiv group kept its 2010 rate per paper", "#2a78d6", ":"),
                          (share_p, "CS as % of all arXiv papers", "#52514e", "--")]:
    ax.plot(ser.index, ser, color=col, ls=ls, lw=2.2, label=lab)
ax.set_ylim(0, 75); pct_axis(ax); ax.set_xlabel("Publication year"); ax.legend(fontsize=8.5, loc="upper left")
ax.set_title("Computer Science: volume vs practice (XML + MD merged)", fontsize=11.5)
ax = axes[1]
R = (O / N.replace(0, np.nan))
show = GROUPS
CL = ["#e34948", "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]
ends = []
for fld, col in zip(show, CL):
    g = R[fld][N[fld] >= 200].dropna()
    ax.plot(g.index, g, color=col, lw=1.8, label=SHORT.get(fld, fld))
ax.set_ylim(bottom=0); ax.set_xlabel("Publication year"); ax.set_ylabel("OADS-URLs per arXiv paper")
ax.legend(fontsize=8, ncol=2, loc="upper left")
ax.set_title("OADS-URLs per paper published, by arXiv group (all arXiv papers)", fontsize=11.5)
fig.subplots_adjust(bottom=0.14, wspace=0.25)
save(fig, f"{D}/c4_cs_volume_vs_practice.png")
spec.append(dict(title="Which fields the OADS-URLs come from: volume or practice?",
                 subtitle="Papers per field = all arXiv papers (snapshot 2026-11-08, primary category; the corpus has 98–100% of them except 2000, 2001, 2024). Preliminary.",
                 image=f"{D}/c4_cs_volume_vs_practice.png", layout="below",
                 notes=[f"CS: **{share_p.loc[2010]:.1f}% → {share_p.loc[LAST_YEAR]:.1f}%** of papers and **{share_o.loc[2010]:.1f}% → {share_o.loc[LAST_YEAR]:.1f}%** of OADS-URLs (2010 → {LAST_YEAR}); "
                        f"with every field's 2010 rate it would be **{share_cf.loc[LAST_YEAR]:.1f}%**: the rise is mostly more CS papers.",
                        "OADS-URLs per paper rose in every field; the practice change is shown by these rates, not by the composition."]))


# C5/C6: which disciplines increased the practice: all arXiv papers as denominator, base year = 2010 or the first year with >= 200 papers
docs = pd.read_parquet(f"{OUT}/docs.parquet")
docs["any_oads"] = docs[[c for c in docs.columns if c.startswith("has_")]].any(axis=1)
SC = ["merged", "xml", "md"]
for lv, lvname, order0 in [("field", "research field", None), ("group", "arXiv group", GROUPS)]:
    col = "field" if lv == "field" else "group"
    Nl = ac.groupby(["year", col]).papers.sum() if lv == "field" else ac.groupby(["year", "group"]).papers.sum()
    res = []
    for sc in SC:
        g = docs[docs.scope == sc].groupby(["year", lv]).agg(oads=("n_oads", "sum"), any_=("any_oads", "sum"))
        g = g.join(Nl.rename("papers"), how="inner")
        g = g[g.index.get_level_values(1) != "unknown"]
        for fld, h in g.groupby(level=1):
            h = h.droplevel(1)
            ok = h[h.papers >= 200]
            if not len(ok) or LAST_YEAR not in ok.index:
                continue
            y0 = max(2010, int(ok.index.min()))
            res.append(dict(scope=sc, discipline=fld, base_year=y0, papers_base=int(h.loc[y0, "papers"]), papers_2023=int(h.loc[LAST_YEAR, "papers"]),
                            pct_base=100 * h.loc[y0, "any_"] / h.loc[y0, "papers"], pct_2023=100 * h.loc[LAST_YEAR, "any_"] / h.loc[LAST_YEAR, "papers"],
                            per_paper_base=h.loc[y0, "oads"] / h.loc[y0, "papers"], per_paper_2023=h.loc[LAST_YEAR, "oads"] / h.loc[LAST_YEAR, "papers"]))
    res = pd.DataFrame(res)
    res["pct_change_pp"] = res.pct_2023 - res.pct_base
    res["per_paper_ratio"] = res.per_paper_2023 / res.per_paper_base
    res.round(3).to_csv(f"{D}/c5_practice_change_{lv}.csv", index=False)
    for meas, base_c, end_c, xl, fmtv, fname in [
            ("pct", "pct_base", "pct_2023", "% of all papers with ≥ 1 OADS-URL", lambda v: f"{v:.0f}%", "c5"),
            ("pp", "per_paper_base", "per_paper_2023", "OADS-URLs per paper published", lambda v: f"{v:.2f}", "c6")]:
        mm = res[res.scope == "merged"].set_index("discipline")
        key = "pct_change_pp" if meas == "pct" else "per_paper_2023"
        order = mm.sort_values("pct_change_pp").index.tolist()
        fig, axes = plt.subplots(1, 3, figsize=(16, 0.42 * len(order) + 1.9), sharey=True, sharex=True)
        for ax, sc in zip(axes, SC):
            d_ = res[res.scope == sc].set_index("discipline").reindex(order)
            yy = np.arange(len(order))
            ax.hlines(yy, d_[base_c], d_[end_c], color="#c3c2b7", lw=2.2, zorder=1)
            ax.scatter(d_[base_c], yy, s=34, color="#86b6ef", zorder=2, label="2010 (or first year with ≥ 200 papers)")
            ax.scatter(d_[end_c], yy, s=40, color=SCOPE_STYLE[sc]["color"] if sc != "merged" else "#1c5cab", zorder=3, label=str(LAST_YEAR))
            for yv, v in zip(yy, d_[end_c]):
                ax.annotate(fmtv(v), (v, yv), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8, color=INK2)
            ax.set_title(SCOPE_NAME[sc], fontsize=12); ax.set_xlabel(xl); ax.grid(axis="y", visible=False)
            if meas == "pct":
                ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
        axes[0].set_xlim(0, res[end_c].max() * 1.18)
        lab = [SHORT.get(x, x).replace("Astrophysics, Gravitation and Cosmology", "Astrophysics, Gravitation & Cosmology")
               .replace("Condensed Matter and Materials Physics", "Condensed Matter & Materials Physics") for x in order]
        axes[0].set_yticks(np.arange(len(order)), [l + (f"  ({int(mm.loc[o,'base_year'])})" if mm.loc[o, "base_year"] != 2010 else "") for l, o in zip(lab, order)], fontsize=9)
        h_, l_ = axes[0].get_legend_handles_labels()
        fig.legend(h_[:1] + [plt.Line2D([], [], marker="o", color="#52514e", ls="none")], [l_[0], f"{LAST_YEAR}"], loc="upper center",
                   ncol=2, bbox_to_anchor=(0.5, 0.06), fontsize=9.5)
        fig.subplots_adjust(bottom=0.24 if lv == "field" else 0.27)
        save(fig, f"{D}/{fname}_{lv}.png")
        top = mm.sort_values("pct_change_pp", ascending=False)
        if meas == "pct":
            spec.append(dict(title=f"Which {lvname}s increased the practice: % of papers with OADS-URLs",
                             subtitle=f"% of all arXiv papers in the {lvname} with ≥ 1 OADS-URL, 2010 → {LAST_YEAR} (base year in brackets if later); papers = arXiv snapshot, primary category",
                             image=f"{D}/{fname}_{lv}.png", layout="below", key=f"c5_{lv}", notes=[]))
        else:
            spec.append(dict(title=f"Which {lvname}s increased the practice: OADS-URLs per paper published",
                             subtitle=f"OADS-URLs per paper = OADS-URLs in the {lvname} / all arXiv papers in the {lvname}, 2010 → {LAST_YEAR}",
                             image=f"{D}/{fname}_{lv}.png", layout="below", key=f"c6_{lv}", notes=[]))

# examples
import os
ex = pd.read_csv(f"{OUT}/cite_context/examples_10.csv") if os.path.exists(f"{OUT}/cite_context/examples_10.csv") else pd.DataFrame(columns=["format"])
S = lambda x: x if isinstance(x, str) else ""
exr = []
for _, r in ex.iterrows():
    t = S(r.target_sentence); u = S(r.url_raw).strip(); j = t.find(u)
    tt = t if len(t) <= 230 else (("…" + t[max(0, j - 150):j + len(u) + 40] + "…") if j >= 0 else t[:230] + "…")
    exr.append({"format": r.format.upper(), "paper": f"{r.doc_id} ({r.year})", "location": r.location, "url": u, "target": tt,
                "kind": S(r.kind)})
json.dump({"partC": spec, "examples": exr}, open(f"{D}/part_c_spec.json", "w"), indent=1)
from PIL import Image
sp = json.load(open(f"{D}/part_c_spec.json"))
for s_ in sp["partC"]:
    w, h = Image.open(s_["image"]).size; s_["img_w"], s_["img_h"] = w, h
json.dump(sp, open(f"{D}/part_c_spec.json", "w"), indent=1)
print("ok", len(spec))
