"""Where the analysis reads and writes. run_oads.py sets these from config.yaml; the defaults work when
the scripts are run by hand from this folder after the pipeline has run."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                                                          # oads_pipeline/
OUT = os.environ.get("OADS_OUT", os.path.join(ROOT, "pipeline_out"))                  # pipeline output
SCRIPTS = os.environ.get("OADS_SCRIPTS", os.path.join(ROOT, "scripts"))               # your scripts + common.py
META = os.environ.get("OADS_META", os.path.join(OUT, "meta", "disciplines"))          # discipline mapping output
