"""
07 - Document location (RQ5): distribution of classified URLs per document location.

Locations: body (main text), footnote, references. The current classifier output has only
`main_text` and `references` (footnote URLs are inside main_text); a `footnote` value is
picked up automatically once the extraction step keeps it.

For every location, the same two fractions as script 01:
  Fraction of All URLs  = Class Count / Total Extracted URL Count in that location * 100
  Fraction of OADS-URLs = Class Count / Total OADS-URL Count in that location * 100
and, across locations, where each class sits:
  % of the class in this location = Class Count in location / Class Count overall * 100

Outputs (analysis_out/07_location/):
  distribution_by_location.csv        per location: Count and both fractions per class
  class_by_location.csv               per class: count and % in each location
  distribution_by_location_year.csv   per location x year: Count and both fractions per class
  fig11a_fraction_of_oads_urls_by_location.png   Fraction of OADS-URLs for each class, per location (all years)
  fig11b_fraction_of_all_urls_by_location.png    Fraction of All URLs that are OADS-URLs, per location and year
  fig11c_class_in_references_by_year.png         % of each OADS class's URLs that are in the references, per year
"""
import os

import matplotlib.pyplot as plt
import pandas as pd

import common as C

out = C.out_dir("07_location")
data = C.load_data(with_discipline=False)
NAMES = {"main_text": "Body", "footnote": "Footnote", "references": "References"}
data["loc"] = data["location"].astype(str).map(NAMES).fillna(data["location"].astype(str))
LOCS = [n for n in ["Body", "Footnote", "References"] if n in set(data["loc"])]
if "Footnote" not in LOCS:
    print("NOTE: no footnote location in the classifier output; footnote URLs are counted in Body.")

t = C.distribution_by(data, "loc").rename(columns={"loc": "location"})
t["location"] = pd.Categorical(t["location"], LOCS, ordered=True)
t.sort_values(["location"], kind="stable").to_csv(os.path.join(out, "distribution_by_location.csv"), index=False)

ct = pd.crosstab(data["cls"].astype(str), data["loc"]).reindex(index=C.CLASS_ORDER, columns=LOCS, fill_value=0)
ct.loc["OADS-URLs (all OADS classes)"] = ct.loc[C.OADS_CLASSES].sum()
ct["Total"] = ct.sum(axis=1)
for l in LOCS:
    ct[f"% in {l}"] = (ct[l] / ct["Total"] * 100).round(2)
ct.to_csv(os.path.join(out, "class_by_location.csv"))

ty = C.distribution_by(data.assign(key=data["loc"] + "|" + data["year"].astype(str)), "key")
ty[["location", "year"]] = ty["key"].str.split("|", expand=True)
ty["year"] = ty["year"].astype(int)
ty.drop(columns="key")[["location", "year", "Class", "Count", "Fraction of All URLs (%)",
                        "Fraction of OADS-URLs (%)"]].to_csv(
    os.path.join(out, "distribution_by_location_year.csv"), index=False)

# fig a: OADS mix per location (stacked bars, one per location + all locations)
mix = t[t["Class"].isin(C.OADS_CLASSES)].pivot(index="location", columns="Class",
                                                values="Fraction of OADS-URLs (%)")[C.OADS_CLASSES]
allmix = C.distribution(data["cls"].value_counts()).set_index("Class").loc[C.OADS_CLASSES, "Fraction of OADS-URLs (%)"]
mix.loc["All locations"] = allmix.values
oads_n = t[t["Class"] == "OADS-URLs (all OADS classes)"].set_index("location")["Count"]
fig, ax = plt.subplots(figsize=(11, 1.0 * len(mix) + 2.2))
left = pd.Series(0.0, index=mix.index)
for cls, color in zip(C.OADS_CLASSES, C.COLORS):
    ax.barh(mix.index[::-1].astype(str), mix[cls][::-1], left=left[::-1], color=color, label=cls,
            edgecolor="white", linewidth=1.5, height=0.6)
    for y, (v, l) in enumerate(zip(mix[cls][::-1], left[::-1])):
        if v >= 4:
            ax.text(l + v / 2, y, f"{v:.1f}", ha="center", va="center", fontsize=8.5, color="white")
    left += mix[cls]
ax.set_yticks(range(len(mix)))
ax.set_yticklabels([f"{l}  (n={int(oads_n.get(l, sum(oads_n))):,})" for l in mix.index[::-1].astype(str)])
ax.set_xlim(0, 100)
C.style(ax, "Fraction of OADS-URLs for each class, by document location, arXiv (XML)", "",
        xlabel="Fraction of OADS-URLs in the location (%)")
ax.grid(axis="y", visible=False)
ax.grid(axis="x", color=C.GRID, linewidth=0.8)
ax.legend(fontsize=9, frameon=False, loc="upper center", ncol=3, bbox_to_anchor=(0.45, -0.25))
note = "n = OADS-URLs in the location. All years (1992–2024)."
if "Footnote" not in LOCS:
    note += " No footnote label in the classifier output: footnote URLs are counted in Body."
fig.tight_layout(rect=(0, C.footnote(fig, note, 0.05), 1, 1))
fig.savefig(os.path.join(out, "fig11a_fraction_of_oads_urls_by_location.png"), dpi=200)
plt.close(fig)

# fig b: OADS-URLs as % of all URLs, per location over time
years = C.plot_years(sorted(data["year"].unique()), C.year_totals(data))
share = ty[ty["Class"] == "OADS-URLs (all OADS classes)"].pivot(index="year", columns="location",
                                                                  values="Fraction of All URLs (%)")
C.line_chart(share.reindex(years)[LOCS], "Fraction of All URLs that are OADS-URLs, by document location",
             "Fraction of All URLs in the location (%)",
             os.path.join(out, "fig11b_fraction_of_all_urls_by_location.png"),
             note="" if "Footnote" in LOCS else "Footnote URLs are counted in Body.")

# fig c: where each OADS class sits over time (% in references)
cy = data[data["cls"].isin(C.OADS_CLASSES)].groupby(["year", "cls"], observed=True)["loc"] \
    .apply(lambda s: (s == "References").mean() * 100).unstack()[C.OADS_CLASSES]
C.line_chart(cy.reindex(years).round(2), "Percentage of each OADS class's URLs that are in the references",
             "% of the class's URLs in References", os.path.join(out, "fig11c_class_in_references_by_year.png"))

print(t[t["Class"].isin(C.OADS_CLASSES + ["OADS-URLs (all OADS classes)", "Total"])].to_string(index=False))
print(ct[[f"% in {l}" for l in LOCS]].to_string())
print(f"\nOutputs in {out}/")
