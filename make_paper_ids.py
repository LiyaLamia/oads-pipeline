"""Writes the list of paper IDs (with year when known) for the discipline mapping.

    python make_paper_ids.py OUT_DIR DEST [PREDICTION_FOLDER ...]

Uses the pipeline's S1 output in OUT_DIR when it exists. Otherwise (OpenAlex run before the pipeline)
it reads paper_id from every CSV in the prediction folders given after DEST.
"""
import glob
import os
import sys
import pandas as pd
import pyarrow.parquet as pq

out_dir, dest, folders = sys.argv[1], sys.argv[2], sys.argv[3:]
s1 = glob.glob(os.path.join(out_dir, "s1_mentions", "*", "*", "*.parquet"))
if s1:
    rows = [pq.read_table(f, columns=["doc_id", "year"]).to_pandas().drop_duplicates("doc_id") for f in s1]
    ids = pd.concat(rows).drop_duplicates("doc_id").rename(columns={"doc_id": "paper_id"})
    src = "the pipeline's S1 output"
else:
    # Rows broken by stray characters in the CSV leave junk in paper_id (S1 drops those rows);
    # keep only real arXiv IDs: 2101.00001 (new style) or hep-th/9901001 (old style).
    arxiv_id = r"^(\d{4}\.\d{4,5}|[a-z\-]+(\.[A-Za-z\-]+)?/\d{7})$"
    year_of, junk = {}, 0
    for folder in folders:
        files = sorted(glob.glob(os.path.join(folder, "*_predictions.csv")))   # same pattern as config.yaml
        if not files:
            print(f"  no *_predictions.csv files in {folder}, skipped")
        for f in files:
            header = pd.read_csv(f, nrows=0).columns
            if "paper_id" not in header:
                print(f"  skipped {f}: no paper_id column (columns: {', '.join(header[:8])})")
                continue
            col = pd.read_csv(f, usecols=["paper_id"], dtype=str)["paper_id"].dropna().str.strip().drop_duplicates()
            ok = col.str.match(arxiv_id)
            junk += int((~ok).sum())
            y = os.path.basename(f)[:4]
            for pid in col[ok]:
                if pid not in year_of or y < year_of[pid]:
                    year_of[pid] = y
            print(f"  {os.path.basename(folder)}/{os.path.basename(f)}: {len(year_of):,} papers so far", flush=True)
    if not year_of:
        sys.exit("No paper IDs found: run the pipeline first, or check the corpora folders in config.yaml.")
    ids = pd.DataFrame({"paper_id": list(year_of), "year": list(year_of.values())})
    src = f"the prediction files ({junk:,} malformed IDs skipped)"
os.makedirs(os.path.dirname(dest), exist_ok=True)
ids.sort_values("paper_id").to_csv(dest, index=False)
print(f"{len(ids):,} paper IDs from {src} -> {dest}")
