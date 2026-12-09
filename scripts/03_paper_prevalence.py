"""
03 - Paper-level prevalence (RQ1): what share of papers link to at least one
OADS-URL of each kind, per year.

Unit = paper. A paper counts once no matter how many URLs of that kind it has.
Base = papers with at least one extracted URL (papers with no URLs are not in
the classifier output). If disciplines/arxiv_paper_counts.csv (script 12) is present, the same rates are
also given over ALL arXiv papers of that year.

Outputs (analysis_out/03_paper_prevalence/):
  paper_prevalence_by_year.csv   per year: papers, % with >= 1 URL of each class / group
  fig5_paper_prevalence.png      % of papers with any OADS-URL, sharing, reuse
  fig6_paper_prevalence_by_class.png   % of papers per OADS class
"""
import os

import pandas as pd

import common as C

out = C.out_dir("03_paper_prevalence")
data = C.load_data(with_discipline=False)
papers = C.paper_table(data)

groups = {
    "Any OADS-URL": C.OADS_CLASSES,
    "Sharing (author-provided dataset/software)": C.SHARING,
    "Reuse (third-party dataset/software)": C.REUSE,
    **{c: [c] for c in C.OADS_CLASSES},
}
for name, cols in groups.items():
    papers[name] = papers[cols].sum(axis=1) > 0

by_year = papers.groupby("year")
t = pd.DataFrame({"papers_with_urls": by_year.size()})
for name in groups:
    t[f"{name} (papers)"] = by_year[name].sum()
    t[f"{name} (% of papers with URLs)"] = (t[f"{name} (papers)"] / t["papers_with_urls"] * 100).round(2)

counts = C.arxiv_paper_counts()
if counts is not None:
    t["all_arxiv_papers"] = counts.groupby("year")["papers"].sum().reindex(t.index)
    t["% of arXiv papers with any URL"] = (t["papers_with_urls"] / t["all_arxiv_papers"] * 100).round(2)
    for name in groups:
        t[f"{name} (% of all arXiv papers)"] = (t[f"{name} (papers)"] / t["all_arxiv_papers"] * 100).round(2)
else:
    print("NOTE: no disciplines/arxiv_paper_counts.csv; rates are over papers with at least one URL only.")
t.to_csv(os.path.join(out, "paper_prevalence_by_year.csv"))

years = C.plot_years(t.index, C.year_totals(data))
pct = lambda names: t.loc[years, [f"{n} (% of papers with URLs)" for n in names]].set_axis(names, axis=1)
C.line_chart(pct(list(groups)[:3]), "Papers linking to datasets or software, arXiv (XML)",
             "% of papers with URLs", os.path.join(out, "fig5_paper_prevalence.png"))
C.line_chart(pct(C.OADS_CLASSES), "Papers linking to each OADS class, arXiv (XML)",
             "% of papers with URLs", os.path.join(out, "fig6_paper_prevalence_by_class.png"))

cols = ["papers_with_urls"] + [f"{n} (% of papers with URLs)" for n in list(groups)[:3]]
print(t.loc[[y for y in (1996, 2000, 2005, 2010, 2015, 2020, 2023) if y in t.index], cols].to_string())
print(f"\nOutputs in {out}/")
