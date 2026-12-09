# OADS-URLs in arXiv: how to run the code

## 1. Set up the environment (once)

```
conda create -n oads python=3.11 -y
conda activate oads
cd /path/to/Availability-Analysis/oads_pipeline
pip install -r requirements.txt
conda install -c conda-forge nodejs -y        # only if you want the slides (python run_oads.py --only slides)
```

Run `conda activate oads` again every time you open a new terminal.

## 2. Put the input files in place

```
Availability-Analysis/
  xml-classification/     <year>_predictions.csv from XML (columns: paper_id, url, location, pred_label_name)
  md-classification/      <year>_predictions.csv from MD (same columns)
  arxiv.zip               Kaggle "arXiv Dataset" metadata snapshot
  oads_pipeline/          this folder
```

Then edit `oads_pipeline/config.yaml`:
- `mailto:` (line 63): your email, in quotes;
- the folder paths, if your files are somewhere else.

## 3. Commands

Run these from inside `oads_pipeline/`, with `conda activate oads`:

| Command | What it does |
| --- | --- |
| `python run_oads.py --sample 40000` | Quick test on the first 40,000 rows of each file (about 20 min). Output goes to `pipeline_out_sample/` |
| `python run_oads.py` | Full availability run: pipeline, metadata, analysis, comparison. No slides. Output goes to `pipeline_out/` |
| `python run_oads.py --from analysis` | Restart at a step (pipeline, meta, openalex, analysis, compare) |
| `python run_oads.py --only compare` | Run one step |
| `python run_oads.py --only slides` | Make the two slide decks. Never runs unless you ask for it |
| `bash run_openalex.sh` | OpenAlex topics for every paper, in the background; asks for your API key. Log: `logs/openalex.log` |

To follow a run in the background: `tail -f logs/<name>.log`. Ctrl+C stops watching, not the run.

## 4. What each step does and what it writes

### Step `pipeline`: builds the dataset (scripts in `pipeline/`)

| Script | What it does | Output | What is in it |
| --- | --- | --- | --- |
| `s1_ingest.py` | Reads every prediction CSV; drops rows with an invalid label or location | `s1_mentions/arxiv/<xml or md>/<year>.parquet` | One row per mention: `doc_id`, `year`, `location`, `url_raw`, `label`, class probabilities, the sentences around the URL |
| `s2_normalize.py` | Cleans and repairs each URL; builds the key that identifies a URL across papers; marks URLs to remove (boilerplate, invalid) | `s2_urlmap/arxiv/<format>/<year>.parquet` | `url_raw`, `url_clean`, `url_key`, repair `flags`, `host`, `removed_reason` |
| `s3_merge.py` | One row per paper and URL; merges XML and MD ("XML + MD merged") | `s3_doc_urls/arxiv/...` | `doc_id`, `year`, `url_key`, `url_clean`, `n_mentions`, `locations`, class and provider in that paper, `kept`, `removed_reason` |
| `s4_resolve.py` | Final class of each URL by majority vote across all papers citing it | `s4_urls/<merged, xml, md>/` | One row per unique URL: `n_papers`, vote counts per class, `final_class`, a flag when the vote needs checking |
| `check_regression.py` | Checks that the XML-only numbers match the ones reported earlier | `regression.csv` | Expected vs measured papers, URLs, unique URLs, OADS-URLs |
| `report.py` | Summary of the run | `REPORT.md`, `totals_by_scope.csv`, `removed_by_reason*.csv` | Totals per format; URLs removed, by reason and class |

### Step `meta`: arXiv discipline of every paper (`scripts/12_discipline_mapping.py`)

| Output (in `pipeline_out/meta/disciplines/`) | What is in it |
| --- | --- |
| `paper_disciplines.csv` | One row per paper: `paper_id`, `year`, arXiv category, discipline, field. After the `openalex` step, also `oa_domain`, `oa_field`, `oa_subfield`, `oa_topic` |
| `arxiv_paper_counts.csv` | arXiv papers per year and discipline (the denominators) |
| `mapping_report.txt` | How many papers got a discipline, and from which source |

### Step `analysis`: every table and chart (scripts in `analysis/`, output in `pipeline_out/analysis/`)

Each chart is saved as a PNG next to the CSV it is drawn from. Files ending `_all` count every URL; files ending `_nocite` leave citation links out.

| Script | What it does | Output |
| --- | --- | --- |
| `build.py` | Builds the tables every chart uses | `oads.parquet`: each OADS-URL once per paper, with `doc_id`, `year`, discipline (`group`, `field`), `url_key`, `url_clean`, final class (`cls`), class in that paper (`cls_own`), `locations`, citation flag (`cite`), `scope` (xml, md, merged). Also `cells.parquet` (counts per year, discipline and class), `docs.parquet` (one row per paper) and `url_flags.parquet` (citation-link flags) |
| `mentions.py` | Mentions per final class | `deck/mentions_by_class.csv` |
| `cite_context.py`, `combine_cite_context.py` | Citation-link check over every mention | `cite_context/cite_context_all_years.csv` |
| `rq1_1.py` | RQ1.1: OADS-URL fraction and class composition | `rq1_1/oads_pct_by_year.csv`, `class_composition_by_year.csv`, `oads_pct_by_group_year.csv`, two summary tables |
| `rq1_2.py` | RQ1.2: OADS-URLs (O) and General URLs (G) per paper | `rq1_2/O_G_by_year.csv`, `table_decomposition.csv`, `table_decomposition_by_group.csv` |
| `rq1_3.py` | RQ1.3: papers with author-provided vs third-party OADS-URLs | `rq1_3/pct_papers_by_year.csv`, `table_crossing_year.csv` |
| `rq1_4.py` | RQ1.4: location in the paper, hosting service types, code-hosting level, risk indicators | `rq1_4/service_types_by_year.csv`, `table_location_by_class.csv`, `github_level_by_year.csv`, `risk_indicators_by_year.csv`, `oads_url_hosting.parquet` (host and hosting type of every URL), and more |
| `rq1_5.py` | RQ1.5: how many papers cite each OADS-URL; most-cited third-party URLs | `rq1_5/frequency_unique_urls_by_n_papers.csv`, `concentration_by_year.csv`, `top20_third_party_merged.csv`, `top10_third_party_by_group_period.csv` |
| `top_hosts.py` | Top 20 hosts, author-provided vs third-party | `rq1_4/top20_hosts_by_provider.csv` |
| `deck.py`, `part_c.py`, `slides_v3.py` | Tables and charts for the remaining results (by discipline, field, location, service type) | `deck/s<slide>_*.csv`, `deck/c*_*.csv`, `deck/v3_*.csv` |

### Step `compare`: comparison with Escamilla et al. (2023)

`analysis/emily_compare.py` puts our data on the same axes as Escamilla et al. Output goes to `pipeline_out/analysis/emily/`:

| File | Content |
| --- | --- |
| `yearly_by_format.csv`, `monthly_by_format.csv` | OADS-URLs per paper over time |
| `table2_top15_emily_vs_ours.csv` | Top 15 hosts in both studies |
| `hostname_frequency_buckets.csv` | Hosts by number of URLs |
| `headline_numbers.csv` | Headline numbers |


### Step `slides`: only when you ask (`python run_oads.py --only slides`)

`headlines.py`, `v3_spec.py` and `terse.py` write the slide titles, bullets and notes (`deck/final_spec_v3.json`). `deck.js` and `emily_deck.js` then build `oads_findings_MD_XML_merged.pptx` and `oads_vs_escamilla_2023.pptx`. This step needs Node.js.

## 5. Running on Wahab

```
bash wahab/setup_env.sh                                   # once, on the login node
sbatch wahab/test_sample.slurm                            # availability, quick test
sbatch wahab/run_all.slurm                                # availability, full run
squeue -u $USER                                           # job status; logs are in logs/
```

The metadata and OpenAlex steps need internet on the compute node. Check with:

```
srun --pty -t 00:05:00 curl -sI https://api.openalex.org | head -1
```

No GPU is needed for any of this code.
