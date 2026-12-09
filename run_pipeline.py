"""
OADS pipeline: one command runs every stage in order.

    python run_pipeline.py                     # all stages; unchanged stages are skipped
    python run_pipeline.py --sample 20000      # quick test: first 20,000 rows of each file
    python run_pipeline.py --force             # redo every stage
    python run_pipeline.py --from s3           # start at a stage (earlier stages must have run)
    python run_pipeline.py --only s4           # one stage
    python run_pipeline.py --config other.yaml

Stages
    s1  ingest        prediction CSVs -> mentions (Parquet), one file per corpus/format/year
    s2  normalize     distinct raw URL strings -> url_clean, url_key, flags, boilerplate reason
    s3  merge         mentions -> document-URL pairs; formats merged with the configured rule
    s4  resolve       pairs -> unique URLs; type vote across papers and flags
    check             regression check against the numbers already reported
    report            pipeline_out/REPORT.md
Settings are in config.yaml. A stage is skipped when its inputs, code and settings are unchanged.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import util as U                                   # noqa: E402
from pipeline import s1_ingest, s2_normalize, s3_merge, s4_resolve, check_regression, report  # noqa: E402

STAGES = [
    ("s1", "ingest", lambda cfg, a: s1_ingest.run(cfg, a.force)),
    ("s2", "normalize and flag", lambda cfg, a: s2_normalize.run(cfg, a.force, a.workers)),
    ("s3", "merge formats", lambda cfg, a: s3_merge.run(cfg, a.force)),
    ("s4", "class resolution", lambda cfg, a: s4_resolve.run(cfg, a.force)),
    ("check", "regression check", lambda cfg, a: check_regression.run(cfg)),
    ("report", "report", lambda cfg, a: report.run(cfg)),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml"))
    ap.add_argument("--from", dest="start", choices=[s[0] for s in STAGES])
    ap.add_argument("--only", choices=[s[0] for s in STAGES])
    ap.add_argument("--force", action="store_true", help="redo stages even if unchanged")
    ap.add_argument("--sample", type=int, help="read only the first N rows of each file (quick test); "
                                               "outputs go to <out_dir>_sample")
    ap.add_argument("--workers", type=int, help="processes for S2 (default: CPU count - 1)")
    a = ap.parse_args()

    cfg = U.load_config(a.config)
    if a.sample:
        cfg["sample_rows"] = a.sample
        cfg["out_dir"] += "_sample"
        cfg["regression"] = {**(cfg.get("regression") or {}), "expected": {}}   # numbers cannot match a sample
    if not os.path.exists(os.path.join(cfg["scripts_dir"], "common.py")):
        sys.exit(f"common.py not found in scripts_dir = {cfg['scripts_dir']} (set it in {a.config})")
    os.makedirs(cfg["out_dir"], exist_ok=True)
    names = [s[0] for s in STAGES]
    todo = [a.only] if a.only else names[names.index(a.start):] if a.start else names
    U.log(f"Config: {cfg['_path']}\nOutput: {cfg['out_dir']}\nStages: {', '.join(todo)}")
    t0 = time.time()
    for key, title, fn in STAGES:
        if key not in todo:
            continue
        U.log(f"\n== {key}: {title}")
        t = time.time()
        fn(cfg, a)
        U.log(f"-- {key} done in {time.time() - t:.0f}s")
    U.log(f"\nAll done in {(time.time() - t0) / 60:.1f} min. Summary: {os.path.join(cfg['out_dir'], 'REPORT.md')}")


if __name__ == "__main__":
    main()
