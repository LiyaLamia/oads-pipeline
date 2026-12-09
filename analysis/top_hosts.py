"""Top 20 hosts of OADS-URLs, author-provided vs third-party (merged, 1992 to 2024).
Unit: each OADS-URL counted once per paper. Hosts shown as extracted (www. dropped); no hosts merged or removed."""
import json
import numpy as np
import matplotlib
import pandas as pd
from PIL import Image
from style import *

D = f"{OUT}/rq1_4"
o = pd.read_parquet(f"{OUT}/oads.parquet", columns=["scope", "doc_id", "year", "url_clean", "cls"])
o = o[(o.scope == "merged") & o.year.between(FIRST_YEAR, LAST_YEAR + 1)]
h = pd.read_parquet(f"{D}/oads_url_hosting.parquet", columns=["url_clean", "host"])
o = o.merge(h, on="url_clean", how="left")
o["host"] = o.host.fillna("").str.replace(r"^www\.", "", regex=True)
cut = o.host.eq("github")                      # github.com links cut at the dot ("https://github.") during extraction
n_cut = int(cut.sum())
o.loc[cut, "host"] = "github.com"
o["prov"] = np.where(o.cls.str.startswith("Author"), "Author-provided", np.where(o.cls.str.startswith("Third"), "Third-party", "Project"))
rows, tops = [], {}
for p in ["Author-provided", "Third-party"]:
    g = o[o.prov == p]
    t = g.groupby("host").size().rename("occurrences").sort_values(ascending=False)
    t = (100 * t / len(g)).rename("pct").to_frame().join(t)
    tops[p] = t.head(20)
    rows.append(t.head(20).reset_index().assign(provider=p, provider_total=len(g)))
pd.concat(rows).to_csv(f"{D}/top20_hosts_by_provider.csv", index=False)

COL = {"Author-provided": "#e34948", "Third-party": "#6250d6"}
fig, axes = plt.subplots(1, 2, figsize=(14, 7.6))
for ax, p in zip(axes, ["Author-provided", "Third-party"]):
    t = tops[p]
    yy = np.arange(len(t))[::-1]
    ax.barh(yy, t.pct, color=COL[p], height=0.7)
    for y_, v in zip(yy, t.pct):
        ax.annotate(f"{v:.1f}%", (v, y_), xytext=(4, 0), textcoords="offset points", va="center", fontsize=12, color="#000000")
    ax.set_yticks(yy, t.index, fontsize=13, color="#000000")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, t.pct.max() * 1.2)
    ax.tick_params(axis="x", labelsize=12, colors="#000000")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
    ax.set_xlabel(f"% of {p.lower()} OADS-URL occurrences", fontsize=13, color="#000000")
    ax.set_title(p, fontsize=15, color="#000000")
fig.subplots_adjust(wspace=0.6, left=0.17, right=0.97, top=0.93, bottom=0.1)
img = f"{D}/fig_top20_hosts_by_provider.png"
save(fig, img)

a, t_ = tops["Author-provided"], tops["Third-party"]
w, hh = Image.open(img).size
spec = dict(rq="RQ1.4", version="none", kind="chart", layout="below",
            title="Top 20 hosts of OADS-URLs, author-provided vs third-party (merged, 1992 to 2024)",
            subtitle="% = OADS-URL occurrences on the host / all OADS-URL occurrences of that provider × 100; occurrence = URL counted once per paper",
            image=img, img_w=w, img_h=hh,
            headline=[f"Author-provided: **github.com {a.pct.iloc[0]:.1f}%**; next {a.index[1]} {a.pct.iloc[1]:.1f}%",
                      f"Third-party: spread out; largest {t_.index[0]} {t_.pct.iloc[0]:.1f}%",
                      f"Top 20 hosts hold {a.pct.sum():.1f}% (author-provided) vs {t_.pct.sum():.1f}% (third-party)",
                      f"github.com includes {n_cut:,} cut-off github.com links (https://github)"],
            notes=[f"{p}, top 20: " + "; ".join(f"{k} {r.pct:.1f}% ({int(r.occurrences):,})" for k, r in tops[p].iterrows()) for p in tops] +
                  [f"github.com includes {n_cut:,} links cut off at the dot during extraction (written as https://github); the rest of the URL is often in the next sentence. "
                   "Other hosts shown as extracted: doi.org and dx.doi.org are the same resolver; "
                   "arxiv.org, adsabs and paperpile.com are likely classifier errors (papers or reference-manager links labelled OADS)."])
json.dump(spec, open(f"{OUT}/deck/top_hosts_spec.json", "w"), indent=1)
print(json.dumps(spec["headline"], indent=1))
print(a.round(1).to_string()); print(t_.round(1).to_string())
