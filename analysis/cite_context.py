"""Context of citation links, whole corpus: every year 1992-2024, every paper, every kept mention, MD and XML.
For each kept mention: is it a citation link; are the context fields filled; does the target sentence contain the URL,
only its identifier (DOI / arXiv id), or neither; how MD writes the link; what visible text sits next to it;
does the target sentence look like a reference entry. Output: counts per (format, year, location)."""
import re, sys, glob, os
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from paths import OUT as P
fmt = sys.argv[1]
OUTD = f"{P}/analysis/cite_context"
os.makedirs(OUTD, exist_ok=True)
fl = pd.read_parquet(f"{P}/analysis/url_flags.parquet", columns=["url_key", "citation_link"])
cite_keys = np.unique(pd.util.hash_pandas_object(fl.url_key[fl.citation_link], index=False).to_numpy())   # 64-bit hashes
del fl
ID = re.compile(r"(10\.\d{4,9}/[^\s]+)|(\d{4}\.\d{4,5})|abs/([a-z\-]+(?:\.[A-Z]{2})?/\d{7})")


def ident(u):
    m = ID.search(u or "")
    return (m.group(1) or m.group(2) or m.group(3)).rstrip("/.").lower()[:15] if m else ""


rows = []
Y0, Y1 = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (1992, 2024)
for year in range(Y0, Y1 + 1):
    yf = f"{OUTD}/part_{fmt}_{year}.csv"
    if os.path.exists(yf):
        rows.append(pd.read_csv(yf)); print(fmt, year, "(saved)", flush=True); continue
    yrows = []
    if not os.path.exists(f"{P}/s1_mentions/arxiv/{fmt}/{year}.parquet"):
        continue                                                         # no papers that year in this format
    mp = pd.read_parquet(f"{P}/s2_urlmap/arxiv/{fmt}/{year}.parquet", columns=["url_raw", "part", "url_key", "url_clean", "removed_reason"])
    mp = mp[(mp.part == 0) & mp.removed_reason.fillna("").eq("")].drop(columns=["part", "removed_reason"]).set_index("url_raw")
    for b in pq.ParquetFile(f"{P}/s1_mentions/arxiv/{fmt}/{year}.parquet").iter_batches(
            batch_size=80000, columns=["location", "url_raw", "label", "target_sentence", "preceding_sentence", "trailing_sentence"]):
        d = b.to_pandas()
        d = d.join(mp, on="url_raw", how="inner")                      # kept mentions only
        d["cite"] = np.isin(pd.util.hash_pandas_object(d.url_key, index=False).to_numpy(), cite_keys)
        g = d.groupby("location").agg(kept=("cite", "size"), cite=("cite", "sum")).reset_index()
        c = d[d.cite]
        if len(c):
            ts = c.target_sentence.fillna("")
            raw = c.url_raw.fillna("").str.strip()
            url_in = np.array([bool(r) and r[:25] in t for r, t in zip(raw, ts)])
            ids = c.url_clean.map(ident)
            id_in = np.array([bool(i) and i in t.lower() for i, t in zip(ids, ts)])
            pos = [t.find(r) if r else -1 for r, t in zip(raw, ts)]
            pre = pd.Series([t[max(0, p - 45):p] if p >= 0 else "" for p, t in zip(pos, ts)], index=c.index)
            md_link = pre.str.endswith("](")
            paren = pre.str.rstrip().str.endswith("(") & ~md_link
            p40 = pre.str[-40:]
            vis_arxiv = p40.str.contains(r"(?i)arxiv[: ]|\b\d{4}\.\d{4,5}|[a-z\-]+/\d{7}")
            vis_doi = ~vis_arxiv & p40.str.contains(r"(?i)\bdoi\b|10\.\d{4,9}/")
            score = (ts.str.contains(r"\bet al\.?").astype(int) + ts.str.contains(r"[\(\s,](?:19|20)\d{2}[a-z]?[\),]").astype(int)
                     + ts.str.contains(r"\b\d{1,4},\s*\d{1,6}\b").astype(int) + ts.str.contains(r"(?i)arxiv:|\bdoi\b|\bpreprint\b").astype(int)
                     + ts.str.contains(r"\b[A-Z]\.\s?(?:[A-Z]\.\s?)?[A-Z][a-z]+").astype(int)
                     + ts.str.contains(r"(?i)\b(?:phys\.|rev\.|apj|mnras|a&a|nature|journal|proc\.|lett\.)").astype(int))
            f = pd.DataFrame({"location": c.location,
                              "target_empty": ts.str.strip().eq(""),
                              "preceding_empty": c.preceding_sentence.fillna("").str.strip().eq(""),
                              "trailing_empty": c.trailing_sentence.fillna("").str.strip().eq(""),
                              "url_in_sentence": url_in, "id_only": ~url_in & id_in,
                              "neither": ~url_in & ~id_in & ~ts.str.strip().eq(""),
                              "md_link_text_url": md_link, "text_then_paren_url": paren, "url_found_at": pd.Series(pos, index=c.index) >= 0,
                              "visible_arxiv_id": url_in & vis_arxiv, "visible_doi": url_in & vis_doi,
                              "visible_url_only": url_in & ~md_link & ~paren,
                              "ref_like": score >= 3, "label_general": c.label.eq("general-url")})
            g = g.merge(f.groupby("location").sum().reset_index(), on="location", how="left")
        g["year"] = year
        yrows.append(g)
        del d, c
    y = pd.concat(yrows).fillna(0).groupby(["year", "location"]).sum().reset_index()
    y.to_csv(yf, index=False)
    rows.append(y)
    del mp
    print(fmt, year, flush=True)
out = pd.concat(rows).fillna(0).groupby(["year", "location"]).sum().reset_index()
out.insert(0, "format", fmt)
out.to_csv(f"{OUTD}/cite_context_{fmt}_{Y0}_{Y1}.csv", index=False)
print("done", fmt, int(out.kept.sum()), int(out.cite.sum()))
