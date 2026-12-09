import re
"""Short presentation bullets (fragments, no full sentences). Numbers copied from the computed headlines in final_spec_v3.json.
The full-sentence headlines move to the speaker notes ("What it shows")."""
import json
from style import OUT

D = f"{OUT}/deck"
T = {
 "URLs per class: % of mentions and % of unique URLs (1992–2024) — All URLs": [
  "Mention: every occurrence of a URL, across all papers",
  "Unique URL: each distinct URL counted once, across all papers",
  "All URLs (= 100%): Merged – 25,264,862 mentions, 6,815,189 unique · XML – 4,636,914 mentions, 2,871,477 unique · MD – 24,838,384 mentions, 6,554,825 unique"],
 "Distribution of classified URLs: fractions (1992–2024) — All URLs": [
  "Largest OADS class: **author-provided software** (37.8%)",
  "XML higher: ~20M citation links count as General URLs in MD/merged"],
 "URLs per class: % of mentions and % of unique URLs (1992–2024) — Excluding citation links": [
  "Mention: every occurrence of a URL, across all papers",
  "Unique URL: each distinct URL counted once, across all papers",
  "Excluding citation links (= 100%): Merged – 4,453,401 mentions, 1,905,448 unique · XML – 2,335,341 mentions, 1,383,654 unique · MD – 4,178,323 mentions, 1,763,420 unique"],
 "Distribution of classified URLs: fractions (1992–2024) — Excluding citation links": [
  "Largest OADS class: **author-provided software** (38.9%)",
  "Formats agree within ~1 point"],
 "OADS-URL fraction, by year — All URLs": [
  "XML: peak **14.9%** (2010) → **11.0%** (2023)",
  "MD, merged: rise to ~**4.1%**",
  "Direction depends on format → RQ1.2"],
 "OADS-URL fraction, by year — Excluding citation links": [
  "All formats rise",
  "Merged **15.5% → 27.5%** (2010 → 2023)",
  "XML 19.5% → 25.9% · MD 13.9% → 28.0%"],
 "Class composition of OADS-URLs, by year": [
  "Author-provided software: **8.2% → 46.7%** (2010 → 2023)",
  "Largest class since **2018**",
  "Third-party software: **49.5% → 16.8%**; same shift in all formats"],
 "Papers with OADS-URLs, by year — All URLs": [
  "OADS-papers: **14.9% → 44.8%** of papers with URLs (2010 → 2023, merged)",
  "Author-provided dataset or software: **2.1% → 31.6%**; drives the rise",
  "Third-party dataset or software: 13.6% → 21.9%; flat since 2018 (19.7%)",
  "Author-provided above third-party from: 2020 merged · 2021 XML · 2019 MD",
  "Same pattern in all three formats"],
 "Papers with OADS-URLs, by year — Excluding citation links": [
  "Author-provided D/S: **3.7% → 41.2%** of papers (2010 → 2023)",
  "Passes third-party: **2020** merged · 2021 XML · 2019 MD",
  "Third-party levels off at ~**28.3%**"],
 "Papers with author-provided datasets vs software, by year — All URLs": [
  "2023, merged: software only **25.6%** · dataset only **3.2%** · both 2.8%",
  "~**81%** of author-provided papers: software only"],
 "Papers with author-provided datasets vs software, by year — Excluding citation links": [
  "2023, merged: software only **33.3%** · dataset only **4.2%** · both 3.7%",
  "~**81%** of author-provided papers: software only"],
 "OADS-URL count by research field (1992–2024)": [
  "Computer Science: **54.1%** of OADS-URLs (XML 49.6%)",
  "Counts reflect field size, not practice"],
 "OADS-URL count by arXiv group (1992–2024)": [
  "Computer Science: **54.1%** of OADS-URLs (XML 49.6%)",
  "Counts reflect group size, not practice"],
 "OADS-URL fraction, by research field (1992–2024) — All URLs": [
  "Highest: **Statistics 20.2%** · EESS 14.3% · CS 13.1%",
  "Lowest: High Energy & Nuclear 0.3%",
  "Largest XML–merged gap: Astrophysics (20.8% vs 2.3%)"],
 "OADS-URL fraction, by research field (1992–2024) — Excluding citation links": [
  "Highest: **Statistics 41.1%** · EESS 29.7% · CS 26.9%",
  "Lowest: High Energy & Nuclear 7.7%"],
 "OADS-URL fraction, by arXiv group (1992–2024) — All URLs": [
  "Highest: **Statistics 20.2%** · EESS 14.3% · CS 13.1%",
  "Lowest: Physics 1.3%",
  "Largest XML–merged gap: Physics (10.3% vs 1.3%)"],
 "OADS-URL fraction, by arXiv group (1992–2024) — Excluding citation links": [
  "Highest: **Statistics 41.1%** · EESS 29.7% · CS 26.9%",
  "Lowest: Mathematics 12.7%"],
 "OADS-URLs per paper, by research field (1992–2024) — All URLs": [
  "Most: **Quant. Biology 1.54** · Statistics 1.32 · CS 1.31",
  "Fewest: High Energy & Nuclear 0.08"],
 "OADS-URLs per paper, by research field (1992–2024) — Excluding citation links": [
  "Most: **Quant. Biology 1.77** · Statistics 1.46 · CS 1.42",
  "Fewest: High Energy & Nuclear 0.23"],
 "OADS-URLs per paper, by arXiv group (1992–2024) — All URLs": [
  "Most: **Quant. Biology 1.54** · Statistics 1.32 · CS 1.31",
  "Fewest: Mathematics 0.17"],
 "OADS-URLs per paper, by arXiv group (1992–2024) — Excluding citation links": [
  "Most: **Quant. Biology 1.77** · Statistics 1.46 · CS 1.42",
  "Fewest: Mathematics 0.31"],
 "Which research fields the OADS-URLs come from (1996–2023)": [
  "CS: **14.2% → 64.8%** of OADS-URLs (2000 → 2023)",
  "Astrophysics: 50.5% → 13.2%",
  "Mostly field size, not practice"],
 "Which research fields the OADS-URLs come from, by year": [
  "CS: **14.2% → 64.8%** of OADS-URLs (2000 → 2023)",
  "Astrophysics: 50.5% → 13.2%",
  "Mostly field size, not practice"],
 "Which arXiv groups the OADS-URLs come from (1996–2023)": [
  "CS: **14.2% → 64.8%** of OADS-URLs (2000 → 2023)",
  "Physics: 80.5% → 21.3%",
  "Mostly group size, not practice"],
 "Which arXiv groups the OADS-URLs come from, by year": [
  "CS: **14.2% → 64.8%** of OADS-URLs (2000 → 2023)",
  "Physics: 80.5% → 21.3%",
  "Mostly group size, not practice"],
 "OADS-URLs by research field and year — All URLs": [
  "Highest 2023: **Statistics 16.4%**",
  "Since 2015: EESS +4.7 pts · Statistics −11.0 pts"],
 "OADS-URLs by research field and year — Excluding citation links": [
  "Highest 2023: **Statistics 41.3%**",
  "Since 2015: EESS +15.8 pts · Quant. Biology −9.9 pts"],
 "OADS-URLs by arXiv group and year — All URLs": [
  "Highest 2023: **Statistics 16.4%**",
  "Since 2015: EESS +4.7 pts · Statistics −11.0 pts"],
 "OADS-URLs by arXiv group and year — Excluding citation links": [
  "Highest 2023: **Statistics 41.3%**",
  "Since 2015: EESS +15.8 pts · Quant. Biology −9.9 pts"],
 "OADS-URLs per paper, by research field and year — All URLs": [
  "Rises in **10 of 10** fields (2010 → 2023)",
  "Highest 2023: **Quant. Biology 2.11**"],
 "OADS-URLs per paper, by research field and year — Excluding citation links": [
  "Rises in **10 of 10** fields (2010 → 2023)",
  "Highest 2023: **Quant. Biology 2.43**"],
 "OADS-URLs per paper, by arXiv group and year — All URLs": [
  "Rises in **6 of 6** groups (2010 → 2023)",
  "Highest 2023: **Quant. Biology 2.11**"],
 "OADS-URLs per paper, by arXiv group and year — Excluding citation links": [
  "Rises in **6 of 6** groups (2010 → 2023)",
  "Highest 2023: **Quant. Biology 2.43**"],
 "Papers with author-provided OADS-URLs, by research field and year — All URLs": [
  "Highest 2023: **CS 49.9%** · Statistics 42.8% · EESS 38.7%",
  "Rises in **11 of 11** fields (2015 → 2023)"],
 "Papers with author-provided OADS-URLs, by research field and year — Excluding citation links": [
  "Highest 2023: **CS 54.9%** · Statistics 47.4% · EESS 45.4%",
  "Rises in **11 of 11** fields (2015 → 2023)"],
 "Papers with author-provided OADS-URLs, by arXiv group and year — All URLs": [
  "Highest 2023: **CS 49.9%** · Statistics 42.8% · EESS 38.7%",
  "Rises in **8 of 8** groups (2015 → 2023)"],
 "Papers with author-provided OADS-URLs, by arXiv group and year — Excluding citation links": [
  "Highest 2023: **CS 54.9%** · Statistics 47.4% · EESS 45.4%",
  "Rises in **8 of 8** groups (2015 → 2023)"],
 "Papers with third-party OADS-URLs, by research field and year — All URLs": [
  "Highest 2023: **Statistics 37.9%** · Quant. Biology 33.1% · Astrophysics 32.6%",
  "Rises in **7 of 11** fields (2015 → 2023); Statistics −8.4 pts"],
 "Papers with third-party OADS-URLs, by research field and year — Excluding citation links": [
  "Highest 2023: **Astrophysics 42.6%** · Statistics 41.8% · Quant. Biology 39.2%",
  "Rises in **6 of 11** fields (2015 → 2023); Statistics −10.8 pts"],
 "Papers with third-party OADS-URLs, by arXiv group and year — All URLs": [
  "Highest 2023: **Statistics 37.9%** · Quant. Biology 33.1% · Economics 32.8%",
  "Rises in **4 of 8** groups (2015 → 2023); Statistics −8.4 pts"],
 "Papers with third-party OADS-URLs, by arXiv group and year — Excluding citation links": [
  "Highest 2023: **Statistics 41.8%** · Quant. Finance 40.2% · Quant. Biology 39.2%",
  "Rises in **4 of 8** groups (2015 → 2023); Statistics −10.8 pts"],
 "OADS-URLs by hosting service type (1992–2024)": [
  "Code hosting: **41.9%**",
  "Unmapped hosts (\"Other website\"): **17.7%**",
  "Institutional: 11.6%"],
 "Where OADS-URLs point: hosting services": [
  "Author-provided software → code hosting: **81.7%**",
  "Third-party datasets: spread out (other website 31.7% · data archive 24.5%)"],
 "RQ1.1: OADS-URL fraction, by arXiv group — All URLs": [
  "2013 → 2023: **EESS +6.9 pts** · **Quant. Biology −12.9 pts**",
  "XML above MD/merged in every group"],
 "RQ1.1: OADS-URL fraction, by arXiv group — Excluding citation links": [
  "2013 → 2023: **EESS +20.5 pts** · **Quant. Biology −12.6 pts**",
  "Formats agree in most groups"],
 "RQ1.2: OADS-URLs per paper (O) and General URLs per paper (G) — All URLs": [
  "XML 2013 → 2023: O **0.44 → 0.88** · G **2.64 → 7.07**",
  "O rises in every format; G rises faster"],
 "RQ1.2: OADS-URLs per paper (O) and General URLs per paper (G) — Excluding citation links": [
  "XML 2013 → 2023: O **0.51 → 1.01** · G **1.96 → 2.88**",
  "O rises in every format"],
 "RQ1.2: What drives the change in the OADS-URL fraction (XML + MD merged) — All URLs": [
  "O: ×**3.3** (2013 → 2023; Δ log O **+1.19**)",
  "G: also up (Δ log G **+0.88**)",
  "OADS-URL fraction: only 3.0% → 4.1%"],
 "RQ1.2: What drives the change in the OADS-URL fraction (XML + MD merged) — Excluding citation links": [
  "O: ×**2.6** (2013 → 2023; Δ log O **+0.94**)",
  "G: small rise (Δ log G +0.28)",
  "OADS-URL fraction: 16.4% → 27.5%"],
 "RQ1.2: What drives the change in the OADS-URL fraction, 2013 → 2023 — All URLs": [
  "XML: Δ log-odds **−0.29** despite O up (**+0.70**)",
  "Cause: G up faster (**+0.98**), not fewer OADS-URLs"],
 "RQ1.2: What drives the change in the OADS-URL fraction, 2013 → 2023 — Excluding citation links": [
  "Every format rises: merged **+0.66** · XML +0.30",
  "O outgrows G in all formats"],
 "RQ1.3: Papers with each OADS-URL class, by year — All URLs": [
  "Author-provided software: **1.7% → 28.4%** of papers (2010 → 2023)",
  "Third-party software: peak ~2014 → **11.1%** (2023)",
  "Author-provided dataset: 6.1%"],
 "RQ1.3: Papers with each OADS-URL class, by year — Excluding citation links": [
  "Author-provided software: **3.1% → 37.0%** of papers (2010 → 2023)",
  "Third-party software: peak ~2014 → **14.4%** (2023)",
  "Author-provided dataset: 7.9%"],
 "RQ1.3: Author-provided vs third-party, by arXiv group (merged) — All URLs": [
  "First to cross: **CS (2018)** · EESS 2019 · Math, Quant. Bio, Stats 2022",
  "Not crossed: Economics · Physics · Quant. Finance"],
 "RQ1.3: Author-provided vs third-party, by arXiv group (merged) — Excluding citation links": [
  "First to cross: **CS (2018)** · EESS 2019 · Math, Quant. Bio, Stats 2022",
  "Not crossed: Economics · Physics · Quant. Finance"],
 "RQ1.3: Author-provided vs third-party by arXiv group, 2023 (model-adjusted) — All URLs": [
  "Largest author-provided lead: **CS 52.3% vs 29.2%**",
  "Third-party ahead: Economics · Quant. Finance"],
 "RQ1.3: Author-provided vs third-party by arXiv group, 2023 (model-adjusted) — Excluding citation links": [
  "Largest author-provided lead: **CS 57.6% vs 31.9%**",
  "Third-party ahead: Economics · Quant. Finance"],
 "RQ1.4: Hosting service type of OADS-URLs, by year (merged)": [
  "Code hosting: **2.0% → 17.5% → 53.3%** (2005 → 2015 → 2023)",
  "Institutional sites: **44.7% → 4.6%**"],
 "RQ1.4: Persistent links, and which part of code-hosting platforms the links point to, by year (merged)": [
  "Author-provided datasets with persistent link: **1.5% → 15.9%**",
  "Author-provided software: only 1.3%",
  "Code hosting, 2023: repository root **85.9%** · path inside a repository 11.0%",
  "By platform, root: GitHub 86.4% · GitLab 83.8% · SourceForge 77.4% · Bitbucket 58.7%"],
 "RQ1.4: Risk indicators for endangered OADS, by year (merged)": [
  "No persistent identifier: **96.2%** (2023)",
  "Deep links: 34.7%",
  "Old scheme (http, ftp): **98.9% → 10.9%**"],
 "RQ1.5: In how many papers does each OADS-URL appear?": [
  "In 1 paper only: author-provided software **84%** · dataset **82%**",
  "Third-party shared more: 72% (datasets) · 70% (software) in 1 paper",
  "URL level; no resource matching yet"],
 "RQ1.5: Concentration of third-party OADS-URLs, by year": [
  "Top 1% of URLs: **12.3% → 14.4% → 18.6%** of links (2005 → 2015 → 2023)",
  "Reuse concentrating on fewer resources"],
 "RQ1.5: 20 most-cited third-party OADS-URLs (merged)": [
  "Top: **MNIST** (4,881 papers) · SciPy (3,260)",
  "\"http://yann\" = cut-off MNIST link",
  "scikit-learn under two URLs (no resource matching yet)"],
 "Citation links: how many of the URLs they are, by year": [
  "MD: **83.0%** of URL mentions",
  "XML: **49.5%**, rising over time"],
 "Where citation links come from": [
  "XML: URL appears in the sentence for **9.8%** of citation links",
  "MD: URL appears in the sentence for **100%**",
  "EnSU label General URL: MD **99.7%**, XML **99.0%**"],
 "Which fields the OADS-URLs come from: volume or practice?": [
  "CS: **9.2% → 38.8%** of papers · **24.0% → 64.8%** of OADS-URLs",
  "At 2010 rates CS would still hold **63.0%** → mostly volume",
  "Per-paper rate up in every discipline"],
 "Which research fields increased the practice: % of papers with OADS-URLs, by year": [
  "Largest rise: **CS 15.4% → 52.0%** · Quant. Biology 19.7% → 44.6%",
  "Smallest: Mathematics 3.3% → 8.4%",
  "Every field rises, all three formats"],
 "Which research fields increased the practice: OADS-URLs per paper, by year": [
  "Fastest growth: **Quantum Physics ×6.8** · EESS ×5.9 (low base)",
  "Highest 2023: **Quant. Biology 1.58**",
  "Every field rises, all three formats"],
 "Which arXiv groups increased the practice: % of papers with OADS-URLs, by year": [
  "Largest rise: **CS 15.4% → 52.0%** · Quant. Biology 19.7% → 44.6%",
  "Smallest: Economics 24.3% → 26.5%",
  "Every group rises, all three formats"],
 "Which arXiv groups increased the practice: OADS-URLs per paper, by year": [
  "Fastest growth: **EESS ×5.9** · Physics ×4.0 (low base)",
  "Highest 2023: **Quant. Biology 1.58**",
  "Every group rises, all three formats"],
}
import pandas as pd
cs = pd.read_csv(f"{D}/c4_cs_volume_vs_practice.csv").set_index("year")
T["Which fields the OADS-URLs come from: volume or practice?"] = [
  f"CS: **{cs.loc[2010,'cs_pct_of_all_arxiv_papers']:.1f}% → {cs.loc[2023,'cs_pct_of_all_arxiv_papers']:.1f}%** of papers · **{cs.loc[2010,'cs_pct_of_oads_urls']:.1f}% → {cs.loc[2023,'cs_pct_of_oads_urls']:.1f}%** of OADS-URLs",
  f"At 2010 rates: CS would still hold **{cs.loc[2023,'cs_pct_if_2010_rates']:.1f}%** → mostly volume",
  "Per-paper rate: up in every arXiv group"]
sp = json.load(open(f"{D}/final_spec_v3.json"))
for part in "ABC":   # one field level only: arXiv group (no physics subfields)
    sp[part] = [x for x in sp[part] if "research field" not in x["title"]]
for x in sp["C"]:
    if x["title"] == "Which fields the OADS-URLs come from: volume or practice?":
        x["title"] = "Which arXiv groups the OADS-URLs come from: volume or practice?"
        x["subtitle"] = "Papers per arXiv group = all arXiv papers (snapshot 2026-11-08, primary category); corpus has 98–100% of them except 2000, 2001, 2024"
T["Which arXiv groups the OADS-URLs come from: volume or practice?"] = T["Which fields the OADS-URLs come from: volume or practice?"]
missing = []
for part in "ABC":
    for s in sp[part]:
        t = T.get(s["title"])
        if t is None:
            missing.append(s["title"]); continue
        s["notes"] = [h.replace("**", "") for h in s.get("headline", [])] + s.get("notes", [])   # full sentences → speaker notes
        s["headline"] = t
assert not missing, missing
# subtitles: plain wording for the audience (no file or script names)
REPL = [("; 95% intervals in table_decomposition.csv", ""),
        ("Service types from domain_map.csv / doi_prefixes.csv; the 7 largest shown", "Hosting service type from the URL's host; 7 largest types shown"),
        ("Persistent = DOI or Handle link, or on a research data repository (script 08 rule)", "Persistent = DOI or Handle link, or a research data repository"),
        ("; service types from domain_map.csv and doi_prefixes.csv", "; service type from the URL's host"),
        ("mapped from the URL's host (service types on the previous slide)", "service type from the URL's host"),
        ("Logistic regression on 2000–2023 papers: indicator ~ natural spline of year × arXiv group (merged)",
         "Model-adjusted (logistic regression, papers 2000–2023), XML + MD merged")]
for part in "ABC":
    for x in sp[part]:
        for a, b in REPL:
            x["subtitle"] = x.get("subtitle", "").replace(a, b)
# removed on request: model-based 2023 estimate (slide 25 and appendix twin), papers-per-URL distribution (slide 29)
DROP = ("(model-adjusted)", "In how many papers does each OADS-URL appear", "OADS-URLs by arXiv group and year", "Which arXiv groups the OADS-URLs come from, by year", "come from: volume or practice?", "OADS-URLs per paper, by arXiv group (1992", "OADS-URLs per paper, by arXiv group and year", "Where citation links come from", "Papers with author-provided OADS-URLs, by arXiv group and year", "Papers with third-party OADS-URLs, by arXiv group and year", "RQ1.4: Persistent links", "RQ1.4: Risk indicators", "RQ1.5: Concentration of third-party OADS-URLs")
for part in "ABC":
    sp[part] = [x for x in sp[part] if not any(d in x["title"] for d in DROP)]
# approved titles (say what is measured)
RETITLE = {"Papers with OADS-URLs, by year — All URLs": "Percentage of papers with at least one OADS-URL, per year",
           "Papers with OADS-URLs, by year — Excluding citation links": "Percentage of papers with at least one OADS-URL, per year — Excluding citation links",
           "Papers with author-provided datasets vs software, by year — All URLs": "Percentage of papers with author-provided dataset URLs, software URLs or both, per year",
           "Papers with author-provided datasets vs software, by year — Excluding citation links": "Percentage of papers with author-provided dataset URLs, software URLs or both, per year — Excluding citation links",
           "Which arXiv groups the OADS-URLs come from (1996–2023)": "Percentage of OADS-URLs from each discipline, per year"}
for part in "ABC":
    for x in sp[part]:
        x["title"] = RETITLE.get(x["title"], x["title"])
        if x.get("version") not in ("nocite", "appendix_format"):   # main deck: no "All URLs" tag in titles
            x["title"] = re.sub(r"\s*—\s*All URLs$", "", x["title"])
# clear titles and formulas for the two discipline measures (A: within-discipline fraction, B: where OADS-URLs come from)
FA = "OADS-URL fraction (d) = OADS-URLs in d / (General URLs + OADS-URLs) in d × 100"
PREFIX = [("OADS-URL fraction, by arXiv group (1992–2024)", "OADS-URL fraction by discipline, 1992 to 2024 combined",
           FA + "; bar split by class"),
          ("RQ1.1: OADS-URL fraction, by arXiv group", "RQ1.1: OADS-URL fraction by discipline, per year",
           FA + ", for each year y; one shared y-axis"),
          ("OADS-URL count by arXiv group (1992–2024)", "Percentage of OADS-URLs from each discipline, 1992 to 2024 combined",
           "% of OADS-URLs from d = OADS-URLs in d / OADS-URLs in all disciplines × 100; label = count (%)"),
          ("Percentage of OADS-URLs from each discipline, per year", None,
           "% of OADS-URLs from d (y) = OADS-URLs in d in year y / OADS-URLs in all disciplines in year y × 100; each year adds up to 100%")]
for part in "ABC":
    for x in sp[part]:
        for old_t, new_t, sub in PREFIX:
            if x["title"].startswith(old_t):
                if new_t:
                    x["title"] = new_t + x["title"][len(old_t):]
                x["subtitle"] = sub + ("; citation links left out" if x.get("version") == "nocite" else "")
                break
for part in "ABC":   # practice charts: bullets beside the chart so the chart can be larger
    for x in sp[part]:
        if "increased the practice" in x["title"]:
            x["layout"] = "side"
for part in "ABC":
    for x in sp[part]:
        if x["title"].startswith("RQ1.2: What drives the change in the OADS-URL fraction (XML + MD merged)"):
            x["title"] = x["title"].replace("RQ1.2: What drives the change in the OADS-URL fraction (XML + MD merged)",
                                            "RQ1.2: Change in the OADS-URL fraction split into O and G, by period (merged)")
for part in "ABC":
    for x in sp[part]:
        if x["title"] == "Where citation links come from":
            x["title"] = "Citation links: does the URL appear in the sentence EnSU classified?"
            x["subtitle"] = "All citation-link mentions, 1992 to 2024; sentence = the target sentence EnSU classified"
for part in "ABC":
    for x in sp[part]:
        if x["title"] == "Where OADS-URLs point: hosting services":
            x["title"] = "Hosting service type of OADS-URLs, by class"
            x["subtitle"] = "% of class c on service type s = OADS-URLs of class c hosted on s / OADS-URLs of class c × 100; service type from the URL's host"
# OADS-paper / URL-paper terms in the formula lines; risk slide retitled
NC = "; papers with ≥ 1 URL here = papers with ≥ 1 URL that is not a citation link"
SUBS = [("Percentage of papers with at least one OADS-URL, per year",
         "% = OADS-papers (y) / papers with ≥ 1 URL (y) × 100; same for author-provided and for third-party OADS-URLs"),
        ("Percentage of papers with author-provided dataset URLs, software URLs or both, per year",
         "% = papers with author-provided dataset URLs only, software URLs only, or both (y) / papers with ≥ 1 URL (y) × 100"),
        ("RQ1.3: Papers with each OADS-URL class, by year",
         "% of papers with class c (y) = papers with ≥ 1 OADS-URL of class c (y) / papers with ≥ 1 URL (y) × 100"),
        ("RQ1.3: Author-provided vs third-party, by arXiv group (merged)",
         "% = papers in d with ≥ 1 author-provided (or third-party) OADS-URL (y) / papers in d with ≥ 1 URL (y) × 100; crossing = first year author-provided stays above third-party through 2023"),
        ("Which arXiv groups increased the practice: % of papers with OADS-URLs, by year",
         "% = OADS-papers in d (y) / all arXiv papers in d (y) × 100; arXiv papers per discipline from the arXiv snapshot (primary category)"),
        ("Which arXiv groups increased the practice: OADS-URLs per paper, by year",
         "OADS-URLs per paper = OADS-URLs in d (y) / all arXiv papers in d (y)")]
for part in "ABC":
    for x in sp[part]:
        for t0, sub in SUBS:
            if x["title"].startswith(t0):
                x["subtitle"] = sub + (NC if x.get("version") == "nocite" else "")
        if x["title"] == "RQ1.4: Risk indicators for endangered OADS, by year (merged)":
            x["title"] = "RQ1.4: % of OADS-URLs with each URL feature, by year (merged)"
            x["subtitle"] = "% = OADS-URLs with the feature (y) / OADS-URLs (y) × 100; feature read from the URL text"
for part in "ABC":   # top-20 chart: chart left, bullets right, white box hugs the chart
    for x in sp[part]:
        if "20 most-cited third-party OADS-URLs" in x["title"]:
            x["layout"] = "side"; x["fit"] = True
for part in "ABC":
    for x in sp[part]:
        if "20 most-cited third-party OADS-URLs" in x["title"]:
            x["subtitle"] = "Papers containing the URL, 1992 to 2024; each URL counted once per paper"
json.dump(sp, open(f"{D}/final_spec_v3.json", "w"), indent=1)
print("ok", sum(len(sp[p]) for p in "ABC"))
