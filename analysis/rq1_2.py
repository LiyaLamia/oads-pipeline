"""RQ1.2: is a change in the percentage of URLs that are OADS-URLs caused by OADS-URLs per paper (O)
or by General URLs per paper (G)?
odds = O / G, so  delta log-odds = delta log O - delta log G  (exact).
Percentage of the change due to O = delta log O / delta log-odds; due to G = -delta log G / delta log-odds.
95% intervals: Poisson bootstrap over papers within each year (200 replicates), sampling error only.
Papers = documents with >= 1 URL in that version (and, for body-only, >= 1 body URL)."""
import os
import numpy as np
import pandas as pd
from style import *

D = f"{OUT}/rq1_2"
os.makedirs(D, exist_ok=True)
B = 200
rng = np.random.default_rng(12)
docs = pd.read_parquet(f"{OUT}/docs.parquet")
docs = docs[docs.year.between(FIRST_YEAR, LAST_YEAR + 1)].copy()
# columns (urls, oads) for each version x location
V = {("All URLs", "all locations"): ("n_urls", "n_oads", None, None),
     ("All URLs", "body only"): ("n_body_urls", "n_body_oads", None, None),
     ("Excluding citation links", "all locations"): ("n_urls", "n_oads", "n_cite", "n_oads_cite"),
     ("Excluding citation links", "body only"): ("n_body_urls", "n_body_oads", "n_body_cite", "n_body_oads_cite")}


def cols(df, spec):
    u, o, uc, oc = spec
    n = df[u] - (df[uc] if uc else 0)
    k = df[o] - (df[oc] if oc else 0)
    return n.to_numpy(float), k.to_numpy(float)


def year_stats(df, spec, boot=True):
    """per year: papers, O, G, pct; plus B bootstrap replicates of log O and log G."""
    n, k = cols(df, spec)
    keep = n > 0
    years = df["year"].to_numpy()[keep]
    n, k = n[keep], k[keep]
    out, reps = {}, {}
    for y in np.unique(years):
        m = years == y
        nn, kk = n[m], k[m]
        p = m.sum()
        O, G = kk.sum() / p, (nn - kk).sum() / p
        out[y] = dict(papers=int(p), O=O, G=G, pct=100 * kk.sum() / nn.sum(), urls=int(nn.sum()))
        if boot:
            w = rng.poisson(1.0, size=(B, p))
            pw = w.sum(1)
            reps[y] = (np.log(w @ kk / pw), np.log(w @ (nn - kk) / pw))
    return pd.DataFrame(out).T, reps


def split(st, reps, y0, y1):
    dO = np.log(st.loc[y1, "O"]) - np.log(st.loc[y0, "O"])
    dG = np.log(st.loc[y1, "G"]) - np.log(st.loc[y0, "G"])
    dl = dO - dG
    r = dict(from_year=y0, to_year=y1, pct_from=st.loc[y0, "pct"], pct_to=st.loc[y1, "pct"],
             O_from=st.loc[y0, "O"], O_to=st.loc[y1, "O"], G_from=st.loc[y0, "G"], G_to=st.loc[y1, "G"],
             delta_log_odds=dl, delta_log_O=dO, delta_log_G=dG,
             pct_of_change_due_to_O=100 * dO / dl, pct_of_change_due_to_G=-100 * dG / dl)
    if reps:
        bO = reps[y1][0] - reps[y0][0]
        bG = reps[y1][1] - reps[y0][1]
        bl = bO - bG
        for name, x in [("delta_log_odds", bl), ("delta_log_O", bO), ("delta_log_G", bG),
                        ("pct_of_change_due_to_O", 100 * bO / bl)]:
            r[name + "_ci_low"], r[name + "_ci_high"] = np.percentile(x, [2.5, 97.5])
    ok = (st.loc[y0, "papers"] >= MIN_PAPERS) & (st.loc[y1, "papers"] >= MIN_PAPERS)
    r["reported"] = bool(ok)
    return r


PERIODS = [(2000, 2010), (2010, 2020), (2013, 2023), (2000, 2023)]
rows, series = [], []
for scope in ["merged", "xml", "md"]:
    ds = docs[docs.scope == scope]
    for (ver, loc), spec in V.items():
        st, reps = year_stats(ds, spec)
        s2 = st.reset_index().rename(columns={"index": "year"})
        s2.insert(0, "scope", scope); s2.insert(1, "version", ver); s2.insert(2, "location", loc)
        series.append(s2)
        full = st[(st.index <= LAST_YEAR) & (st.papers >= MIN_PAPERS) & (st.urls >= MIN_URLS)]
        peak = int(full[full.index >= 2000].pct.idxmax())
        per = PERIODS + ([(peak, LAST_YEAR)] if peak < LAST_YEAR else [])
        for y0, y1 in per:
            r = split(st, reps, y0, y1)
            r.update(scope=scope, version=ver, location=loc, comparison="peak year to 2023" if (y0, y1) == (peak, LAST_YEAR)
                     and (y0, y1) not in PERIODS else "period")
            rows.append(r)
        print(scope, ver, loc, "peak", peak, flush=True)
dec = pd.DataFrame(rows)
first = ["scope", "version", "location", "comparison", "from_year", "to_year"]
dec = dec[first + [c for c in dec.columns if c not in first]]
dec.round(4).to_csv(f"{D}/table_decomposition.csv", index=False)
series = pd.concat(series)
series.round(4).to_csv(f"{D}/O_G_by_year.csv", index=False)

# ---- per arXiv group (merged), 2013 -> 2023 and 2010 -> 2020 ----
grows = []
dm = docs[docs.scope == "merged"]
for gname in GROUPS:
    for (ver, loc), spec in V.items():
        if loc != "all locations":
            continue
        st, reps = year_stats(dm[dm.group == gname], spec)
        for y0, y1 in [(2013, 2023), (2018, 2023)]:
            if y0 in st.index and y1 in st.index:
                r = split(st, reps, y0, y1)
                r.update(group=gname, version=ver)
                grows.append(r)
gdec = pd.DataFrame(grows)
gdec = gdec[["group", "version", "from_year", "to_year"] + [c for c in gdec.columns if c not in ("group", "version", "from_year", "to_year")]]
gdec.round(4).to_csv(f"{D}/table_decomposition_by_group.csv", index=False)

# ---- figures: O and G per paper by year, and the 2013 -> 2023 decomposition; one figure per denominator ----
sel = dec[(dec.from_year == 2013) & (dec.to_year == 2023) & (dec.location == "all locations")]
for v, ver in [("all", "All URLs"), ("nocite", "Excluding citation links")]:
    fig, axes = plt.subplots(1, 2, figsize=(15, 5), sharex=True)
    for ax, (meas, lab) in zip(axes, [("O", "OADS-URLs per paper (O)"), ("G", "General URLs per paper (G)")]):
        ends = []
        for scope in ["merged", "xml", "md"]:
            g = series[(series.scope == scope) & (series.version == ver) & (series.location == "all locations")
                       & (series.papers >= MIN_PAPERS) & (series.urls >= MIN_URLS)]
            full, part = g[g.year <= LAST_YEAR], g[g.year > LAST_YEAR]
            ax.plot(full.year, full[meas], label=SCOPE_NAME[scope], **SCOPE_STYLE[scope])
            ax.plot(part.year, part[meas], marker="o", ms=5, mfc="#fcfcfb", mec=SCOPE_STYLE[scope]["color"], mew=1.4, ls="none")
            ends.append((full.iloc[-1][meas], scope))
        ax.set_ylim(bottom=0); ax.set_xlim(FIRST_YEAR - 0.5, LAST_YEAR + 4)
        end_labels(ax, ends, LAST_YEAR, (lambda x: f"{x:.2f}") if meas == "O" else (lambda x: f"{x:.1f}"))
        ax.set_ylabel(lab); ax.set_title(lab, fontsize=11.5); ax.set_xlabel("Year (arXiv first submission)")
    axes[0].plot([], [], marker="o", mfc="#fcfcfb", mec=MUTED, ls="none", label="2024 (partial year)")
    h_, l_ = axes[0].get_legend_handles_labels()
    fig.legend(h_, l_, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.13))
    note(fig, f"{ver}. Papers = documents with ≥ 1 URL in that version. Panels have different y-axis scales. "
              f"Years with < {MIN_PAPERS} papers or < {MIN_URLS} URLs not shown.\n")
    fig.subplots_adjust(bottom=0.3)
    save(fig, f"{D}/fig4_O_and_G_per_paper_{v}.png")

    fig, ax = plt.subplots(figsize=(10, 4.4))
    s_ = sel[sel.version == ver].set_index("scope").loc[["md", "xml", "merged"]]
    y = np.arange(3)
    ax.barh(y + 0.2, s_.delta_log_O, height=0.36, color="#2a78d6", label="Δ log O (OADS-URLs per paper)")
    ax.barh(y - 0.2, -s_.delta_log_G, height=0.36, color="#eb6834", label="− Δ log G (General URLs per paper)")
    ax.scatter(s_.delta_log_odds, y, marker="D", s=40, color=INK, zorder=3, label="Δ log-odds = Δ log O − Δ log G")
    right = max(s_.delta_log_O.max(), (-s_.delta_log_G).max(), s_.delta_log_odds.max(), 0)
    left = min(s_.delta_log_O.min(), (-s_.delta_log_G).min(), s_.delta_log_odds.min(), 0)
    ax.set_xlim(left - 0.08 * (right - left), right + 0.34 * (right - left))
    for yy, val in zip(y, s_.delta_log_odds):
        ax.annotate(f"Δ log-odds {val:+.2f}", (right, yy), xytext=(10, 0), textcoords="offset points", ha="left", va="center",
                    fontsize=8.5, color=INK2)
    ax.axvline(0, color=AXIS, lw=1)
    ax.set_yticks(y, [SCOPE_NAME[x] for x in s_.index]); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Change in log, 2013 → 2023")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=2, fontsize=9)
    note(fig, f"{ver}. Positive Δ log-odds = the OADS-URL fraction rose. A bar to the left = that part pushed the OADS-URL fraction down.\n")
    fig.subplots_adjust(bottom=0.38)
    save(fig, f"{D}/fig5_decomposition_2013_2023_{v}.png")

show = ["scope", "version", "location", "from_year", "to_year", "pct_from", "pct_to", "O_from", "O_to", "G_from", "G_to",
        "delta_log_odds", "pct_of_change_due_to_O", "pct_of_change_due_to_O_ci_low", "pct_of_change_due_to_O_ci_high"]
pd.set_option("display.width", 250)
print(dec[show].round(2).to_string())
print(gdec[["group", "version", "from_year", "to_year", "pct_from", "pct_to", "delta_log_odds", "pct_of_change_due_to_O"]].round(2).to_string())
