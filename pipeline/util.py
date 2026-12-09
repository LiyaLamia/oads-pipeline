"""Shared helpers: config, paths, skip-unchanged manifests, logging, access to common.py."""
import glob
import hashlib
import json
import os
import re
import sys
import time

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# classifier label -> (class name, type, provider)
LABELS = {
    "general-url": ("General URL", "general", None),
    "author-provided-dataset": ("Author-provided dataset", "dataset", "author"),
    "author-provided-software": ("Author-provided software", "software", "author"),
    "third-party-dataset": ("Third-party dataset", "dataset", "third-party"),
    "third-party-software": ("Third-party software", "software", "third-party"),
    "project": ("Project", "project", None),
}
LOCATIONS = ["main_text", "footnote", "references"]
LOCATION_RANK = {"main_text": 0, "footnote": 1, "references": 2}   # tie-break order within a paper


def load_config(path):
    with open(path) as f:
        cfg = yaml.safe_load(f)
    base = os.path.dirname(os.path.abspath(path))
    absp = lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))
    cfg["scripts_dir"] = absp(cfg["scripts_dir"])
    cfg["out_dir"] = absp(cfg["out_dir"])
    for c in cfg["corpora"].values():
        c["formats"] = {k: absp(v) for k, v in c["formats"].items()}
    cfg["_path"] = os.path.abspath(path)
    return cfg


def out(cfg, *parts):
    p = os.path.join(cfg["out_dir"], *parts)
    os.makedirs(os.path.dirname(p) if os.path.splitext(p)[1] else p, exist_ok=True)
    return p


def year_files(folder, pattern):
    """{year: path} for <year>_predictions.csv files in a folder."""
    res = {}
    for f in sorted(glob.glob(os.path.join(folder, pattern))):
        m = re.search(r"(19|20)\d{2}", os.path.basename(f))
        if m:
            res[int(m.group(0))] = f
    return res


def common(cfg):
    """Import common.py from the scripts folder (boilerplate rules, service launch years)."""
    if cfg["scripts_dir"] not in sys.path:
        sys.path.insert(0, cfg["scripts_dir"])
    import common as C
    return C


# ---------- skip unchanged ----------
def _file_sig(p):
    st = os.stat(p)
    return f"{p}|{st.st_size}|{int(st.st_mtime)}"


def fingerprint(inputs, code_files, settings):
    """Hash of input files (path, size, mtime), code files (content) and settings."""
    h = hashlib.sha256()
    for p in sorted(inputs):
        h.update(_file_sig(p).encode())
    for p in sorted(code_files):
        with open(p, "rb") as f:
            h.update(f.read())
    h.update(json.dumps(settings, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def is_done(manifest_path, fp, outputs):
    if not os.path.exists(manifest_path) or not all(os.path.exists(o) for o in outputs):
        return False
    with open(manifest_path) as f:
        return json.load(f).get("fingerprint") == fp


def mark_done(manifest_path, fp, extra=None):
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    with open(manifest_path, "w") as f:
        json.dump({"fingerprint": fp, "finished": time.strftime("%Y-%m-%d %H:%M:%S"), **(extra or {})}, f, indent=1)


def code(*names):
    """Paths of pipeline code files a stage depends on."""
    return [os.path.join(ROOT, n) for n in names]


def log(msg):
    print(msg, flush=True)
