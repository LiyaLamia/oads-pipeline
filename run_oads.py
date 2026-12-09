"""
OADS: one command runs the availability analysis, from the prediction CSVs to the tables and charts.

    python run_oads.py                    # all steps except slides; finished pipeline stages are skipped
    python run_oads.py --sample 20000     # quick test: first 20,000 rows of each file (output in pipeline_out_sample/)
    python run_oads.py --from analysis    # start at a step (earlier steps must have run)
    python run_oads.py --only openalex    # one step
    python run_oads.py --force            # redo the pipeline stages even if unchanged
    python run_oads.py --only slides      # the slides, only when you ask for them

Steps
    pipeline   S1 to S4 + report: prediction CSVs -> pipeline_out/ (run_pipeline.py)
    meta       arXiv discipline of every paper + arXiv paper counts (scripts/12_discipline_mapping.py, arXiv snapshot)
    openalex   OpenAlex topics for every paper (same script); only when metadata.openalex is true or --openalex is given
    analysis   tables and charts for RQ1.1 to RQ1.5 -> pipeline_out/analysis/
    compare    our results next to Escamilla et al. (2023): charts and CSVs -> pipeline_out/analysis/emily/
    slides     NOT run by default: slide text and the two decks (Node.js + pptxgenjs); only with --only slides
Settings are in config.yaml.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
STEPS = ["pipeline", "meta", "openalex", "analysis", "compare", "slides"]
ANALYSIS = [  # order matters: each script reads what the earlier ones wrote
    ["build.py"], ["mentions.py"], ["cite_context.py", "md"], ["cite_context.py", "xml"], ["combine_cite_context.py"],
    ["rq1_1.py"], ["rq1_2.py"], ["rq1_3.py"], ["rq1_4.py"], ["rq1_5.py"], ["deck.py"], ["part_c.py"],
    ["slides_v3.py"], ["top_hosts.py"]]
SLIDE_TEXT = [["headlines.py"], ["v3_spec.py"], ["terse.py"]]   # slide titles, bullets, notes: only for --only slides


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def run(cmd, env=None, cwd=None):
    log("  $ " + " ".join(cmd))
    r = subprocess.run(cmd, env=env, cwd=cwd)
    if r.returncode != 0:
        sys.exit(f"\nStopped: this command failed (exit code {r.returncode}):\n  {' '.join(cmd)}\n"
                 "Fix the error above, then rerun with --from <step> to continue.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--from", dest="start", choices=STEPS)
    ap.add_argument("--only", choices=STEPS)
    ap.add_argument("--sample", type=int, help="quick test on the first N rows of each file")
    ap.add_argument("--force", action="store_true", help="redo pipeline stages even if unchanged")
    ap.add_argument("--openalex", action="store_true", help="run the OpenAlex step even if config says false")
    a = ap.parse_args()

    cfgp = os.path.abspath(a.config)
    base = os.path.dirname(cfgp)
    cfg = yaml.safe_load(open(cfgp))
    absp = lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))
    out_dir = absp(cfg["out_dir"]) + ("_sample" if a.sample else "")
    scripts = absp(cfg["scripts_dir"])
    meta = cfg.get("metadata") or {}
    meta_dir = os.path.join(out_dir, "meta", "disciplines")
    ids_csv = os.path.join(out_dir, "meta", "paper_ids.csv")
    deck_file = absp(cfg.get("deck_file", "oads_findings_MD_XML_merged.pptx"))
    if a.sample:
        deck_file = deck_file.replace(".pptx", "_sample.pptx")

    todo = [a.only] if a.only else STEPS[STEPS.index(a.start):] if a.start else STEPS
    if not a.only and "slides" in todo:
        todo.remove("slides")                     # slides only when asked for: python run_oads.py --only slides
    if "openalex" in todo and not (meta.get("openalex") or a.openalex or a.only == "openalex"):
        todo.remove("openalex")
    log(f"Config: {cfgp}\nOutput: {out_dir}\nSteps: {', '.join(todo)}")
    t0 = time.time()
    env = dict(os.environ, OADS_OUT=out_dir, OADS_SCRIPTS=scripts, OADS_META=meta_dir, MPLBACKEND="Agg")
    m12 = [PY, os.path.join(scripts, "12_discipline_mapping.py"), "--ids", ids_csv, "--out", meta_dir]
    if meta.get("mailto"):
        m12 += ["--mailto", meta["mailto"]]

    for step in todo:
        log(f"\n== {step}")
        t = time.time()
        if step == "pipeline":
            cmd = [PY, os.path.join(HERE, "run_pipeline.py"), "--config", cfgp]
            cmd += ["--sample", str(a.sample)] if a.sample else []
            cmd += ["--force"] if a.force else []
            run(cmd)
        elif step == "meta":
            snap = absp(meta.get("arxiv_snapshot", "../arxiv.zip"))
            if not os.path.exists(snap):
                sys.exit(f"arXiv snapshot not found: {snap}\nSet metadata.arxiv_snapshot in {cfgp}.")
            run([PY, os.path.join(HERE, "make_paper_ids.py"), out_dir, ids_csv])
            run(m12 + ["--snapshot", snap, "--skip-openalex"])        # steps: arxiv, arxivapi, combine
        elif step == "openalex":
            key = os.environ.get("OPENALEX_API_KEY", "")
            if not key:
                log("  No OPENALEX_API_KEY in the environment: about 100,000 papers per day. "
                    "Set it first, e.g.  export OPENALEX_API_KEY=...  (Windows: set OPENALEX_API_KEY=...)")
            if not os.path.exists(ids_csv):     # from S1 output, or straight from the prediction files
                folders = [absp(p) for c in cfg["corpora"].values() for p in c["formats"].values()]
                run([PY, os.path.join(HERE, "make_paper_ids.py"), out_dir, ids_csv] + folders)
            if not os.path.exists(os.path.join(meta_dir, "work", "arxiv_meta.csv")):   # arXiv fields, needed to combine
                snap = absp(meta.get("arxiv_snapshot", "../arxiv.zip"))
                if not os.path.exists(snap):
                    sys.exit(f"arXiv snapshot not found: {snap}\nSet metadata.arxiv_snapshot in {cfgp}.")
                run(m12 + ["--snapshot", snap, "--step", "arxiv"])
                run(m12 + ["--step", "arxivapi"])
            run(m12 + ["--step", "openalex"])     # the script reads OPENALEX_API_KEY itself: the key never appears in logs
            run(m12 + ["--step", "combine"])
        elif step == "analysis":
            for s in ANALYSIS:
                run([PY, s[0]] + s[1:], env=env, cwd=os.path.join(HERE, "analysis"))
        elif step == "compare":
            cmp = cfg.get("compare") or {}
            snap = absp(meta.get("arxiv_snapshot", "../arxiv.zip"))
            hosts = absp(cmp.get("emily_hosts", "analysis/escamilla_inputs/emily_hosts.csv"))
            figs = absp(cmp.get("emily_figures", "analysis/escamilla_inputs"))
            dst = os.path.join(out_dir, "analysis", "emily")
            os.makedirs(dst, exist_ok=True)
            for f in ["emily_fig2.png", "emily_fig3.png", "emily_fig4.png", "emily_fig5.png"]:
                if os.path.exists(os.path.join(figs, f)):
                    shutil.copy(os.path.join(figs, f), dst)
            run([PY, "emily_compare.py", snap, hosts], env=env, cwd=os.path.join(HERE, "analysis"))
        elif step == "slides":
            for sc in SLIDE_TEXT:
                run([PY, sc[0]] + sc[1:], env=env, cwd=os.path.join(HERE, "analysis"))
            node = shutil.which("node")
            if not node:
                sys.exit("Node.js not found: install it (conda install -c conda-forge nodejs), then rerun --only slides")
            if not os.path.exists(os.path.join(HERE, "node_modules", "pptxgenjs")):
                run(["npm", "install", "--no-audit", "--no-fund", "pptxgenjs"], cwd=HERE)
            run([node, os.path.join(HERE, "analysis", "deck.js"), deck_file], env=env, cwd=HERE)
            run([PY, os.path.join(HERE, "analysis", "fix_pptx.py"), deck_file])
            log(f"  Slides: {deck_file}")
            if os.path.exists(os.path.join(out_dir, "analysis", "emily", "headline_numbers.csv")):
                cdeck = absp((cfg.get("compare") or {}).get("deck_file", "oads_vs_escamilla_2023.pptx"))
                if a.sample:
                    cdeck = cdeck.replace(".pptx", "_sample.pptx")
                run([node, os.path.join(HERE, "analysis", "emily_deck.js"), cdeck], env=env, cwd=HERE)
                run([PY, os.path.join(HERE, "analysis", "fix_pptx.py"), cdeck])
                log(f"  Slides: {cdeck}")
        log(f"-- {step} done in {time.time() - t:.0f}s")
    log(f"\nAll done in {(time.time() - t0) / 60:.1f} min.")


if __name__ == "__main__":
    main()
