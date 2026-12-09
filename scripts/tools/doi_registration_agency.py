"""
Resolve DOI prefixes that are not in doi_prefixes.csv: which agency registered them, and for
Crossref prefixes the publisher's name. Run it where the web is reachable (your computer or Wahab):

    python tools/doi_registration_agency.py analysis_out/14_boilerplate_and_publishers/doi_prefixes_unknown.csv \
        --mailto you@odu.edu

Writes doi_registration_agency.csv next to common.py (prefix, agency, publisher). Rerun
14_boilerplate_and_publishers.py afterwards: Crossref (and other publisher agencies) -> publisher,
DataCite -> data or software repository.

Sources: https://doi.org/ra/<prefix,prefix,...> (registration agency, up to 20 per call) and
https://api.crossref.org/prefixes/<prefix> (Crossref member name). Resumable: prefixes already in
the output file are skipped.
"""
import argparse
import csv
import json
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "doi_registration_agency.csv")


def get(url, mailto):
    req = urllib.request.Request(url, headers={"User-Agent": f"oads-analysis (mailto:{mailto})"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:                       # noqa: BLE001 - retry any network error
            if attempt == 3:
                print(f"  failed: {url} ({e})")
                return None
            time.sleep(2 ** attempt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix_file", help="CSV with a 'prefix' column (doi_prefixes_unknown.csv)")
    ap.add_argument("--mailto", required=True, help="your email, sent to Crossref as polite-pool contact")
    ap.add_argument("--min-mentions", type=int, default=1, help="skip prefixes seen fewer times")
    args = ap.parse_args()

    with open(args.prefix_file, newline="") as f:
        rows = [r for r in csv.DictReader(f) if int(r.get("all_mentions", 1) or 1) >= args.min_mentions]
    prefixes = [r["prefix"] for r in rows]
    done = {}
    if os.path.exists(OUT):
        with open(OUT, newline="") as f:
            done = {r["prefix"]: r for r in csv.DictReader(f)}
    todo = [p for p in prefixes if p not in done]
    print(f"{len(prefixes):,} prefixes, {len(todo):,} to look up")

    new = os.path.exists(OUT)
    with open(OUT, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["prefix", "agency", "publisher"])
        if not new:
            w.writeheader()
        for i in range(0, len(todo), 20):
            batch = todo[i:i + 20]
            ra = get("https://doi.org/ra/" + ",".join(batch), args.mailto) or []
            agency = {x.get("DOI"): x.get("RA", x.get("status", "")) for x in ra}
            for p in batch:
                a = agency.get(p, "")
                name = ""
                if a == "Crossref":
                    js = get(f"https://api.crossref.org/prefixes/{p}?mailto={args.mailto}", args.mailto)
                    name = (js or {}).get("message", {}).get("name", "")
                w.writerow({"prefix": p, "agency": a, "publisher": name})
            f.flush()
            print(f"  {min(i + 20, len(todo)):,}/{len(todo):,}")
            time.sleep(1)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
