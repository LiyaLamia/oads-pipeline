"""
Shared configuration and helpers for the arXiv XML URL analyses.

Every analysis script imports this module. The first script that runs reads
xml-classification/*.csv once and saves a compact cache (cache/urls.pkl);
later scripts load the cache in a few seconds. Delete cache/ to rebuild it
after the CSVs change.
"""

import glob
import ipaddress
import os
import re
from urllib.parse import urlsplit

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

if os.environ.get("OADS_SLIDES") == "1":
    # slide figures are drawn at the size they appear on a 13.33-inch slide, so 14 pt here = 14 pt on the slide
    plt.rcParams.update({"font.size": 14, "axes.labelsize": 14, "xtick.labelsize": 14,
                         "ytick.labelsize": 14, "legend.fontsize": 14, "axes.titlesize": 16})
    # Calibri (as on the slides) if installed, else Carlito, its metric-compatible open copy
    from matplotlib import font_manager as _fm
    _have = {f.name for f in _fm.fontManager.ttflist}
    _font = next((f for f in ("Calibri", "Carlito") if f in _have), None)
    if _font:
        plt.rcParams["font.family"] = _font

# ---------------- CONFIG ----------------
DATA_DIR = "xml-classification"
FILE_PATTERN = "*_predictions.csv"
DISCIPLINE_FILE = os.path.join("disciplines", "paper_disciplines.csv")   # from 12_discipline_mapping.py
COUNTS_FILE = os.path.join("disciplines", "arxiv_paper_counts.csv")      # all arXiv papers (denominators)
DISCIPLINE_LEVELS = ["arxiv_group", "field", "arxiv_category"]   # analysed by scripts 02 and 06
# field = research field of comparable breadth across arXiv (field_map.csv): arXiv's own archive level
# is uneven (cs and math are one archive each, physics is split into ~13 archives such as
# hep-ph / hep-th / nucl-ex), so it is not used by default; add "arxiv_archive" to see it.
# OpenAlex levels ("oa_domain", "oa_field", "oa_subfield") are left out: the arXiv-DOI lookup matched
# only 32% of the papers it tried (16,180 of 50,000), too few for a discipline analysis.
DEFAULT_LEVEL = "field"
CACHE_DIR = "cache"
# Slide mode (OADS_SLIDES=1): figures without footnotes, larger text,
# written to analysis_out_slides/ so the regular outputs are untouched.
SLIDES = os.environ.get("OADS_SLIDES") == "1"
# Clean mode (OADS_CLEAN=1): boilerplate URLs (see boilerplate_reason) are dropped before every
# analysis and outputs go to *_clean/ folders, so the original results stay side by side.
CLEAN = os.environ.get("OADS_CLEAN") == "1"
OUT_ROOT = ("analysis_out_slides" if SLIDES else "analysis_out") + ("_clean" if CLEAN else "")

LABELS = {                                           # classifier label -> display name
    "general-url": "General URL",
    "author-provided-dataset": "Author-provided dataset",
    "author-provided-software": "Author-provided software",
    "third-party-dataset": "Third-party dataset",
    "third-party-software": "Third-party software",
    "project": "Project",
}
OADS_CLASSES = ["Author-provided dataset", "Author-provided software",
                "Third-party dataset", "Third-party software", "Project"]
SHARING = ["Author-provided dataset", "Author-provided software"]     # authors release
REUSE = ["Third-party dataset", "Third-party software"]               # authors use others'
DATASET = ["Author-provided dataset", "Third-party dataset"]
SOFTWARE = ["Author-provided software", "Third-party software"]

WEB_START_YEAR = 1991        # the Web went public in 1991; papers before this are excluded
SERVICE_LAUNCH_YEAR = {      # a URL to a service in a paper first submitted before the service launched
    "github.com": 2008,      # comes from a later revision; such rows are excluded
    "github.io": 2008, "bitbucket.org": 2008, "dropbox.com": 2008, "bit.ly": 2008,
    "zenodo.org": 2013, "figshare.com": 2011, "huggingface.co": 2016, "kaggle.com": 2010,
    "paperswithcode.com": 2018, "youtube.com": 2005, "youtu.be": 2005, "wikipedia.org": 2001,
    "sourceforge.net": 1999, "readthedocs.io": 2010, "readthedocs.org": 2010,
}
MIN_URLS_TO_PLOT = 1000      # years with fewer URL rows are left out of figures (kept in tables)
PARTIAL_YEARS = [2024]       # marked in figures as incomplete
# ----------------------------------------

LOCATIONS = ["main_text", "footnote", "references"]   # valid location values (others = malformed rows)
CLASS_ORDER = ["General URL"] + OADS_CLASSES
GROBID_TMP = r"^file://localhost/(?:[^ ]*?grobid-home/)?tmp/"   # also the shorter file://localhost/tmp/ variant
# categorical colors, fixed order (validated reference palette); text stays in ink colors
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
INK, INK_2, GRID = "#0b0b0b", "#52514e", "#e6e5e1"


# ---------- loading ----------
def _build_cache(path):
    frames, quality = [], []
    files = sorted(glob.glob(os.path.join(DATA_DIR, FILE_PATTERN)))
    if not files:
        raise FileNotFoundError(f"No files matched {DATA_DIR}/{FILE_PATTERN}")
    for f in files:
        year = int(re.search(r"(19|20)\d{2}", os.path.basename(f)).group(0))
        df = pd.read_csv(f, usecols=["paper_id", "url", "location", "pred_label_name"], dtype=str)
        n = len(df)
        df = df[df["pred_label_name"].isin(LABELS) & df["location"].isin(LOCATIONS)]
        df = pd.DataFrame({
            "paper_id": df["paper_id"].str.strip(),
            "year": year,
            "cls": df["pred_label_name"].map(LABELS),
            "location": df["location"],
            "url": df["url"].fillna(""),
        })
        frames.append(df)
        quality.append({"year": year, "rows_read": n, "rows_dropped": n - len(df),
                        "rows_used": len(df), "papers": df["paper_id"].nunique()})
        print(f"  read {os.path.basename(f)}: {len(df):,} rows")
    data = pd.concat(frames, ignore_index=True)
    for c in ("cls", "location"):
        data[c] = data[c].astype("category")
    os.makedirs(CACHE_DIR, exist_ok=True)
    data.to_pickle(path)
    pd.DataFrame(quality).to_csv(os.path.join(CACHE_DIR, "data_quality.csv"), index=False)
    return data


def load_data(with_discipline=True):
    """One row per extracted URL: paper_id, year, cls, location, url (+ discipline)."""
    path = os.path.join(CACHE_DIR, "urls.pkl")
    if os.path.exists(path):
        data = pd.read_pickle(path)
    else:
        print(f"Building cache from {DATA_DIR}/ (first run only) ...")
        data = _build_cache(path)
    # GROBID resolved some relative links against its temp folder:
    # file://localhost/opt/grobid/grobid-home/tmp/github.com/x/y -> github.com/x/y
    data["url"] = data["url"].str.replace(GROBID_TMP, "", regex=True)
    data = _drop_out_of_period(data)
    if CLEAN:
        data = _drop_boilerplate(data)
    if with_discipline:
        data = add_disciplines(data)
    return data


def _drop_out_of_period(data):
    """Exclude papers before the Web and URLs to services that did not exist yet in the
    paper's year (later revisions). Writes the excluded rows to cache/excluded_rows.csv."""
    before_web = data["year"] < WEB_START_YEAR
    hosts = data["url"].map(host_of)
    launch = hosts.map(SERVICE_LAUNCH_YEAR)
    regs = hosts[launch.isna()].str.extract(r"([^.]+\.[^.]+)$")[0]     # user.github.io -> github.io
    launch = launch.fillna(regs.map(SERVICE_LAUNCH_YEAR))
    anachronism = launch.notna() & (data["year"] < launch)
    drop = before_web | anachronism
    if drop.any():
        ex = data[drop].assign(reason=["before the Web" if b else "service not launched yet"
                                       for b in before_web[drop]])
        os.makedirs(CACHE_DIR, exist_ok=True)
        ex.to_csv(os.path.join(CACHE_DIR, "excluded_rows.csv"), index=False)
        print(f"Excluded {drop.sum():,} rows: {before_web.sum():,} before {WEB_START_YEAR}, "
              f"{anachronism.sum():,} URLs to a service before it launched (cache/excluded_rows.csv)")
    return data[~drop]


# ---------- disciplines (from 12_discipline_mapping.py) ----------
def year_from_id(arxiv_id):
    """0704.0001 -> 2007 ; hep-th/9901001 -> 1999"""
    yy = int(arxiv_id.split("/")[-1][:2])
    return 1900 + yy if yy >= 90 else 2000 + yy


_disc = None
_codes = {}
NAME_FIXES = {           # archive names that read badly on their own
    "Physics (other)": "Physics (general)",
}


def _names(d, code_col, name_col):
    """Full discipline names; a name used by two codes gets its group added
    ('Machine Learning (Computer Science)' / 'Machine Learning (Statistics)')."""
    pairs = d[[code_col, name_col, "arxiv_group"]].drop_duplicates(code_col)
    name = pairs[name_col].replace(NAME_FIXES)
    dup = name.duplicated(keep=False)
    name[dup] = name[dup] + " (" + pairs.loc[dup, "arxiv_group"] + ")"
    return dict(zip(pairs[code_col], name))


def load_disciplines():
    """paper_disciplines.csv with one readable label (full name, no codes) per level, or None."""
    global _disc
    if _disc is None and os.path.exists(DISCIPLINE_FILE):
        d = pd.read_csv(DISCIPLINE_FILE, dtype=str).set_index("paper_id")
        lab = pd.DataFrame(index=d.index)
        lab["arxiv_group"] = d["arxiv_group"]
        for lv, code, name in (("arxiv_archive", "arxiv_archive", "arxiv_archive_name"),
                               ("arxiv_category", "arxiv_category", "arxiv_category_name")):
            names = _names(d, code, name)
            lab[lv] = d[code].map(names)
            _codes[lv] = {v: k for k, v in names.items()}
        fmap = pd.read_csv(os.path.join(HERE, "field_map.csv"), dtype=str)
        lab["field"] = d["arxiv_archive"].map(dict(zip(fmap["archive"], fmap["field"])))
        missing = sorted(set(d.loc[lab["field"].isna() & (d["arxiv_group"] != "unknown"), "arxiv_archive"]))
        if missing:
            print(f"NOTE: archives not in field_map.csv (shown as unknown field): {missing}")
        for lv in ("oa_domain", "oa_field", "oa_subfield"):
            if lv in d:
                lab[lv] = d[lv]
        lab.loc[d["arxiv_group"] == "unknown", ["arxiv_archive", "field", "arxiv_category"]] = "unknown"
        _disc = lab.fillna("unknown")
    return _disc


def discipline_code(level, label):
    """arXiv code for a label (for tables); empty for groups and unknown labels."""
    load_disciplines()
    return _codes.get(level, {}).get(label, "")


def discipline_levels():
    """Levels available in this run, in DISCIPLINE_LEVELS order."""
    d = load_disciplines()
    if d is None:
        return ["arxiv_archive"]
    return [lv for lv in DISCIPLINE_LEVELS if lv in d.columns]


def add_disciplines(data):
    """Adds one column per available level (named like the level), plus 'discipline' = default level."""
    d = load_disciplines()
    if d is None:
        # fallback without the mapping file: old-style IDs name their archive (to March 2007 only)
        old = data["paper_id"].str.extract(r"^([a-z\-]+)(?:\.[A-Za-z\-]+)?/\d{7}$")[0].fillna("unknown")
        old[data["year"] >= 2007] = "unknown"      # a partial 2007 would bias comparisons
        data["arxiv_archive"] = old
        data["discipline"] = old
        return data
    j = d.reindex(data["paper_id"].values)
    for lv in d.columns:
        data[lv] = j[lv].fillna("unknown").values
    data["discipline"] = data[DEFAULT_LEVEL if DEFAULT_LEVEL in d.columns else "arxiv_group"]
    return data


def has_metadata():
    return os.path.exists(DISCIPLINE_FILE)


def arxiv_paper_counts():
    """All arXiv papers per year x group x archive x category (denominators), or None."""
    return pd.read_csv(COUNTS_FILE) if os.path.exists(COUNTS_FILE) else None


def level_name(level):
    return {"arxiv_group": "arXiv group", "arxiv_archive": "arXiv archive", "arxiv_category": "arXiv category",
            "field": "research field",
            "oa_domain": "OpenAlex domain", "oa_field": "OpenAlex field",
            "oa_subfield": "OpenAlex subfield"}.get(level, level)


# ---------- URL-level distribution ----------
def distribution(counts):
    """counts: Series indexed by class -> Count, Fraction of All URLs, Fraction of OADS-URLs."""
    counts = counts.reindex(CLASS_ORDER, fill_value=0)
    total_all, total_oads = counts.sum(), counts[OADS_CLASSES].sum()
    rows = [{"Class": c, "Count": int(n),
             "Fraction of All URLs (%)": round(n / total_all * 100, 2) if total_all else 0.0,
             "Fraction of OADS-URLs (%)": (round(n / total_oads * 100, 2)
                                           if c in OADS_CLASSES and total_oads else None)}
            for c, n in counts.items()]
    rows.append({"Class": "OADS-URLs (all OADS classes)", "Count": int(total_oads),
                 "Fraction of All URLs (%)": round(total_oads / total_all * 100, 2) if total_all else 0.0,
                 "Fraction of OADS-URLs (%)": 100.0 if total_oads else None})
    rows.append({"Class": "Total", "Count": int(total_all),
                 "Fraction of All URLs (%)": 100.0, "Fraction of OADS-URLs (%)": None})
    return pd.DataFrame(rows)


def distribution_by(data, col):
    parts = []
    for key, g in data.groupby(col):
        t = distribution(g["cls"].value_counts())
        t.insert(0, col, key)
        parts.append(t)
    return pd.concat(parts, ignore_index=True)


# ---------- paper-level table ----------
def paper_table(data):
    """One row per paper: year, discipline, distinct-URL counts per class, total distinct URLs."""
    d = data.drop_duplicates(["paper_id", "url", "cls"])
    counts = (d.groupby(["paper_id", "cls"], observed=True).size()
              .unstack(fill_value=0).reindex(columns=CLASS_ORDER, fill_value=0))
    cols = ["year", "discipline"] if "discipline" in data else ["year"]
    papers = data.groupby("paper_id")[cols].first().join(counts)
    papers["all_urls"] = d.groupby("paper_id")["url"].nunique()
    papers["oads_urls"] = papers[OADS_CLASSES].sum(axis=1)
    return papers


# ---------- hosting service ----------
# Curated maps live next to this file (domain_map.csv, doi_prefixes.csv): edit them, not the code.
HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_TYPES = [
    "Code hosting", "Project pages & web apps", "Snippets & raw files",
    "Research data repository", "Data archive & facility", "ML model & dataset hubs",
    "Package registry & software index", "Software project site", "Cloud storage",
    "Company / vendor site", "Literature & scholarly service", "Web platform & media",
    "Web archive", "Institutional", "Government & national lab",
    "Unresolved pointer", "Extraction defect", "Other website",
]
TYPE_COLORS = {  # one fixed color per service type in every figure
    "Code hosting": "#2a78d6", "Other website": "#eb6834", "Institutional": "#1baf7a",
    "Data archive & facility": "#eda100", "Literature & scholarly service": "#e87ba4",
    "Software project site": "#008300", "Project pages & web apps": "#6250d6",
    "All other types": "#e34948",
}
HOST_RULES = [   # applied to hosts not in the curated map, before the domain map
    (r"^(gitlab|git|gitea|forge)\.[^.]+\.[^.]+", "Self-hosted Git", "Code hosting"),  # git.ligo.org, not git.io
    (r"^dataverse\.", "Dataverse", "Research data repository"),
]
TLD_RULES = [    # applied to the registered domain when nothing curated matched
    (r"\.(edu|edu\.[a-z]{2}|ac\.[a-z]{2})$|(^|\.)(uni|univ|universit)[a-z-]*\.[a-z]{2,3}$",
     "University / research institute", "Institutional"),
    (r"\.(gov|gov\.[a-z]{2}|mil|int)$", "Government / national lab", "Government & national lab"),
]
_maps = None
_extract = None


def _load_maps():
    global _maps, _extract
    if _maps is None:
        m = pd.read_csv(os.path.join(HERE, "domain_map.csv"), dtype=str).fillna("")
        doi = pd.read_csv(os.path.join(HERE, "doi_prefixes.csv"), dtype=str).fillna("")
        _maps = {
            "host": {r.pattern: (r.service, r.service_type) for r in m[m.level == "host"].itertuples()},
            "wild": sorted(((r.pattern, (r.service, r.service_type)) for r in m[m.level == "wildcard"].itertuples()),
                           key=lambda x: -len(x[0])),
            "domain": {r.pattern: (r.service, r.service_type) for r in m[m.level == "domain"].itertuples()},
            "doi": {r.prefix: (r.service, r.service_type) for r in doi.itertuples()},
        }
        import tldextract
        _extract = tldextract.TLDExtract(suffix_list_urls=())   # bundled public-suffix snapshot, no network
    return _maps


def registered_domain(host):
    _load_maps()
    if not host or host == "(no host)":
        return "(no host)"
    return _extract(host).top_domain_under_public_suffix or host


def classify_url(url):
    """-> (host, registered domain, service, service type, how it was mapped)."""
    maps = _load_maps()
    if clean_url(url).lower().startswith("mailto:"):
        return "(email)", "(email)", "Email address", "Extraction defect", "rule"
    host = host_of(url) or "(no host)"
    domain = registered_domain(host)
    if host not in maps["host"] and host != "(no host)" and "." not in host:
        return host, domain, "Truncated URL", "Extraction defect", "rule"   # 'https://cran', 'https://github'
    if host in ("doi.org", "dx.doi.org"):
        m = re.search(r"(10\.\d{4,9})/", clean_url(url))
        if m and m.group(1) in maps["doi"]:
            return (host, domain, *maps["doi"][m.group(1)], "curated DOI prefix")
        return host, domain, "DOI (other publisher)", "Unresolved pointer", "DOI not in prefix list"
    try:
        if ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback:
            return host, domain, "Local address", "Extraction defect", "rule"
    except ValueError:
        pass
    if host in maps["host"]:
        return (host, domain, *maps["host"][host], "curated host")
    for pattern, hit in maps["wild"]:
        if host.endswith("." + pattern):
            return (host, domain, *hit, "curated host")
    for dom, name, group in _load_pub()["hosts"]:      # publisher / preprint / index hosts
        if host == dom or host.endswith("." + dom):
            return host, domain, name, "Literature & scholarly service", "publisher list"
    for pattern, service, stype in HOST_RULES:
        if re.search(pattern, host):
            return host, domain, service, stype, "rule"
    if domain in maps["domain"]:
        return (host, domain, *maps["domain"][domain], "curated domain")
    for pattern, service, stype in TLD_RULES:
        if re.search(pattern, domain):
            return host, domain, service, stype, "rule"
    return host, domain, domain, "Other website", "not mapped"


def classify_urls(urls):
    """Vectorised classify_url over a Series (each unique URL is classified once)."""
    uniq = pd.Series(urls.unique())
    res = pd.DataFrame([classify_url(u) for u in uniq],
                       columns=["host", "domain", "service", "service_type", "mapped_by"])
    res.index = uniq.values
    return res.reindex(urls.values).set_index(urls.index)


def github_granularity(url):
    """For github.com URLs: user / org page, repository root, or path inside a repository."""
    path = urlsplit(clean_url(url) if "://" in clean_url(url) else "http://" + clean_url(url)).path
    parts = [p for p in path.split("/") if p]
    if not parts:
        return "github.com only"
    if len(parts) == 1:
        return "user / org page"
    if len(parts) == 2 or (len(parts) == 3 and parts[2] in ("", ".git")):
        return "repository root"
    return "path inside repository"


def clean_url(url):
    """Undo common extraction slips: wrapping (<...>, (...), LaTeX \\protect), junk before
    the scheme, a missing scheme ('://x.org'), trailing punctuation."""
    u = str(url).strip().strip("<>()[]\"' ").rstrip(".,;:)]}>'\"›")
    m = re.search(r"https?://", u, flags=re.I)
    if m and m.start() > 0:
        u = u[m.start():]
    elif u.startswith("://"):
        u = "http" + u
    return u


def host_of(url):
    u = clean_url(url)
    try:
        host = urlsplit(u if "://" in u else "http://" + u).hostname or ""
    except ValueError:
        return ""
    return host.lower().rstrip(".").removeprefix("www.")


# ---------- publisher URLs and boilerplate ----------
# publisher_hosts.csv: publisher and preprint/index hosts (Nishikawa-Pacher 2022 top-100 publishers,
# STEM society and proceedings publishers, preprint servers and indexes); doi_prefixes.csv: DOI
# prefix -> registrant, note 'publisher' / 'preprint server' / data repositories.
# Optional doi_registration_agency.csv (from tools/doi_registration_agency.py, run where the web is
# reachable): prefix -> Crossref / DataCite / ..., used for DOI prefixes not in doi_prefixes.csv.
_pub = None
SUPPL = re.compile(r"suppl|supplement|/esm/|moesm|mmc\d|/sd\d|\.s\d{3}(\b|$)|supporting|/attachments?/|epaps|/datasets?\b|"
                   r"\.(zip|csv|xlsx?|tar|gz|tgz|bz2|mat|h5|hdf5|dat|json|npz|npy|ipynb|rar|7z|fits)$", re.I)
ARTICLE = re.compile(r"/doi/|/article|/abs/|/full|/pdf|\.pdf$|/content/[a-z]*\d|pii|/document/\d|/chapter|"
                     r"/book/|10\.\d{4,}|/paper|/view/|/citation|/abstract|/proceedings/|/volumes?/\d|"
                     r"/v\d+/|/issues?/\d|/\d{4,}|/[a-z]+\d{4,}|/papers/|/record/|/fulltext|/epdf|/html/|"
                     r"/presentation|forum\?id=|pdf\?id=|/[A-Z]\d{2}-\d{4}|/conference/[^/]+/[^/]+|arnumber=|/[a-z]+-\d{4}-\d+", re.I)


def _load_pub():
    global _pub
    if _pub is None:
        h = pd.read_csv(os.path.join(HERE, "publisher_hosts.csv"), dtype=str).fillna("")
        d = pd.read_csv(os.path.join(HERE, "doi_prefixes.csv"), dtype=str).fillna("")
        ra_path = os.path.join(HERE, "doi_registration_agency.csv")
        ra = pd.read_csv(ra_path, dtype=str).fillna("") if os.path.exists(ra_path) else None
        _pub = {
            "hosts": sorted(((r.domain, r.publisher, r.group) for r in h.itertuples()), key=lambda x: -len(x[0])),
            "doi": {r.prefix: (r.service, r.note) for r in d.itertuples()},
            "ra": {r.prefix: (r.agency, getattr(r, "publisher", "")) for r in ra.itertuples()} if ra is not None else {},
        }
    return _pub


def _split(u):
    """(path, query) of a URL; ('', '') when it cannot be parsed."""
    try:
        p = urlsplit(u if "://" in u else "http://" + u)
        return p.path or "", p.query or ""
    except ValueError:
        return "", ""


def publisher_info(url):
    """-> (name, group, kind). group: 'publisher', 'preprint or index', 'data or software repository',
    'DOI, registrant unknown' or '' (not scholarly). kind (publisher URLs): 'article or DOI',
    'supplementary material', 'journal or landing page'."""
    pub = _load_pub()
    u = clean_url(url)
    host = host_of(url)
    if host in ("doi.org", "dx.doi.org"):
        m = re.search(r"(10\.\d{4,9})/(\S*)", u)
        if not m:
            return "DOI (incomplete)", "DOI, registrant unknown", ""
        prefix, suffix = m.group(1), m.group(2)
        kind = "supplementary material" if SUPPL.search(suffix) else "article or DOI"
        if prefix in pub["doi"]:
            name, note = pub["doi"][prefix]
            if note == "publisher" or note == "software paper":
                return name, "publisher", kind
            if note == "preprint server":
                return name, "preprint or index", ""
            return name, "data or software repository", ""
        agency, rname = pub["ra"].get(prefix, ("", ""))
        if agency == "DataCite":
            return f"DataCite DOI {prefix}", "data or software repository", ""
        if agency in ("Crossref", "mEDRA", "JaLC", "KISTI", "CNKI", "Airiti", "ISTIC", "OP"):
            return rname or f"{agency} DOI {prefix}", "publisher", kind
        return f"DOI {prefix}", "DOI, registrant unknown", kind
    if host.split(".")[0] in ("dev", "api", "developer", "developers", "data", "datasets"):
        return "", "", ""                  # a publisher's API or data service, not a journal page
    for dom, name, group in pub["hosts"]:
        if host == dom or host.endswith("." + dom):
            if group != "publisher":
                return name, group, ""
            pth, qry = _split(u)
            rest = pth + ("?" + qry if qry else "")
            if SUPPL.search(rest):
                return name, group, "supplementary material"
            if ARTICLE.search(rest):
                return name, group, "article or DOI"
            return name, group, "journal or landing page"
    return "", "", ""


LICENSE = re.compile(r"(creativecommons\.org/(licenses|publicdomain)|opensource\.org/licen[cs]es|"
                     r"gnu\.org/(licenses|copyleft)|apache\.org/licenses|choosealicense\.com|spdx\.org/licenses|"
                     r"mit-license\.org|wtfpl\.net)", re.I)
ORCID = re.compile(r"(^|//|\.)orcid\.org/", re.I)
FUNDER_PAGE = re.compile(r"(nsf\.gov/awardsearch|nsf\.gov/award|reporter\.nih\.gov/project|projectreporter\.nih\.gov|"
                         r"cordis\.europa\.eu/project|gepris\.dfg\.de/gepris/projekt|gtr\.ukri\.org/projects|"
                         r"kaken\.nii\.ac\.jp/grant|app\.dimensions\.ai/details/grant|energy\.gov/downloads/doe-public-access-plan)", re.I)
FUNDER_HOME = {"nsf.gov", "nih.gov", "erc.europa.eu", "dfg.de", "nserc-crsng.gc.ca", "ukri.org", "epsrc.ukri.org",
               "energy.gov", "science.osti.gov", "anr.fr", "jsps.go.jp", "jst.go.jp", "nsfc.gov.cn", "arc.gov.au",
               "snf.ch", "nwo.nl", "simonsfoundation.org", "sloan.org", "moore.org", "wellcome.org", "gatesfoundation.org",
               "fnih.org", "iaifi.org", "editage.com"}
# computing centres thanked for compute time (homepage only; a page about their data or code stays)
FACILITY_HOME = {"dirac.ac.uk", "gauss-centre.eu", "lrz.de", "tacc.utexas.edu", "sharcnet.ca", "westgrid.ca",
                 "universe-cluster.de", "nscc.sg", "csd3.cam.ac.uk", "grid5000.fr", "nersc.gov", "olcf.ornl.gov",
                 "alcf.anl.gov", "xsede.org", "access-ci.org", "prace-ri.eu", "computecanada.ca", "alliancecan.ca",
                 "nci.org.au", "pawsey.org.au", "hlrs.de", "csc.fi", "archer.ac.uk", "archer2.ac.uk", "sdsc.edu",
                 "ncsa.illinois.edu", "calculquebec.ca", "scinet.utoronto.ca", "genci.fr", "idris.fr", "cines.fr",
                 "bsc.es", "cineca.it", "surf.nl", "snic.se", "naiss.se", "sigma2.no", "hpc.cam.ac.uk"}
ACK_LINK = re.compile(r"cosmos\.esa\.int/web/gaia/dpac/consortium", re.I)   # fixed text of a required acknowledgement
ARXIV_ARCHIVES = {"astro-ph", "cond-mat", "gr-qc", "hep-ex", "hep-lat", "hep-ph", "hep-th", "math-ph", "nlin",
                  "nucl-ex", "nucl-th", "physics", "quant-ph", "math", "cs", "q-bio", "q-fin", "stat", "eess", "econ",
                  "alg-geom", "chao-dyn", "cmp-lg", "comp-gas", "dg-ga", "funct-an", "mtrl-th", "patt-sol", "q-alg",
                  "solv-int", "supr-con", "adap-org", "acc-phys", "ao-sci", "atom-ph", "bayes-an", "chem-ph",
                  "plasm-ph", "cond-mat", "astro-ph"}
FAKE_ARXIV = re.compile(r"arxiv\.org/(?:abs|pdf)/([A-Za-z][A-Za-z-]*)(?:\.[A-Za-z-]+)?/\d", re.I)
GRANT_PREFIX = re.compile(r"^(de|doe|nsf|onr|nkbrsf|nasa|dtra|dod|nsa|arc|ldrd|fondecyt|fondap|conicet|pip|pitn|erc|"
                          r"h2020|fp7|sub|start|projekt|project|alma|gemini|dmr|dmref|mps|sip|tg|grant|award|contract|"
                          r"cnpq|fapesp|nserc|nwo|anr|dfg|jsps|kakenhi|nsfc|stfc|epsrc|bmbf|mineco|feder)(-|$)", re.I)
_ARX_FLAT = {a.replace("-", "") for a in ARXIV_ARCHIVES}


def fake_arxiv_kind(u):
    """For arxiv.org/abs/<x>/<digits> links whose <x> is not an arXiv archive (GROBID turned an
    identifier into an arXiv link): 'grant' (DE-SC..., NSF-DMS...), 'identifier' (2MASX J..., obs-id,
    LIGO-P...), or None (a real arXiv id, also with a typo like astroph / quant--ph)."""
    m = FAKE_ARXIV.search(u)
    if not m:
        return None
    pre = m.group(1).lower()
    if pre in ARXIV_ARCHIVES or pre.replace("-", "") in _ARX_FLAT:
        return None
    return "grant" if GRANT_PREFIX.search(pre) else "identifier"
PLACEHOLDER = {"example.com", "example.org", "example.net", "yoursite.com", "domain.com"}


def boilerplate_reason(url):
    """Why a URL is boilerplate (dropped in clean mode), or None. Decided by the URL itself only,
    never by words in the sentence, so a real dataset/software URL in an acknowledgement stays."""
    u = clean_url(url)
    host = host_of(url)
    if LICENSE.search(u):
        return "license page"
    if ORCID.search(u):
        return "ORCID profile"
    if FUNDER_PAGE.search(u):
        return "funder or grant page"
    path = _split(u)[0].strip("/")
    if host in FUNDER_HOME and path == "":
        return "funder homepage"
    if host in PLACEHOLDER or any(host.endswith("." + p) for p in PLACEHOLDER):
        return "placeholder (example.com)"
    if host in FACILITY_HOME and path == "":
        return "computing facility homepage"
    if ACK_LINK.search(u):
        return "required acknowledgement link"
    if fake_arxiv_kind(u) == "grant":
        return "grant number read as arXiv link"     # e.g. DE-SC0012704 -> arxiv.org/abs/de-sc/0012704
    name, group, kind = publisher_info(url)
    if group == "publisher" and kind == "journal or landing page":
        return "publisher journal or landing page"
    return None


_bp = None


def boilerplate_flags(urls):
    """Vectorised boilerplate_reason over a Series of URLs. Results are saved in
    cache/boilerplate_flags.pkl and reused until common.py or a map file changes."""
    path = os.path.join(CACHE_DIR, "boilerplate_flags.pkl")
    deps = [os.path.join(HERE, f) for f in ("common.py", "publisher_hosts.csv", "doi_prefixes.csv",
                                             "doi_registration_agency.csv")]
    newest = max(os.path.getmtime(f) for f in deps if os.path.exists(f))
    cached = pd.read_pickle(path) if os.path.exists(path) and os.path.getmtime(path) > newest else pd.Series(dtype=object)
    uniq = pd.Series(urls.unique())
    todo = uniq[~uniq.isin(cached.index)]
    if len(todo):
        new = pd.Series([boilerplate_reason(u) for u in todo], index=todo.values, dtype=object)
        cached = pd.concat([cached, new])
        os.makedirs(CACHE_DIR, exist_ok=True)
        cached.to_pickle(path)
    return pd.Series(cached.reindex(urls.values).values, index=urls.index)


def _drop_boilerplate(data):
    flags = boilerplate_flags(data["url"])
    drop = flags.notna()
    print(f"Clean mode: dropped {drop.sum():,} boilerplate URL rows "
          f"({drop.mean() * 100:.2f}%), see 14_boilerplate for the list")
    return data[~drop]


# ---------- output & figures ----------
def out_dir(name):
    path = os.path.join(OUT_ROOT, name)
    os.makedirs(path, exist_ok=True)
    return path


SLIDE_FIG = {"line": (8.1, 5.0), "heatmap": (11.6, 4.1), "scatter": (11.6, 4.7), "bars": (11.6, 4.0)}
DPI = 250 if SLIDES else 200
SAVE_KW = {"dpi": DPI, "bbox_inches": "tight", "pad_inches": 0.08} if SLIDES else {"dpi": DPI}


def figsize(kind, normal):
    """Figure size: the on-slide size in slide mode, else the normal size."""
    return SLIDE_FIG[kind] if SLIDES else normal


def fs(size):
    """Font size: at least 14 pt in slide mode."""
    return max(size, 14) if SLIDES else size


def plot_years(series_index, totals_by_year):
    """Years that have enough URL rows to plot."""
    return [y for y in series_index if totals_by_year.get(y, 0) >= MIN_URLS_TO_PLOT]


def footnote(fig, text, bottom):
    """Footnote under the figure (left out in slide mode). Returns the bottom margin for tight_layout."""
    if SLIDES:
        return 0
    fig.text(0.01, 0.01, text, fontsize=8, color=INK_2)
    return bottom


def style(ax, title, ylabel, xlabel="Publication year"):
    ax.set_title(title, loc="left", fontsize=16 if SLIDES else 12, color=INK, pad=12)
    ax.set_xlabel(xlabel, color=INK_2)
    ax.set_ylabel(ylabel, color=INK_2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=INK_2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def line_chart(df, title, ylabel, path, note=None, ylim0=True, colors=None):
    """df: index = year, one column per series (fixed color order, or colors={series: hex})."""
    fig, ax = plt.subplots(figsize=figsize("line", (10, 5.3)))
    palette = [colors[c] for c in df.columns] if colors else COLORS
    for col, color in zip(df.columns, palette):
        s = df[col].dropna()
        ax.plot(s.index, s.values, color=color, linewidth=2, label=col)
        for y in PARTIAL_YEARS:
            if y in s.index:
                ax.plot([y], [s[y]], marker="o", markersize=7, markerfacecolor="white",
                        markeredgecolor=color, markeredgewidth=2, zorder=3)
    style(ax, title, ylabel)
    if ylim0:
        ax.set_ylim(bottom=0)
    if len(df.columns) > 1:
        longest = max(len(str(c)) for c in df.columns)
        ncol = (1 if longest > 28 else 2) if SLIDES else min(3, len(df.columns))
        ax.legend(fontsize=fs(9), frameon=False, loc="upper center",
                  ncol=ncol, bbox_to_anchor=(0.5, -0.2 if SLIDES else -0.12))
    notes = [f"Years with < {MIN_URLS_TO_PLOT:,} URL rows omitted."]
    flagged = [str(y) for y in PARTIAL_YEARS if y in df.index]
    if flagged:
        notes.append(f"{', '.join(flagged)}: partial year (hollow marker).")
    if note:
        notes.append(note)
    fig.tight_layout(rect=(0, footnote(fig, " ".join(notes), 0.04), 1, 1))
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def year_totals(data):
    return data.groupby("year").size().to_dict()
