"""
02 - Disciplinary analysis, 1992-2024, at every discipline level available.

Levels (from disciplines/paper_disciplines.csv, made by 12_discipline_mapping.py):
  arxiv_group     8 groups (Computer Science, Mathematics, Physics, Statistics, ...)
  arxiv_archive   cs, math, astro-ph, cond-mat, hep-th, ...
  arxiv_category  cs.CL, astro-ph.GA, ... (astro-ph has no subcategories before 2009)
  oa_domain / oa_field / oa_subfield   OpenAlex topics, if the OpenAlex step was run
Without the mapping file, only arxiv_archive from old-style IDs (to March 2007) is available.

Per level (analysis_out/02_discipline/<level>/):
  table3_by_discipline.csv     URL distribution (both fractions) per discipline
  table4_discipline_year.csv   per discipline x year: URL counts, OADS-URL share, papers with URLs,
                               % papers sharing (>= 1 author-provided dataset/software URL),
                               and all arXiv papers in that discipline-year (arXiv levels only)
  adoption_year.csv            first year a discipline's sharing rate reaches 5% / 10% / 20% and stays there
                               3 years in a row (only discipline-years with >= 100 papers)
  fig3_fraction_of_all_urls_heatmap.png  Fraction of All URLs that are OADS-URLs, discipline x year
  fig3b_fraction_of_oads_urls_heatmap.png  discipline's OADS-URLs in year y / all OADS-URLs in year y x 100
  fig4_sharing_heatmap.png     % of papers sharing (>= 1 author-provided D/S URL), discipline x year
  fig4b_reuse_heatmap.png      % of papers reusing (>= 1 third-party D/S URL), same color scale as fig4
  fig6_oads_by_discipline_bars.png  all years: Fraction of All URLs per OADS class, one stacked bar per discipline
  table5_class_fraction_by_discipline.csv  the numbers behind fig6
  fig6c_oads_per_paper_bars.png  all years: OADS-URLs per paper with URLs, per discipline (practice)
  table9_oads_per_paper_by_discipline.csv  the numbers behind fig6c
  fig10_oads_per_paper_heatmap.png  OADS-URLs per paper, discipline x year
  fig6b_oads_count_by_discipline.png  all years: OADS-URL count per discipline, labeled with its Fraction of OADS-URLs
  table6_oads_count_by_discipline.csv  the numbers behind fig6b
  fig9_fraction_of_oads_urls_area.png  Fraction of OADS-URLs per discipline and year as a 100% stacked area
  table8_fraction_of_oads_urls_by_year.csv  the numbers behind fig9
  fig8_rank_bump_chart.png     each discipline's rank by Fraction of All URLs that are OADS-URLs, per year
  table7_rank_by_year.csv      the ranks behind fig8
  fig7_fraction_lines_by_discipline.png  fig3 as small line charts, one panel per discipline (grey = all)
  fig5_sharing_lines.png       % of papers sharing over time, one line per discipline
                               (arxiv_group and oa_domain only: few enough lines to read)
"""
import os
import textwrap

import matplotlib.pyplot as plt
import pandas as pd

import common as C

TOP_DISCIPLINES = 15      # rows in heatmaps (by URL volume)
MIN_CELL_URLS = 50        # heatmap cells with fewer URL rows are blank
MIN_CELL_PAPERS = 30      # same, for the paper-level heatmap
ADOPT_MIN_PAPERS = 100    # adoption years only count discipline-years with at least this many papers
ADOPT_RUN = 3             # ... and the rate must stay at or above the threshold this many years in a row
THRESHOLDS = [5, 10, 20]
BUMP_START = 2007          # bump chart (fig8) from this year: Statistics and Economics start on arXiv in 2007
BUMP_HIGHLIGHT = ["Quantitative Biology", "Statistics", "Electrical Engineering and Systems Science",
                  "Astrophysics, Gravitation and Cosmology", "Computer Science"]   # colored lines; others grey  # adoption thresholds (% of papers sharing)
LINE_LEVELS = ["arxiv_group", "oa_domain"]

root = C.out_dir("02_discipline")
data = C.load_data()
if not C.has_metadata():
    print("NOTE: no disciplines/paper_disciplines.csv (run 12_discipline_mapping.py); "
          "only old-style IDs (to early 2007) have a discipline.")
data["is_oads"] = data["cls"].isin(C.OADS_CLASSES)
papers_all = None
counts = C.arxiv_paper_counts()
COUNT_KEY = {"arxiv_group": "group", "arxiv_archive": "archive", "field": "archive", "arxiv_category": "category"}


def heatmap(t4, values, counts_col, min_count, label, title, path, level, vmax=None):
    g = t4[t4["discipline"] != "unknown"].groupby("discipline")[["oads_urls", "all_urls"]].sum()
    g = g.loc[g["all_urls"].nlargest(TOP_DISCIPLINES).index]          # the largest disciplines ...
    top = (g["oads_urls"] / g["all_urls"]).sort_values(ascending=False).index
    # ... ordered by Fraction of All URLs that are OADS-URLs (all years), the same order as fig6,
    # so a discipline sits on the same row in every heatmap
    cells = t4[t4["discipline"].isin(top) & (t4[counts_col] >= min_count)]
    hm = cells.pivot(index="discipline", columns="year", values=values).reindex(top)
    fig, ax = plt.subplots(figsize=C.figsize("heatmap", (14, 0.42 * len(hm) + 2.2)))
    im = ax.imshow(hm.values, aspect="auto", cmap="Blues", vmin=0, vmax=vmax)
    ax.set_xticks(range(len(hm.columns)))
    ax.set_xticklabels(hm.columns, rotation=90, fontsize=C.fs(8))
    ax.set_yticks(range(len(hm.index)))
    ax.set_yticklabels(hm.index, fontsize=C.fs(8.5))
    fig.colorbar(im, ax=ax, label=label, fraction=0.03)
    ax.set_title(f"{title}, by {C.level_name(level)}" if C.SLIDES else
                 f"{title} ({C.level_name(level)}; top {len(hm)} by URL volume)", loc="left",
                 fontsize=16 if C.SLIDES else 11, pad=12)
    note = "Rows: highest to lowest Fraction of All URLs that are OADS-URLs (all years). "
    note += f"Blank = fewer than {min_count} {counts_col.replace('all_', '').replace('_', ' ')} in that cell."
    if C.PARTIAL_YEARS:
        note += f" {', '.join(map(str, C.PARTIAL_YEARS))}: partial year."
    if not C.has_metadata():
        note += " No discipline mapping file: only old-style IDs (to early 2007) have a discipline."
    if level == "arxiv_category":
        note += " astro-ph has no subcategories before 2009."
    fig.tight_layout(rect=(0, C.footnote(fig, note, 0.04), 1, 1))
    fig.savefig(path, **C.SAVE_KW)
    plt.close(fig)


for level in C.discipline_levels():
    out = C.out_dir(os.path.join("02_discipline", level))
    data["discipline"] = data[level]
    def add_code(df):                    # arXiv code next to the name (archive and category levels only)
        if level in ("arxiv_archive", "arxiv_category"):
            df.insert(1, "arxiv_code", df["discipline"].map(lambda x: C.discipline_code(level, x)))
    t3 = C.distribution_by(data, "discipline")
    add_code(t3)
    t3.to_csv(os.path.join(out, "table3_by_discipline.csv"), index=False)

    url = data.groupby(["discipline", "year"])["is_oads"].agg(oads_urls="sum", all_urls="count")
    url["OADS-URLs as % of All URLs"] = (url["oads_urls"] / url["all_urls"] * 100).round(2)
    # Fraction of OADS-URLs per discipline-year = (discipline's OADS-URLs in year y / all OADS-URLs in year y) x 100
    url["Fraction of OADS-URLs (%)"] = (url["oads_urls"] / url.groupby("year")["oads_urls"].transform("sum") * 100).round(2)
    papers = C.paper_table(data)
    papers["sharing"] = papers[C.SHARING].sum(axis=1) > 0
    papers["reuse"] = papers[C.REUSE].sum(axis=1) > 0
    g = papers.groupby(["discipline", "year"])
    pap = g["sharing"].agg(papers="count", sharing_papers="sum").join(g["reuse"].agg(reuse_papers="sum"))
    pap["% papers sharing"] = (pap["sharing_papers"] / pap["papers"] * 100).round(2)
    pap["% papers reusing"] = (pap["reuse_papers"] / pap["papers"] * 100).round(2)
    t4 = url.join(pap).reset_index()
    # OADS-URLs per paper (papers with at least one URL in that discipline-year): linking practice,
    # not volume (mentions; a URL repeated in one paper counts each time, as in all URL counts)
    t4["OADS-URLs per paper"] = (t4["oads_urls"] / t4["papers"]).round(3)

    if counts is not None and level in COUNT_KEY:
        labels = data.drop_duplicates("paper_id")
        key = COUNT_KEY[level]
        # counts file holds codes; map codes to the same labels used in `discipline`
        code_col = {"group": "arxiv_group", "archive": "arxiv_archive", "category": "arxiv_category"}[key]
        d = C.load_disciplines()
        raw = pd.read_csv(C.DISCIPLINE_FILE, dtype=str, usecols=["paper_id", code_col]).set_index("paper_id")[code_col]
        lab = pd.Series(d[level].values, index=raw.reindex(d.index).values)
        lab = lab[~lab.index.duplicated()]
        tot = counts.assign(discipline=counts[key].map(lab).fillna(counts[key])) \
            .groupby(["discipline", "year"])["papers"].sum().rename("all_arxiv_papers")
        t4 = t4.merge(tot.reset_index(), on=["discipline", "year"], how="left")
        t4["% of arXiv papers with URLs"] = (t4["papers"] / t4["all_arxiv_papers"] * 100).round(2)
        t4["% of all arXiv papers sharing"] = (t4["sharing_papers"] / t4["all_arxiv_papers"] * 100).round(2)
    t4c = t4.copy()
    add_code(t4c)
    t4c.to_csv(os.path.join(out, "table4_discipline_year.csv"), index=False)

    ok = t4[(t4["papers"] >= MIN_CELL_PAPERS) & (t4["discipline"] != "unknown")]
    rows = []
    for disc, g in t4[t4["discipline"] != "unknown"].groupby("discipline"):
        g = g.sort_values("year").set_index("year")
        row = {"discipline": disc, "papers_with_urls": int(g["papers"].sum())}
        big = g[g["papers"] >= ADOPT_MIN_PAPERS]["% papers sharing"]
        for th in THRESHOLDS:
            first = None
            for y in big.index:          # sustained: y, y+1, ... all present and >= threshold
                run = [y + k for k in range(ADOPT_RUN)]
                if all(k in big.index and big[k] >= th for k in run):
                    first = int(y)
                    break
            row[f"first_year_>={th}%"] = first
        rows.append(row)
    adopt = pd.DataFrame(rows).sort_values("papers_with_urls", ascending=False)
    for th in THRESHOLDS:
        adopt[f"first_year_>={th}%"] = adopt[f"first_year_>={th}%"].astype("Int64")
    add_code(adopt)
    adopt.to_csv(os.path.join(out, "adoption_year.csv"), index=False)

    heatmap(t4, "OADS-URLs as % of All URLs", "all_urls", MIN_CELL_URLS, "Fraction of All URLs (%)",
            "Fraction of All URLs that are OADS-URLs" if C.SLIDES else
            "Fraction of All URLs that are OADS-URLs, by discipline and year",
            os.path.join(out, "fig3_fraction_of_all_urls_heatmap.png"), level)
    heatmap(t4, "Fraction of OADS-URLs (%)", "all_urls", MIN_CELL_URLS, "Fraction of OADS-URLs (%)",
            "Fraction of OADS-URLs (each year adds to 100%)" if C.SLIDES else
            "Fraction of OADS-URLs, by discipline and year (each year's column adds to 100%)",
            os.path.join(out, "fig3b_fraction_of_oads_urls_heatmap.png"), level)
    ok_cells = t4[(t4["papers"] >= MIN_CELL_PAPERS) & (t4["discipline"] != "unknown")]
    vmax = ok_cells[["% papers sharing", "% papers reusing"]].max().max()     # same scale on both maps
    heatmap(t4, "% papers sharing", "papers", MIN_CELL_PAPERS, "% of papers sharing",
            "Sharing: papers with an author-provided dataset/software URL",
            os.path.join(out, "fig4_sharing_heatmap.png"), level, vmax=vmax)
    heatmap(t4, "% papers reusing", "papers", MIN_CELL_PAPERS, "% of papers reusing",
            "Reuse: papers with a third-party dataset/software URL",
            os.path.join(out, "fig4b_reuse_heatmap.png"), level, vmax=vmax)
    heatmap(t4, "OADS-URLs per paper", "papers", MIN_CELL_PAPERS, "OADS-URLs per paper",
            "OADS-URLs per paper" if C.SLIDES else "OADS-URLs per paper (papers with URLs)",
            os.path.join(out, "fig10_oads_per_paper_heatmap.png"), level)


    # fig6: all years together, Fraction of All URLs per OADS class, one stacked bar per discipline
    cls = data[data["discipline"] != "unknown"].groupby(["discipline", "cls"], observed=True).size().unstack(fill_value=0)
    frac = cls.reindex(columns=C.OADS_CLASSES, fill_value=0).div(cls.sum(axis=1), axis=0) * 100
    frac = frac.loc[cls.sum(axis=1).nlargest(TOP_DISCIPLINES).index]
    frac = frac.loc[frac.sum(axis=1).sort_values().index]                 # largest at the top
    frac.round(2).assign(**{"OADS-URLs (all classes)": frac.sum(axis=1).round(2)}) \
        .sort_values("OADS-URLs (all classes)", ascending=False).to_csv(os.path.join(out, "table5_class_fraction_by_discipline.csv"))
    fig, ax = plt.subplots(figsize=C.figsize("bars", (11, 0.45 * len(frac) + 1.8)) if not C.SLIDES
                           else (11.6, 0.3 * len(frac) + 1.0))
    left = pd.Series(0.0, index=frac.index)
    for col, color in zip(C.OADS_CLASSES, C.COLORS):
        ax.barh(frac.index, frac[col], left=left, color=color, label=col, edgecolor="white", linewidth=1, height=0.7)
        left += frac[col]
    for i, v in enumerate(left):
        ax.text(v + 0.2, i, f"{v:.1f}%", va="center", fontsize=C.fs(9), color=C.INK_2)
    C.style(ax, f"Fraction of All URLs that are OADS-URLs, by {C.level_name(level)}, all years", "",
            xlabel="Fraction of All URLs (%)")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=C.GRID, linewidth=0.8)
    ax.set_xlim(0, left.max() * 1.12)
    ax.legend(fontsize=C.fs(9), frameon=False, loc="lower right", ncol=1)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig6_oads_by_discipline_bars.png"), **C.SAVE_KW)
    plt.close(fig)

    # fig6c: all years together, OADS-URLs per paper (papers with URLs) by discipline, highest at the top
    known = data[data["discipline"] != "unknown"]
    per = (known[known["is_oads"]].groupby("discipline").size()
           / known.groupby("discipline")["paper_id"].nunique()).reindex(frac.index).fillna(0).sort_values()
    per.round(3).rename("OADS-URLs per paper").iloc[::-1].to_csv(os.path.join(out, "table9_oads_per_paper_by_discipline.csv"))
    fig, ax = plt.subplots(figsize=(11, 0.45 * len(per) + 1.8) if not C.SLIDES else (11.6, 0.3 * len(per) + 1.0))
    ax.barh(per.index, per.values, color=C.COLORS[0], height=0.7)
    for i, v in enumerate(per.values):
        ax.text(v + per.max() * 0.01, i, f"{v:.2f}", va="center", fontsize=C.fs(9), color=C.INK_2)
    C.style(ax, f"OADS-URLs per paper, by {C.level_name(level)}, all years", "", xlabel="OADS-URLs per paper with URLs")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=C.GRID, linewidth=0.8)
    ax.set_xlim(0, per.max() * 1.15)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig6c_oads_per_paper_bars.png"), **C.SAVE_KW)
    plt.close(fig)

    # fig6b: all years together, OADS-URL COUNT per discipline (stacked by class), largest first.
    # Label: count and Fraction of OADS-URLs = (discipline's OADS-URL count / total OADS-URL count) x 100
    cnt = cls.reindex(columns=C.OADS_CLASSES, fill_value=0).loc[frac.index]
    tot = cnt.sum(axis=1).sort_values()
    cnt = cnt.loc[tot.index]
    share = tot / cls.reindex(columns=C.OADS_CLASSES, fill_value=0).sum().sum() * 100
    pd.DataFrame({"OADS-URLs": tot, "Fraction of OADS-URLs (%)": share.round(2)}).iloc[::-1] \
        .to_csv(os.path.join(out, "table6_oads_count_by_discipline.csv"))
    fig, ax = plt.subplots(figsize=(11, 0.45 * len(cnt) + 1.8) if not C.SLIDES else (11.6, 0.3 * len(cnt) + 1.0))
    left = pd.Series(0.0, index=cnt.index)
    for col, color in zip(C.OADS_CLASSES, C.COLORS):
        ax.barh(cnt.index, cnt[col] / 1000, left=left, color=color, label=col, edgecolor="white", linewidth=1, height=0.7)
        left += cnt[col] / 1000
    for i, (v, sh) in enumerate(zip(left, share)):
        ax.text(v + left.max() * 0.01, i, f"{v * 1000:,.0f} ({sh:.1f}%)", va="center", fontsize=C.fs(9), color=C.INK_2)
    C.style(ax, f"OADS-URL count by {C.level_name(level)}, all years", "", xlabel="OADS-URLs (thousands)")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=C.GRID, linewidth=0.8)
    ax.set_xlim(0, left.max() * 1.25)
    ax.legend(fontsize=C.fs(9), frameon=False, loc="lower right", ncol=1)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig6b_oads_count_by_discipline.png"), **C.SAVE_KW)
    plt.close(fig)

    # fig7: Fraction of All URLs that are OADS-URLs over time, one small panel per discipline
    # (same numbers as fig3; the grey line in every panel is all disciplines together)
    allyr = data.groupby("year")["is_oads"].mean() * 100
    years_ok = C.plot_years(allyr.index, C.year_totals(data))
    order = list(frac.index[::-1])                                        # same order as fig6 / heatmaps
    ncol = 4
    nrow = -(-len(order) // ncol)
    fig, axes = plt.subplots(nrow, ncol, sharex=True, sharey=True,
                             figsize=(11.6, 1.3 * nrow + 0.5) if C.SLIDES else (12, 2.2 * nrow + 0.8))
    cells = t4[t4["all_urls"] >= MIN_CELL_URLS]
    for ax, disc in zip(axes.flat, order):
        g = cells[cells["discipline"] == disc].set_index("year")["OADS-URLs as % of All URLs"]
        g = g[g.index.isin(years_ok)]
        ax.plot(allyr.loc[years_ok].index, allyr.loc[years_ok].values, color="#B9B8B3", linewidth=1.5)
        ax.plot(g.index, g.values, color=C.COLORS[0], linewidth=2)
        ax.set_title(textwrap.fill(disc, 30), fontsize=C.fs(9), loc="left", color=C.INK)
        ax.grid(axis="y", color=C.GRID, linewidth=0.8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    for ax in list(axes.flat)[len(order):]:
        ax.axis("off")
    last = list(axes.flat)[len(order)] if len(order) < nrow * ncol else None
    if last is not None:
        last.axis("off")
        last.text(0.05, 0.5, "Blue: the field\nGrey: all fields", fontsize=C.fs(9), color=C.INK_2, va="center",
                  transform=last.transAxes)
    axes.flat[0].set_ylim(0, 45)
    axes.flat[0].set_xticks([2000, 2010, 2020])
    fig.supylabel("Fraction of All URLs (%)", fontsize=C.fs(10), color=C.INK_2)
    fig.suptitle(f"Fraction of All URLs that are OADS-URLs, by {C.level_name(level)}", x=0.01, ha="left",
                 fontsize=16 if C.SLIDES else 12, color=C.INK)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig7_fraction_lines_by_discipline.png"), **C.SAVE_KW)
    plt.close(fig)

    # fig8: bump chart = each discipline's RANK by Fraction of All URLs that are OADS-URLs, per year.
    # Shows the ranking and how it changes. Years from BUMP_START to the last full year; cells with
    # fewer than MIN_CELL_URLS URLs are left out (a discipline's line starts when it has enough URLs).
    if len(order) <= 12:
        last_full = max(y for y in t4["year"].unique() if y not in C.PARTIAL_YEARS)
        bt = t4[(t4["year"].between(BUMP_START, last_full)) & (t4["all_urls"] >= MIN_CELL_URLS)
                & (t4["discipline"].isin(order))]
        val = bt.pivot(index="discipline", columns="year", values="OADS-URLs as % of All URLs")
        rank = val.rank(ascending=False, method="first")
        rank.to_csv(os.path.join(out, "table7_rank_by_year.csv"))
        fig, ax = plt.subplots(figsize=(11.6, 4.9) if C.SLIDES else (12, 6))
        hi = BUMP_HIGHLIGHT
        pal = dict(zip(hi, C.COLORS))
        for disc in rank.index:
            r = rank.loc[disc].dropna()
            col = pal.get(disc, "#C4C3BE")
            lw = 2.6 if disc in pal else 1.4
            ax.plot(r.index, r.values, color=col, linewidth=lw, marker="o", markersize=5 if disc in pal else 3,
                    zorder=3 if disc in pal else 2)
            v_end = val.loc[disc, r.index[-1]]
            ax.text(r.index[-1] + 0.4, r.values[-1], f"{disc} ({v_end:.1f}%)", va="center", fontsize=C.fs(9),
                    color=col if disc in pal else C.INK_2, fontweight="bold" if disc in pal else "normal")
        ax.invert_yaxis()
        ax.set_yticks(range(1, len(rank) + 1))
        ax.set_xlim(BUMP_START - 0.4, last_full + 0.3)
        ax.set_xticks(range(BUMP_START, last_full + 1, 2))
        C.style(ax, f"Rank by Fraction of All URLs that are OADS-URLs, by {C.level_name(level)}", "Rank (1 = highest)")
        ax.grid(axis="y", visible=False)
        fig.tight_layout()
        fig.savefig(os.path.join(out, "fig8_rank_bump_chart.png"), **C.SAVE_KW)
        plt.close(fig)

    # fig9: Fraction of OADS-URLs per discipline and year (each year = 100%) as a 100% stacked area.
    # Band thickness = the discipline's slice of that year's OADS-URLs; legend lists disciplines in stack
    # order (largest in the last full year at the bottom) with that year's value.
    if len(order) <= 12:
        last_full = max(y for y in t4["year"].unique() if y not in C.PARTIAL_YEARS)
        yrs = [y for y in C.plot_years(sorted(t4["year"].unique()), C.year_totals(data)) if y <= last_full]
        fr = t4[t4["discipline"].isin(order)].pivot(index="year", columns="discipline", values="oads_urls") \
            .reindex(yrs).fillna(0)
        fr = fr.div(fr.sum(axis=1), axis=0) * 100
        stack = list(fr.loc[last_full].sort_values(ascending=False).index)
        fr = fr[stack]
        fr.round(2).to_csv(os.path.join(out, "table8_fraction_of_oads_urls_by_year.csv"))
        colors = (C.COLORS + ["#8d6e63", "#7f8c8d", "#b0bec5", "#cfd8dc"])[:len(stack)]
        fig, ax = plt.subplots(figsize=(11.6, 4.9) if C.SLIDES else (12, 6))
        ax.stackplot(fr.index, fr.T.values, colors=colors, edgecolor="white", linewidth=0.6,
                     labels=[f"{d} ({fr.loc[last_full, d]:.1f}%)" for d in stack])
        ax.set_xlim(fr.index.min(), fr.index.max())
        ax.set_ylim(0, 100)
        C.style(ax, f"Fraction of OADS-URLs by {C.level_name(level)} (each year = 100%)", "Fraction of OADS-URLs (%)")
        h, l = ax.get_legend_handles_labels()
        ax.legend(h[::-1], l[::-1], fontsize=C.fs(9), frameon=False, loc="center left", bbox_to_anchor=(1.01, 0.5),
                  title=f"{last_full} value", title_fontsize=C.fs(9))
        fig.tight_layout()
        fig.savefig(os.path.join(out, "fig9_fraction_of_oads_urls_area.png"), **C.SAVE_KW)
        plt.close(fig)

    if level in LINE_LEVELS:
        top = t4[t4["discipline"] != "unknown"].groupby("discipline")["papers"].sum().nlargest(8).index
        lines = ok[ok["discipline"].isin(top)].pivot(index="year", columns="discipline", values="% papers sharing")
        years = C.plot_years(lines.index, C.year_totals(data))
        lines = lines.reindex(years)[[c for c in top if c in lines.columns]]
        C.line_chart(lines, f"Papers sharing a dataset or software URL, by {C.level_name(level)}",
                     "% of papers with URLs", os.path.join(out, "fig5_sharing_lines.png"),
                     note=f"Discipline-years with fewer than {MIN_CELL_PAPERS} papers omitted.")

    print(f"\n== {C.level_name(level)}: {data['discipline'].nunique()} disciplines, "
          f"{(data.drop_duplicates('paper_id')['discipline'] == 'unknown').mean() * 100:.1f}% of papers unknown")
    print(adopt.head(10).to_string(index=False))
print(f"\nOutputs in {root}/<level>/")
