"""URL normalization for the OADS pipeline (Papers 1 and 2).

Three fields per URL:
  url_raw   - exactly as extracted (never changed; kept by the caller)
  url_clean - extraction slips repaired, meaning kept (used for requests and boilerplate rules)
  url_key   - SURT-style matching key (used for counting unique URLs, merging formats, archive lookup)

normalize(raw) -> Result(url_clean, url_key, flags, kind)

kind says what the URL points to; it never drops a URL:
  web            http, https, ftp or no scheme, with a public host
  other_scheme   git://, svn:// ... (still a URL; key keeps the scheme)
  email          mailto:
  local_file     file:///C:/Users/... (a path on the author's computer)
  local_address  localhost, *.local, private or loopback IP
  no_host        a host without a dot ('http://www', 'http://somewhere')
  empty          nothing left after cleaning (the only case without a key)

Every rule is listed in the docstring of the function that applies it. Change a rule ->
bump VERSION and add a changelog line below.

Changelog
  1.0  first version
  1.1  flag space_joined
  1.2  web archive URLs, query parameters and doi.org/https://doi.org/ kept whole
  1.5  normalize_all returns every URL of a joined string; access notes ('(visited on 01/07/2021)',
       'Retrieved 3 Aug 2015', 'wos:...') removed from the end
  1.4  second URL inside a string: archive paths and archive-it/memento hosts kept whole; an
       incomplete first part (host only or 'arxiv.org/abs/') gives way to the inner URL only when
       it is the same host or an ID prefix, else the first URL is kept; footnote number on the host
       removed ('rsync.samba.org.32')
  1.3  every URL gets a key (kind replaces the not_web/no_host exclusion); citation year removed
       (',2015' at the end); p:// and hp:// repaired; other schemes such as git:// kept
"""
import ipaddress
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

VERSION = "1.5"

# ---------- step 1: characters ----------
LOOKALIKES = {
    "\u223c": "~", "\u02dc": "~", "\u301c": "~", "\u2053": "~",            # ∼ ˜ 〜 ⁓
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u00ab": '"', "\u00bb": '"',
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u203a": "'", "\u2039": "'",
}
INVISIBLE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")      # zero-width, BOM, soft hyphen

# ---------- step 2: LaTeX leftovers ----------
LATEX = [
    (re.compile(r"\\string\s*~"), "~"),
    (re.compile(r"\\(?:textasciitilde|textasciitilde\{\})"), "~"),
    (re.compile(r"\\~\{\}"), "~"),
    (re.compile(r"\\~"), "~"),
    (re.compile(r"\\_"), "_"),
    (re.compile(r"\\%"), "%"),
    (re.compile(r"\\#"), "#"),
    (re.compile(r"\\&"), "&"),
    (re.compile(r"\\protect\s*"), ""),
    (re.compile(r"\\url\s*\{"), ""),
]

# ---------- step 3: wrappers and junk ----------
GROBID_TMP = re.compile(r"^file://localhost/(?:[^ ]*?grobid-home/)?tmp/", re.I)
SCHEME_START = re.compile(r"(?:https?|ftp)://", re.I)
LEAD_JUNK = "<([{\"'$%!*,;|`^ "
TRUNCATED_HTTPS = {"ttps", "tps", "ps", "hps", "htps", "htts", "htttps", "htpps", "hhttps"}
TRUNCATED_HTTP = {"ttp", "tp", "htp", "htttp", "hhttp", "htpp", "httm", "p", "hp"}

# ---------- step 6: trailing punctuation ----------
TRAIL = set(".,;:'\"!?`$*|")
PAIRS = {")": "(", "]": "[", "}": "{", ">": "<"}

UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
PCT = re.compile(r"%([0-9A-Fa-f]{2})")
DEFAULT_PORT = {"http": 80, "https": 443, "ftp": 21}


@dataclass
class Result:
    url_clean: str
    url_key: str
    flags: list = field(default_factory=list)
    kind: str = "web"


def fix_characters(u):
    """NFKC; lookalikes (∼ ˜ → ~, Unicode dashes → -, smart quotes → straight); remove
    zero-width characters and soft hyphens."""
    u = "".join(LOOKALIKES.get(c, c) for c in u)          # before NFKC: NFKC turns ˜ into ' ' + combining tilde
    u = unicodedata.normalize("NFKC", u)
    u = "".join(LOOKALIKES.get(c, c) for c in u)
    return INVISIBLE.sub("", u)


def fix_latex(u):
    """\\string~ \\~{} \\~ → ~ ; \\_ → _ ; \\% → % ; \\# → # ; \\& → & ; \\protect and \\url{ removed."""
    for pat, rep in LATEX:
        u = pat.sub(rep, u)
    return u


ARCHIVE_HOSTS = re.compile(r"^(?:https?|ftp)://(?:www\.)?(?:web\.archive\.org|wayback\.archive\.org|wayback\.archive-it\.org"
                           r"|archive\.(?:org|today|is|ph|li|vn|fo|md)|webcitation\.org|perma\.cc|arquivo\.pt"
                           r"|webarchive\.[a-z.]+|mementoarchive\.lanl\.gov|timetravel\.mementoweb\.org"
                           r"|manifest\.ws-dl\.cs\.odu\.edu)[:/]", re.I)
AVAILABLE_AT = re.compile(r"(?:[\s.,;:]*(?:available\s*(?:at|from|online)|accessed)|[\s.,;:]+(?:url|link|online|see|and|or))+[\s:.,;]*$", re.I)


ARCHIVE_PATH = re.compile(r"/(?:web|wayback)/|/\d{6,14}(?:[a-z]{2}_|\*)?/$|/\*/$", re.I)
WRAPPER_HOSTS = re.compile(r"^(?:https?://)?(?:[^/]*\.)?(?:urldefense\.com|urldefense\.proofpoint\.com)/", re.I)
RESOLVERS = {"doi.org", "dx.doi.org", "hdl.handle.net", "n2t.net", "identifiers.org"}
ID_PREFIX = re.compile(r"/(?:abs|pdf|document|abstract|pmc|articles|doi|record|handle)/$", re.I)
FOOTNOTE_HOST = re.compile(r"^((?:https?|ftp)://[^/:?#]*[a-z][^/:?#]*?)\.\d{1,3}(?=$|/)", re.I)


_REMAINDER = None


def _host_of(u):
    m = re.match(r"(?:https?|ftp)://([^/:?#]*)", u, re.I)
    return m.group(1).lower().removeprefix("www.") if m else ""


def _valid_host(h):
    return bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", h)) or bool(re.fullmatch(r"\d+(?:\.\d+){3}", h))


def strip_wrappers(u, flags):
    """Trim spaces; drop the GROBID temp prefix; drop text before the first scheme;
    drop leading wrapper characters (<([{"'$ ...). A second scheme later in the string:
      1. web archive URL (archive host such as web.archive.org, archive-it.org, perma.cc, or an
         archive path such as /web/<time>/): kept whole, flag archive_url
      2. after '=' or inside the query (?u=http://...): a parameter, kept whole
      3. link-protection wrapper (urldefense.com): the inner URL, flag outer_dropped
      4. first part is only a resolver host (doi.org, dx.doi.org, hdl.handle.net ...): the inner URL,
         flag outer_dropped; first part is only another host: same host as the inner URL, or not a valid host
         ('https://www.https://x.org'): the inner URL, flag outer_dropped; another host: two URLs
         stuck together, keep the first, flag split_concat
      5. first part ends in '/' and is an incomplete prefix (same host as the inner URL, or ends in
         /abs/, /pdf/, /document/ ...: 'arxiv.org/abs/https://doi.org/10.x'): the inner URL,
         flag outer_dropped
      6. otherwise two URLs stuck together: keep the first, drop a trailing 'Available at:'
         and flag split_concat
    A footnote number stuck to the host ('https://rsync.samba.org.32') is removed, flag footnote_removed."""
    u = u.strip()
    u = GROBID_TMP.sub("", u)
    u = re.sub(r"^(?:(?:https?|ftp):/*)+(?=(?:https?|ftp)://)", "", u, flags=re.I)   # http://https://x -> https://x
    m = SCHEME_START.search(u)
    if m and m.start() > 0:
        u = u[m.start():]
    else:
        u = u.lstrip(LEAD_JUNK)
    if ARCHIVE_HOSTS.match(u):
        flags.append("archive_url")
        return u
    m2 = SCHEME_START.search(u, 1)
    if m2 and m2.start() > 0 and SCHEME_START.match(u):
        before, inner = u[:m2.start()], u[m2.start():]
        if ARCHIVE_PATH.search(before):
            flags.append("archive_url")
            return u
        if before.endswith("=") or "?" in before:
            return u
        if WRAPPER_HOSTS.match(before):
            flags.append("outer_dropped")
            return strip_wrappers(inner, flags)
        b = AVAILABLE_AT.sub("", before).rstrip().rstrip(".,;:")
        hb, hi = _host_of(b), _host_of(inner)
        if not _valid_host(hb) and _valid_host(re.sub(r"\.\d{1,3}$", "", hb)):   # 'samba.org.32' + next URL
            b = re.sub(r"\.\d{1,3}(?=/?$)", "", b)
            hb = _host_of(b)
            flags.append("footnote_removed")
        if hb in RESOLVERS and re.fullmatch(r"(?:https?|ftp)://[^/]*/?", b, re.I):
            flags.append("outer_dropped")                    # 'doi.org/http://dx.doi.org/10.x'
            return strip_wrappers(inner, flags)
        if re.fullmatch(r"(?:https?|ftp)://[^/]*/?", b, re.I):
            if hb == hi or not _valid_host(hb.rstrip(".")):
                flags.append("outer_dropped")
                return strip_wrappers(inner, flags)
        elif b.endswith("/") and (hb == hi or ID_PREFIX.search(b)):
            flags.append("outer_dropped")
            return strip_wrappers(inner, flags)
        u = b
        flags.append("split_concat")
        global _REMAINDER
        _REMAINDER = inner                               # the next URL(s), for normalize_all
    f = FOOTNOTE_HOST.match(u)
    if f and not re.fullmatch(r"[\d.]+", _host_of(u)):
        u = f.group(1) + u[f.end():]
        flags.append("footnote_removed")
    return u


def join_spaces(u, flags):
    """Spaces next to . / - _ : are extraction slips ('github. com/x'); other spaces are
    kept and flagged space_inside."""
    j = re.sub(r"\s*([./_:-])\s*", r"\1", u)
    if j != u:
        flags.append("space_joined")
    u = j
    if re.search(r"\s", u):
        flags.append("space_inside")
    return u


def strip_trailing(u):
    """Drop trailing . , ; : ' " ! ? ` $ * | ; drop a closing bracket only when it has no
    opening partner in the URL (keeps wiki/Foo_(bar))."""
    while u:
        c = u[-1]
        if c in TRAIL:
            u = u[:-1]
        elif c in PAIRS and u.count(PAIRS[c]) < u.count(c):
            u = u[:-1]
        else:
            break
    return u


_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_DATE = (r"(?:\d{1,4}[\s/.\-]\d{1,2}[\s/.\-]\d{2,4}|\d{1,2}\s*" + _MONTH + r"\.?,?\s*\d{4}|" + _MONTH +
         r"\.?\s*\d{1,2},?\s*\d{4}|" + _MONTH + r"\.?,?\s*\d{4}|\d{4})")
ACCESS_NOTE = re.compile(r"[\s(\[,;.]*(?:last\s*)?(?:visited|accessed|retrieved|viewed)\s*(?:on|at)?\s*:?\s*"
                         + _DATE + r"[\])\s.]*$", re.I)
WOS_NOTE = re.compile(r"[\s.,;]*wos:\d{6,}$", re.I)


def strip_access_note(u, flags):
    """A reference note joined to the URL by GROBID: '(visited on 01/07/2021)', 'Retrieved 3 Aug 2015',
    'accessed 2019-05-01', 'wos:000373695100003' at the end; flag note_removed."""
    v = WOS_NOTE.sub("", ACCESS_NOTE.sub("", u))
    if v != u and v:
        flags.append("note_removed")
        return strip_trailing(v)
    return u


CITATION_YEAR = re.compile(r",\s*(?:19[89]\d|20[0-2]\d)[a-z]?$")


def strip_citation_year(u, flags):
    """A reference's year joined to the URL by GROBID ('github.com/fchollet/keras,2015'):
    drop ',1980'-',2029' (optionally with a letter, ',2015a') at the end; flag year_removed."""
    if CITATION_YEAR.search(u):
        u = strip_trailing(CITATION_YEAR.sub("", u))
        flags.append("year_removed")
    return u


def fix_scheme(u, flags):
    """Lower-case the scheme; repair cut schemes (ttps:// → https://, ttp://, p:// → http://);
    '://x', '//x' and a missing scheme → http://. Returns (url, kind): mailto → email,
    file → local_file, any other scheme (git, svn, ...) → other_scheme, else web."""
    if u.lower().startswith("mailto:"):
        return "mailto:" + u[7:], "email"
    if u.startswith("//"):
        flags.append("scheme_added")
        return "http:" + u, "web"
    if "://" in u:
        scheme, rest = u.split("://", 1)
        s = scheme.lower()
        if s in ("http", "https", "ftp"):
            return s + "://" + rest, "web"
        if s in TRUNCATED_HTTPS:
            flags.append("scheme_repaired")
            return "https://" + rest, "web"
        if s in TRUNCATED_HTTP or s == "":
            flags.append("scheme_repaired")
            return "http://" + rest, "web"
        if s == "file":
            return "file://" + rest, "local_file"
        return s + "://" + rest, "other_scheme"
    flags.append("scheme_added")
    return "http://" + u, "web"


def lower_host(u):
    """Host is case-insensitive: lower-case it; drop a trailing dot. Path case is kept."""
    m = re.match(r"^([a-z]+://)([^/?#]*)(.*)$", u, re.S)
    if not m:
        return u
    host = m.group(2).lower()
    hp, sep, port = host.rpartition(":")
    if sep and port.isdigit():
        host = hp.rstrip(".") + ":" + port
    else:
        host = host.rstrip(".")
    return m.group(1) + host + m.group(3)


def host_kind(u):
    """local_address: localhost, *.local, private or loopback IP. no_host: no dot in host."""
    try:
        host = (urlsplit(u).hostname or "")
    except ValueError:
        return "no_host"
    if host == "localhost" or host.endswith(".local"):
        return "local_address"
    try:
        ip = ipaddress.ip_address(host)
        return "local_address" if (ip.is_private or ip.is_loopback) else "web"
    except ValueError:
        pass
    if not host or "." not in host:
        return "no_host"
    return "web"


def clean(raw):
    """raw -> (url_clean, flags, kind). Steps in order: characters, LaTeX, wrappers, spaces,
    trailing punctuation, citation year, scheme, host case."""
    global _REMAINDER
    _REMAINDER = None
    flags = []
    u = "" if raw is None else str(raw)
    u = fix_characters(u)
    u = fix_latex(u)
    u = strip_wrappers(u, flags)
    u = strip_access_note(strip_trailing(u), flags)
    u = join_spaces(u, flags)
    u = strip_trailing(u)
    if "note_removed" not in flags:
        u = strip_access_note(u, flags)
    u = strip_citation_year(u, flags)
    if not u:
        return "", ["empty"], "empty"
    u, kind = fix_scheme(u, flags)
    if kind in ("web", "other_scheme"):
        u = lower_host(u)
    if kind == "web":
        kind = host_kind(u)
    return u, flags, kind


# ---------- url_key ----------
def _pct(s):
    """Decode %XX of unreserved characters (%7E → ~); upper-case the hex of the rest."""
    def rep(m):
        ch = chr(int(m.group(1), 16))
        return ch if ch in UNRESERVED else "%" + m.group(1).upper()
    return PCT.sub(rep, s)


def _remove_dot_segments(path):
    """RFC 3986 section 5.2.4."""
    out = []
    for seg in path.split("/"):
        if seg == ".":
            continue
        if seg == "..":
            if len(out) > 1:
                out.pop()
            continue
        out.append(seg)
    res = "/".join(out)
    if path.endswith(("/.", "/..")):
        res += "/"
    return res


def key(url_clean):
    """url_clean -> SURT-style key.
    scheme: http = https (dropped); ftp kept as 'ftp:' prefix
    host:   lower case, default port dropped, IDN → punycode, leading 'www.' dropped,
            labels reversed and joined by ',' then ')'
    path:   case kept, dot segments removed, unreserved escapes decoded, space = %20, trailing '/' dropped;
            DOI URLs: the DOI part lower-cased
    query:  kept; utm_* dropped; parameters sorted
    fragment: dropped"""
    if not url_clean:
        return ""
    try:
        p = urlsplit(url_clean)
        host = p.hostname or ""
        port = p.port
    except ValueError:
        return url_clean.lower()
    scheme = p.scheme.lower()
    host = host.rstrip(".")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    if host.startswith("www."):
        host = host[4:]
    surt_host = ",".join(reversed(host.split("."))) if host and not host.replace(".", "").isdigit() else host
    if port and port != DEFAULT_PORT.get(scheme):
        surt_host = f"{surt_host}:{port}"
    path = _remove_dot_segments(_pct((p.path or "").replace(" ", "%20")))   # 'a b' = 'a%20b'
    path = path.rstrip("/")
    if host in ("doi.org", "dx.doi.org"):
        path = path.lower()
    query = ""
    if p.query:
        parts = [q for q in p.query.split("&") if q and not q.lower().startswith("utm_")]
        parts = sorted(_pct(q) for q in parts)
        query = ("?" + "&".join(parts)) if parts else ""
    prefix = "" if scheme in ("http", "https") else scheme + ":"     # ftp:, git:, svn: ... kept apart
    return f"{prefix}{surt_host}){path}{query}"


def normalize(raw):
    """Every URL gets a key except an empty one. Email: 'mailto:' + lower-cased address.
    Local file and no host: the cleaned string (lower-cased scheme) - nothing to normalize."""
    u, flags, kind = clean(raw)
    if kind == "empty":
        k = ""
    elif kind == "email":
        k = "mailto:" + u[7:].strip().lower()
    elif kind in ("local_file", "no_host"):
        k = kind + ":" + u
    else:
        k = key(u)
    return Result(u, k, flags, kind)


def normalize_all(raw, _depth=0):
    """Every URL in a string. Two or more different URLs joined into one string (split_concat)
    give one Result each, all flagged from_joined; the same URL repeated is kept once."""
    r = normalize(raw)
    rest = _REMAINDER
    if "split_concat" not in r.flags or not rest or _depth > 10:
        return [r]
    out = [r] + normalize_all(rest, _depth + 1)
    seen, uniq = set(), []
    for x in out:
        if x.url_key in seen:
            continue
        seen.add(x.url_key)
        if "from_joined" not in x.flags:
            x.flags.append("from_joined")
        uniq.append(x)
    if len(uniq) == 1:                                   # 'x.org/ahttp://x.org/a': one URL after all
        uniq[0].flags.remove("from_joined")
    return uniq
