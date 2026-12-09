"""RQ1.4: location and hosting of OADS-URLs (arXiv, by format).
Location: percentage of document-URL pairs found in the body text / footnotes / references (a pair found in two
places counts in both). Hosting, GitHub level, persistent links: Lamia's common.classify_url(),
common.github_granularity() and the 'persistent' rule of script 08, used unchanged.
Risk indicators: plan, 'Risk indicators for endangered OADS'."""
import os, re
from urllib.parse import urlsplit
import numpy as np
import pandas as pd
import sys
from paths import SCRIPTS
sys.path.insert(0, SCRIPTS)
import common as C  # noqa: E402
from style import *  # noqa: E402

D = f"{OUT}/rq1_4"
os.makedirs(D, exist_ok=True)
PARTIAL = LAST_YEAR + 1
oads = pd.read_parquet(f"{OUT}/oads.parquet", columns=["scope", "doc_id", "year", "url_clean", "cls", "locations"])
oads = oads[oads.year.between(FIRST_YEAR, PARTIAL)]
cells = pd.read_parquet(f"{OUT}/cells.parquet")
cells = cells[cells.year.between(FIRST_YEAR, PARTIAL)]
oads["provider"] = np.where(oads.cls.str.startswith("Author"), "Author-provided",
                            np.where(oads.cls.str.startswith("Third"), "Third-party", "Project"))
oads["type"] = oads.cls.str.extract(r"(dataset|software)$")[0].fillna("project")
for loc, key in [("body", "main_text"), ("footnote", "footnote"), ("references", "references")]:
    oads[loc] = oads.locations.str.contains(key, regex=False)

# ---------- location ----------
loc_rows = []
for scope, g in oads[oads.year <= LAST_YEAR].groupby("scope"):
    for cl, h in list(g.groupby("cls")) + [("All OADS-URLs", g)]:
        loc_rows.append(dict(scope=scope, cls=cl, urls=len(h), **{f"pct_in_{l}": 100 * h[l].mean()
                                                                  for l in ("body", "footnote", "references")}))
gen = cells[(cells.cls == "General URL") & (cells.year <= LAST_YEAR)].groupby("scope")[["pairs", "body_pairs"]].sum()
for scope, r in gen.iterrows():
    loc_rows.append(dict(scope=scope, cls="General URL", urls=int(r.pairs), pct_in_body=100 * r.body_pairs / r.pairs))
loc = pd.DataFrame(loc_rows)
loc.round(2).to_csv(f"{D}/table_location_by_class.csv", index=False)

# figure 10: percentage of URLs found in the body text, per class and format
order = OADS + ["All OADS-URLs", "General URL"]
fig, ax = plt.subplots(figsize=(13, 4.8))
x = np.arange(len(order))
for i, s in enumerate(["merged", "xml", "md"]):
    v = loc[loc.scope == s].set_index("cls").reindex(order).pct_in_body
    ax.bar(x + (i - 1) * 0.27, v, width=0.25, color=SCOPE_STYLE[s]["color"], label=SCOPE_NAME[s],
           edgecolor="#fcfcfb", linewidth=0.6)
    for xx, vv in zip(x + (i - 1) * 0.27, v):
        ax.annotate(f"{vv:.0f}%", (xx, vv), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7.5, color=INK2)
ax.set_xticks(x, [o.replace(" ", "\n", 1) for o in order], fontsize=9); ax.grid(axis="x", visible=False)
pct_axis(ax); ax.set_ylim(0, 105); ax.set_ylabel("Percentage of URLs found in the body text")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=3, fontsize=9)
ax.set_title("Percentage of URLs found in the body text (not only in references), by class (arXiv, 1992–2023)")
note(fig, "Unit: document–URL pairs. A pair found in both the body and the references counts as found in the body. "
          "Body = main text; MD has no separate footnotes.\n")
fig.subplots_adjust(bottom=0.3)
save(fig, f"{D}/fig10_location_by_class.png")

# figure 11: location x provider x year (merged): percentage of OADS-URLs found in the body text
ly = oads[oads.provider != "Project"].groupby(["scope", "provider", "year"]).agg(urls=("body", "size"), pct_body=("body", "mean")).reset_index()
ly["pct_body"] *= 100
ly.round(3).to_csv(f"{D}/pct_in_body_by_provider_year.csv", index=False)
fig, ax = plt.subplots(figsize=(10, 4.8))
for prov, col, ls in [("Author-provided", "#e34948", "-"), ("Third-party", "#6250d6", "--")]:
    for s in ["merged", "xml", "md"]:
        g = ly[(ly.scope == s) & (ly.provider == prov) & (ly.urls >= MIN_URLS)]
        full, part = g[g.year <= LAST_YEAR], g[g.year > LAST_YEAR]
        ax.plot(full.year, full.pct_body, color=col, ls=ls, lw=2.2 if s == "merged" else 1.0,
                alpha=1 if s == "merged" else 0.55, label=f"{prov} — {SCOPE_NAME[s]}")
        ax.plot(part.year, part.pct_body, marker="o", ms=4, mfc="#fcfcfb", mec=col, ls="none")
pct_axis(ax); ax.set_ylim(0, 100); ax.set_xlabel("Year (arXiv first submission)")
ax.set_ylabel("Percentage of OADS-URLs\nfound in the body text")
ax.legend(fontsize=8, ncol=2, loc="lower left")
ax.set_title("Percentage of OADS-URLs found in the body text, by provider and year (arXiv)")
note(fig, f"Thick lines: XML + MD merged; thin lines: XML only and MD only. Years with < {MIN_URLS} OADS-URLs not shown. "
          "Open circles: 2024 (partial year).\n")
fig.subplots_adjust(bottom=0.2)
save(fig, f"{D}/fig11_body_by_provider_year.png")

# ---------- hosting ----------
uniq = pd.Series(oads.url_clean.unique())
cl = pd.DataFrame([C.classify_url(u) for u in uniq], columns=["host", "domain", "service", "service_type", "mapped_by"])
cl["url_clean"] = uniq.values
def gh_level(u):
    try:
        return C.github_granularity(u)
    except ValueError:
        return "unparsable"


cl["github_level"] = ""
ghm = cl.host == "github.com"
cl.loc[ghm, "github_level"] = cl.loc[ghm, "url_clean"].map(gh_level)
# repository level for every code-hosting platform (one rule per platform's URL layout)
def code_level(u, host):
    try:
        x = C.clean_url(u)
        path = urlsplit(x if "://" in x else "http://" + x).path
    except ValueError:
        return "unparsable"
    parts = [q for q in path.split("/") if q]
    if host == "github.com":
        lv = gh_level(u)
        return "platform home page" if lv == "github.com only" else lv
    if host == "gitlab.com" or host.startswith("gitlab."):
        if not parts:
            return "platform home page"
        if "-" in parts:
            return "path inside repository"
        return "user / org page" if len(parts) == 1 else "repository root"   # group/subgroup/repo counted as root
    if host == "bitbucket.org":
        if not parts:
            return "platform home page"
        return {1: "user / org page", 2: "repository root"}.get(len(parts), "path inside repository")
    if host in ("sourceforge.net", "www.sourceforge.net"):
        if len(parts) >= 2 and parts[0] in ("projects", "p"):
            return "repository root" if len(parts) == 2 else "path inside repository"
        if len(parts) >= 2 and parts[0] == "u":
            return "user / org page"
        return "platform home page" if not parts else "other page on the platform"
    if host.endswith(".sourceforge.net") or host.endswith(".sf.net"):   # project website on a SourceForge subdomain
        return "repository root" if not parts else "path inside repository"
    if host == "code.google.com":
        if parts[:1] == ["archive"]:
            parts = parts[1:]
        if len(parts) >= 2 and parts[0] == "p":
            return "repository root" if len(parts) == 2 else "path inside repository"
        return "platform home page" if not parts else "other page on the platform"
    if host == "anonymous.4open.science":
        if len(parts) >= 2 and parts[0] == "r":
            return "repository root" if len(parts) == 2 else "path inside repository"
        return "platform home page" if not parts else "other page on the platform"
    return "platform without a rule"


cl["code_level"] = ""
chm = cl.service_type == "Code hosting"
cl.loc[chm, "code_level"] = [code_level(u, h_) for u, h_ in zip(cl.loc[chm, "url_clean"], cl.loc[chm, "host"])]
cl["persistent"] = cl.host.isin(["doi.org", "dx.doi.org", "hdl.handle.net"]) | (cl.service_type == "Research data repository")
# risk indicators (plan): computed on the URL string only
FILE = re.compile(r"\.(zip|tar|gz|tgz|bz2|xz|7z|rar|csv|tsv|xlsx?|json|txt|dat|h5|hdf5|mat|npz|npy|pdf|ps|fits|pkl|parquet)$", re.I)


def path_of(u):
    try:
        return urlsplit(u if "://" in u else "http://" + u).path
    except ValueError:
        return ""


paths = cl.url_clean.map(path_of)
depth = paths.map(lambda p: len([x for x in p.split("/") if x]))
cl["risk_personal_page"] = paths.str.match(r"^/~")
cl["risk_institutional_site"] = cl.service_type == "Institutional"
cl["risk_deep_link"] = np.where(cl.host == "github.com", cl.github_level == "path inside repository", depth >= 2)
cl["risk_no_persistent_identifier"] = ~(cl.host.isin(["doi.org", "dx.doi.org", "hdl.handle.net", "n2t.net", "identifiers.org"])
                                        | cl.url_clean.str.contains(r"ark:/", regex=False) | (cl.service_type == "Web archive"))
cl["risk_old_scheme"] = cl.url_clean.str.match(r"(?i)^(http|ftp)://")
cl["risk_file_link"] = paths.str.contains(FILE)
cl["risk_cloud_storage"] = cl.service_type == "Cloud storage"
RISK = [c for c in cl.columns if c.startswith("risk_")]
cl["risk_any"] = cl[RISK].any(axis=1)
cl.to_parquet(f"{D}/oads_url_hosting.parquet", index=False)
cov = cl.mapped_by.value_counts(normalize=True).mul(100).round(2)
cov.to_csv(f"{D}/hosting_mapping_coverage_unique_urls.csv")
h = oads.merge(cl, on="url_clean", how="left")

# service types by year (merged, and per provider), top types + Other
top = h[(h.scope == "merged") & (h.year <= LAST_YEAR)].service_type.value_counts().index[:7].tolist()
h["stype"] = np.where(h.service_type.isin(top), h.service_type, "Other")
st = h.groupby(["scope", "provider", "year", "stype"]).size().rename("urls").reset_index()
st_all = h.groupby(["scope", "year", "stype"]).size().rename("urls").reset_index().assign(provider="All OADS-URLs")
st = pd.concat([st, st_all])
st["pct"] = 100 * st.urls / st.groupby(["scope", "provider", "year"]).urls.transform("sum")
st.round(3).to_csv(f"{D}/service_types_by_year.csv", index=False)
ST_ORDER = top + ["Other"]
ST_COL = dict(zip(ST_ORDER, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#c3c2b7"]))
fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
for ax, prov in zip(axes, ["All OADS-URLs", "Author-provided", "Third-party"]):
    s = st[(st.scope == "merged") & (st.provider == prov)].pivot(index="year", columns="stype", values="pct").reindex(columns=ST_ORDER).fillna(0)
    tot = st[(st.scope == "merged") & (st.provider == prov)].groupby("year").urls.sum()
    s = s[tot.reindex(s.index) >= MIN_URLS]
    s = s[s.index >= 1995]
    bottom = np.zeros(len(s))
    for t in ST_ORDER:
        ax.bar(s.index, s[t], bottom=bottom, color=ST_COL[t], width=0.86, edgecolor="#fcfcfb", linewidth=0.5, label=t,
               hatch=["//" if y == PARTIAL else "" for y in s.index])
        bottom += s[t].values
    ax.set_title(prov, fontsize=11.5); ax.set_ylim(0, 100); pct_axis(ax); ax.grid(axis="x", visible=False)
    ax.set_xlabel("Year")
axes[0].set_ylabel("Percentage of OADS-URLs")
hh, ll = axes[0].get_legend_handles_labels()
fig.legend(hh, ll, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.05), fontsize=9)
fig.suptitle("Hosting service type of OADS-URLs, by year (arXiv, XML + MD merged)", y=1.13, fontweight="bold", color=INK)
note(fig, "Service types from your domain_map.csv / doi_prefixes.csv via common.classify_url(); the 7 largest shown, the rest "
          f"in Other. Years before 1995 and with < {MIN_URLS} OADS-URLs not shown. Hatched bar: 2024 (partial year).\n")
fig.subplots_adjust(bottom=0.17)
save(fig, f"{D}/fig12_service_types_by_year.png")

# persistent links by year, per class (merged), and GitHub level by year
pe = h.groupby(["scope", "cls", "year"]).agg(urls=("persistent", "size"), pct_persistent=("persistent", "mean")).reset_index()
pe["pct_persistent"] *= 100
pe.round(3).to_csv(f"{D}/persistent_by_class_year.csv", index=False)
gh = h[h.service_type == "Code hosting"].groupby(["scope", "year", "code_level"]).size().rename("urls").reset_index().rename(columns={"code_level": "github_level"})
cp = h[(h.service_type == "Code hosting") & (h.scope == "merged") & (h.year == LAST_YEAR)]
cp = cp.assign(platform=np.where(cp.host == "github.com", "GitHub", np.where(cp.host.str.contains("gitlab"), "GitLab",
               np.where(cp.host == "bitbucket.org", "Bitbucket", np.where(cp.host.str.contains("sourceforge|sf.net"), "SourceForge", "Other platforms")))))
cpt = pd.crosstab(cp.platform, cp.code_level, normalize="index").mul(100).round(1)
cpt["urls"] = cp.platform.value_counts()
cpt.to_csv(f"{D}/code_level_by_platform_{LAST_YEAR}.csv")
gh["pct"] = 100 * gh.urls / gh.groupby(["scope", "year"]).urls.transform("sum")
gh.round(3).to_csv(f"{D}/github_level_by_year.csv", index=False)
fig, axes = plt.subplots(1, 2, figsize=(15, 4.8))
ax = axes[0]
for c in [x for x in OADS if x != "Project"]:
    g = pe[(pe.scope == "merged") & (pe.cls == c) & (pe.urls >= MIN_URLS) & (pe.year <= LAST_YEAR) & (pe.year >= 1995)]
    ax.plot(g.year, g.pct_persistent, color=CLASS_COLOR[c], lw=2, ls="-" if c.startswith("Author") else "--", label=c)
pct_axis(ax); ax.set_ylim(bottom=0); ax.set_xlabel("Year"); ax.legend(fontsize=8.5)
ax.set_ylabel("Percentage of OADS-URLs")
ax.set_title("With a DOI / Handle or on a research data repository", fontsize=11)
ax = axes[1]
GL = {"repository root": "#2a78d6", "path inside repository": "#eb6834", "user / org page": "#1baf7a", "platform without a rule": "#c3c2b7"}
for lvl, col in GL.items():
    g = gh[(gh.scope == "merged") & (gh.github_level == lvl) & (gh.year <= LAST_YEAR) & (gh.year >= 2008)]
    tot = gh[(gh.scope == "merged") & (gh.year <= LAST_YEAR)].groupby("year").urls.sum()
    g = g[g.year.map(tot) >= MIN_URLS]
    ax.plot(g.year, g.pct, color=col, lw=2, label=lvl)
pct_axis(ax); ax.set_ylim(bottom=0); ax.set_xlabel("Year"); ax.legend(fontsize=8.5)
ax.set_ylabel("Percentage of code-hosting OADS-URLs")
ax.set_title("Which part of the code-hosting platform the link points to", fontsize=11)
fig.suptitle("Persistent links, and which part of code-hosting platforms OADS-URLs point to, by year (arXiv, XML + MD merged)", fontweight="bold", color=INK)
note(fig, f"Each URL counted once per paper. Years with < {MIN_URLS} URLs not shown. Persistent = DOI or Handle link, or a research data repository. "
          "Code hosting = GitHub, GitLab, Bitbucket, SourceForge, Google Code, 4open.science and others; each platform has its own rule.\n")
fig.subplots_adjust(bottom=0.18)
save(fig, f"{D}/fig13_persistent_and_github_level.png")

# risk indicators: percentage of OADS-URLs with each indicator, by year (merged) and by class (2019-2023)
RN = {"risk_personal_page": "Personal page (~user)", "risk_institutional_site": "Institutional site",
      "risk_deep_link": "Deep link", "risk_no_persistent_identifier": "No persistent identifier",
      "risk_old_scheme": "Old scheme (http, ftp)", "risk_file_link": "File link", "risk_cloud_storage": "Cloud storage",
      "risk_any": "At least one indicator"}
ry = h.groupby(["scope", "year"])[list(RN)].mean().mul(100)
ry["urls"] = h.groupby(["scope", "year"]).size()
ry.round(3).reset_index().to_csv(f"{D}/risk_indicators_by_year.csv", index=False)
rc = h[h.year.between(2019, LAST_YEAR)].groupby(["scope", "cls"])[list(RN)].mean().mul(100)
rc["urls"] = h[h.year.between(2019, LAST_YEAR)].groupby(["scope", "cls"]).size()
rc.round(2).reset_index().to_csv(f"{D}/risk_indicators_by_class_2019_2023.csv", index=False)
fig, ax = plt.subplots(figsize=(12.5, 5.2))
RC = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]
for (k, name), col in zip([(k, v) for k, v in RN.items() if k != "risk_any"], RC):
    g = ry.loc["merged"]
    g = g[(g.urls >= MIN_URLS) & (g.index >= 1995) & (g.index <= LAST_YEAR)]
    ax.plot(g.index, g[k], color=col, lw=1.8, label=name)
ends = [(float(ry.loc["merged"].loc[LAST_YEAR, k]), None) for k in RN if k != "risk_any"]
pct_axis(ax); ax.set_ylim(0, 100); ax.set_xlim(1994.5, LAST_YEAR + 1)
end_labels(ax, ends, LAST_YEAR, lambda v: f"{v:.1f}%", gap=0.04); ax.set_xlabel("Year (arXiv first submission)"); ax.set_ylabel("Percentage of OADS-URLs")
ax.legend(fontsize=8.5, loc="center left", bbox_to_anchor=(1.07, 0.5))
ax.set_title("% of OADS-URLs with each URL feature, by year (arXiv, XML + MD merged)")
note(fig, "Features read from the URL string only. Personal page = path starting with ~user.\n")
fig.subplots_adjust(bottom=0.18)
save(fig, f"{D}/fig14_risk_indicators_by_year.png")

pd.set_option("display.width", 220)
print(loc.round(1).to_string())
print("mapping coverage (unique OADS-URLs):", cov.to_dict())
print(st[(st.scope == "merged") & (st.provider == "All OADS-URLs") & st.year.isin([2005, 2015, 2023])].pivot(index="stype", columns="year", values="pct").round(1).to_string())
print(pe[(pe.scope == "merged") & pe.year.isin([2010, 2023])].pivot(index="cls", columns="year", values="pct_persistent").round(1).to_string())
print(gh[(gh.scope == "merged") & gh.year.isin([2012, 2018, 2023])].pivot(index="github_level", columns="year", values="pct").round(1).to_string())
print(cpt.to_string())
print(ry.loc["merged"].loc[[2005, 2015, 2023]].round(1).T.to_string())
print(rc.loc["merged"].round(1).to_string())
