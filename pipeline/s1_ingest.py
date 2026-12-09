"""S1 ingest: prediction CSVs -> one Parquet file per corpus, format and year (the mentions table).

One row = one URL mention as the classifier saw it. Nothing is repaired here; rows with an unknown
label or location are counted and dropped (the same rule as common.py), so the regression check
can reproduce the reported numbers.
Output: out/s1_mentions/<corpus>/<format>/<year>.parquet and out/s1_mentions/quality.csv
"""
import os

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from . import util as U

BASE_COLS = ["paper_id", "url", "location", "pred_label_name"]
CHUNK = 200_000


def _ingest_file(path, year, keep, sample_rows, dest):
    head = pd.read_csv(path, nrows=0).columns.tolist()
    missing = [c for c in BASE_COLS if c not in head]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    prob_cols = [c for c in head if c.startswith("prob_")]
    extra = [c for c in keep if c in head]
    usecols = BASE_COLS + extra + prob_cols
    dtypes = {c: str for c in BASE_COLS + extra}
    dtypes.update({c: "float32" for c in prob_cols})
    q = {"rows_read": 0, "bad_label": 0, "bad_location": 0, "empty_url": 0, "rows_used": 0}
    writer, row0 = None, 0
    reader = pd.read_csv(path, usecols=usecols, dtype=dtypes, chunksize=CHUNK,
                         nrows=sample_rows or None, keep_default_na=False, na_values=[""])
    tmp = dest + ".tmp"
    for df in reader:
        n = len(df)
        df["mention_no"] = range(row0, row0 + n)
        row0 += n
        q["rows_read"] += n
        bad_lab = ~df["pred_label_name"].isin(U.LABELS)
        bad_loc = ~bad_lab & ~df["location"].isin(U.LOCATIONS)
        q["bad_label"] += int(bad_lab.sum())
        q["bad_location"] += int(bad_loc.sum())
        df = df[~bad_lab & ~bad_loc]
        q["empty_url"] += int(df["url"].isna().sum())       # kept; S2 marks them 'empty'
        t = pd.DataFrame({
            "doc_id": df["paper_id"].fillna("").str.strip(),
            "year": pd.Series(year, index=df.index, dtype="int16"),
            "location": df["location"],
            "url_raw": df["url"].fillna(""),
            "label": df["pred_label_name"],
            "mention_no": df["mention_no"].astype("int32"),
        })
        if prob_cols:
            p = df[prob_cols]
            t["p_max"] = p.max(axis=1).astype("float32")      # classifier confidence of its label
            for c in prob_cols:
                t[c] = p[c]
        for c in extra:
            t[c] = df[c]
        q["rows_used"] += len(t)
        tab = pa.Table.from_pandas(t, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(tmp, tab.schema, compression="zstd")
        writer.write_table(tab.cast(writer.schema))
    if writer is None:                                         # empty file
        pd.DataFrame(columns=["doc_id", "year", "location", "url_raw", "label", "mention_no"]).to_parquet(tmp)
    else:
        writer.close()
    os.replace(tmp, dest)
    return q


def run(cfg, force=False):
    rows = []
    for corpus, c in cfg["corpora"].items():
        for fmt, folder in c["formats"].items():
            if not os.path.isdir(folder):
                U.log(f"  S1 {corpus}/{fmt}: folder not found ({folder}), skipped")
                continue
            files = U.year_files(folder, c.get("file_pattern", "*_predictions.csv"))
            if not files:
                U.log(f"  S1 {corpus}/{fmt}: no prediction files in {folder}, skipped")
                continue
            for year, path in files.items():
                dest = U.out(cfg, "s1_mentions", corpus, fmt, f"{year}.parquet")
                man = U.out(cfg, "_manifests", "s1", corpus, fmt, f"{year}.json")
                fp = U.fingerprint([path], U.code("pipeline/s1_ingest.py"),
                                   [cfg["keep_columns"], cfg.get("sample_rows", 0)])
                if not force and U.is_done(man, fp, [dest]):
                    import json
                    with open(man) as f:
                        q = json.load(f)["quality"]
                    status = "unchanged"
                else:
                    q = _ingest_file(path, year, cfg["keep_columns"], cfg.get("sample_rows", 0), dest)
                    U.mark_done(man, fp, {"quality": q})
                    status = "read"
                rows.append({"corpus": corpus, "format": fmt, "year": year, **q})
                U.log(f"  S1 {corpus}/{fmt}/{year}: {q['rows_used']:,} mentions ({status})")
    # years ingested earlier whose source CSV was removed afterwards (to save disk) still count
    import glob
    import json
    seen = {(r["corpus"], r["format"], r["year"]) for r in rows}
    for man in glob.glob(os.path.join(cfg["out_dir"], "_manifests", "s1", "*", "*", "*.json")):
        c, f, y = man.split(os.sep)[-3], man.split(os.sep)[-2], int(os.path.basename(man)[:4])
        pq_ = os.path.join(cfg["out_dir"], "s1_mentions", c, f, f"{y}.parquet")
        if (c, f, y) not in seen and os.path.exists(pq_) and c in cfg["corpora"] and f in cfg["corpora"][c]["formats"]:
            with open(man) as fh:
                rows.append({"corpus": c, "format": f, "year": y, **json.load(fh)["quality"]})
    qual = pd.DataFrame(rows).sort_values(["corpus", "format", "year"])
    qual.to_csv(U.out(cfg, "s1_mentions", "quality.csv"), index=False)
    return qual


def mention_files(cfg, corpus=None, fmt=None):
    """[(corpus, format, year, path)] of S1 outputs."""
    res = []
    for c, conf in cfg["corpora"].items():
        if corpus and c != corpus:
            continue
        for f in conf["formats"]:
            if fmt and f != fmt:
                continue
            d = os.path.join(cfg["out_dir"], "s1_mentions", c, f)
            if os.path.isdir(d):
                for name in sorted(os.listdir(d)):
                    if name.endswith(".parquet"):
                        res.append((c, f, int(name[:4]), os.path.join(d, name)))
    return res
