"""
01 - Distribution of Classified URLs in arXiv papers (XML), overall and by year.

Fraction of All URLs  = Class Count / Total Extracted URL Count * 100
Fraction of OADS-URLs = Class Count / Total OADS-URL Count      * 100

Outputs (analysis_out/01_url_distribution/):
  table0_dataset_summary.csv (papers, URLs, unique URLs, mean/median URLs per paper, OADS counts)
  table1_overall.csv (counts and unique URLs per class), table2_by_year.csv, data_quality.csv
  fig1_fraction_of_all_urls_by_year.png    Fraction of All URLs that are OADS-URLs, per year
  fig2_fraction_of_oads_urls_by_year.png   Fraction of OADS-URLs for each class, per year
"""
import os
import shutil

import common as C

out = C.out_dir("01_url_distribution")
data = C.load_data(with_discipline=False)
shutil.copy(os.path.join(C.CACHE_DIR, "data_quality.csv"), out)

y0, y1 = data["year"].min(), data["year"].max()
t1 = C.distribution(data["cls"].value_counts())
# Unique URLs: distinct URL strings with that label. A URL can get different labels in different
# papers, so the class rows add up to slightly more than the OADS / Total rows (distinct overall).
uq = data.drop_duplicates(["url", "cls"])["cls"].value_counts()
t1["Unique URLs"] = t1["Class"].map(uq)
tot = t1["Class"] == "Total"
t1.loc[tot, "Unique URLs"] = data["url"].nunique()      # all distinct URL strings (a URL can be in two classes)
t1.loc[t1["Class"] == "OADS-URLs (all OADS classes)", "Unique URLs"] = \
    data.loc[data["cls"].isin(C.OADS_CLASSES), "url"].nunique()
t1.to_csv(os.path.join(out, "table1_overall.csv"), index=False)

# dataset summary (slide 1)
per = data.groupby("paper_id").size()
oads = data[data["cls"].isin(C.OADS_CLASSES)]
summary = {
    "papers with at least one URL": data["paper_id"].nunique(),
    "extracted URLs (mentions)": len(data),
    "unique URLs": data["url"].nunique(),
    "URLs per paper, mean": round(per.mean(), 2),
    "URLs per paper, median": float(per.median()),
    "papers with exactly 1 URL (%)": round((per == 1).mean() * 100, 2),
    "OADS-URLs (mentions)": len(oads),
    "OADS-URLs, unique": oads["url"].nunique(),
    "papers with at least one OADS-URL": oads["paper_id"].nunique(),
    "OADS-URLs per paper with URLs, mean": round(len(oads) / data["paper_id"].nunique(), 3),
    "references share of URLs (%)": round((data["location"] == "references").mean() * 100, 2),
}
import pandas as pd
pd.Series(summary).rename("value").to_csv(os.path.join(out, "table0_dataset_summary.csv"))
print(pd.Series(summary).to_string())
print(f"\nDistribution of Classified URLs in arXiv papers (XML) ({y0}-{y1})")
print(t1.to_string(index=False))

t2 = C.distribution_by(data, "year")
t2.to_csv(os.path.join(out, "table2_by_year.csv"), index=False)

years = C.plot_years(sorted(data["year"].unique()), C.year_totals(data))
t2p = t2[t2["year"].isin(years)]

s = (t2p[t2p["Class"] == "OADS-URLs (all OADS classes)"]
     .set_index("year")[["Fraction of All URLs (%)"]]
     .rename(columns={"Fraction of All URLs (%)": "OADS-URLs"}))
C.line_chart(s, "Fraction of All URLs that are OADS-URLs, by year, arXiv (XML)",
             "Fraction of All URLs that are OADS-URLs (%)",
             os.path.join(out, "fig1_fraction_of_all_urls_by_year.png"),
             note="Fraction of All URLs = OADS-URL count / Total Extracted URL count x 100.")

mix = (t2p[t2p["Class"].isin(C.OADS_CLASSES)]
       .pivot(index="year", columns="Class", values="Fraction of OADS-URLs (%)")[C.OADS_CLASSES])
C.line_chart(mix, "Fraction of OADS-URLs for each class, by year, arXiv (XML)", "Fraction of OADS-URLs (%)",
             os.path.join(out, "fig2_fraction_of_oads_urls_by_year.png"),
             note="Fraction of OADS-URLs = Class count / Total OADS-URL count x 100; the five classes add up to 100% each year.")
print(f"\nOutputs in {out}/")
