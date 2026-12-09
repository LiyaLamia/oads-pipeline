"""Headline bullets (2-3, on the slide) and detail notes (speaker notes) for every slide, computed from the saved tables.
Also sorts slides into the main deck (All URLs) and the appendix (Excluding citation links).
Writes deck/final_spec.json for deck.js."""
import json
import numpy as np
import pandas as pd
from PIL import Image
from style import OUT, LAST_YEAR

D = f"{OUT}/deck"
A = OUT
p1 = lambda v: f"{v:.1f}%"
p2 = lambda v: f"{v:.2f}%"
SN = {"merged": "merged", "xml": "XML", "md": "MD"}
SHORTF = {"Electrical Engineering and Systems Science": "EESS", "Astrophysics, Gravitation and Cosmology": "Astrophysics",
          "Condensed Matter and Materials Physics": "Condensed Matter", "High Energy and Nuclear Physics": "High Energy & Nuclear",
          "General and Applied Physics": "General & Applied Physics", "Quantitative Biology": "Quant. Biology", "Economics and Finance": "Economics & Finance"}
sf = lambda x: SHORTF.get(x, x)
spec = json.load(open(f"{D}/deck_spec.json"))


def ver(sp):
    t = sp["title"]
    return "nocite" if "Excluding citation links" in t else ("all" if "All URLs" in t else "none")


def lvl(sp):
    return "group" if "arXiv group" in sp["title"] else "field"


def crossing(a, t):
    yrs = [y for y in a.index if y <= LAST_YEAR and y in t.index]
    ab = [a[y] > t[y] for y in yrs]
    for i, y in enumerate(yrs):
        if all(ab[i:]) and i > 0:
            return y
    return None


def headA(sp):
    d, v, lv = sp["deck"], ver(sp), lvl(sp)
    vs = "all URLs" if v == "all" else "excluding citation links"
    if d == "6":
        t = pd.read_csv(f"{D}/s06_distribution_{v}.csv").set_index("Class")
        o = "OADS-URLs (all OADS classes)"
        big = t.loc[["Author-provided dataset", "Author-provided software", "Third-party dataset", "Third-party software", "Project"], "merged|Class composition"]
        h = [f"OADS-URL fraction: XML **{p2(t.loc[o,'xml|Class fraction'])}**, merged **{p2(t.loc[o,'merged|Class fraction'])}**, MD **{p2(t.loc[o,'md|Class fraction'])}** ({vs})",
             f"Largest OADS class: **{big.idxmax().lower()}** ({p1(big.max())} of OADS-URLs, merged)"]
        h.append("XML is higher because MD and merged count about 20M citation links as General URLs" if v == "all"
                 else "Without citation links the three formats agree within about 1 point")
        return h
    if d == "7":
        t = pd.read_csv(f"{D}/s07_fraction_by_year_{v}.csv")
        g = {s: t[(t.scope == s) & t.year.between(1996, LAST_YEAR)].set_index("year").pct for s in ["merged", "xml", "md"]}
        if v == "all":
            return [f"XML: OADS-URL fraction peaks at **{p1(g['xml'].max())}** ({int(g['xml'].idxmax())}) and falls to **{p1(g['xml'].loc[LAST_YEAR])}** ({LAST_YEAR})",
                    f"MD and merged rise to about **{p1(g['merged'].loc[LAST_YEAR])}**: their denominator is mostly citation links",
                    "The direction of the trend depends on the format; RQ1.2 shows why (General URLs per paper)"]
        return [f"Without citation links all three formats rise: merged **{p1(g['merged'].loc[2010])} → {p1(g['merged'].loc[LAST_YEAR])}** (2010 → {LAST_YEAR})",
                f"XML {p1(g['xml'].loc[2010])} → {p1(g['xml'].loc[LAST_YEAR])}; MD {p1(g['md'].loc[2010])} → {p1(g['md'].loc[LAST_YEAR])}",
                "The fall in the all-URLs XML line comes from citation links in reference lists"]
    if d == "8":
        t = pd.read_csv(f"{D}/s08_class_fraction_by_year.csv")
        m = t[t.scope == "merged"].set_index("year")
        ap, tps = m["Author-provided software"], m["Third-party software"]
        lead = next((y for y in m.index if y >= 2005 and m.loc[y, ["Author-provided dataset", "Third-party dataset", "Third-party software", "Project"]].max() < ap[y]), None)
        return [f"Author-provided software: **{p1(ap.loc[2010])} → {p1(ap.loc[LAST_YEAR])}** of OADS-URLs (merged, 2010 → {LAST_YEAR}); the largest class from **{lead}**",
                f"Third-party software falls from **{p1(tps.loc[2010])}** to **{p1(tps.loc[LAST_YEAR])}**",
                "All three formats show the same shift"]
    if d == "9":
        t = pd.read_csv(f"{D}/s09_papers_{v}.csv")
        cy = {}
        for s in ["merged", "xml", "md"]:
            g = t[(t.scope == s) & (t.papers >= 1000) & (t.year <= LAST_YEAR)].set_index("year")
            cy[s] = crossing(g.ap, g.tp)
        m = t[t.scope == "merged"].set_index("year")
        return [f"Papers with author-provided dataset/software URLs: **{p1(m.ap.loc[2010])} → {p1(m.ap.loc[LAST_YEAR])}** (merged, 2010 → {LAST_YEAR})",
                f"Author-provided passes third-party in **{cy['merged']}** (merged), {cy['xml']} (XML), {cy['md']} (MD)",
                f"Third-party levels off at about **{p1(m.tp.loc[LAST_YEAR])}** of papers"]
    if d == "10":
        t = pd.read_csv(f"{D}/s10_sharing_{v}.csv")
        m = t[(t.scope == "merged") & (t.year == LAST_YEAR)].iloc[0]
        share_sw = 100 * m.sw_only / (m.sw_only + m.ds_only + m.both)
        return [f"Software drives the growth: **{p1(m.sw_only)}** of papers have author-provided software URLs only, **{p1(m.ds_only)}** dataset only, {p1(m.both)} both ({LAST_YEAR}, merged)",
                f"About **{share_sw:.0f}%** of papers with author-provided OADS-URLs have software URLs only"]
    if d == "11":
        t = pd.read_csv(f"{D}/s11_location.csv").set_index("Class")
        return [f"In the body, author-provided software leads: **{p1(t.loc['Author-provided software','merged|Body %'])}** of OADS-URLs (merged)",
                f"In the references, third-party dataset and software make up **{p1(t.loc['Third-party dataset','merged|References %'] + t.loc['Third-party software','merged|References %'])}** of OADS-URLs",
                "MD labels many reference entries as body text (Part C), so body counts for MD and merged are too high"]
    if d == "12":
        t = pd.read_csv(f"{D}/s12_count_{lv}.csv")
        oc = [c for c in t.columns if c not in ("scope", lv)]
        t["tot"] = t[oc].sum(1)
        m = t[t.scope == "merged"].set_index(lv).tot
        x = t[t.scope == "xml"].set_index(lv).tot
        top = m.idxmax()
        return [f"{sf(top)} holds **{p1(100*m[top]/m.sum())}** of all OADS-URLs (merged; XML {p1(100*x[top]/x.sum())})",
                "Counts follow how many papers a discipline publishes, not its practice: see the per-paper slides and Part C"]
    if d == "13":
        t = pd.read_csv(f"{D}/s13_fraction_{lv}_{v}.csv")
        oc = [c for c in t.columns if c not in ("scope", lv)]
        t["tot"] = t[oc].sum(1)
        m = t[t.scope == "merged"].set_index(lv).tot.sort_values(ascending=False)
        x = t[t.scope == "xml"].set_index(lv).tot
        dif = (x - m).sort_values(ascending=False)
        h = [f"Highest OADS-URL fraction (merged): **{sf(m.index[0])} {p1(m.iloc[0])}**, {sf(m.index[1])} {p1(m.iloc[1])}, {sf(m.index[2])} {p1(m.iloc[2])}",
             f"Lowest: {sf(m.index[-1])} {p1(m.iloc[-1])}"]
        if v == "all":
            h.append(f"Largest gap between XML and merged: {sf(dif.index[0])} ({p1(x[dif.index[0]])} vs {p1(m[dif.index[0]])}): citation links in its references")
        return h
    if d == "14":
        t = pd.read_csv(f"{D}/s14_per_paper_{lv}_{v}.csv")
        m = t[t.scope == "merged"].set_index(lv).per_paper.sort_values(ascending=False)
        return [f"Most OADS-URLs per paper with URLs (merged): **{sf(m.index[0])} {m.iloc[0]:.2f}**, {sf(m.index[1])} {m.iloc[1]:.2f}, {sf(m.index[2])} {m.iloc[2]:.2f}",
                f"Fewest: {sf(m.index[-1])} {m.iloc[-1]:.2f}; per paper shows practice, the count slide shows size"]
    if d in ("15", "16"):
        t = pd.read_csv(f"{D}/s15_fields_of_oads_{lv}.csv")
        m = t[t.scope == "merged"].set_index("year")
        cols = [c for c in m.columns if c not in ("scope",)]
        top = m.loc[LAST_YEAR, cols].astype(float).idxmax()
        y2 = m.loc[2000, cols].astype(float).idxmax()
        h = [f"{sf(top)}: **{p1(m.loc[2000, top])} → {p1(m.loc[LAST_YEAR, top])}** of OADS-URLs (merged, 2000 → {LAST_YEAR})"]
        if y2 != top:
            h.append(f"{sf(y2)}: {p1(m.loc[2000, y2])} → {p1(m.loc[LAST_YEAR, y2])}")
        h.append("This mostly reflects how many papers each discipline publishes; Part C separates volume from practice")
        return h
    if d == "17":
        t = pd.read_csv(f"{D}/s17_fraction_{lv}_{v}.csv")
        m = t[t.scope == "merged"].pivot(index=lv, columns="year", values="fraction")
        top = m[LAST_YEAR].idxmax()
        ch = (m[LAST_YEAR] - m[2015]).dropna().sort_values()
        return [f"Highest in {LAST_YEAR} (merged): **{sf(top)} {p1(m.loc[top, LAST_YEAR])}**",
                f"Since 2015, largest rise: {sf(ch.index[-1])} ({ch.iloc[-1]:+.1f} points); largest fall: {sf(ch.index[0])} ({ch.iloc[0]:+.1f} points)"]
    if d == "18":
        t = pd.read_csv(f"{D}/s18_per_paper_{lv}_{v}.csv")
        m = t[t.scope == "merged"].pivot(index=lv, columns="year", values="per_paper")
        ch = (m[LAST_YEAR] - m[2010]).dropna()
        top = m[LAST_YEAR].idxmax()
        return [f"OADS-URLs per paper rise in **{(ch > 0).sum()} of {len(ch)}** disciplines with data in 2010 and {LAST_YEAR} (merged)",
                f"Highest in {LAST_YEAR}: **{sf(top)} {m.loc[top, LAST_YEAR]:.2f}**"]
    if d in ("19", "20"):
        key = "ap" if d == "19" else "tp"
        t = pd.read_csv(f"{D}/s{d}_{key}_{lv}_{v}.csv")
        m = t[t.scope == "merged"].pivot(index=lv, columns="year", values="pct_papers")
        ch = (m[LAST_YEAR] - m[2015]).dropna()
        top = m[LAST_YEAR].sort_values(ascending=False)
        nm = "author-provided" if key == "ap" else "third-party"
        return [f"Highest in {LAST_YEAR} (merged): **{sf(top.index[0])} {p1(top.iloc[0])}**, {sf(top.index[1])} {p1(top.iloc[1])}, {sf(top.index[2])} {p1(top.iloc[2])}",
                f"Papers with {nm} OADS-URLs rise in **{(ch > 0).sum()} of {len(ch)}** disciplines with data in 2015 and {LAST_YEAR}"
                + (f"; largest fall: {sf(ch.idxmin())} ({ch.min():+.1f} points)" if (ch < 0).any() else "")]
    if d == "21":
        t = pd.read_csv(f"{D}/s21_service_types.csv").set_index("service_type")
        return [f"Code hosting holds **{p1(t.loc['Code hosting','merged'])}** of OADS-URLs (merged)",
                f"\"Other website\" (host not in the curated lists): **{p1(t.loc['Other website','merged'])}**; the next largest type is {t.index[2].lower()} ({p1(t.iloc[2]['merged'])})"]
    if d == "22":
        t = pd.read_csv(f"{D}/s22_service_types_by_class.csv").set_index(["scope", "cls"])
        m = t.loc["merged"]
        tds = m.loc["Third-party dataset"].drop("All other types", errors="ignore").sort_values(ascending=False)
        return [f"Code hosting holds **{p1(m.loc['Author-provided software','Code hosting'])}** of author-provided software URLs (merged)",
                f"Third-party datasets are spread out: {tds.index[0].lower()} {p1(tds.iloc[0])}, {tds.index[1].lower()} {p1(tds.iloc[1])}"]
    return []


for sp in spec:
    sp["version"] = ver(sp)
    sp["headline"] = headA(sp)
    sp["part"] = "A"

# ---------------- Part B ----------------
B = []
r11 = pd.read_csv(f"{A}/rq1_1/oads_pct_by_group_year.csv")
for v, vn in [("all", "All URLs"), ("nocite", "Excluding citation links")]:
    g = r11[(r11.version == vn) & (r11.scope == "merged") & r11.reported & (r11.year <= LAST_YEAR)]
    ch = g[g.year.isin([2013, LAST_YEAR])].pivot(index="group", columns="year", values="pct").dropna()
    d = (ch[LAST_YEAR] - ch[2013]).sort_values()
    B.append(dict(rq="RQ1.1", version=v, title=f"OADS-URL fraction, by arXiv group — {vn}",
                  subtitle="OADS-URL fraction = (OADS-URLs / all URLs) × 100, by arXiv group and year; one shared y-axis",
                  image=f"{A}/rq1_1/fig3_oads_pct_by_group_{v}.png",
                  headline=[f"2013 → {LAST_YEAR} (merged): largest rise **{sf(d.index[-1])} ({d.iloc[-1]:+.1f} points)**, largest fall **{sf(d.index[0])} ({d.iloc[0]:+.1f} points)**",
                            "XML runs above MD and merged in every group" if v == "all" else "Without citation links the three formats agree in most groups"],
                  notes=[f"{k}: {ch.loc[k,2013]:.1f}% → {ch.loc[k,LAST_YEAR]:.1f}%" for k in ch.index]))
dec = pd.read_csv(f"{A}/rq1_2/table_decomposition.csv")
for v, vn in [("all", "All URLs"), ("nocite", "Excluding citation links")]:
    r = dec[(dec.version == vn) & (dec.location == "all locations") & (dec.from_year == 2013) & (dec.to_year == 2023)].set_index("scope")
    x, m = r.loc["xml"], r.loc["merged"]
    B.append(dict(rq="RQ1.2", version=v, title=f"OADS-URLs per paper (O) and General URLs per paper (G) — {vn}",
                  subtitle="OADS-URL fraction falls when G grows faster than O; papers = documents with ≥ 1 URL in that version",
                  image=f"{A}/rq1_2/fig4_O_and_G_per_paper_{v}.png",
                  headline=[f"XML, 2013 → 2023: O **{x.O_from:.2f} → {x.O_to:.2f}** OADS-URLs per paper; G **{x.G_from:.2f} → {x.G_to:.2f}** General URLs per paper",
                            "OADS-URLs per paper keep rising in every format" + ("; G grows even faster (citation links)" if v == "all" else "")],
                  notes=[f"{SN[s]}: O {r.loc[s,'O_from']:.2f} → {r.loc[s,'O_to']:.2f}; G {r.loc[s,'G_from']:.2f} → {r.loc[s,'G_to']:.2f}; OADS-URL fraction {r.loc[s,'pct_from']:.2f}% → {r.loc[s,'pct_to']:.2f}%" for s in ["merged", "xml", "md"]]))
    B.append(dict(rq="RQ1.2", version=v, title=f"What drives the change in the OADS-URL fraction, 2013 → 2023 — {vn}",
                  subtitle="Δ log-odds = Δ log O − Δ log G (exact split); 95% intervals in table_decomposition.csv",
                  image=f"{A}/rq1_2/fig5_decomposition_2013_2023_{v}.png",
                  headline=([f"XML falls (Δ log-odds **{x.delta_log_odds:+.2f}**) although O rises (Δ log O **{x.delta_log_O:+.2f}**): G rises faster (Δ log G **{x.delta_log_G:+.2f}**)",
                             "The fall is caused by more General URLs per paper, not by fewer OADS-URLs"] if v == "all" else
                            [f"Without citation links every format rises: merged Δ log-odds **{m.delta_log_odds:+.2f}**, XML {x.delta_log_odds:+.2f}",
                             "O grows faster than G in all three formats"]),
                  notes=[f"{SN[s]}: Δ log O {r.loc[s,'delta_log_O']:+.3f}, Δ log G {r.loc[s,'delta_log_G']:+.3f}, Δ log-odds {r.loc[s,'delta_log_odds']:+.3f} "
                         f"(95% interval {r.loc[s,'delta_log_odds_ci_low']:+.3f} to {r.loc[s,'delta_log_odds_ci_high']:+.3f})" for s in ["merged", "xml", "md"]]))
p3 = pd.read_csv(f"{A}/rq1_3/pct_papers_by_year.csv")
cr = pd.read_csv(f"{A}/rq1_3/table_crossing_year.csv")
for v, vn in [("all", "All URLs"), ("nocite", "Excluding citation links")]:
    g = p3[(p3.version == vn) & (p3.group == "All groups") & (p3.scope == "merged")]
    q = lambda ind, y: float(g[(g.indicator == ind) & (g.year == y)].pct.iloc[0])
    B.append(dict(rq="RQ1.3", version=v, title=f"Papers with each OADS-URL class, by year — {vn}",
                  subtitle="% of papers with ≥ 1 URL of the class; papers = documents with ≥ 1 URL" + ("" if v == "all" else " that is not a citation link"),
                  image=f"{A}/rq1_3/fig7_dataset_vs_software_{v}.png",
                  headline=[f"Author-provided software: **{p1(q('Author-provided software',2010))} → {p1(q('Author-provided software',LAST_YEAR))}** of papers (merged, 2010 → {LAST_YEAR})",
                            f"Third-party software peaks around 2014 and is **{p1(q('Third-party software',LAST_YEAR))}** in {LAST_YEAR}; author-provided dataset reaches {p1(q('Author-provided dataset',LAST_YEAR))}"],
                  notes=[f"{ind} {LAST_YEAR}: {p1(q(ind, LAST_YEAR))}" for ind in ["Author-provided dataset", "Author-provided software", "Third-party dataset", "Third-party software"]]))
    c = cr[(cr.version == vn) & (cr.scope == "merged") & (cr.group != "All groups")]
    crossed = c.dropna(subset=["crossing_year"]).sort_values("crossing_year")
    notc = c[c.crossing_year.isna()]
    B.append(dict(rq="RQ1.3", version=v, title=f"Author-provided vs third-party, by arXiv group (merged) — {vn}",
                  subtitle="Crossing = first year from which author-provided stays above third-party through 2023",
                  image=f"{A}/rq1_3/fig8_by_group_{v}.png",
                  headline=[f"Crossed earliest: **{sf(crossed.iloc[0].group)} ({int(crossed.iloc[0].crossing_year)})**; then " +
                            ", ".join(f"{sf(r.group)} ({int(r.crossing_year)})" for r in crossed.iloc[1:].itertuples()),
                            ("Not crossed by 2023: " + ", ".join(sf(x) for x in notc.group)) if len(notc) else "Every group has crossed by 2023"],
                  notes=[f"{r.group}: author-provided {r.pct_author_provided_2023:.1f}%, third-party {r.pct_third_party_2023:.1f}% in {LAST_YEAR}" for r in c.itertuples()]))
lc = pd.read_csv(f"{A}/rq1_4/table_location_by_class.csv").set_index(["scope", "cls"])
B.append(dict(rq="RQ1.4", version="none", title="URLs found in the body text, by class",
              subtitle="% of document–URL pairs found in the body (main text or footnote); a pair in body and references counts as body",
              image=f"{A}/rq1_4/fig10_location_by_class.png",
              headline=[f"Author-provided OADS-URLs sit in the body: **{p1(lc.loc[('merged','Author-provided software'),'pct_in_body'])}** (software, merged); third-party {p1(lc.loc[('merged','Third-party software'),'pct_in_body'])}",
                        f"General URLs in the body: XML **{p1(lc.loc[('xml','General URL'),'pct_in_body'])}** vs MD {p1(lc.loc[('md','General URL'),'pct_in_body'])}: MD labels reference entries as body (Part C)"],
              notes=[]))
st = pd.read_csv(f"{A}/rq1_4/service_types_by_year.csv")
s_ = st[(st.scope == "merged") & (st.provider == "All OADS-URLs")].pivot(index="year", columns="stype", values="pct")
B.append(dict(rq="RQ1.4", version="none", title="Hosting service type of OADS-URLs, by year (merged)",
              subtitle="Service types from domain_map.csv / doi_prefixes.csv; the 7 largest shown",
              image=f"{A}/rq1_4/fig12_service_types_by_year.png",
              headline=[f"Code hosting: **{p1(s_.loc[2005,'Code hosting'])} → {p1(s_.loc[2015,'Code hosting'])} → {p1(s_.loc[LAST_YEAR,'Code hosting'])}** of OADS-URLs (2005 → 2015 → {LAST_YEAR})",
                        f"Institutional sites: **{p1(s_.loc[2005,'Institutional'])} → {p1(s_.loc[LAST_YEAR,'Institutional'])}**: OADS move from university pages to GitHub"],
              notes=[]))
pe = pd.read_csv(f"{A}/rq1_4/persistent_by_class_year.csv")
pm = pe[pe.scope == "merged"].pivot(index="year", columns="cls", values="pct_persistent")
gh = pd.read_csv(f"{A}/rq1_4/github_level_by_year.csv")
gm = gh[gh.scope == "merged"].pivot(index="year", columns="github_level", values="pct")
B.append(dict(rq="RQ1.4", version="none", title="Persistent links, and which part of code-hosting platforms the links point to, by year (merged)",
              subtitle="Persistent = DOI or Handle link, or a research data repository; code hosting = GitHub, GitLab, Bitbucket, SourceForge and others",
              image=f"{A}/rq1_4/fig13_persistent_and_github_level.png",
              headline=[f"Author-provided datasets with a persistent link: **{p1(pm.loc[2010,'Author-provided dataset'])} → {p1(pm.loc[LAST_YEAR,'Author-provided dataset'])}**; author-provided software only {p1(pm.loc[LAST_YEAR,'Author-provided software'])}",
                        f"**{p1(gm.loc[LAST_YEAR,'repository root'])}** of code-hosting OADS-URLs point to the repository root and {p1(gm.loc[LAST_YEAR,'path inside repository'])} to a path inside a repository ({LAST_YEAR})"],
              notes=[f"{LAST_YEAR}, by platform (repository root / path inside): " + "; ".join(
                  f"{k} {r['repository root']:.1f}% / {r['path inside repository']:.1f}% ({int(r['urls']):,} URLs)"
                  for k, r in pd.read_csv(f"{A}/rq1_4/code_level_by_platform_{LAST_YEAR}.csv").set_index("platform").sort_values("urls", ascending=False).iterrows()),
                  "Rules: GitHub user/repo; GitLab group/(subgroup/)repo, path after /-/; Bitbucket user/repo; SourceForge projects/name; Google Code p/name; 4open.science r/name. "
                  "Platforms without a rule (e.g. hepforge) shown separately."]))
ry = pd.read_csv(f"{A}/rq1_4/risk_indicators_by_year.csv")
rm = ry[ry.scope == "merged"].set_index("year")
B.append(dict(rq="RQ1.4", version="none", title="Risk indicators for endangered OADS, by year (merged)",
              subtitle="% of OADS-URLs with each indicator; computed on the URL string only (Paper 2 tests them)",
              image=f"{A}/rq1_4/fig14_risk_indicators_by_year.png",
              headline=[f"No persistent identifier: **{p1(rm.loc[LAST_YEAR,'risk_no_persistent_identifier'])}** of OADS-URLs; deep links {p1(rm.loc[LAST_YEAR,'risk_deep_link'])} ({LAST_YEAR})",
                        f"Old scheme (http, ftp) falls **{p1(rm.loc[2010,'risk_old_scheme'])} → {p1(rm.loc[LAST_YEAR,'risk_old_scheme'])}**; institutional sites {p1(rm.loc[2010,'risk_institutional_site'])} → {p1(rm.loc[LAST_YEAR,'risk_institutional_site'])}"],
              notes=["\"At least one indicator\" is about 100% because almost no URL has a persistent identifier, so it is not shown."]))
o1 = pd.read_csv(f"{A}/rq1_5/table_cited_by_one_paper.csv").set_index(["scope", "cls"])
B.append(dict(rq="RQ1.5", version="none", title="Unique OADS-URLs cited by 1, 2, 3, … papers",
              subtitle="URL level: a resource cited through two different URLs counts twice (resource matching not done yet)",
              image=f"{A}/rq1_5/fig15_frequency.png",
              headline=[f"Most OADS-URLs are cited once: **{p1(o1.loc[('merged','Author-provided software'),'pct_cited_by_one_paper'])}** of author-provided software, {p1(o1.loc[('merged','Third-party dataset'),'pct_cited_by_one_paper'])} of third-party datasets",
                        "A few third-party URLs are cited by thousands of papers (long tail)"],
              notes=[]))
cc5 = pd.read_csv(f"{A}/rq1_5/concentration_by_year.csv")
cm = cc5[cc5.scope == "merged"].set_index("year").pct_links_to_top1pct
B.append(dict(rq="RQ1.5", version="none", title="Concentration of third-party OADS-URLs, by year",
              subtitle="% of third-party OADS-URL links that go to the most-cited 1% of that year's unique third-party OADS-URLs",
              image=f"{A}/rq1_5/fig16_concentration.png",
              headline=[f"The top 1% of third-party OADS-URLs get **{p1(cm.loc[2005])} → {p1(cm.loc[2015])} → {p1(cm.loc[LAST_YEAR])}** of links (2005 → 2015 → {LAST_YEAR})",
                        "Reuse concentrates on fewer popular datasets and software"],
              notes=[]))
top = pd.read_csv(f"{A}/rq1_5/top20_third_party_merged.csv")
B.append(dict(rq="RQ1.5", version="none", title="20 most-cited third-party OADS-URLs (merged)",
              subtitle="Papers citing the URL, 1992–2023; URL level", image=f"{A}/rq1_5/fig17_top20_third_party.png",
              headline=[f"Most cited: **{top.iloc[0].url}** ({int(top.iloc[0].n_papers):,} papers), then {top.iloc[1].url} ({int(top.iloc[1].n_papers):,})",
                        "http://yann is a cut-off MNIST link; scikit-learn appears under two URLs (no resource matching yet)"],
              notes=[]))
for b in B:
    b["part"] = "B"; b["layout"] = "below"; b["title"] = f"{b['rq']}: {b['title']}"

# ---------------- Part C ----------------
pc = json.load(open(f"{D}/part_c_spec.json"))
C = pc["partC"]
cc = pd.read_csv(f"{A}/cite_context/cite_context_all_years.csv")
tot = cc.groupby("format")[["kept", "cite", "url_in_sentence", "id_only", "neither", "ref_like", "label_general", "visible_arxiv_id", "visible_doi"]].sum()
mt = cc[(cc.format == "md") & (cc.location == "main_text")][["cite", "ref_like"]].sum()
C[0]["headline"] = [f"Citation links are **{p1(100*tot.loc['md','cite']/tot.loc['md','kept'])}** of MD URL mentions and **{p1(100*tot.loc['xml','cite']/tot.loc['xml','kept'])}** of XML mentions (all years)",
                    "MD has them in every year; in XML their share grows over time"]
C[1]["headline"] = [f"XML: URL in the target sentence for only **{p1(100*tot.loc['xml','url_in_sentence']/tot.loc['xml','cite'])}**",
                    f"MD: URL in the target sentence for **{p1(100*tot.loc['md','url_in_sentence']/tot.loc['md','cite'])}**; the 40 characters before it contain an arXiv ID ({p1(100*tot.loc['md','visible_arxiv_id']/tot.loc['md','cite'])}) or a DOI ({p1(100*tot.loc['md','visible_doi']/tot.loc['md','cite'])})",
                    f"EnSU predicts General URL for **{p1(100*tot.loc['md','label_general']/tot.loc['md','cite'])}** (MD) and **{p1(100*tot.loc['xml','label_general']/tot.loc['xml','cite'])}** (XML)"]
C[2]["headline"] = [f"**{p1(100*mt.ref_like/mt.cite)}** of MD citation links labelled \"main text\" sit in reference entries",
                    "So MD and merged overstate URLs in the body (RQ1.4 location, RQ1.2 body-only)"]
for c_ in C:
    c_["part"] = "C"; c_["version"] = "none"
cs = pd.read_csv(f"{D}/c4_cs_volume_vs_practice.csv").set_index("year")
C[3]["headline"] = [f"CS: **{p1(cs.loc[2010,'cs_pct_of_all_arxiv_papers'])} → {p1(cs.loc[LAST_YEAR,'cs_pct_of_all_arxiv_papers'])}** of arXiv papers and **{p1(cs.loc[2010,'cs_pct_of_oads_urls'])} → {p1(cs.loc[LAST_YEAR,'cs_pct_of_oads_urls'])}** of OADS-URLs (2010 → {LAST_YEAR})",
                    f"With every discipline's 2010 rate per paper, CS would still hold **{p1(cs.loc[LAST_YEAR,'cs_pct_if_2010_rates'])}**: the rise is mostly more CS papers",
                    "OADS-URLs per paper rose in every discipline: the rates show practice, the composition does not"]
for c_ in C[4:]:
    lv = c_["key"].split("_")[1]
    r = pd.read_csv(f"{D}/c5_practice_change_{lv}.csv")
    m = r[r.scope == "merged"].set_index("discipline")
    if c_["key"].startswith("c5"):
        s = m.sort_values("pct_change_pp", ascending=False)
        c_["headline"] = [f"Largest rise in papers with OADS-URLs (merged): **{sf(s.index[0])} {p1(s.iloc[0].pct_base)} → {p1(s.iloc[0].pct_2023)}**, {sf(s.index[1])} {p1(s.iloc[1].pct_base)} → {p1(s.iloc[1].pct_2023)}",
                          f"Smallest: {sf(s.index[-1])} {p1(s.iloc[-1].pct_base)} → {p1(s.iloc[-1].pct_2023)}; every discipline rises",
                          "Denominator = all arXiv papers, so citation links and papers without URLs cannot distort it"]
        c_["notes"] = [f"{k}: {p1(x.pct_base)} ({int(x.base_year)}) → {p1(x.pct_2023)} ({LAST_YEAR}), {x.pct_change_pp:+.1f} points; papers {int(x.papers_base):,} → {int(x.papers_2023):,}" for k, x in s.iterrows()]
    else:
        s = m.sort_values("per_paper_ratio", ascending=False)
        c_["headline"] = [f"Fastest growth in OADS-URLs per paper (merged): **{sf(s.index[0])} ×{s.iloc[0].per_paper_ratio:.1f}**, {sf(s.index[1])} ×{s.iloc[1].per_paper_ratio:.1f} (from low levels)",
                          f"Highest level in {LAST_YEAR}: **{sf(m.per_paper_2023.idxmax())} {m.per_paper_2023.max():.2f}** OADS-URLs per paper"]
        c_["notes"] = [f"{k}: {x.per_paper_base:.2f} ({int(x.base_year)}) → {x.per_paper_2023:.2f} ({LAST_YEAR}), ×{x.per_paper_ratio:.1f}" for k, x in s.iterrows()]

for s in spec + B + C:
    s["notes"] = s.get("notes") or []
    if s.get("image"):
        w, h = Image.open(s["image"]).size
        s["img_w"], s["img_h"] = w, h
json.dump({"A": spec, "B": B, "C": C, "examples": pc["examples"]}, open(f"{D}/final_spec.json", "w"), indent=1, default=float)
for s in spec + B + C:
    print(s.get("version", ""), "|", s["title"][:70])
    for h in s.get("headline", []):
        print("     -", h)
