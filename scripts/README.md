# arXiv XML URL Classification: Analysis Scripts

Analyses of the EnSU classifier output on arXiv XML URL contexts (1992–2024). One script per analysis; all share `common.py`.

## Setup

Put these in one working folder (the scripts can live anywhere):

```
working-folder/
├── xml-classification/      1992_predictions.csv … 2024_predictions.csv
└── disciplines/             from 12_discipline_mapping.py (see "Discipline mapping")
```

Run every command from the working folder:

```
python /path/to/oads_analysis/run_all.py
```

Requirements: Python 3.9+, `pandas`, `numpy`, `matplotlib`, `tldextract` (scripts 08, 10, 11; uses its bundled public-suffix list, no network); `requests` for scripts 09 and 12.

**First run:** reads the 33 CSVs once (about 3 minutes) and saves `cache/urls.pkl`. Later runs load the cache in seconds. Delete `cache/` if the CSVs change.

**Disciplines:** run `12_discipline_mapping.py` once (any computer with internet; see "Discipline mapping") and put its `disciplines/` folder in the working folder. It is needed for:
- disciplines for every year (scripts 02 and 06). Without it, only old-style IDs (`astro-ph/0501003`, up to March 2007) name their archive, and all 2007+ papers are "unknown".
- rates over all arXiv papers, including papers with no URLs (scripts 02 and 03).

## Scripts

| Script | Question | Runtime* |
|---|---|---|
| `run_all.py` | Runs 01–08 and 11 (and 10 if crawl results exist) | 3 min |
| `01_url_distribution.py` | Distribution of classified URLs, overall and by year | 5 s |
| `02_discipline.py` | RQ2: distribution by discipline; discipline × year; adoption year (every level) | 1–2 min |
| `03_paper_prevalence.py` | RQ1: what share of papers link to datasets/software, by year | 15 s |
| `04_dataset_vs_software.py` | RQ4: papers with dataset only / software only / both | 15 s |
| `05_paper_distribution.py` | How many OADS-URLs a paper has | 15 s |
| `06_sharing_vs_reuse.py` | RQ3: sharing vs reuse by discipline and period (every level) | 1 min |
| `07_location.py` | RQ5: URL distribution per document location (body / footnote / references) | 10 s |
| `08_hosting_service.py` | RQ6: hosting services, persistent (DOI-based) share | 15 s |
| `09_alive_dead_check.py` | RQ7: checks every unique OADS-URL (run on Wahab) | many hours |
| `10_alive_dead_analysis.py` | RQ7: alive/dead rates from the crawl results | 20 s |
| `11_domain_ranking.py` | Top domains and hosts, no categories; GitHub breakdowns | 30 s |
| `12_discipline_mapping.py` | Discipline of every paper (arXiv taxonomy + OpenAlex); standalone, needs internet | 3–6 h |

\* with the cache built. Every script writes to `analysis_out/<script name>/`.

## Definitions used by all scripts

- **Classes:** General URL, Author-provided dataset, Author-provided software, Third-party dataset, Third-party software, Project.
- **OADS-URLs:** every class except General URL (`OADS_CLASSES` in `common.py`).
- **Sharing:** author-provided dataset or software. **Reuse:** third-party dataset or software.
- **Year:** from the file name (`2005_predictions.csv` → 2005).
- **Discipline:** from the paper's primary arXiv category, at three levels: arXiv group (8), research field (11, `field_map.csv`), arXiv category (153). See "Discipline mapping". Cross-listings are recorded but not counted.
- **URL level vs paper level:** URL-level counts every extracted URL row. Paper-level counts each paper once; within a paper, the same URL is counted once.

## What each script does

### 01 URL distribution
- Fraction of All URLs = Class Count / Total Extracted URL Count × 100
- Fraction of OADS-URLs = Class Count / Total OADS-URL Count × 100

`table1_overall.csv` (all years), `table2_by_year.csv`, `data_quality.csv` (rows read, malformed rows dropped, papers per year), `fig1_fraction_of_all_urls_by_year.png`, `fig2_fraction_of_oads_urls_by_year.png`.

### 02 Discipline (RQ2)
Runs once per discipline level (arxiv_group, field, arxiv_category; OpenAlex levels are switched off, see below) into `analysis_out/02_discipline/<level>/`. Per level: the two fractions per discipline (`table3_by_discipline.csv`); per discipline × year (`table4_discipline_year.csv`): OADS-URLs as % of all URLs, % of papers sharing, and, at arXiv levels, all arXiv papers in that cell and % of all arXiv papers sharing; `adoption_year.csv`: first year a discipline's sharing rate reaches 5%, 10%, 20% and stays there 3 years in a row (only discipline-years with at least 100 papers; a single noisy year does not count). Heatmaps 1993–2024: `fig3` (Fraction of All URLs that are OADS-URLs), `fig4` (% of papers sharing), top 15 disciplines by URL volume, sparse cells blank. `fig5`: sharing over time, one line per discipline (arXiv group and OpenAlex domain only).

### 03 Paper prevalence (RQ1)
Per year: % of papers with at least one URL of each class, any OADS-URL, sharing, reuse. Base: papers with at least one extracted URL; with the metadata, also all arXiv papers. `paper_prevalence_by_year.csv`, `fig5`, `fig6`.

### 04 Dataset vs software (RQ4)
Each paper falls in one group: dataset only, software only, both, neither. Two scopes: sharing (author-provided only) and any OADS (author-provided + third-party). `cooccurrence_by_year.csv`: 2×2 counts and odds ratio (OR > 1: papers sharing software are more likely to also share a dataset). `fig7`, `fig8`.

### 05 Paper distribution
Distinct OADS-URLs per paper, among papers with at least one: mean, median, p90, p99, max, Gini, share of URLs in the top 1% and 10% of papers. Kinds: all OADS, dataset, software, sharing. `summary_overall.csv`, `summary_by_year.csv`, `histogram.csv`, `fig9_ccdf.png` (log-log).

### 06 Sharing vs reuse (RQ3)
Per discipline and period (1996–2006, 2007–2014, 2015–2023), at every level as in 02: sharing rate and reuse rate (% of papers). `fig10` places each discipline at (reuse, sharing) with an arrow from its first to its last period. Needs the discipline mapping to show more than the first period.

### 07 Location (RQ5)
The script 01 distribution (Count, Fraction of All URLs, Fraction of OADS-URLs) within each document location: Body, Footnote, References. `distribution_by_location.csv`, `distribution_by_location_year.csv`, `class_by_location.csv` (where each class sits: % in each location). `fig11a`: Fraction of OADS-URLs for each class, per location; `fig11b`: Fraction of All URLs that are OADS-URLs, per location over time; `fig11c`: % of each OADS class's URLs that are in the references, over time.

**Footnotes:** the current classifier output has only `main_text` and `references`, so footnote URLs are counted in Body. GROBID's TEI marks footnotes (`<note place="foot">`); once the extraction step writes `footnote` as the location, the script reports three locations with no code change (delete `cache/` first).

### 08 Hosting service (RQ6)
Each URL gets a **service** (GitHub, GitHub Pages, Zenodo, CDS Strasbourg ...) and a **service type**, using the curated maps described in "Hosting-service maps" below. Results cover all OADS-URLs together and each OADS class.

Outputs: `service_types_by_class.csv`, `top_services_by_class.csv`, `service_types_by_year.csv`, `github_granularity.csv` (repository root / inside a repository / user-org page), `persistent_by_year.csv` (DOI or Handle link, or on a research data repository), `mapping_coverage.csv`, `unmapped_top_domains.csv` (top 200 domains still "Other website": candidates to add to the map), `fig12a` (types over time), `fig12b` (% of each class's URLs per service type), `fig12c` (persistent links over time), `fig12d` (all service types).

### 11 Domain ranking
Ranks domains with no categories, at two levels: full host (`cs.stanford.edu`, `user.github.io`) and registered domain (`stanford.edu`, `github.io`, via the Public Suffix List). Top 100 per scope (all OADS and each class), each with its share, cumulative share, papers, and how the map classifies it ("mapped as"). Also: `coverage.csv` (how many domains cover 50/80/90/95% of URLs), `domains_by_era.csv`, `github_family.csv` (github.com, GitHub Pages, Gist, raw ...), `github_granularity.csv`. Use it to review and extend the map.

**Research field level (`field_map.csv`).** arXiv's archive level is uneven: cs and math are one archive each, while physics is split into about 13 archives (High Energy Physics alone has four: Phenomenology, Theory, Experiment, Lattice). The research field level maps every archive to a field of comparable breadth: Computer Science; Mathematics; Statistics; Electrical Engineering and Systems Science; Quantitative Biology; Economics and Finance (econ, q-fin); Astrophysics, Gravitation and Cosmology (astro-ph, gr-qc); High Energy and Nuclear Physics (hep-*, nucl-*); Condensed Matter and Materials Physics; Quantum Physics; General and Applied Physics (physics, nlin, math-ph). Edit `field_map.csv` to change it. The archive level is still available: add `"arxiv_archive"` to `DISCIPLINE_LEVELS` in `common.py`.

**Discipline names in figures and tables.** Figures show full names (e.g. "Computer Vision and Pattern Recognition", "High Energy Physics - Phenomenology"), never arXiv codes. A name shared by two categories gets its group added ("Machine Learning (Computer Science)" / "Machine Learning (Statistics)"). Tables keep the code in an `arxiv_code` column next to the name.

## Discipline mapping (script 12)

Standalone: copy `12_discipline_mapping.py`, `arxiv_taxonomy.csv` and `paper_ids.csv` (the 898,658 paper IDs, with year) to any computer with internet.

1. `pip install pandas requests`
2. Download the arXiv metadata snapshot: Kaggle, dataset "arXiv" by Cornell University (file `arxiv.zip`, a few GB; the script reads the zip directly, no need to unzip). With the Kaggle CLI: `kaggle datasets download -d Cornell-University/arxiv`.
3. Run:
   ```
   python 12_discipline_mapping.py --ids paper_ids.csv --snapshot arxiv.zip --mailto your@odu.edu --api-key YOUR_KEY
   ```
   Add `--api-key YOUR_KEY` (free OpenAlex key). Optional: `--title-fallback` (OpenAlex exact-title match for papers the DOI lookup misses; one search per paper, costly against the daily budget), `--skip-openalex`, `--step arxiv|arxivapi|openalex|combine`.
4. Copy the output folder `disciplines/` (`paper_disciplines.csv`, `arxiv_paper_counts.csv`, `mapping_report.txt`) into the working folder of the analysis scripts and rerun `run_all.py`.

The script is resumable: if it stops (laptop asleep, network down), rerun the same command and it continues. Steps and time: arxiv snapshot (about 2 min) → arXiv API for papers missing from the snapshot (3 s per 100 papers) → OpenAlex (about 9,000 requests of 100 papers, 1–2 h) → combine (2 min). **OpenAlex needs a free API key** (openalex.org → settings/api, pass `--api-key`): requests are billed against a daily budget that refills at midnight UTC, and without a key it covers only about 100,000 papers a day. When the budget runs out, the script saves progress, writes `paper_disciplines.csv` with what is done, and stops; rerun the same command after midnight UTC.

**arXiv taxonomy (primary).** The primary category is chosen by the authors and checked by arXiv moderators; every paper has one. `arxiv_taxonomy.csv` maps every category to its archive and group (8 groups: Computer Science, Economics, Electrical Engineering and Systems Science, Mathematics, Physics, Quantitative Biology, Quantitative Finance, Statistics). Pre-2007 archives later folded into current categories are mapped (`alg-geom` → math.AG, `cmp-lg` → cs.CL, `chao-dyn` → nlin.CD ... 18 in total; 15 occur in this data). Notes:
- In the snapshot the primary category is the first one listed; the arXiv API fallback reads it explicitly.
- astro-ph had no subcategories before 2009, and cond-mat, physics, math and cs had papers without one in the early years; those papers keep the archive as category ("no subcategory"). Use group or archive level for trends across 2009.
- `cross_listed_other_group` marks papers also listed in another group (interdisciplinary papers).

**OpenAlex (secondary; switched off).** In the real run the arXiv-DOI lookup matched only 32% of the papers it tried (16,180 of 50,000), so the OpenAlex levels are left out of `DISCIPLINE_LEVELS`; add them back only with a lookup that matches most papers. Description: domain (4) → field (26) → subfield (about 250) → topic, assigned by OpenAlex's classifier from title, abstract and citations. The same scheme covers every source, so it supports comparison with other corpora (e.g. PMC). Papers are found by their arXiv DOI (`10.48550/arXiv.<id>`); preprints that OpenAlex merged into a journal version can be missed, which `--title-fallback` partly recovers. `mapping_report.txt` gives the match rate per year; report it next to any OpenAlex-based result.

**Levels in the analyses.** `DISCIPLINE_LEVELS` and `DEFAULT_LEVEL` in `common.py` set which levels scripts 02 and 06 run and which one fills the `discipline` column.

## Hosting-service maps

Two CSV files next to the scripts hold every curation decision. Edit them, not the code, then rerun 08 / 10 / 11.

- `domain_map.csv`: `level` (host / wildcard / domain), `pattern`, `service`, `service_type`, `note`. A wildcard matches any subdomain (`ipac.caltech.edu` matches `irsa.ipac.caltech.edu`).
- `doi_prefixes.csv`: DOI prefix → service (`10.5281` → Zenodo, `10.17909` → MAST, `10.1016` → Elsevier ...).

A URL is matched in this order; the step is recorded in `mapped_by`:
1. `mailto:` or a host without a dot (`https://github`, `https://cran`) → Extraction defect
2. `doi.org` links → DOI prefix map; unknown prefixes → "DOI (other publisher)", Unresolved pointer
3. Private / loopback address → Extraction defect
4. Exact host, then wildcard host (longest first)
5. Host rules: `gitlab.*`, `git.*`, `gitea.*`, `forge.*` subdomains → Self-hosted Git; `dataverse.*` → Dataverse
6. Registered domain
7. TLD rules: `.edu`, `.edu.xx`, `.ac.xx`, `uni*` domains → Institutional; `.gov`, `.gov.xx`, `.mil`, `.int` → Government & national lab
8. Anything else → "Other website" (the domain is kept as the service name)

**Service types (18):** Code hosting · Project pages & web apps · Snippets & raw files · Research data repository · Data archive & facility · ML model & dataset hubs · Package registry & software index · Software project site · Cloud storage · Company / vendor site · Literature & scholarly service · Web platform & media · Web archive · Institutional · Government & national lab · Unresolved pointer · Extraction defect · Other website.

**Rule for service types:** a host is typed by what the platform *is* (repository host, website, archive, registry, hub ...), never by what it holds. Whether a link is data or software comes from the classifier label, so a dataset on GitHub is "Author-provided dataset x Code hosting".

**Key decisions in the map:**
- Google Colab = Project pages & web apps (a notebook environment that runs code, not a repository). Hugging Face, Kaggle, OpenML, Papers with Code, Grand Challenge = ML model & dataset hubs (community hubs with model/dataset cards, like package registries are for software).
- `github.com` = repositories. GitHub Pages = `*.github.io` plus legacy `user.github.com` subdomains (Pages used `.github.com` before 2013). GitHub's own sites (`docs.`, `api.`, `help.github.com` ...) = Company / vendor site. Gists and `raw.githubusercontent.com` = Snippets & raw files. `git.io` (GitHub's shortener) = Unresolved pointer.
- Multi-service domains are split by host: `sites.google.com` (Project pages), `drive.google.com` (Cloud storage), `code.google.com` (Google Code, defunct, Code hosting).
- Data archives hosted at universities are mapped by host before the `.edu` rule: `snap.stanford.edu`, `archive.ics.uci.edu`, `*.ipac.caltech.edu`, `cxc.harvard.edu` ...
- Publisher DOIs and links (Elsevier, APS, ACM, arXiv, NASA ADS ...) are "Literature & scholarly service": usually the classifier labeling a paper link as a dataset or software.
- URL shorteners (bit.ly, tinyurl, goo.gl, git.io) and unknown DOIs are "Unresolved pointer". The alive/dead crawl's final URL can resolve them later.

### 09 Alive/dead check (RQ7), run on Wahab
1. Set `CONTACT` at the top of the script to your email (it goes in the User-Agent).
2. Pilot: `python 09_alive_dead_check.py --sample 2000`
3. Full run (about 390k unique URLs; GitHub alone is about 140k; expect many hours): `python 09_alive_dead_check.py`
4. Optional Internet Archive pass for non-live URLs: `python 09_alive_dead_check.py --wayback`

The script is **resumable**: after a crash or SLURM time limit, rerun the same command and finished URLs are skipped. It repairs extraction slips (`urlhttps://`, `ttps://`, missing scheme, trailing punctuation), limits requests per host, and backs off on HTTP 429/503.

| State | Meaning |
|---|---|
| alive | final response 2xx (after redirects) |
| dead | 404 / 410, unknown host, connection refused |
| uncertain | 401 / 403 / 429 / 5xx, timeout, TLS error |
| not_checked | ftp and other non-HTTP schemes, localhost, private addresses |

Soft-404 test: for each host with a live URL, it requests a random path that cannot exist. If the host answers 200, its live URLs become "alive (unverified)" in script 10. Outputs: `check_results.csv`, `soft404_hosts.csv`, `wayback.csv`.

### 10 Alive/dead analysis (RQ7)
Copy `analysis_out/09_alive_dead/` from Wahab into the working folder, then run. % alive / dead / uncertain per class, per year (sharing vs reuse), per hosting service and service type. **Effective availability:** % of papers sharing vs % of papers whose shared URL still resolves. With `wayback.csv`: % of non-live URLs archived. `fig14`, `fig15`.

## Data handling

- **Malformed rows** (class label or location not valid, from shifted columns) are dropped: 37 rows in total. See `data_quality.csv`.
- **GROBID temp paths:** 21,879 URLs (0.5%) look like `file://localhost/opt/grobid/grobid-home/tmp/github.com/x/y`, where GROBID resolved a relative link against its temp folder. The loader strips the prefix, so the URL becomes `github.com/x/y`. Classes are unchanged.
- **Time period:** papers before 1991 (the Web going public) are excluded (none exist: the data starts in 1992). URLs to a service in a paper first submitted before the service launched (GitHub 2008, Zenodo 2013, YouTube 2005 ... see `SERVICE_LAUNCH_YEAR` in `common.py`) come from later revisions and are excluded: 12 rows, listed in `cache/excluded_rows.csv`. The year is the arXiv first-submission year, which matches the arXiv ID for every row.
- **Sparse years:** tables keep every year. Line charts leave out years with fewer than 1,000 URL rows (1992–1995). 2024 is partial (10,048 papers vs 115,812 in 2023) and is marked with a hollow marker.
- **Settings** (thresholds, periods, partial years, class groups) are constants at the top of `common.py` and of each script.

## Cleaning: truncated URLs, boilerplate, publisher URLs (scripts 13-15)

| Script | What it does | Run |
|---|---|---|
| `13_truncated_urls.py` | Lists truncated / broken URLs with a reason (no dot in host, ends with -, continues in the sentence, bare host, broken scheme, malformed, identifier read as arXiv link, local file, email). **Listed only, never removed.** | `python 13_truncated_urls.py` |
| `14_boilerplate_and_publishers.py` | Lists boilerplate URLs (removed in clean mode) and publisher URLs (kept, labelled article/DOI, supplementary material, or journal/landing page) with how each was identified; lists unknown DOI prefixes. | `python 14_boilerplate_and_publishers.py` |
| `tools/doi_registration_agency.py` | Asks doi.org which agency registered each unknown DOI prefix (Crossref = publisher, DataCite = data repository). Needs the web: run on your computer or Wahab, then rerun 14. | `python tools/doi_registration_agency.py analysis_out/14_boilerplate_and_publishers/doi_prefixes_unknown.csv --mailto you@odu.edu` |
| `15_alive_input.py` | Cleaned unique OADS-URLs, a stratified 2,000-URL pilot, and a SLURM job for the alive check on Wahab. | `OADS_CLEAN=1 python 15_alive_input.py` |

**Clean mode.** `OADS_CLEAN=1` in front of any script drops boilerplate rows before the analysis and writes to `analysis_out_clean/` (or `analysis_out_slides_clean/` with `OADS_SLIDES=1`), so original and cleaned results sit side by side. Boilerplate is decided by the URL itself (`common.boilerplate_reason`), never by words in the sentence. The flags are cached in `cache/boilerplate_flags.pkl` and rebuilt when `common.py` or a map file changes.

**Publisher lists.** `publisher_hosts.csv` (166 hosts: 137 publishers from the Nishikawa-Pacher 2022 top-100 list plus STEM society and proceedings publishers; 29 preprint servers and indexes such as arXiv, NASA ADS, SSRN, HAL, which are *not* publishers) and `doi_prefixes.csv` (DOI prefix -> registrant; note = publisher / preprint server / data repository). Publisher URLs are never removed from any count.

### Alive check: order of runs
1. `python 09_alive_dead_check.py --input alive_input/oads_urls_clean.csv` (resumable; rerun the same command after an interruption)
2. FTP links: `python 09_alive_dead_check.py --retry-not-checked` checks ftp:// links (anonymous FTP login; 550 = dead) that an older version skipped. Newer versions check FTP in the main run.
3. A few days later: `python 09_alive_dead_check.py --recheck` retries temporary failures (timeouts, connection/TLS errors, 5xx, 429, unknown host) with a longer timeout. A URL counts as dead or uncertain only if it fails both times.
4. Optional: `python 09_alive_dead_check.py --wayback`
5. `OADS_CLEAN=1 python 10_alive_dead_analysis.py`. Besides soft-404 hosts, it now also marks deep links redirected to the site homepage as "alive (unverified)", and redirects to a sign-in page as "uncertain". `state_reasons.csv` lists every state with the detail behind it.
