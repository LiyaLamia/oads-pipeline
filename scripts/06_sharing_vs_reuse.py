"""
06 - Sharing vs reuse by discipline (RQ3), at every discipline level available.

Per discipline and period:
  sharing rate = % of papers with >= 1 author-provided dataset/software URL
  reuse rate   = % of papers with >= 1 third-party dataset/software URL
The figure places each discipline at (reuse, sharing) and draws an arrow from its
first to its last period.

Per level (analysis_out/06_sharing_vs_reuse/<level>/):
  sharing_reuse_by_period.csv
  fig10_sharing_vs_reuse.png    (top 12 disciplines by papers)
"""
import os
import textwrap

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd

import common as C

PERIODS = [(1996, 2006), (2007, 2014), (2015, 2023)]   # 2024 left out (partial year)
TOP_DISCIPLINES = 12
# slide labels for the research-field level: (fields, (x, y, ha, va) of the text in data units, text)
MANUAL_FIELD = [
    (["Statistics"], (39.8, 34.3, "left", "bottom"), "Statistics"),
    (["Computer Science"], (25.8, 33.6, "center", "bottom"), "Computer Science"),
    (["Quantitative Biology"], (41.6, 27.0, "left", "center"), "Quantitative Biology"),
    (["Electrical Engineering and Systems Science"], (20.2, 26.3, "right", "bottom"),
     "Electrical Engineering and\nSystems Science"),
    (["Astrophysics, Gravitation and Cosmology"], (34.3, 23.5, "right", "center"),
     "Astrophysics,\nGravitation and\nCosmology"),
    (["Economics and Finance"], (30.2, 10.9, "center", "bottom"), "Economics and\nFinance"),
    (["General and Applied Physics"], (18.4, 12.4, "right", "bottom"), "General and\nApplied\nPhysics"),
    (["Quantum Physics"], (6.6, 9.5, "right", "top"), "Quantum\nPhysics"),
    (["Mathematics", "Condensed Matter and Materials Physics", "High Energy and Nuclear Physics"],
     (0.4, 12.0, "left", "bottom"),
     "Mathematics\nCondensed Matter and\nMaterials Physics\nHigh Energy and\nNuclear Physics"),
]
MIN_PAPERS = 100                                        # discipline-periods with fewer papers are left out

data = C.load_data()
for level in C.discipline_levels():
    out = C.out_dir(os.path.join("06_sharing_vs_reuse", level))
    data["discipline"] = data[level]
    papers = C.paper_table(data)
    papers["sharing"] = papers[C.SHARING].sum(axis=1) > 0
    papers["reuse"] = papers[C.REUSE].sum(axis=1) > 0
    papers["period"] = None
    for a, b in PERIODS:
        papers.loc[papers["year"].between(a, b), "period"] = f"{a}-{b}"
    papers = papers.dropna(subset=["period"])
    papers = papers[papers["discipline"] != "unknown"]

    t = papers.groupby(["discipline", "period"]).agg(papers=("sharing", "size"),
                                                      sharing_papers=("sharing", "sum"),
                                                      reuse_papers=("reuse", "sum"))
    t["sharing rate (%)"] = (t["sharing_papers"] / t["papers"] * 100).round(2)
    t["reuse rate (%)"] = (t["reuse_papers"] / t["papers"] * 100).round(2)
    t["sharing / reuse"] = (t["sharing_papers"] / t["reuse_papers"].where(t["reuse_papers"] > 0)).round(2)
    t = t.reset_index()
    if level in ("arxiv_archive", "arxiv_category"):
        t.insert(1, "arxiv_code", t["discipline"].map(lambda x: C.discipline_code(level, x)))
    t.to_csv(os.path.join(out, "sharing_reuse_by_period.csv"), index=False)

    ok = t[t["papers"] >= MIN_PAPERS]
    top = ok.groupby("discipline")["papers"].sum().nlargest(TOP_DISCIPLINES).index
    fig, ax = plt.subplots(figsize=C.figsize("scatter", (10, 7)))
    xmax = ymax = 0
    labels = []
    all_pts = []                                  # every marker, so labels avoid hollow points too
    seg_pts = []
    for disc in top:
        g = ok[ok["discipline"] == disc].sort_values("period")
        x, y = g["reuse rate (%)"].values, g["sharing rate (%)"].values
        xmax, ymax = max(xmax, x.max()), max(ymax, y.max())
        all_pts += list(zip(x, y))
        for k in range(len(x) - 1):               # points along each segment/arrow, so labels avoid lines too
            seg_pts += [(x[k] + (x[k + 1] - x[k]) * t / 20, y[k] + (y[k + 1] - y[k]) * t / 20) for t in range(1, 20)]
        ax.plot(x, y, color=C.INK_2, linewidth=1, alpha=.5)
        ax.scatter(x[:-1], y[:-1], s=25, color="white", edgecolor=C.COLORS[0], linewidth=1.5, zorder=3)
        ax.scatter(x[-1:], y[-1:], s=45, color=C.COLORS[0], zorder=4)
        if len(x) > 1:
            ax.annotate("", xy=(x[-1], y[-1]), xytext=(x[-2], y[-2]),
                        arrowprops=dict(arrowstyle="->", color=C.COLORS[0], lw=1.5))
        labels.append((textwrap.fill(disc, 30 if C.SLIDES else 24), x[-1], y[-1]))       # full name, wrapped
    xmax, ymax = xmax * 1.15 + 1, ymax * 1.25 + 1
    lim = min(xmax, ymax)
    ax.plot([0, lim], [0, lim], color=C.INK_2, linewidth=1, linestyle="--", alpha=.4)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    diag = ax.text(lim * .97, lim * .97, "sharing = reuse ", fontsize=C.fs(8), color=C.INK_2, va="top", ha="right",
                   rotation=0)

    C.style(ax, f"Sharing vs reuse by {C.level_name(level)}",
            "Sharing rate (% of papers)" if C.SLIDES else "Sharing rate: % papers with author-provided D/S URL",
            xlabel="Reuse rate (% of papers)" if C.SLIDES else "Reuse rate: % papers with third-party D/S URL")
    ax.grid(axis="x", color=C.GRID, linewidth=0.8)
    note = ("Hollow = earlier period, filled = latest period; arrow = direction of change. "
            f"Periods: {', '.join(f'{a}-{b}' for a, b in PERIODS)}. Papers with at least one URL.")
    if not C.has_metadata():
        note += "\nNo discipline mapping file: only old-style IDs (to early 2007) have a discipline."
    fig.tight_layout(rect=(0, C.footnote(fig, note, 0.06), 1, 1))      # layout first: it moves the points, labels must come after

    # place each label at the first free spot around its point (leader line when moved away).
    # Stage 1 avoids other labels and every marker; stage 2 (crowded spots) only avoids other labels
    # and the filled markers, and searches farther out.
    renderer = fig.canvas.get_renderer()
    box = lambda p: matplotlib.transforms.Bbox.from_extents(p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6)
    texts = [diag.get_window_extent(renderer)]
    filled = [box(p) for p in ax.transData.transform([(lx, ly) for _, lx, ly in labels])]
    hollow = [box(p) for p in ax.transData.transform(all_pts)]
    lines = [matplotlib.transforms.Bbox.from_extents(p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2)
             for p in ax.transData.transform(seg_pts)] if seg_pts else []
    near = [(7, 4), (7, -12), (-7, 4), (-7, -12), (0, 12), (0, -18)]
    ring = lambda radii: [(dx, dy) for r in radii for dx, dy in
                          ((r, 0), (r, r * .6), (r, -r * .6), (-r, 0), (-r, r * .6), (-r, -r * .6), (0, r), (0, -r))]
    stages = [(near + ring((22, 34, 46, 60, 80, 100, 125, 150, 180)), True), (near + ring((22, 34, 46, 60, 80, 100, 125, 150, 180, 210, 250)), False)]
    axbox = ax.get_window_extent(renderer)

    def try_place(text, lx, ly, offsets, avoid_hollow):
        for k, (dx, dy) in enumerate(offsets):
            ann = ax.annotate(text, (lx, ly), xytext=(dx, dy), textcoords="offset points", fontsize=C.fs(8.5),
                              color=C.INK, ha="left" if dx >= 0 else "right",
                              arrowprops=dict(arrowstyle="-", color=C.INK_2, lw=0.6) if k >= len(near) else None)
            ann.update_positions(renderer)       # apply the offset before measuring
            # text box only: an Annotation's own extent includes its leader line
            bb = matplotlib.text.Text.get_window_extent(ann, renderer).expanded(1.04, 1.15)
            inside = axbox.contains(bb.x0, bb.y0) and axbox.contains(bb.x1, bb.y1)
            blocked = texts + filled + (hollow + lines if avoid_hollow else [])
            if inside and not any(bb.overlaps(o) for o in blocked):
                texts.append(bb)
                return True
            ann.remove()
        return False

    if C.SLIDES and level == "field":            # slides: hand-placed labels (the automatic search crowds at 14 pt)
        ends = {t.replace("\n", " "): (lx, ly) for t, lx, ly in labels}
        if all(n in ends for names, _, _ in MANUAL_FIELD for n in names):
            for names, (tx, ty, ha, va), text in MANUAL_FIELD:
                px = sum(ends[n][0] for n in names) / len(names)
                py = sum(ends[n][1] for n in names) / len(names)
                ax.annotate(text, (px, py), xytext=(tx, ty), textcoords="data", ha=ha, va=va, fontsize=C.fs(8.5),
                            color=C.INK, bbox=dict(fc="white", ec="none", alpha=.85, pad=1),
                            arrowprops=dict(arrowstyle="-", color=C.INK_2, lw=0.7, shrinkA=2, shrinkB=5,
                                            relpos=(1, 0) if len(names) > 1 else (0.5, 0.5)))
            labels = []
    for text, lx, ly in labels:
        if not any(try_place(text, lx, ly, offs, avoid) for offs, avoid in stages):
            ax.annotate(text, (lx, ly), xytext=(7, 4), textcoords="offset points", fontsize=C.fs(8.5), color=C.INK)
            print(f"  note: no free spot for label '{text}'")
    fig.savefig(os.path.join(out, "fig10_sharing_vs_reuse.png"), **C.SAVE_KW)
    plt.close(fig)
    print(f"== {C.level_name(level)}: {len(top)} disciplines plotted")
print(f"\nOutputs in analysis_out/06_sharing_vs_reuse/<level>/")
