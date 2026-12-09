"""Collapse audit: how many URL strings merge under url_key, and why.
Usage: python tools/audit_collapse.py <csv with a 'url' column> <out_dir>"""
import os, sys, re
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import urlnorm as n

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
d = pd.read_csv(src, dtype=str, keep_default_na=False)
res = [n.normalize(u) for u in d["url"]]
d["url_clean"] = [r.url_clean for r in res]
d["url_key"] = [r.url_key for r in res]
d["flags"] = [";".join(r.flags) for r in res]
d["papers"] = pd.to_numeric(d.get("papers", 1), errors="coerce").fillna(0).astype(int)

def why(a, b):
    """Reason two strings with the same key differ (first rule that explains it)."""
    A, B = n.clean(a)[0], n.clean(b)[0]
    if A == B:
        return "repair only (wrappers, characters, LaTeX, punctuation, scheme)"
    strip = lambda s, f: f(s)
    tests = [
        ("http vs https", lambda s: re.sub(r"^https?://", "", s)),
        ("www vs no www", lambda s: re.sub(r"^(https?://)www\.", r"\1", s)),
        ("trailing slash", lambda s: s.rstrip("/")),
        ("fragment", lambda s: s.split("#")[0]),
        ("default port", lambda s: re.sub(r":(80|443)(?=/|$)", "", s)),
    ]
    for name, f in tests:
        if f(A) == f(B):
            return name
    return "several rules"

flagged = d[d["url_key"] == ""]
keyed = d[d["url_key"] != ""]
groups = keyed.groupby("url_key")
sizes = groups.size()
multi = sizes[sizes > 1]
reasons = []
for k in multi.index:
    g = keyed.loc[keyed["url_key"] == k, "url"].tolist() if len(multi) < 5000 else None
    break
# reasons per merged pair (first string vs each other)
rows = []
for k, g in keyed[keyed["url_key"].isin(multi.index)].groupby("url_key"):
    urls = g["url"].tolist()
    for other in urls[1:]:
        rows.append({"url_key": k, "a": urls[0], "b": other, "reason": why(urls[0], other)})
pairs = pd.DataFrame(rows)

summary = {
    "url strings in": len(d),
    "no key (empty after cleaning)": len(flagged),
    "with key": len(keyed),
    "unique keys": int(sizes.size),
    "keys with 2+ strings": int(multi.size),
    "strings merged away": int(len(keyed) - sizes.size),
}
pd.Series(summary).to_csv(os.path.join(out, "summary.csv"), header=["value"])
flag_counts = pd.Series([f for fs in d["flags"] for f in fs.split(";") if f]).value_counts()
flag_counts.to_csv(os.path.join(out, "flag_counts.csv"), header=["rows"])
pairs["reason"].value_counts().to_csv(os.path.join(out, "merge_reasons.csv"), header=["pairs"])
pairs.sample(min(100, len(pairs)), random_state=1).to_csv(os.path.join(out, "merged_pairs_sample100.csv"), index=False)
flagged.sample(min(100, len(flagged)), random_state=1)[["url", "url_clean", "flags"]].to_csv(os.path.join(out, "no_key_sample100.csv"), index=False)
d[["url", "url_clean", "url_key", "flags"]].to_csv(os.path.join(out, "normalized.csv"), index=False)
print(pd.Series(summary).to_string())
print("\nflags:\n" + flag_counts.to_string())
print("\nmerge reasons:\n" + pairs["reason"].value_counts().to_string())
