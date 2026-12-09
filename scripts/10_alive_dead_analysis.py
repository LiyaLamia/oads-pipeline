"""
10 - Analysis of the alive/dead check (RQ7). Run after 09_alive_dead_check.py
(copy analysis_out/09_alive_dead/ back from Wahab if you ran 09 there).

Final state per URL: alive, alive (unverified) [live, but the host answers 200 for
missing pages, or a deep link was sent to the site's homepage], dead, uncertain
[includes live answers that were redirects to a sign-in page], not checked. Rates use the checked URLs:
  % alive = (alive + alive unverified) / (alive + alive unverified + dead + uncertain)
URLs are counted once per paper (same URL twice in a paper = once).

Outputs (analysis_out/10_alive_dead_analysis/):
  url_states.csv              per unique URL: final state and the detail behind it
  state_reasons.csv           unique URLs per state and detail
  state_by_class.csv          per OADS class: URLs per state and % alive / dead / uncertain
  state_by_year.csv           per group (sharing / reuse) x year: same
  state_by_service.csv        per hosting service: same
  effective_availability.csv  per year: % papers sharing vs % papers with at least one LIVE shared URL
  wayback_by_year.csv         (with wayback.csv) of non-live URLs, % archived in the Internet Archive
  fig14_alive_by_year.png     % alive by publication year, sharing vs reuse
  fig15_effective_availability.png
"""
import os
import re
from urllib.parse import urlsplit

import pandas as pd

import common as C

src = C.out_dir("09_alive_dead")
out = C.out_dir("10_alive_dead_analysis")
res_path = os.path.join(src, "check_results.csv")
if not os.path.exists(res_path):
    raise SystemExit(f"{res_path} not found: run 09_alive_dead_check.py first.")

res = pd.read_csv(res_path, dtype=str).drop_duplicates("url", keep="last")
soft = os.path.join(src, "soft404_hosts.csv")
if os.path.exists(soft):
    s = pd.read_csv(soft, dtype=str)
    soft_hosts = set(s.loc[s["soft404"] == "True", "host"])
else:
    soft_hosts = set()
res["final_host"] = res["final_url"].fillna("").map(C.host_of)

# Live answers that do not show the cited page (checked from the final URL after redirects):
#   redirected to a sign-in page  -> uncertain (access restricted; can't tell from outside)
#   deep link sent to the site's homepage -> alive (unverified) (page probably gone, site still up)
#   host answers 200 for missing pages (soft-404) -> alive (unverified)
LOGIN = re.compile(r"(^|[/.])(login|signin|sign_in|sign-in|sso|idp|cas|auth|oauth2?|accounts)([/._?=-]|$)", re.I)
HOME = {"", "index.html", "index.htm", "index.php", "home", "home.html", "default.aspx", "en", "index"}


def _path(u):
    try:
        return urlsplit(u).path.strip("/").lower()
    except ValueError:
        return ""


def _login(u):
    try:
        s = urlsplit(u)
    except ValueError:
        return False
    return s.netloc.lower().startswith("accounts.google.") or bool(LOGIN.search(s.path)) \
        or "login" in s.query.lower() or "returnurl" in s.query.lower()


res["detail"] = ""
live = res["state"] == "alive"
login = live & res["final_url"].fillna("").map(_login) & ~res["url_checked"].fillna("").map(_login)
res.loc[login, ["state", "detail"]] = ["uncertain", "redirected to sign-in page"]
live = res["state"] == "alive"
home = live & res["final_url"].fillna("").map(_path).isin(HOME) \
    & ~res["url_checked"].fillna("").map(_path).isin(HOME)
res.loc[home, ["state", "detail"]] = ["alive (unverified)", "deep link redirected to homepage"]
live = res["state"] == "alive"
soft_live = live & res["final_host"].isin(soft_hosts)
res.loc[soft_live, ["state", "detail"]] = ["alive (unverified)", "host answers 200 for missing pages"]
res.loc[res["detail"] == "", "detail"] = res["reason"]
res.to_csv(os.path.join(out, "url_states.csv"), index=False,
           columns=["url", "url_checked", "state", "detail", "status_code", "final_url"])

data = C.load_data(with_discipline=False)
oads = data[data["cls"].isin(C.OADS_CLASSES)].drop_duplicates(["paper_id", "url", "cls"]).copy()
oads["cls"] = oads["cls"].astype(str)
oads = oads.merge(res[["url", "url_checked", "state", "reason", "detail"]], on="url", how="left")
oads["state"] = oads["state"].fillna("not in results")
print(f"{len(oads):,} OADS-URL occurrences; matched to results: {(oads['state'] != 'not in results').sum():,}")

oads["group"] = oads["cls"].map(lambda c: "Sharing" if c in C.SHARING else "Reuse" if c in C.REUSE else "Project")
oads = oads.join(C.classify_urls(oads["url"])[["service", "service_type"]])
STATES = ["alive", "alive (unverified)", "dead", "uncertain", "not_checked", "not in results"]
CHECKED = ["alive", "alive (unverified)", "dead", "uncertain"]


def summarize(keys):
    t = oads.groupby(keys + ["state"]).size().unstack(fill_value=0).reindex(columns=STATES, fill_value=0)
    checked = t[CHECKED].sum(axis=1)
    t["checked"] = checked
    t["% alive"] = ((t["alive"] + t["alive (unverified)"]) / checked * 100).round(2)
    t["% dead"] = (t["dead"] / checked * 100).round(2)
    t["% uncertain"] = (t["uncertain"] / checked * 100).round(2)
    return t


summarize(["cls"]).reindex(C.OADS_CLASSES).to_csv(os.path.join(out, "state_by_class.csv"))
reasons = res.groupby(["state", "detail"]).size().rename("unique URLs").reset_index()
reasons["% of unique URLs"] = (reasons["unique URLs"] / len(res) * 100).round(2)
reasons.sort_values(["state", "unique URLs"], ascending=[True, False]).to_csv(
    os.path.join(out, "state_reasons.csv"), index=False)
by_year = summarize(["group", "year"])
by_year.to_csv(os.path.join(out, "state_by_year.csv"))
summarize(["service"]).sort_values("checked", ascending=False).to_csv(os.path.join(out, "state_by_service.csv"))
summarize(["service_type"]).sort_values("checked", ascending=False).to_csv(
    os.path.join(out, "state_by_service_type.csv"))

# effective availability: papers with a shared artifact that still resolves
papers_with_urls = data.groupby("year")["paper_id"].nunique()
share = oads[oads["group"] == "Sharing"]
live = share[share["state"].isin(["alive", "alive (unverified)"])]
eff = pd.DataFrame({
    "papers_with_urls": papers_with_urls,
    "papers_sharing": share.groupby("year")["paper_id"].nunique(),
    "papers_with_live_shared_url": live.groupby("year")["paper_id"].nunique(),
}).fillna(0).astype(int)
eff["% papers sharing"] = (eff["papers_sharing"] / eff["papers_with_urls"] * 100).round(2)
eff["% papers with live shared URL"] = (eff["papers_with_live_shared_url"] / eff["papers_with_urls"] * 100).round(2)
eff.to_csv(os.path.join(out, "effective_availability.csv"))

wb_path = os.path.join(src, "wayback.csv")
if os.path.exists(wb_path):
    wb = pd.read_csv(wb_path, dtype=str).drop_duplicates("url_checked", keep="last")
    nl = oads[oads["state"].isin(["dead", "uncertain"])].merge(wb, on="url_checked", how="left")
    nl["archived"] = nl["archived"] == "True"
    w = nl.groupby(["group", "year"])["archived"].agg(non_live="size", archived="sum")
    w["% archived"] = (w["archived"] / w["non_live"] * 100).round(2)
    w.to_csv(os.path.join(out, "wayback_by_year.csv"))

years = C.plot_years(sorted(data["year"].unique()), C.year_totals(data))
alive = by_year["% alive"].unstack(0).reindex(years)[["Sharing", "Reuse"]]
C.line_chart(alive, "OADS-URLs that still resolve, by publication year", "% alive (of checked URLs)",
             os.path.join(out, "fig14_alive_by_year.png"))
C.line_chart(eff.loc[years, ["% papers sharing", "% papers with live shared URL"]],
             "Papers sharing a dataset/software URL vs papers whose shared URL still resolves",
             "% of papers with URLs", os.path.join(out, "fig15_effective_availability.png"))

print(summarize(["cls"]).reindex(C.OADS_CLASSES)[["checked", "% alive", "% dead", "% uncertain"]].to_string())
print(f"\nOutputs in {out}/")
