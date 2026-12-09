"""
09 - Alive/dead check of OADS-URLs (RQ7). RUN ON WAHAB: it needs internet access
and takes many hours (about 390k unique URLs; GitHub alone is about 140k).

What it does
  1. Takes every unique OADS-URL (all OADS classes) and repairs extraction slips
     ("urlhttps://", "ttps://", missing scheme, trailing punctuation).
  2. Requests each URL (HEAD, falling back to GET), following redirects, and records
     the final status. Polite: limited requests per host, identifying User-Agent,
     backs off on HTTP 429 / 503.
  3. Soft-404 test: for every host with at least one live URL, requests a random
     path that cannot exist. If the host answers 200, live URLs on that host are
     marked "alive (unverified)" by 10_alive_dead_analysis.py.
  4. Optional (--wayback): asks the Internet Archive whether each non-live URL was
     ever archived, so dead URLs split into "dead but archived" and "lost".

States
  alive        final response 2xx
  dead         404 / 410, unknown host (DNS), connection refused
  uncertain    401 / 403 / 429 / 5xx, timeouts, TLS errors (cannot tell from outside)
  not_checked  other non-HTTP schemes (file:, mailto: ...), localhost / private addresses,
               broken URLs with no real host
FTP links (ftp://) are checked with an anonymous FTP login: the directory or file exists
-> alive; reply 550 (no such file or directory) -> dead; login refused -> uncertain.

Resumable: rerun the same command after a crash or a SLURM time limit; finished
URLs are skipped.

Usage
  python 09_alive_dead_check.py --input alive_input/pilot_2000.csv    # stratified pilot (from 15_alive_input.py)
  python 09_alive_dead_check.py --input alive_input/oads_urls_clean.csv  # all cleaned unique OADS-URLs
  python 09_alive_dead_check.py --sample 2000      # pilot run on a random sample first
  python 09_alive_dead_check.py                    # full run
  python 09_alive_dead_check.py --retry-not-checked  # ftp links skipped by an older version
  python 09_alive_dead_check.py --recheck          # a few days later: retry temporary failures
  python 09_alive_dead_check.py --wayback          # Internet Archive pass for non-live URLs

Outputs (analysis_out/09_alive_dead/):
  check_results.csv   url, url_checked, state, reason, status_code, final_url, checked_at
  soft404_hosts.csv   host, soft404 (True = host returns 200 for missing pages)
  wayback.csv         url_checked, archived, closest_snapshot (with --wayback)
"""
import argparse
import csv
import ftplib
import ipaddress
import os
import random
import re
import socket
import string
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

import requests

import common as C

# ---------------- CONFIG ----------------
CONTACT = "your-email@odu.edu"     # put your email here: site admins can reach you
WORKERS = 32                       # parallel requests overall
PER_HOST = 2                       # parallel requests to one host
HOST_DELAY = 0.5                   # seconds between requests to the same host
TIMEOUT = (10, 20)                 # connect, read (seconds)
RETRIES = 2                        # extra tries after 429 / 503
WAYBACK_WORKERS = 4
# ----------------------------------------

USER_AGENT = f"Mozilla/5.0 (compatible; OADS-linkcheck/1.0; research at Old Dominion University; mailto:{CONTACT})"
FIELDS = ["url", "url_checked", "state", "reason", "status_code", "final_url", "checked_at"]
OUT = C.out_dir("09_alive_dead")
RESULTS = os.path.join(OUT, "check_results.csv")
SOFT404 = os.path.join(OUT, "soft404_hosts.csv")
WAYBACK = os.path.join(OUT, "wayback.csv")
REAL_404_HOSTS = {"github.com", "gitlab.com", "bitbucket.org", "huggingface.co", "zenodo.org",
                  "doi.org", "dx.doi.org", "arxiv.org", "pypi.org", "cran.r-project.org"}


# ---------- URL repair ----------
TRUNCATED = {"ttps", "tps", "ps", "hps", "htps", "htts", "htttps", "htpps", "hhttps"}
TRUNCATED_HTTP = {"ttp", "tp", "htp", "htttp", "hhttp", "htpp", "httm"}


def repair(url):
    """Return (url_to_check, None) or (None, reason it cannot be checked)."""
    u = url.strip().strip("<>\"'").rstrip(".,;:)]}'\"")
    if not u:
        return None, "empty"
    m = re.search(r"https?://", u, flags=re.I)                  # junk before the scheme
    if m and m.start() > 0:
        u = u[m.start():]
    if "://" in u:
        scheme, rest = u.split("://", 1)
        s = scheme.lower()
        if s in TRUNCATED:
            u = "https://" + rest
        elif s in TRUNCATED_HTTP:
            u = "http://" + rest
        elif s == "":
            u = "http://" + rest                                 # "://host/..." lost its scheme
        elif s == "ftp":
            u = "ftp://" + rest
        elif s not in ("http", "https"):
            return None, f"scheme:{s}"
    else:
        u = "http://" + u
    host = C.host_of(u)
    if host == "localhost" or host.endswith(".local"):
        return None, "local address"
    if not host or "." not in host:
        return None, "no host"
    try:
        if ipaddress.ip_address(host).is_private:
            return None, "private address"
    except ValueError:
        pass
    return u, None


# ---------- politeness ----------
_host_locks, _host_last, _guard = {}, {}, threading.Lock()


def host_slot(host):
    with _guard:
        if host not in _host_locks:
            _host_locks[host] = threading.Semaphore(PER_HOST)
            _host_last[host] = 0.0
        return _host_locks[host]


def wait_turn(host):
    with _guard:
        wait = _host_last[host] + HOST_DELAY - time.time()
        _host_last[host] = max(time.time(), _host_last[host] + HOST_DELAY)
    if wait > 0:
        time.sleep(wait)


session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT, "Accept": "*/*"})
adapter = requests.adapters.HTTPAdapter(pool_connections=200, pool_maxsize=200)
session.mount("http://", adapter)
session.mount("https://", adapter)


def request(url):
    """HEAD, then GET when HEAD is refused or fails. Retries 429/503 with backoff."""
    host = C.host_of(url)
    with host_slot(host):
        for attempt in range(RETRIES + 1):
            wait_turn(host)
            try:
                r = session.head(url, allow_redirects=True, timeout=TIMEOUT)
                if not 200 <= r.status_code < 300:      # some servers mishandle HEAD: confirm with GET
                    wait_turn(host)
                    r = session.get(url, allow_redirects=True, timeout=TIMEOUT, stream=True)
                    r.close()
            except requests.exceptions.SSLError:
                return None, "tls error"
            except requests.exceptions.Timeout:
                return None, "timeout"
            except requests.exceptions.TooManyRedirects:
                return None, "redirect loop"
            except requests.exceptions.ConnectionError as e:
                text = str(e).lower()
                if any(k in text for k in ("name or service not known", "nodename nor servname",
                                           "failed to resolve", "no address associated", "getaddrinfo")):
                    return None, "unknown host"
                if "refused" in text:
                    return None, "connection refused"
                return None, "connection error"
            except (requests.exceptions.RequestException, ValueError) as e:
                return None, f"error:{type(e).__name__}"
            if r.status_code in (429, 503) and attempt < RETRIES:
                try:
                    pause = min(int(r.headers.get("Retry-After", "30")), 120)
                except ValueError:
                    pause = 30
                time.sleep(pause)
                continue
            return r, None
    return None, "gave up"


def classify(r, err):
    if r is None:
        if err in ("unknown host", "connection refused"):
            return "dead", err, "", ""
        return "uncertain", err, "", ""
    code = r.status_code
    if 200 <= code < 300:
        return "alive", "ok", code, r.url
    if code in (404, 410):
        return "dead", f"http {code}", code, r.url
    return "uncertain", f"http {code}", code, r.url


# ---------- FTP ----------
FTP_TIMEOUT = 30


def ftp_check(u):
    """(state, reason, code, final) for an ftp:// URL: anonymous login, then look for the
    directory (CWD) or the file (SIZE, then NLST). 550 = no such file or directory."""
    sp = urlsplit(u)
    host, port = sp.hostname, sp.port or 21
    path = requests.utils.unquote(sp.path or "/")
    with host_slot(host):
        wait_turn(host)
        ftp = ftplib.FTP(timeout=FTP_TIMEOUT)
        try:
            ftp.connect(host, port)
            ftp.login("anonymous", CONTACT)
            if path.strip("/") == "":
                return "alive", "ftp ok (server)", "230", u
            try:
                ftp.cwd(path)
                return "alive", "ftp ok (directory)", "250", u
            except ftplib.error_perm:
                pass
            try:
                ftp.voidcmd("TYPE I")
                if ftp.size(path) is not None:
                    return "alive", "ftp ok (file)", "213", u
            except ftplib.error_perm:
                pass
            try:
                if ftp.nlst(path):
                    return "alive", "ftp ok (listing)", "226", u
            except ftplib.error_perm:
                pass
            return "dead", "ftp 550 not found", "550", ""
        except socket.gaierror:
            return "dead", "unknown host", "", ""
        except ConnectionRefusedError:
            return "dead", "connection refused", "", ""
        except (socket.timeout, TimeoutError):
            return "uncertain", "timeout", "", ""
        except ftplib.error_perm as e:                       # e.g. 530 anonymous login refused
            return "uncertain", f"ftp {str(e)[:3]} login refused", str(e)[:3], ""
        except (ftplib.Error, OSError, EOFError) as e:
            return "uncertain", f"ftp error:{type(e).__name__}", "", ""
        finally:
            try:
                ftp.quit()
            except Exception:
                ftp.close()


def check(url):
    u, why = repair(url)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if u is None:
        return {"url": url, "url_checked": "", "state": "not_checked", "reason": why,
                "status_code": "", "final_url": "", "checked_at": now}
    if u.lower().startswith("ftp://"):
        state, reason, code, final = ftp_check(u)
    else:
        state, reason, code, final = classify(*request(u))
    return {"url": url, "url_checked": u, "state": state, "reason": reason,
            "status_code": code, "final_url": final, "checked_at": now}


# ---------- passes ----------
def run_pool(func, items, out_path, fields, workers, label):
    new = not os.path.exists(out_path)
    lock = threading.Lock()
    done = 0
    t0 = time.time()
    with open(out_path, "a", newline="") as f, ThreadPoolExecutor(workers) as pool:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        futures = [pool.submit(func, x) for x in items]
        for fut in as_completed(futures):
            row = fut.result()
            with lock:
                w.writerow(row)
                done += 1
                if done % 1000 == 0:
                    f.flush()
                    rate = done / (time.time() - t0)
                    left = (len(items) - done) / rate / 3600 if rate else 0
                    print(f"  {label}: {done:,}/{len(items):,}  ({rate:.1f}/s, about {left:.1f} h left)", flush=True)


def already(path, col):
    if not os.path.exists(path):
        return set()
    with open(path, newline="") as f:
        return {row[col] for row in csv.DictReader(f)}


def soft404_probe(host):
    junk = "".join(random.choices(string.ascii_lowercase + string.digits, k=24))
    r, err = request(f"https://{host}/{junk}-oads-linkcheck")
    if r is None:
        r, err = request(f"http://{host}/{junk}-oads-linkcheck")
    return {"host": host, "soft404": bool(r is not None and 200 <= r.status_code < 300)}


def wayback_lookup(url):
    api = "https://archive.org/wayback/available?url=" + quote(url, safe="")
    for attempt in range(3):
        try:
            r = session.get(api, timeout=TIMEOUT)
            if r.status_code == 429:
                time.sleep(30)
                continue
            snap = r.json().get("archived_snapshots", {}).get("closest") or {}
            return {"url_checked": url, "archived": bool(snap.get("available")),
                    "closest_snapshot": snap.get("timestamp", "")}
        except (requests.exceptions.RequestException, ValueError):
            time.sleep(5)
    return {"url_checked": url, "archived": "", "closest_snapshot": ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, help="check a random sample of N URLs (pilot)")
    ap.add_argument("--wayback", action="store_true", help="Internet Archive pass for non-live URLs")
    ap.add_argument("--skip-soft404", action="store_true")
    ap.add_argument("--retry-not-checked", action="store_true",
                    help="check URLs an older version skipped: ftp:// links and links that lost "
                         "their scheme ('://host/...')")
    ap.add_argument("--recheck", action="store_true",
                    help="second pass, a few days after the first: re-request URLs that failed in a way "
                         "that can be temporary (timeouts, connection/TLS errors, 5xx, 429, unknown host) "
                         "with a longer timeout; the newer result replaces the older one")
    ap.add_argument("--input", help="CSV with a 'url' column to check instead of reading the data "
                                    "(use the lists from 15_alive_input.py: no data files needed on Wahab)")
    args = ap.parse_args()

    if args.wayback:
        import pandas as pd
        res = pd.read_csv(RESULTS, dtype=str)
        todo = res.loc[res["state"].isin(["dead", "uncertain"]), "url_checked"].dropna().unique().tolist()
        todo = [u for u in todo if u not in already(WAYBACK, "url_checked")]
        print(f"Wayback pass: {len(todo):,} URLs")
        run_pool(wayback_lookup, todo, WAYBACK, ["url_checked", "archived", "closest_snapshot"],
                 WAYBACK_WORKERS, "wayback")
        return

    if args.retry_not_checked:
        import pandas as pd
        res = pd.read_csv(RESULTS, dtype=str).drop_duplicates("url", keep="last")
        todo = res.loc[res["reason"].isin(["scheme:ftp", "scheme:"]), "url"].tolist()
        print(f"Retry: {len(todo):,} URLs skipped earlier (ftp, lost scheme)")
        run_pool(check, todo, RESULTS, FIELDS, WORKERS, "retry")
        print(f"Done. Results in {OUT}/")
        return

    if args.recheck:
        global TIMEOUT
        import pandas as pd
        TIMEOUT = (20, 60)
        res = pd.read_csv(RESULTS, dtype=str).drop_duplicates("url", keep="last")
        temp = res["reason"].isin(["timeout", "connection error", "tls error", "unknown host", "gave up",
                                   "http 429"]) | res["reason"].fillna("").str.match(r"http 5\d\d|ftp error")
        todo = res.loc[temp, "url"].tolist()
        print(f"Recheck: {len(todo):,} URLs that failed in a way that can be temporary")
        random.shuffle(todo)
        run_pool(check, todo, RESULTS, FIELDS, WORKERS, "recheck")
        print(f"Done. Results in {OUT}/")
        return

    if args.input:
        import pandas as pd
        urls = pd.read_csv(args.input, dtype=str)["url"].dropna().drop_duplicates().tolist()
    else:
        data = C.load_data(with_discipline=False)
        urls = data.loc[data["cls"].isin(C.OADS_CLASSES), "url"].drop_duplicates().tolist()
    if args.sample:
        random.seed(42)
        urls = random.sample(urls, min(args.sample, len(urls)))
    done = already(RESULTS, "url")
    todo = [u for u in urls if u not in done]
    print(f"{len(urls):,} unique OADS-URLs; {len(done):,} already checked; {len(todo):,} to check")
    random.shuffle(todo)                        # spreads hosts out, so per-host limits rarely block
    run_pool(check, todo, RESULTS, FIELDS, WORKERS, "check")

    if not args.skip_soft404:
        import pandas as pd
        res = pd.read_csv(RESULTS, dtype=str)
        live = res.loc[res["state"] == "alive", "final_url"].dropna()
        hosts = live[live.str.lower().str.startswith("http")].map(C.host_of).dropna().unique()
        hosts = [h for h in hosts if h and h not in REAL_404_HOSTS and h not in already(SOFT404, "host")]
        print(f"Soft-404 test: {len(hosts):,} hosts")
        run_pool(soft404_probe, hosts, SOFT404, ["host", "soft404"], WORKERS, "soft-404")
    print(f"Done. Results in {OUT}/")


if __name__ == "__main__":
    main()
