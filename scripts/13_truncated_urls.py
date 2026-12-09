"""
13 - List truncated / broken URLs (listed only; they stay in every analysis).

Needs cache/sentences.pkl (target sentence per row, same order as cache/urls.pkl);
it is built here on first run.

A URL is flagged when one of these holds (first match is the reason):
  no dot in host         'https://github', 'http://cran'  (GROBID cut the host)
  bare service host      github.com / gitlab.com / bitbucket.org / doi.org with nothing after it,
                         or a DOI prefix with no suffix ('doi.org/10.1016/')
  ends with - or _       cut at a line-break hyphen ('.../CommutativeLieGroupVAE-')
  continues in sentence  the sentence shows the URL going on right after it ends, with no space
                         ('mit.edu/' + '∼andoni/LSH/', '.../press-' + 'releases.htm')
  broken scheme          'ttps://', 'tp://', 's: //' (start of the URL cut)
  email address          mailto: or user@host
  local file or address  file:///C:/Users/..., localhost, private IP
  identifier read as arXiv link  GROBID turned a catalogue/observation/document id into an arXiv link
                         ('arxiv.org/abs/masx-j/0026202', '.../obs-id/0112880'); grant numbers read
                         the same way are boilerplate instead (14_boilerplate_and_publishers)
  malformed but recoverable  not cut, but written wrongly: 'https://10.1109/20.996272' (DOI as host),
                         'http://doi:10.1111/...', 'https://arXiv:0807.4059', 'http://http://...',
                         bare 'astro-ph/9911160'
Reasons are checked in this order: email, local, malformed, broken scheme, no dot, bare host,
ends with - or _, continues in sentence.

Outputs (analysis_out/13_truncated_urls/):
  truncated_urls.csv     one row per flagged URL mention: paper_id, year, field, class, location,
                         url, reason, sentence
  summary.csv            counts per reason, all URLs and OADS-URLs, mentions and unique URLs
"""
import glob
import ipaddress
import os
import re

import pandas as pd

import common as C

out = C.out_dir("13_truncated_urls")
SENT = os.path.join(C.CACHE_DIR, "sentences.pkl")


def build_sentences():
    frames = []
    for f in sorted(glob.glob(os.path.join(C.DATA_DIR, C.FILE_PATTERN))):
        df = pd.read_csv(f, usecols=["url", "location", "pred_label_name", "target_sentence"], dtype=str)
        df = df[df["pred_label_name"].isin(C.LABELS) & df["location"].isin(C.LOCATIONS)]
        frames.append(df["target_sentence"].fillna(""))
    s = pd.concat(frames, ignore_index=True).to_frame("target_sentence")
    s.to_pickle(SENT)
    return s


BARE = re.compile(r"^(?:https?://)?(?:www\.)?(github\.com|gitlab\.com|bitbucket\.org|doi\.org|dx\.doi\.org)/?$", re.I)
DOI_NO_SUFFIX = re.compile(r"doi\.org/10\.\d{4,9}/?$", re.I)
BROKEN_SCHEME = re.compile(r"^(ttps?|tps?|ps|s|p):\s*//|^h?ttps?:/[^/]|^https?:\s+//", re.I)
EMAIL = re.compile(r"^mailto:|^[^/@\s]+@[^/@\s]+\.[a-z]{2,}$", re.I)
# written wrongly but recoverable: DOI or arXiv id in place of the host, doubled scheme, bare arXiv id
MALFORMED = re.compile(r"^(?:https?://)?(?:10\.\d{4,9}/|doi:|arxiv:)|^https?://https?://|^(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(v\d+)?$", re.I)
CLOSERS = set(".,;:)]}\"'>»”’!?")


def is_local(u, host):
    if u.lower().startswith("file:") or host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return False


def reason(url, sent):
    u = str(url).strip()
    if not u:
        return "empty"
    if EMAIL.search(u):
        return "email address"
    host = C.host_of(u)
    if is_local(u, host):
        return "local file or address"
    if MALFORMED.search(u):
        return "malformed but recoverable"
    if C.fake_arxiv_kind(u) == "identifier":
        return "identifier read as arXiv link"   # '2MASX J0026202' -> arxiv.org/abs/masx-j/0026202
    if BROKEN_SCHEME.search(u):
        return "broken scheme"
    if host and "." not in host:
        return "no dot in host"
    if BARE.search(u) or DOI_NO_SUFFIX.search(u):
        return "bare service host"
    if u.endswith(("-", "_")):
        return "ends with - or _"
    core = re.sub(r"^[a-z]+://", "", u, flags=re.I)
    if len(core) >= 6 and sent:
        i = sent.find(core)
        if i >= 0:
            j = i + len(core)
            if j < len(sent):
                c = sent[j]
                if not c.isspace() and c not in CLOSERS:
                    return "continues in sentence"
    return None


data = C.load_data()
sent = pd.read_pickle(SENT) if os.path.exists(SENT) else build_sentences()
data["sentence"] = sent["target_sentence"].reindex(data.index).values
data["reason"] = [reason(u, s) for u, s in zip(data["url"].values, data["sentence"].values)]
flag = data[data["reason"].notna()].copy()
flag["is_oads"] = flag["cls"].isin(C.OADS_CLASSES)
cols = ["paper_id", "year", C.DEFAULT_LEVEL, "cls", "location", "url", "reason", "sentence"]
flag[[c for c in cols if c in flag]].rename(columns={"cls": "class", C.DEFAULT_LEVEL: "field"}) \
    .sort_values(["reason", "year"]).to_csv(os.path.join(out, "truncated_urls.csv"), index=False)

rows = []
all_n, oads_n = len(data), data["cls"].isin(C.OADS_CLASSES).sum()
for r, g in list(flag.groupby("reason")) + [("ALL REASONS", flag)]:
    o = g[g["is_oads"]]
    rows.append({"reason": r, "mentions": len(g), "% of all URLs": round(len(g) / all_n * 100, 3),
                 "unique URLs": g["url"].nunique(), "OADS mentions": len(o),
                 "% of OADS-URLs": round(len(o) / oads_n * 100, 3), "OADS unique": o["url"].nunique()})
summ = pd.DataFrame(rows)
summ.to_csv(os.path.join(out, "summary.csv"), index=False)
print(summ.to_string(index=False))
print(f"\nOutputs in {out}/")
