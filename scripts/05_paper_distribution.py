"""
05 - Paper-level distribution: how many OADS-URLs does a paper have?

Counts distinct URLs per paper (a URL cited twice in one paper counts once).
Only papers with at least one URL of the kind are included.
Kinds: all OADS-URLs, dataset URLs (author-provided + third-party),
software URLs (author-provided + third-party), sharing URLs (author-provided).

Outputs (analysis_out/05_paper_distribution/):
  summary_overall.csv     per kind: papers, mean, median, p90, p99, max, Gini,
                          share of URLs held by the top 1% / 10% of papers
  summary_by_year.csv     per kind x year: papers, mean, median, p90
  histogram.csv           papers with 1, 2, 3 ... 10, 11-20, 21-50, >50 URLs, per kind
  fig9_ccdf.png           % of papers with at least N URLs (log-log), per kind
"""
import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import common as C

out = C.out_dir("05_paper_distribution")
data = C.load_data(with_discipline=False)
papers = C.paper_table(data)

KINDS = {
    "All OADS-URLs": C.OADS_CLASSES,
    "Dataset URLs": C.DATASET,
    "Software URLs": C.SOFTWARE,
    "Sharing URLs (author-provided)": C.SHARING,
}


def gini(x):
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())) if n and x.sum() else 0.0


def top_share(x, frac):
    x = np.sort(np.asarray(x))[::-1]
    k = max(1, int(round(len(x) * frac)))
    return round(x[:k].sum() / x.sum() * 100, 2)


overall, yearly, hist = [], [], []
bins = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 50, np.inf]
labels = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11-20", "21-50", ">50"]
fig, ax = plt.subplots(figsize=(9, 5.5))
for (kind, cols), color in zip(KINDS.items(), C.COLORS):
    n = papers[cols].sum(axis=1)
    n = n[n > 0]
    overall.append({"kind": kind, "papers": len(n), "urls": int(n.sum()), "mean": round(n.mean(), 2),
                    "median": n.median(), "p90": n.quantile(.9), "p99": n.quantile(.99), "max": int(n.max()),
                    "gini": round(gini(n), 3), "top_1%_share_of_urls": top_share(n, .01),
                    "top_10%_share_of_urls": top_share(n, .10)})
    g = n.groupby(papers.loc[n.index, "year"])
    yearly.append(pd.DataFrame({"kind": kind, "papers": g.size(), "mean": g.mean().round(2),
                                "median": g.median(), "p90": g.quantile(.9)}))
    h = pd.cut(n, bins, labels=labels).value_counts().reindex(labels)
    hist.append(pd.DataFrame({"kind": kind, "urls_per_paper": labels, "papers": h.values,
                              "% of papers": (h.values / len(n) * 100).round(2)}))
    v = np.sort(n.values)
    uniq = np.unique(v)
    ccdf = [(v >= u).mean() * 100 for u in uniq]
    ax.plot(uniq, ccdf, color=color, linewidth=2, label=kind)

ax.set_xscale("log")
ax.set_yscale("log")
C.style(ax, "How many OADS-URLs a paper has, arXiv (XML)", "% of papers with at least N URLs",
        xlabel="N distinct URLs in the paper")
ax.legend(fontsize=9, frameon=False)
fig.tight_layout(rect=(0, C.footnote(fig, "Papers with at least one URL of each kind; all years (1992-2024).", 0.03), 1, 1))
fig.savefig(os.path.join(out, "fig9_ccdf.png"), dpi=200)
plt.close(fig)

overall = pd.DataFrame(overall)
overall.to_csv(os.path.join(out, "summary_overall.csv"), index=False)
pd.concat(yearly).reset_index(names="year").to_csv(os.path.join(out, "summary_by_year.csv"), index=False)
pd.concat(hist).to_csv(os.path.join(out, "histogram.csv"), index=False)
print(overall.to_string(index=False))
print(f"\nOutputs in {out}/")
