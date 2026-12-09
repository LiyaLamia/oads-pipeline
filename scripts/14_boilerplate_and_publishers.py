"""
14 - Boilerplate URLs (dropped in clean mode) and publisher URLs (kept, only listed).

Boilerplate is decided by the URL itself (common.boilerplate_reason), never by words in the
sentence, so a dataset/software URL that sits in an acknowledgement is not dropped:
  license page                  creativecommons.org/licenses, opensource.org/licenses, gnu.org/licenses ...
  ORCID profile                 orcid.org/...
  funder or grant page          nsf.gov/awardsearch, reporter.nih.gov/project, cordis.europa.eu/project ...
  funder homepage               nsf.gov, erc.europa.eu, dfg.de ... with no path
  placeholder (example.com)     example.com / .org / .net
  publisher journal or landing page   a publisher host (publisher_hosts.csv) whose path is not an article,
                                a DOI or supplementary material (e.g. journals.aps.org/prl/, www.mdpi.com/journal/x)

Publisher URLs (common.publisher_info) are NOT removed. Each is labelled:
  group   publisher | preprint or index | data or software repository | DOI, registrant unknown
  kind    article or DOI | supplementary material | journal or landing page (= boilerplate)
  identified_by   which list matched: publisher host list (with its source), DOI prefix table,
                  or DOI registration agency (doi_registration_agency.csv)

Outputs (analysis_out/14_boilerplate_and_publishers/):
  boilerplate_summary.csv          per reason: mentions / unique, all URLs and OADS-URLs
  boilerplate_urls.csv             every boilerplate URL mention (paper, year, field, class, url, reason)
  boilerplate_in_oads_review.csv   the OADS-URL mentions that would be dropped, with the sentence (to check)
  repeated_url_candidates.csv      URLs found in >= 50 papers that no rule flags, for review (not dropped)
  publisher_summary.csv            OADS-URLs and all URLs by publisher group and kind
  publisher_oads_urls.csv          every OADS-URL mention that is a publisher URL or an unknown DOI,
                                   with publisher, kind, how it was identified and the sentence
  doi_prefixes_unknown.csv         DOI prefixes not in doi_prefixes.csv (all URLs and OADS) ->
                                   resolve with tools/doi_registration_agency.py
"""
import os
import re

import pandas as pd

import common as C

out = C.out_dir("14_boilerplate_and_publishers")
data = C.load_data()
sent_path = os.path.join(C.CACHE_DIR, "sentences.pkl")
if os.path.exists(sent_path):
    data["sentence"] = pd.read_pickle(sent_path)["target_sentence"].reindex(data.index).values
data["is_oads"] = data["cls"].isin(C.OADS_CLASSES)
fld = C.DEFAULT_LEVEL if C.DEFAULT_LEVEL in data else None

# one call per unique URL
uniq = pd.Series(data["url"].unique())
info = pd.DataFrame([C.publisher_info(u) for u in uniq], columns=["publisher", "group", "kind"], index=uniq.values)
info["boilerplate"] = [C.boilerplate_reason(u) for u in uniq]
pub = C._load_pub()
host_src = pd.read_csv(os.path.join(C.HERE, "publisher_hosts.csv"), dtype=str).fillna("")
src = dict(zip(host_src["domain"], host_src["source"]))


def identified_by(url, group):
    if not group:
        return ""
    h = C.host_of(url)
    if h in ("doi.org", "dx.doi.org"):
        m = re.search(r"(10\.\d{4,9})/", C.clean_url(url))
        p = m.group(1) if m else ""
        if p in pub["doi"]:
            return f"DOI prefix table ({p})"
        if p in pub["ra"]:
            return f"DOI registration agency ({p}: {pub['ra'][p][0]})"
        return f"DOI prefix not yet resolved ({p})"
    for dom, _, _ in pub["hosts"]:
        if h == dom or h.endswith("." + dom):
            return f"publisher host list: {dom} ({src.get(dom, '')})"
    return ""


info["identified_by"] = [identified_by(u, g) for u, g in zip(info.index, info["group"])]
data = data.join(info, on="url")

base = ["paper_id", "year"] + ([fld] if fld else []) + ["cls", "location", "url"]
ren = {"cls": "class", fld: "field"} if fld else {"cls": "class"}

# ---- boilerplate ----
bp = data[data["boilerplate"].notna()]
rows = []
n_all, n_oads = len(data), data["is_oads"].sum()
for r, g in list(bp.groupby("boilerplate")) + [("ALL BOILERPLATE", bp)]:
    o = g[g["is_oads"]]
    rows.append({"reason": r, "mentions": len(g), "% of all URLs": round(len(g) / n_all * 100, 3),
                 "unique URLs": g["url"].nunique(), "OADS mentions": len(o),
                 "% of OADS-URLs": round(len(o) / n_oads * 100, 3), "OADS unique": o["url"].nunique()})
pd.DataFrame(rows).to_csv(os.path.join(out, "boilerplate_summary.csv"), index=False)
bp[base + ["boilerplate"]].rename(columns=ren).to_csv(os.path.join(out, "boilerplate_urls.csv"), index=False)
cols = base + ["boilerplate"] + (["sentence"] if "sentence" in bp else [])
bp[bp["is_oads"]][cols].rename(columns=ren).to_csv(os.path.join(out, "boilerplate_in_oads_review.csv"), index=False)

# ---- repeated URLs no rule catches (review only) ----
keep = data[data["boilerplate"].isna()]
rep = keep.groupby("url").agg(papers=("paper_id", "nunique"), mentions=("paper_id", "size"),
                              oads_share=("is_oads", "mean"), first_year=("year", "min"))
rep = rep[rep["papers"] >= 50].sort_values("papers", ascending=False)
rep["oads_share"] = (rep["oads_share"] * 100).round(1)
svc = C.classify_urls(pd.Series(rep.index, index=rep.index))
rep = rep.join(svc[["service", "service_type"]])
rep.to_csv(os.path.join(out, "repeated_url_candidates.csv"))

# ---- publisher URLs (kept) ----
rows = []
for scope, df in [("All URLs", data), ("OADS-URLs", data[data["is_oads"]])]:
    tot = len(df)
    for (g, k), x in df[df["group"] != ""].groupby(["group", "kind"], dropna=False):
        rows.append({"scope": scope, "group": g, "kind": k or "-", "mentions": len(x),
                     "% of scope": round(len(x) / tot * 100, 3), "unique URLs": x["url"].nunique()})
pd.DataFrame(rows).to_csv(os.path.join(out, "publisher_summary.csv"), index=False)
po = data[data["is_oads"] & data["group"].isin(["publisher", "DOI, registrant unknown"])]
pcols = base + ["publisher", "group", "kind", "identified_by"] + (["sentence"] if "sentence" in po else [])
po[pcols].rename(columns=ren).sort_values(["group", "kind", "publisher"]) \
    .to_csv(os.path.join(out, "publisher_oads_urls.csv"), index=False)

# ---- DOI prefixes to resolve ----
doi = data[data["url"].map(C.host_of).isin(["doi.org", "dx.doi.org"])].copy()
doi["prefix"] = doi["url"].astype(str).str.extract(r"(10\.\d{4,9})/")[0]
unk = doi[doi["prefix"].notna() & ~doi["prefix"].isin(list(pub["doi"]))]
unk.groupby("prefix").agg(all_mentions=("url", "size"), oads_mentions=("is_oads", "sum"),
                          unique_urls=("url", "nunique")) \
    .sort_values("all_mentions", ascending=False).to_csv(os.path.join(out, "doi_prefixes_unknown.csv"))

print(pd.read_csv(os.path.join(out, "boilerplate_summary.csv")).to_string(index=False))
print()
print(pd.read_csv(os.path.join(out, "publisher_summary.csv")).to_string(index=False))
print(f"\nrepeated-URL candidates (>= 50 papers, not flagged): {len(rep):,}")
print(f"unknown DOI prefixes: {unk['prefix'].nunique():,} ({len(unk):,} mentions, {int(unk['is_oads'].sum()):,} OADS)")
print(f"\nOutputs in {out}/")
