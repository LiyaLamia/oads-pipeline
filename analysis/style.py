"""Shared chart style and terms for the preliminary arXiv analysis."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from paths import OUT as _P
OUT = _P + "/analysis"
LAST_YEAR = 2023          # 2024 is a partial year in this data (12,875 papers) and is left out of trends
FIRST_YEAR = 1992
MIN_URLS, MIN_PAPERS = 50, 30   # plan, Step 8: smaller cells are not reported

SCOPE_NAME = {"merged": "XML + MD merged", "xml": "XML only", "md": "MD only"}
SCOPE_STYLE = {"merged": dict(color="#2a78d6", lw=2.4, ls="-"),
               "xml": dict(color="#eb6834", lw=1.6, ls="--"),
               "md": dict(color="#1baf7a", lw=1.6, ls=":")}
OADS = ["Author-provided dataset", "Author-provided software", "Third-party dataset",
        "Third-party software", "Project"]
CLASS_COLOR = dict(zip(OADS, ["#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]))
GROUPS = ["Physics", "Computer Science", "Mathematics", "Statistics",
          "Electrical Engineering and Systems Science", "Quantitative Biology",
          "Quantitative Finance", "Economics"]
SHORT = {"Electrical Engineering and Systems Science": "Electrical Eng. & Systems Sci."}
NOTE = "Source: arXiv EnSU predictions (MD, XML), pipeline v1.7; arXiv group from arXiv metadata snapshot 2026-11-08. Uncorrected (preliminary)."

INK, INK2, MUTED, GRID, AXIS = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlecolor": INK, "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb",
    "savefig.facecolor": "#fcfcfb", "legend.frameon": False, "figure.dpi": 110,
})


def note(fig, extra=""):
    fig.text(0.01, 0.005, (extra + "  " if extra else "") + NOTE, fontsize=7, color=MUTED, ha="left", va="bottom",
             wrap=True)


OVERLAP_LOG = f"{OUT}/overlap_check.log"


def _texts(fig):
    """(name, bbox) of every visible, non-empty text item in the figure, legends as one box each."""
    r = fig.canvas.get_renderer()
    out = []
    for t in fig.texts:
        if t.get_visible() and t.get_text().strip():
            out.append((f"fig:{t.get_text()[:30]}", t.get_window_extent(r)))
    for ax in fig.axes:
        items = [ax.title, ax._left_title, ax._right_title, ax.xaxis.label, ax.yaxis.label] + list(ax.texts)
        x0, x1 = sorted(ax.get_xlim()); y0, y1 = sorted(ax.get_ylim())
        items += [t for t, loc in zip(ax.get_xticklabels(), ax.get_xticks()) if x0 - 1e-9 <= loc <= x1 + 1e-9]
        items += [t for t, loc in zip(ax.get_yticklabels(), ax.get_yticks()) if y0 - 1e-9 <= loc <= y1 + 1e-9]
        for t in items:
            if t.get_visible() and t.get_text().strip():
                out.append((f"{ax.get_title()[:20] or 'ax'}:{t.get_text()[:30]}", t.get_window_extent(r)))
        lg = ax.get_legend()
        if lg is not None and lg.get_visible():
            out.append((f"{ax.get_title()[:20] or 'ax'}:legend", lg.get_window_extent(r)))
    for lg in fig.legends:
        out.append(("fig:legend", lg.get_window_extent(r)))
    return out


def _hit(a, b, pad=0.5):
    return a.x0 + pad < b.x1 and b.x0 + pad < a.x1 and a.y0 + pad < b.y1 and b.y0 + pad < a.y1


def check_overlaps(fig):
    import numpy as np
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    tx = _texts(fig)
    probs = []
    for i in range(len(tx)):
        for j in range(i + 1, len(tx)):
            if _hit(tx[i][1], tx[j][1]):
                probs.append(f"text/text: [{tx[i][0]}] x [{tx[j][0]}]")
    for ax in fig.axes:                       # labels and legends vs data marks in the same axes
        boxes = [(f"label {t.get_text()[:30]}", t.get_window_extent(r)) for t in ax.texts
                 if t.get_visible() and t.get_text().strip() and t.get_gid() != "inbar"]   # value labels inside their own bar segment are intended
        lg = ax.get_legend()
        if lg is not None and lg.get_visible():
            boxes.append(("legend", lg.get_window_extent(r)))
        for lg in fig.legends:
            boxes.append(("figure legend", lg.get_window_extent(r)))
        for ln in ax.lines:
            if not isinstance(ln, Line2D) or not ln.get_visible() or ln.get_label().startswith("_child") is False and False:
                continue
            xy = ln.get_xydata()
            if len(xy) == 0:
                continue
            try:
                pts = ax.transData.transform(np.asarray(xy, float))
            except Exception:
                continue
            pts = pts[np.isfinite(pts).all(1)]
            if len(pts) > 1 and ln.get_linestyle() not in ("None", "none", "", " "):
                k = np.linspace(0, 1, 12)[:, None, None]
                pts = (pts[:-1][None] * (1 - k) + pts[1:][None] * k).reshape(-1, 2)
            for name, b in boxes:
                inside = (pts[:, 0] > b.x0 + 1) & (pts[:, 0] < b.x1 - 1) & (pts[:, 1] > b.y0 + 1) & (pts[:, 1] < b.y1 - 1)
                if inside.any() and not (name.startswith("label") and _own_label(ln, name)):
                    probs.append(f"{name} covers line '{ln.get_label()[:25]}' ({ax.get_title()[:25]})")
        from matplotlib.collections import LineCollection
        for col in ax.collections:          # interval bars (errorbar) are line collections
            if isinstance(col, LineCollection) and col.get_visible():
                for seg in col.get_segments():
                    if len(seg) < 2:
                        continue
                    sp = ax.transData.transform(np.asarray(seg, float))
                    k = np.linspace(0, 1, 20)[:, None]
                    pts2 = sp[0] * (1 - k) + sp[-1] * k
                    for name, b in boxes:
                        ins = (pts2[:, 0] > b.x0 + 1) & (pts2[:, 0] < b.x1 - 1) & (pts2[:, 1] > b.y0 + 1) & (pts2[:, 1] < b.y1 - 1)
                        if ins.any():
                            probs.append(f"{name} covers an interval bar ({ax.get_title()[:25]})")
        for p in ax.patches:
            if isinstance(p, Rectangle) and p.get_height() and p.get_width():
                pb = p.get_window_extent(r)
                for name, b in boxes:
                    if _hit(pb, b, pad=1.5):
                        probs.append(f"{name} covers a bar ({ax.get_title()[:25]})")
    return sorted(set(probs))


def _own_label(ln, name):
    return False


def _clean_fig(fig):
    from textclean import clean
    from matplotlib.ticker import FixedFormatter
    fig.canvas.draw()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            f = axis.get_major_formatter()
            if isinstance(f, FixedFormatter):
                f.seq = [clean(x) for x in f.seq]
    import re as _re
    heads = [fig._suptitle] if getattr(fig, "_suptitle", None) else []
    heads += [ax.title for ax in fig.axes]
    for t in heads:   # chart titles: no "All URLs" tag (appendix charts keep "Excluding citation links")
        t.set_text(_re.sub(r"\s*(?:[,—:]\s*|\()All URLs\)?", "", t.get_text()))
    for t in fig.findobj(matplotlib.text.Text):
        t.set_text(clean(t.get_text()))


def save(fig, path):
    _clean_fig(fig)
    probs = check_overlaps(fig)
    with open(OVERLAP_LOG, "a") as f:
        for pr in probs:
            f.write(f"{path.split('/')[-1]}\t{pr}\n")
    if probs:
        print(f"OVERLAP {path.split('/')[-1]}: {len(probs)} problem(s); first: {probs[0]}", flush=True)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def pct_axis(ax):
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))


def ratio_ci(o, n):
    """Ratio sum(o)/sum(n) with a 95% interval, clustered by paper (linearization)."""
    import numpy as np
    o, n = np.asarray(o, float), np.asarray(n, float)
    m = len(n)
    if m < 2 or n.sum() == 0:
        return float("nan"), float("nan"), float("nan")
    r = o.sum() / n.sum()
    z = o - r * n
    se = (m / (m - 1) * (z ** 2).sum()) ** 0.5 / n.sum()
    return r, r - 1.96 * se, r + 1.96 * se


def end_labels(ax, items, x, fmt, gap=0.05):
    """items: list of (value, color). Writes value labels at x, spread so they never overlap."""
    lo, hi = ax.get_ylim()
    its = sorted(items)
    ys = [v for v, _ in its]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + (hi - lo) * gap)
    for (v, _), y in zip(its, ys):
        ax.annotate(fmt(v), (x, y), xytext=(24, 0), textcoords="offset points", fontsize=8.5, color=INK2,
                    va="center", annotation_clip=False)
