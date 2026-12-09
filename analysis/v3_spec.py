"""Apply Lamia's 2026-11-12 evening feedback on top of final_spec.json; writes final_spec_v3.json for deck.js."""
import json
import pandas as pd
from PIL import Image
from style import OUT, LAST_YEAR

D = f"{OUT}/deck"
LY = LAST_YEAR
sp = json.load(open(f"{D}/final_spec.json"))
A, B, C = sp["A"], sp["B"], sp["C"]
p1 = lambda v: f"{v:.1f}%"
CITE_EX = ("Citation link = the clickable link to a cited paper that sits on a reference. Example (paper 1211.6136): in the reference "
           "\"[36] U. Haisch and F. Mahmoudi, arXiv:1210.7806 [hep-ph]\" the PDF links arXiv:1210.7806 to http://arxiv.org/abs/1210.7806, "
           "and that URL is a citation link.")

# 1. location slides removed (pending): earlier-deck slide 11, RQ1.4 body text, MD location labels
A = [s for s in A if s.get("deck") != "11"]
B = [s for s in B if "URLs found in the body text" not in s["title"]]
C = [s for s in C if "location labels" not in s["title"]]

# 2. earlier-deck slide 6 table split into two slides (counts; fractions) so it fits at 15 pt
A2 = []
for s in A:
    if s.get("kind") == "table6":
        a = dict(s, kind="table6a", title=s["title"].replace("Distribution of Classified URLs", "Distribution of classified URLs: counts"),
                 subtitle="Count = document–URL pairs (one URL in one paper); Unique URLs = one URL across all papers",
                 headline=[h for h in s["headline"] if "Largest" not in h][:1] + [
                     "Each unique URL has one class (majority vote), so the class rows add up to the OADS and Total rows"])
        mm = pd.read_csv(f"{D}/mentions_by_class.csv")
        if s.get("version") == "nocite":
            mm = mm[~mm.cite]
        mt = mm.groupby(["scope", "cls"]).mentions.sum()
        rows6 = []
        for r in a["table"]:
            r = dict(r)
            for sc in ["merged", "xml", "md"]:
                if r["Class"] == "Total":
                    r[f"{sc}|Mentions"] = int(mt.loc[sc].sum())
                elif r["Class"].startswith("OADS-URLs"):
                    r[f"{sc}|Mentions"] = int(mt.loc[sc].drop("General URL", errors="ignore").sum())
                else:
                    r[f"{sc}|Mentions"] = int(mt.get((sc, r["Class"]), 0))
            rows6.append(r)
        a["table"] = rows6
        a["subtitle"] = "Classified URLs after boilerplate and local URL removal"
        a["headline"] = []
        a["notes"] = ["% of mentions = class mentions / all mentions in that column. Mentions count every occurrence of a URL, across all papers (a URL 3 times in paper A and 2 times in paper B = 5 mentions).",
                      "% of unique URLs = class unique URLs / all unique URLs in that column. Each distinct URL counted once across all papers.",
                      "Merged mentions: per paper, the larger of the MD and XML counts, then summed across papers.",
                      "Each unique URL has one class (majority vote), so General URL + All OADS-URLs = 100% in every column."] + (
                     ["Citation links (links to other scholarly papers) left out."] if s.get("version") == "nocite" else [])
        a["title"] = a["title"].replace("Distribution of classified URLs: counts", "URLs per class: % of mentions and % of unique URLs")
        b = dict(s, kind="table6b", title=s["title"].replace("Distribution of Classified URLs", "Distribution of classified URLs: fractions"))
        A2 += [a, b]
    else:
        A2.append(s)
A = A2

# 3. RQ1.2: merged by period in the main deck; the per-format version moves to the appendix
dec = pd.read_csv(f"{OUT}/rq1_2/table_decomposition.csv")
B2 = []
for s in B:
    if "What drives the change" in s["title"]:
        v = s["version"]
        vn = "All URLs" if v == "all" else "Excluding citation links"
        m = dec[(dec.scope == "merged") & (dec.version == vn) & (dec.location == "all locations")].set_index(["from_year", "to_year"])
        r = m.loc[(2013, 2023)]; r0 = m.loc[(2000, 2010)]
        new = dict(s, version=v, title=f"RQ1.2: What drives the change in the OADS-URL fraction (XML + MD merged) — {vn}",
                   subtitle="Δ log-odds = Δ log O − Δ log G (exact split); O = OADS-URLs per paper, G = General URLs per paper; papers = documents with ≥ 1 URL",
                   image=f"{D}/v3_rq12_periods_{v}.png",
                   headline=[f"OADS-URLs per paper grow strongly in every period (2013 → 2023: Δ log O **{r.delta_log_O:+.2f}**, about ×{2.718**r.delta_log_O:.1f})",
                             (f"General URLs per paper grow too (Δ log G **{r.delta_log_G:+.2f}**), so the OADS-URL fraction rises only {p1(r.pct_from)} → {p1(r.pct_to)}"
                              if v == "all" else f"Without citation links G grows little (Δ log G {r.delta_log_G:+.2f}), so the OADS-URL fraction rises {p1(r.pct_from)} → {p1(r.pct_to)}")],
                   notes=[f"{a} → {b}: Δ log O {x.delta_log_O:+.3f}, Δ log G {x.delta_log_G:+.3f}, Δ log-odds {x.delta_log_odds:+.3f} "
                          f"(95% interval {x.delta_log_odds_ci_low:+.3f} to {x.delta_log_odds_ci_high:+.3f}); OADS-URL fraction {x.pct_from:.2f}% → {x.pct_to:.2f}%"
                          for (a, b), x in m.loc[[(2000, 2010), (2010, 2020), (2013, 2023), (2000, 2023)]].iterrows()]
                   + ["Why not by format: the format rows only show how the extraction changes the count (XML misses most citation links); "
                      "they say nothing about authors' practice."])
        B2.append(new)
        B2.append(dict(s, version="appendix_format"))
    else:
        B2.append(s)
B = B2

# 4. RQ1.5: bands chart instead of the log-log scatter
bd = pd.read_csv(f"{D}/v3_rq15_bands.csv").set_index(["scope", "cls"])
for s in B:
    if "cited by 1, 2, 3" in s["title"]:
        s.update(title="RQ1.5: In how many papers does each OADS-URL appear?",
                 subtitle="Each unique OADS-URL (one URL across all papers) is counted once, by the number of papers that contain it; 1992–2023",
                 image=f"{D}/v3_rq15_bands.png",
                 headline=[f"Most OADS-URLs appear in one paper only: **{bd.loc[('merged','Author-provided software'),'1 paper']:.0f}%** of author-provided software URLs, "
                           f"**{bd.loc[('merged','Author-provided dataset'),'1 paper']:.0f}%** of author-provided dataset URLs (merged)",
                           f"Third-party URLs are shared more: {bd.loc[('merged','Third-party dataset'),'1 paper']:.0f}% (datasets) and "
                           f"{bd.loc[('merged','Third-party software'),'1 paper']:.0f}% (software) appear in one paper only",
                           "A URL is counted once per paper; the same resource under two URLs counts twice (no resource matching yet)"],
                 notes=[f"{c}: " + ", ".join(f"{b} {bd.loc[('merged', c), b]:.1f}%" for b in bd.columns) for c in
                        ["Author-provided dataset", "Author-provided software", "Third-party dataset", "Third-party software", "Project"]])

# 5. risk indicators: rules in the notes
RULES = ["Rules (each read from the URL string only; features listed in the IMLS plan):",
         "Personal page: the path starts with ~user (e.g. /~smith/data).",
         "Institutional site: the host is typed 'Institutional' in domain_map.csv (university or institute website).",
         "Deep link: two or more path levels below the host (e.g. site.org/a/b); for github.com: a path inside a repository.",
         "No persistent identifier: not a doi.org, dx.doi.org, hdl.handle.net, n2t.net or identifiers.org link, no ark:/, and not a web archive.",
         "Old scheme: starts with http:// or ftp:// (not https://).",
         "File link: the path ends in a file extension (.zip, .tar, .gz, .csv, .txt, .dat, .h5, .mat, .pdf, …).",
         "Cloud storage: the host is typed 'Cloud storage' in domain_map.csv (Dropbox, Google Drive, …).",
         "This chart shows only how often each feature occurs. It does not show that any URL stopped working; a falling line means the mix of hosts changed (e.g. more GitHub, fewer university sites). Whether these features predict link failure is untested (Paper 2)."]
for s in B:
    if "Risk indicators" in s["title"]:
        s["subtitle"] = "% of OADS-URLs with each indicator, judged from the URL alone"
        s["notes"] = RULES + s.get("notes", [])

# 6. Part C: source chart by format only; practice slides as lines over the years
for s in C:
    if s["title"] == "Where citation links come from":
        s["image"] = f"{D}/v3_cite_where_from.png"
        s["subtitle"] = "Whole corpus, all 33 years, MD and XML; the target sentence is the context EnSU classifies"
        s["notes"] = [CITE_EX] + s.get("notes", [])
    if s["title"].startswith("Citation links: how many"):
        s["subtitle"] = "Citation link = the clickable link to a cited paper on a reference (e.g. [36] … arXiv:1210.7806 → http://arxiv.org/abs/1210.7806); kept, only flagged"
        s["notes"] = [CITE_EX] + s.get("notes", [])
for s in C:
    k = s.get("key", "")
    if k.startswith("c5_") or k.startswith("c6_"):
        lv = k.split("_")[1]
        lvn = "research field" if lv == "field" else "arXiv group"
        meas = "pct_papers" if k.startswith("c5") else "per_paper"
        s["image"] = f"{D}/v3_practice_{meas}_{lv}.png"
        if meas == "pct_papers":
            s["title"] = f"Which {lvn}s increased the practice: % of papers with OADS-URLs, by year"
            s["subtitle"] = f"y = % of all arXiv papers in the {lvn} that contain ≥ 1 OADS-URL; x = publication year; papers per {lvn} from the arXiv snapshot (primary category)"
        else:
            s["title"] = f"Which {lvn}s increased the practice: OADS-URLs per paper, by year"
            s["subtitle"] = f"y = OADS-URLs in the {lvn} ÷ all arXiv papers in the {lvn}; x = publication year"
        s["headline"] = [h for h in s["headline"] if not h.startswith("Denominator")]
        s["headline"].append("Each panel shows 2010 → 2023 (merged) at the top; every discipline rises in all three formats")

# 7. order: main deck = all URLs; appendix = excluding citation links + per-format RQ1.2 checks
for s in A + B + C:
    if s.get("image"):
        w, h = Image.open(s["image"]).size
        s["img_w"], s["img_h"] = w, h
json.dump({"A": A, "B": B, "C": C, "examples": sp["examples"], "cite_example": CITE_EX}, open(f"{D}/final_spec_v3.json", "w"), indent=1, default=float)
print(len(A), len(B), len(C))
