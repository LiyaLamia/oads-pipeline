"""Mentions (every occurrence) per final class, per format, with/without citation links. Merged: per pair, max over formats."""
import glob
import pandas as pd
from paths import OUT
import os
os.makedirs(OUT + "/analysis/deck", exist_ok=True)
SUB = {"merged": "merged", "xml": "by_format/xml", "md": "by_format/md"}
fl = pd.read_parquet(f"{OUT}/analysis/url_flags.parquet", columns=["url_key", "citation_link"]).set_index("url_key").citation_link
rows = []
for sc, sub in SUB.items():
    fc = pd.concat(pd.read_parquet(f, columns=["url_key", "final_class"]) for f in glob.glob(f"{OUT}/s4_urls/{sc}/urls/*.parquet")).set_index("url_key").final_class
    for f in sorted(glob.glob(f"{OUT}/s3_doc_urls/arxiv/{sub}/*.parquet")):
        d = pd.read_parquet(f, columns=["url_key", "n_mentions", "cls", "kept"])
        d = d[d.kept]
        d["cls"] = d.url_key.map(fc).fillna(d.cls)
        d["cite"] = d.url_key.map(fl).fillna(False).astype(bool)
        rows.append(d.groupby(["cls", "cite"]).n_mentions.sum().rename("mentions").reset_index().assign(scope=sc))
    print(sc, flush=True)
m = pd.concat(rows).groupby(["scope", "cls", "cite"]).mentions.sum().reset_index()
m.to_csv(f"{OUT}/analysis/deck/mentions_by_class.csv", index=False)
print(m.groupby("scope").mentions.sum())
