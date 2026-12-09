"""
04 - Dataset vs software per paper (RQ4).

Each paper with URLs is put in one group, separately for
  (a) sharing: author-provided dataset / software URLs, and
  (b) any OADS: author-provided + third-party dataset / software URLs:
      neither, dataset only, software only, both.
Also: does sharing software go with sharing data? Odds ratio per year
(OR > 1 = papers that share software are more likely to also share data).

Outputs (analysis_out/04_dataset_vs_software/):
  groups_by_year.csv          per year and scope: papers and % in each group
  cooccurrence_by_year.csv    2x2 counts and odds ratio (sharing scope)
  fig7_sharing_groups.png     % of papers: dataset only / software only / both (sharing)
  fig8_oads_groups.png        same for any OADS-URL
"""
import os

import numpy as np
import pandas as pd

import common as C

out = C.out_dir("04_dataset_vs_software")
data = C.load_data(with_discipline=False)
papers = C.paper_table(data)

SCOPES = {
    "sharing": (["Author-provided dataset"], ["Author-provided software"]),
    "any OADS": (C.DATASET, C.SOFTWARE),
}
GROUPS = ["Dataset only", "Software only", "Both", "Neither"]

rows = []
for scope, (dcols, scols) in SCOPES.items():
    has_d = papers[dcols].sum(axis=1) > 0
    has_s = papers[scols].sum(axis=1) > 0
    grp = np.select([has_d & ~has_s, ~has_d & has_s, has_d & has_s], GROUPS[:3], "Neither")
    papers[f"group ({scope})"] = grp
    ct = pd.crosstab(papers["year"], papers[f"group ({scope})"]).reindex(columns=GROUPS, fill_value=0)
    for year, r in ct.iterrows():
        total = r.sum()
        for g in GROUPS:
            rows.append({"scope": scope, "year": year, "group": g, "papers": int(r[g]),
                         "% of papers with URLs": round(r[g] / total * 100, 2)})
groups = pd.DataFrame(rows)
groups.to_csv(os.path.join(out, "groups_by_year.csv"), index=False)

# co-occurrence (sharing scope), Haldane correction for zero cells
d = papers["Author-provided dataset"] > 0
s = papers["Author-provided software"] > 0
co = pd.DataFrame({
    "both": (d & s).groupby(papers["year"]).sum(),
    "dataset_only": (d & ~s).groupby(papers["year"]).sum(),
    "software_only": (~d & s).groupby(papers["year"]).sum(),
    "neither": (~d & ~s).groupby(papers["year"]).sum(),
})
co["odds_ratio"] = (((co["both"] + .5) * (co["neither"] + .5)) /
                    ((co["dataset_only"] + .5) * (co["software_only"] + .5))).round(2)
co.to_csv(os.path.join(out, "cooccurrence_by_year.csv"))

years = C.plot_years(sorted(papers["year"].unique()), C.year_totals(data))
for scope, fname, title in [("sharing", "fig7_sharing_groups.png", "Papers sharing datasets vs software"),
                            ("any OADS", "fig8_oads_groups.png", "Papers linking to datasets vs software (any OADS)")]:
    piv = (groups[(groups["scope"] == scope) & groups["group"].isin(GROUPS[:3])]
           .pivot(index="year", columns="group", values="% of papers with URLs")
           .reindex(years)[GROUPS[:3]])
    C.line_chart(piv, f"{title}, arXiv (XML)", "% of papers with URLs", os.path.join(out, fname))

show = groups[(groups["scope"] == "sharing") & groups["year"].isin([2000, 2010, 2015, 2020, 2023])]
print(show.pivot(index="year", columns="group", values="% of papers with URLs")[GROUPS].to_string())
print(co.loc[[y for y in (2000, 2010, 2015, 2020, 2023) if y in co.index], ["odds_ratio"]].T.to_string())
print(f"\nOutputs in {out}/")
