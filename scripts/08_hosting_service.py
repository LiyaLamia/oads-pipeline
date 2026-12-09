"""
08 - Hosting service (RQ6): where do OADS-URLs point, and how has that changed?

Each URL gets a service (GitHub, GitHub Pages, Zenodo, CDS Strasbourg ...) and a
service type (Code hosting, Project pages & web apps, Research data repository ...)
from the curated maps domain_map.csv and doi_prefixes.csv, then rules for the tail
(self-hosted Git; .edu / .ac.* / uni-* -> Institutional; .gov / .mil / .int ->
Government & national lab). Matching order and the full type list are in common.py.
Every URL records how it was mapped, so coverage is reported (mapping_coverage.csv).

Counting unit: a URL occurrence in a paper (same URL twice in a paper = once).
Results are given for all OADS-URLs together and for each OADS class.

Outputs (analysis_out/08_hosting_service/):
  service_types_by_class.csv     URLs and % per service type, per class and All OADS
  top_services_by_class.csv      top 30 services per class and All OADS
  service_types_by_year.csv      % per service type per year, per class and All OADS
  github_granularity.csv         github.com URLs: repository root / inside repo / user-org page
  persistent_by_year.csv         % of URLs that are DOI / Handle links or on a research data repository
  mapping_coverage.csv           share of URLs mapped by curated host / domain / DOI prefix, rule, or not mapped
  unmapped_top_domains.csv       top 200 domains left as "Other website" (candidates for domain_map.csv)
  fig12a_service_types_by_year.png   service types over time, All OADS
  fig12b_service_types_by_class.png  % of each OADS class's URLs per service type
  fig12c_persistent_by_year.png      persistent links over time, per class
  fig12d_all_service_types.png       all service types, All OADS (fig12a/b show the 7 largest)
"""
import os

import matplotlib.pyplot as plt
import pandas as pd

import common as C

out = C.out_dir("08_hosting_service")
data = C.load_data(with_discipline=False)
oads = data[data["cls"].isin(C.OADS_CLASSES)].drop_duplicates(["paper_id", "url", "cls"]).copy()
oads["cls"] = oads["cls"].astype(str)
oads = oads.join(C.classify_urls(oads["url"]))
both = pd.concat([oads.assign(scope=oads["cls"]), oads.assign(scope="All OADS")])
SCOPES = ["All OADS"] + C.OADS_CLASSES


def shares(df, keys, col):
    t = df.groupby(keys + [col]).size().rename("urls").reset_index()
    t["%"] = (t["urls"] / t.groupby(keys)["urls"].transform("sum") * 100).round(2)
    return t


st = shares(both, ["scope"], "service_type")
st.pivot(index="service_type", columns="scope", values="%").reindex(C.SERVICE_TYPES)[SCOPES].fillna(0) \
  .join(st.pivot(index="service_type", columns="scope", values="urls")[SCOPES].add_suffix(" (urls)")) \
  .to_csv(os.path.join(out, "service_types_by_class.csv"))

sv = shares(both, ["scope"], "service")
sv = sv.merge(oads.drop_duplicates("service")[["service", "service_type"]], on="service", how="left")
sv.sort_values(["scope", "urls"], ascending=[True, False]).groupby("scope").head(30) \
  .to_csv(os.path.join(out, "top_services_by_class.csv"), index=False)

sty = shares(both, ["scope", "year"], "service_type")
sty.to_csv(os.path.join(out, "service_types_by_year.csv"), index=False)

gh = both[both["host"] == "github.com"].copy()
gh["granularity"] = gh["url"].map(C.github_granularity)
shares(gh, ["scope"], "granularity").to_csv(os.path.join(out, "github_granularity.csv"), index=False)

both["persistent"] = both["host"].isin(["doi.org", "dx.doi.org", "hdl.handle.net"]) | \
    (both["service_type"] == "Research data repository")
pers = (both.groupby(["year", "scope"])["persistent"].mean() * 100).round(2).unstack()[SCOPES]
pers.to_csv(os.path.join(out, "persistent_by_year.csv"))

cov = shares(both, ["scope"], "mapped_by").pivot(index="scope", columns="mapped_by", values="%").reindex(SCOPES)
cov.to_csv(os.path.join(out, "mapping_coverage.csv"))

un = oads[oads["mapped_by"] == "not mapped"].groupby("domain") \
    .agg(urls=("url", "size"), papers=("paper_id", "nunique"), example=("url", "first")) \
    .sort_values("urls", ascending=False).head(200)
un.to_csv(os.path.join(out, "unmapped_top_domains.csv"))

# figures
years = C.plot_years(sorted(data["year"].unique()), C.year_totals(data))
SHOWN = [t for t in C.TYPE_COLORS if t != "All other types"]   # the 7 largest types, fixed colors
a = sty[sty["scope"] == "All OADS"].pivot(index="year", columns="service_type", values="%").fillna(0).reindex(years)
a = a.reindex(columns=SHOWN, fill_value=0).assign(**{"All other types": 100 - a.reindex(columns=SHOWN, fill_value=0).sum(axis=1)})
C.line_chart(a, "Where OADS-URLs point: service types, arXiv (XML)", "% of OADS-URLs",
             os.path.join(out, "fig12a_service_types_by_year.png"), colors=C.TYPE_COLORS)

p = st.pivot(index="scope", columns="service_type", values="%").fillna(0).reindex(SCOPES)
p = p.reindex(columns=SHOWN, fill_value=0)
p = p.assign(**{"All other types": 100 - p.sum(axis=1)})
fig, ax = plt.subplots(figsize=C.figsize("bars", (11, 5.5)))
left = pd.Series(0.0, index=p.index)
for col, color in zip(p.columns, [C.TYPE_COLORS[c] for c in p.columns]):
    ax.barh(p.index[::-1], p[col][::-1], left=left[::-1], color=color, label=col,
            edgecolor="white", linewidth=1.5, height=0.65)
    left += p[col]
ax.set_xlim(0, 100)
C.style(ax, "Service types by OADS class, arXiv (XML), all years", "", xlabel="% of the class's URLs")
ax.grid(axis="y", visible=False)
ax.grid(axis="x", color=C.GRID, linewidth=0.8)
ax.legend(fontsize=C.fs(8.5), frameon=False, loc="upper center", ncol=4, bbox_to_anchor=(0.45, -0.3 if C.SLIDES else -0.13))
fig.tight_layout()
fig.savefig(os.path.join(out, "fig12b_service_types_by_class.png"), **C.SAVE_KW)
plt.close(fig)

allt = st[st["scope"] == "All OADS"].set_index("service_type").sort_values("%")
fig, ax = plt.subplots(figsize=(10, 7))
ax.barh(allt.index, allt["%"], color=C.COLORS[0], height=0.65)
for i, (v, k) in enumerate(zip(allt["%"], allt["urls"])):
    ax.text(v + 0.4, i, f"{v:.2f}%  ({int(k):,})", va="center", fontsize=8.5, color=C.INK_2)
ax.set_xlim(0, allt["%"].max() * 1.25)
C.style(ax, f"All {len(allt)} service types, OADS-URLs, arXiv (XML)", "",
        xlabel="% of OADS-URLs (URL occurrences in papers)")
ax.grid(axis="y", visible=False)
ax.grid(axis="x", color=C.GRID, linewidth=0.8)
fig.tight_layout()
fig.savefig(os.path.join(out, "fig12d_all_service_types.png"), dpi=200)
plt.close(fig)

C.line_chart(pers.reindex(years)[C.OADS_CLASSES],
             "OADS-URLs with a persistent identifier or on a research data repository",
             "% of URLs in the class", os.path.join(out, "fig12c_persistent_by_year.png"),
             note="Persistent = DOI or Handle link, or a research data repository (Zenodo, Figshare, Dryad, OSF, Dataverse ...).")

print(cov.round(1).to_string())
print(p.round(1).to_string())
print(f"\nOutputs in {out}/")
