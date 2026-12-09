"""Build small test folders in the layout of the real prediction files, from real OADS-URL strings.

    python tools/make_test_data.py <oads_urls_clean.csv> <out_dir> [n_urls]

Writes <out_dir>/xml-classification/<year>_predictions.csv and <out_dir>/md-classification/...
The MD copy is the XML copy with typical extraction differences: dropped and extra URLs, trailing
punctuation, truncated paths, http/https, a space inside the URL. Known edge rows are added
(bad label, bad location, GROBID temp prefix, a year before the Web, GitHub before 2008).
"""
import os
import random
import sys

import pandas as pd

LAB = {"General URL": "general-url", "Author-provided dataset": "author-provided-dataset",
       "Author-provided software": "author-provided-software", "Third-party dataset": "third-party-dataset",
       "Third-party software": "third-party-software", "Project": "project"}
LABELS = list(LAB.values())
GENERAL = ["http://arxiv.org/abs/{}", "https://doi.org/10.1103/PhysRev.{}", "http://www.nature.com/articles/{}",
           "https://creativecommons.org/licenses/by/4.0/", "https://orcid.org/0000-0002-{}"]


def row(pid, year, url, loc, label, rnd):
    probs = [rnd.random() * 0.1 for _ in LABELS]
    probs[LABELS.index(label) if label in LABELS else 0] = 0.9
    s = sum(probs)
    r = {"paper_id": pid, "publication_year": year, "url": url, "location": loc,
         "target_sentence": f"See {url} for details.", "preceding_sentence": "", "trailing_sentence": "",
         "pred_label_id": LABELS.index(label) if label in LABELS else -1, "pred_label_name": label}
    for i, l in enumerate(LABELS):
        r[f"prob_{i}_{l}"] = probs[i] / s
    return r


def main(src, out, n=30000, seed=7):
    rnd = random.Random(seed)
    d = pd.read_csv(src, dtype=str, keep_default_na=False)
    d = d[d["first_year"].str.match(r"^\d{4}$")]
    d = d.sample(min(n, len(d)), random_state=seed)
    xml, md = [], []
    # each real URL goes into 1-3 papers of its first year; ~30% of papers get a conflicting class
    pid_no = 0
    for _, r in d.iterrows():
        y = int(r["first_year"])
        for _ in range(rnd.choice([1, 1, 1, 2, 3])):
            pid_no += 1
            pid = f"{str(y)[2:]}{rnd.randint(1, 12):02d}.{pid_no:05d}"
            lab = LAB.get(r["main_class"], "third-party-software")
            if rnd.random() < 0.3:
                lab = rnd.choice(LABELS)
            loc = rnd.choice(["main_text", "main_text", "footnote", "references"])
            rows = [row(pid, y, r["url"], loc, lab, rnd)]
            if rnd.random() < 0.3:                                    # second mention, same paper
                rows.append(row(pid, y, r["url"], "references", rnd.choice([lab, "general-url"]), rnd))
            for _ in range(rnd.choice([0, 1, 2])):                    # general URLs in the paper
                rows.append(row(pid, y, rnd.choice(GENERAL).format(pid_no), "references", "general-url", rnd))
            xml.extend(rows)
            for x in rows:                                            # MD copy with differences
                u = x["url"]
                p = rnd.random()
                if p < 0.08:
                    continue                                          # MD missed it
                if p < 0.16:
                    u = u + rnd.choice([".", ",", ")", ";"])
                elif p < 0.21 and u.count("/") > 3:
                    u = u[: u.rfind("/")]                             # truncated at a line break
                elif p < 0.26:
                    u = u.replace("https://", "http://") if "https://" in u else u.replace("http://", "https://")
                elif p < 0.28 and "/" in u[8:]:
                    i = u.index("/", 8)
                    u = u[:i] + " " + u[i:]                           # space inside
                md.append({**x, "url": u})
            if rnd.random() < 0.03:                                   # URL only MD found
                md.append(row(pid, y, f"https://github.com/user{pid_no}/tool", "footnote", "author-provided-software", rnd))
    edge = [row("9001.00001", 1990, "http://info.cern.ch/x", "main_text", "general-url", rnd),
            row("0501.00002", 2005, "https://github.com/a/b", "main_text", "third-party-software", rnd),
            row("1501.00003", 2015, "file://localhost/opt/grobid/grobid-home/tmp/github.com/c/d", "footnote",
                "author-provided-software", rnd),
            row("1501.00004", 2015, "http://x.org/a", "main_text", "not-a-label", rnd),
            row("1501.00005", 2015, "http://x.org/b", "abstract", "general-url", rnd)]
    xml.extend(edge)
    for name, rows in (("xml-classification", xml), ("md-classification", md)):
        df = pd.DataFrame(rows)
        os.makedirs(os.path.join(out, name), exist_ok=True)
        for y, g in df.groupby("publication_year"):
            g.to_csv(os.path.join(out, name, f"{y}_predictions.csv"), index=False)
        print(f"{name}: {len(df):,} rows, {df['paper_id'].nunique():,} papers")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 30000)
