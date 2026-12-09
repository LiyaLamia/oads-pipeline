"""
11 - Domain ranking: which domains do OADS-URLs point to? Data-driven, no categories.

Two levels:
  host               full host name           (cs.stanford.edu, user.github.io, gist.github.com)
  registered domain  domain bought from a registrar (stanford.edu, github.io, github.com)
                     via the Public Suffix List (tldextract, offline snapshot)

Counting unit: a URL occurrence in a paper (the same URL twice in a paper counts once),
the same unit as scripts 05 and 10. Also reports unique URLs and papers per domain.

GitHub granularity (github.com URLs): user/org page, repository root, or a path
inside a repository (file, folder, release, wiki ...). Gists and GitHub Pages
are separate hosts (gist.github.com, *.github.io).

Each ranked domain / host also shows how the curated map classifies it ("mapped as":
top services with their share), so the map can be reviewed against the ranking.

Outputs (analysis_out/11_domain_ranking/):
  top_registered_domains.csv   top 100 per scope: rank, domain, urls, %, cumulative %, unique URLs, papers, mapped as
  top_hosts.csv                same at host level
  coverage.csv                 per scope: how many domains cover 50% / 80% / 90% / 95% of URLs
  domains_by_era.csv           top 25 registered domains per scope and era
  github_granularity.csv       github.com URLs by granularity, per scope
  github_family.csv            GitHub-related hosts (github.com, github.io, gist, raw ...) per scope
Scopes: All OADS and each OADS class.
"""
import os

import pandas as pd

import common as C

TOP = 100
ERAS = [(1992, 2006), (2007, 2014), (2015, 2024)]

out = C.out_dir("11_domain_ranking")
data = C.load_data(with_discipline=False)
oads = data[data["cls"].isin(C.OADS_CLASSES)].drop_duplicates(["paper_id", "url", "cls"]).copy()
oads["cls"] = oads["cls"].astype(str)
oads = oads.join(C.classify_urls(oads["url"]))
oads["svc"] = oads["service"] + " [" + oads["service_type"] + "]"


def top_services(s):
    vc = s.value_counts()
    return "; ".join(f"{k} {v / vc.sum() * 100:.0f}%" for k, v in vc.head(3).items())

SCOPES = {"All OADS": C.OADS_CLASSES, **{c: [c] for c in C.OADS_CLASSES}}


def rank(df, key, n=TOP):
    g = df.groupby(key).agg(urls=("url", "size"), unique_urls=("url", "nunique"), papers=("paper_id", "nunique"))
    g = g.sort_values("urls", ascending=False)
    head = g.head(n).index
    g["mapped as"] = df[df[key].isin(head)].groupby(key)["svc"].agg(top_services)
    share = g["urls"] / g["urls"].sum() * 100
    g["%"] = share.round(2)
    g["cumulative %"] = share.cumsum().round(2)        # cumulate before rounding
    g.insert(0, "rank", range(1, len(g) + 1))
    return g.head(n).reset_index().rename(columns={key: "domain" if key == "domain" else "host"}), g


tops, host_tops, cov, eras, gh_gran, gh_fam = [], [], [], [], [], []
for scope, classes in SCOPES.items():
    df = oads[oads["cls"].isin(classes)]
    t, full = rank(df, "domain")
    t.insert(0, "scope", scope)
    tops.append(t)
    h, _ = rank(df, "host")
    h.insert(0, "scope", scope)
    host_tops.append(h)
    row = {"scope": scope, "urls": int(full["urls"].sum()), "registered_domains": len(full)}
    cum = full["urls"].cumsum() / full["urls"].sum() * 100
    for p in (50, 80, 90, 95):
        row[f"domains for {p}%"] = int((cum < p).sum() + 1)
    cov.append(row)
    for a, b in ERAS:
        e, _ = rank(df[df["year"].between(a, b)], "domain", 25)
        e.insert(0, "era", f"{a}-{b}")
        e.insert(0, "scope", scope)
        eras.append(e)

    gh = df[df["host"] == "github.com"]
    gc = gh["url"].map(C.github_granularity).value_counts()
    gh_gran.append(pd.DataFrame({"scope": scope, "granularity": gc.index, "urls": gc.values,
                                 "%": (gc.values / gc.sum() * 100).round(2)}))

    fam = df[df["domain"].isin(["github.com", "github.io", "githubusercontent.com"])]
    fh = fam["host"].where(~fam["host"].str.endswith(".github.io"), "*.github.io (GitHub Pages)")
    fc = fh.value_counts()
    gh_fam.append(pd.DataFrame({"scope": scope, "host": fc.index, "urls": fc.values,
                                "% of scope": (fc.values / len(df) * 100).round(2)}))

pd.concat(tops).to_csv(os.path.join(out, "top_registered_domains.csv"), index=False)
pd.concat(host_tops).to_csv(os.path.join(out, "top_hosts.csv"), index=False)
pd.DataFrame(cov).to_csv(os.path.join(out, "coverage.csv"), index=False)
pd.concat(eras).to_csv(os.path.join(out, "domains_by_era.csv"), index=False)
pd.concat(gh_gran).to_csv(os.path.join(out, "github_granularity.csv"), index=False)
pd.concat(gh_fam).to_csv(os.path.join(out, "github_family.csv"), index=False)

print(pd.DataFrame(cov).to_string(index=False))
print(f"\nOutputs in {out}/")
