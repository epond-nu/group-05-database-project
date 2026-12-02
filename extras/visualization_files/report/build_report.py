"""
Builds visualization_report.pdf for BookstoreDB (Group 5).

  1. reads the reporting views from SQL Server
  2. writes a CSV extract of each view to ../data  (Power BI / Tableau can
     import these when the database is not reachable)
  3. draws the dashboard charts as SVG files in ../charts
  4. writes ../report/report.html and prints it to PDF with Microsoft Edge

Screenshots of the finished Power BI pages placed in ../powerbi/screenshots
(*.png, named in page order) are included as the dashboard section.

Usage (from this folder):
    pip install -r requirements.txt
    python build_report.py                      # localhost, Windows login
    python build_report.py --server MYPC\\SQLEXPRESS
    python build_report.py --server host --user sa --password ...
"""
from __future__ import annotations

import argparse
import base64
import html
import shutil
import subprocess
import tempfile
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pyodbc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # visualization_files/
# In the repo this folder is extras/visualization_files and the PDF belongs in P5/;
# anywhere else (e.g. the unzipped submission) the PDF goes next to the folder.
DEFAULT_PDF = (ROOT.parent.parent / "P5" if ROOT.parent.name == "extras" else ROOT.parent) / "visualization_report.pdf"

VIEWS = [
    "vw_SalesDetail", "vw_MonthlySalesSummary", "vw_BookPerformance", "vw_InventoryStatus",
    "vw_CustomerSummary", "vw_SupplierPurchaseSummary", "vw_MembershipProgramPerformance",
]
PII_COLUMNS = {"Email"}  # never written to the CSV extracts

# Palette (validated: categorical slots 1-2, status set, chart chrome)
INK, INK2, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"
BLUE, ORANGE, MUTED = "#257de0", "#f47230", "#c9ced6"
STATUS = {"Healthy": "#0aac23", "Low": "#fbb315", "Reorder Now": "#dc3c3d", "Out of Stock": "#dc3c3d"}
STATUS_TEXT = {"Healthy": "#ffffff", "Low": "#0b0b0b", "Reorder Now": "#ffffff", "Out of Stock": "#ffffff"}
TIER = {"VIP": ("#1757ac", "#ffffff"), "Regular": ("#338ced", "#ffffff"), "Occasional": ("#84b9f3", "#0b0b0b")}
FONT = "Segoe UI, system-ui, -apple-system, sans-serif"


# ---------------------------------------------------------------- data access
def connect(args) -> pyodbc.Connection:
    drivers = pyodbc.drivers()
    driver = next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server")
                   if d in drivers), None)
    if driver is None:
        raise SystemExit("No SQL Server ODBC driver found. Install 'ODBC Driver 18 for SQL Server'.")
    auth = f"UID={args.user};PWD={args.password};" if args.user else "Trusted_Connection=yes;"
    return pyodbc.connect(f"DRIVER={{{driver}}};SERVER={args.server};DATABASE={args.database};"
                          f"{auth}TrustServerCertificate=yes;")


def query(conn, sql: str) -> pd.DataFrame:
    cur = conn.cursor()
    cur.execute(sql)
    cols = [c[0] for c in cur.description]
    df = pd.DataFrame.from_records([tuple(r) for r in cur.fetchall()], columns=cols)
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, Decimal)).any():
            df[c] = df[c].astype(float)
    return df


# ---------------------------------------------------------------- formatting
def usd(v: float, cents: bool = False) -> str:
    return f"${v:,.2f}" if cents else f"${v:,.0f}"


def compact_usd(v: float) -> str:
    return f"${v / 1000:,.1f}K" if v >= 10_000 else usd(v)


def pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def esc(s) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------- SVG marks
def _svg(width: float, height: float, body: list[str], label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
            f'width="{width:.0f}" height="{height:.0f}" role="img" aria-label="{esc(label)}" '
            f'font-family="{FONT}">' + "".join(body) + "</svg>")


def _text(x, y, s, size=11, fill=INK2, anchor="start", weight=400, baseline="central") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" dominant-baseline="{baseline}" '
            f'style="font-variant-numeric: tabular-nums">{esc(s)}</text>')


def _hbar(x, y, w, h, fill, r=4) -> str:
    """Horizontal bar: square at the baseline, 4px rounded data-end."""
    if w <= 0.5:
        return ""
    r = min(r, w, h / 2)
    return (f'<path d="M{x:.1f},{y:.1f} H{x + w - r:.1f} A{r},{r} 0 0 1 {x + w:.1f},{y + r:.1f} '
            f'V{y + h - r:.1f} A{r},{r} 0 0 1 {x + w - r:.1f},{y + h:.1f} H{x:.1f} Z" fill="{fill}"/>')


def _col(x, y_top, w, h, fill, rounded=True, r=4) -> str:
    """Column: square at the baseline, rounded data-end on top when it is the top segment."""
    if h <= 0.5:
        return ""
    if not rounded:
        return f'<rect x="{x:.1f}" y="{y_top:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>'
    r = min(r, w / 2, h)
    return (f'<path d="M{x:.1f},{y_top + h:.1f} V{y_top + r:.1f} A{r},{r} 0 0 1 {x + r:.1f},{y_top:.1f} '
            f'H{x + w - r:.1f} A{r},{r} 0 0 1 {x + w:.1f},{y_top + r:.1f} V{y_top + h:.1f} Z" fill="{fill}"/>')


def _nice_step(vmax: float, target_ticks: int = 4) -> float:
    raw = vmax / target_ticks
    mag = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 1
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def hbar_chart(rows, fmt, width=700, label_w=230, bar_h=14, gap=9, colors=None, label="Bar chart") -> str:
    """Ranked horizontal bars, value at the tip, single baseline."""
    vmax = max((v for _, v in rows), default=1) or 1
    value_w = 64
    plot_w = width - label_w - value_w
    top = 4
    height = top + len(rows) * (bar_h + gap) - gap + 4
    body = [f'<line x1="{label_w}" y1="0" x2="{label_w}" y2="{height}" stroke="{AXIS}" stroke-width="1"/>']
    for i, (name, v) in enumerate(rows):
        y = top + i * (bar_h + gap)
        w = plot_w * v / vmax
        body.append(_text(label_w - 8, y + bar_h / 2, name, size=11, fill=INK2, anchor="end"))
        body.append(_hbar(label_w + 1, y, w, bar_h, colors[i] if colors else BLUE))
        body.append(_text(label_w + 1 + w + 6, y + bar_h / 2, fmt(v), size=11, fill=INK))
    return _svg(width, height, body, label)


def stacked_columns(categories, series, names, colors, width=700, height=250, label_idx=(),
                    label="Stacked column chart") -> str:
    """Stacked columns (<=24px wide) with a 2px surface gap between segments and a legend."""
    left, right, top, bottom = 52, 8, 34, 24
    plot_w, plot_h = width - left - right, height - top - bottom
    totals = [sum(s[i] for s in series) for i in range(len(categories))]
    step = _nice_step(max(totals))
    vmax = step * (int(max(totals) / step) + 1)
    base_y = top + plot_h
    body = []
    # legend (always present for 2+ series)
    lx = left
    for name, color in zip(names, colors):
        body.append(f'<rect x="{lx}" y="6" width="10" height="10" rx="2" fill="{color}"/>')
        body.append(_text(lx + 15, 11.5, name, size=11, fill=INK2))
        lx += 15 + 7 * len(name) + 22
    # gridlines + y ticks
    t = 0.0
    while t <= vmax + 0.01:
        y = base_y - plot_h * t / vmax
        if t > 0:
            body.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(left - 8, y, f"${t:,.0f}", size=10, fill=INK2, anchor="end"))
        t += step
    body.append(f'<line x1="{left}" y1="{base_y}" x2="{width - right}" y2="{base_y}" stroke="{AXIS}" stroke-width="1"/>')
    slot = plot_w / len(categories)
    colw = min(24, slot * 0.55)
    for i, cat in enumerate(categories):
        x = left + slot * i + (slot - colw) / 2
        y_cursor = base_y
        nonzero = [k for k in range(len(series)) if series[k][i] > 0]
        for k in range(len(series)):
            v = series[k][i]
            if v <= 0:
                continue
            h = plot_h * v / vmax
            gap = 2 if k != nonzero[0] else 0
            body.append(_col(x, y_cursor - h, colw, h - gap, colors[k], rounded=(k == nonzero[-1])))
            y_cursor -= h
        body.append(_text(x + colw / 2, base_y + 13, cat, size=10, fill=INK2, anchor="middle"))
        if i in label_idx:
            body.append(_text(x + colw / 2, y_cursor - 9, f"${totals[i]:,.0f}", size=10, fill=INK, anchor="middle", weight=600))
    return _svg(width, height, body, label)


def segmented_bar(parts, width=700, label="Segmented bar") -> str:
    """Tall segmented bar (28px): one whole split into parts, share printed inside each block that fits it."""
    parts = [p for p in parts if p[1] > 0]
    total = sum(p[1] for p in parts)
    gap, bar_h = 2, 28
    avail = width - gap * (len(parts) - 1)
    body, x, legend = [], 0.0, []
    for name, value, fill, text_fill, inside in parts:
        w = avail * value / total
        body.append(f'<rect x="{x:.1f}" y="0" width="{w:.1f}" height="{bar_h}" rx="4" fill="{fill}"/>')
        fits = w >= 7 * len(inside) + 16
        if fits:
            body.append(_text(x + 8, bar_h / 2, inside, size=12, fill=text_fill, weight=600))
        legend.append((name, fill, None if fits else inside))
        x += w + gap
    lx, ly = 0, bar_h + 18
    for name, fill, extra in legend:
        txt = name if extra is None else f"{name} ({extra})"
        body.append(f'<rect x="{lx}" y="{ly - 5}" width="10" height="10" rx="2" fill="{fill}"/>')
        body.append(_text(lx + 15, ly, txt, size=11, fill=INK2))
        lx += 15 + 6.6 * len(txt) + 22
    return _svg(width, bar_h + 30, body, label)


# ---------------------------------------------------------------- analysis
def analyse(d: dict) -> dict:
    sd, ms, bp, inv = d["vw_SalesDetail"], d["vw_MonthlySalesSummary"], d["vw_BookPerformance"], d["vw_InventoryStatus"]
    cs, sp = d["vw_CustomerSummary"], d["vw_SupplierPurchaseSummary"]
    active = sd[sd.OrderStatus != "Cancelled"]
    a = {}

    # KPIs
    a["net_sales"] = ms.NetSales.sum()
    a["orders"] = int(ms.OrderCount.sum())
    a["aov"] = a["net_sales"] / a["orders"]
    a["units"] = int(ms.UnitsSold.sum())
    a["discounts"] = ms.Discounts.sum()
    a["customers"] = len(cs)
    a["buyers"] = int((cs.OrderCount > 0).sum())
    a["reorder_now"] = int(inv.StockStatus.isin(["Reorder Now", "Out of Stock"]).sum())
    a["cancelled"] = int(sd[sd.OrderStatus == "Cancelled"].OrderID.nunique())
    a["period_start"] = pd.to_datetime(sd.OrderDay).min()
    a["period_end"] = pd.to_datetime(sd.OrderDay).max()

    # monthly trend by channel
    ms = ms.copy()
    ms["MonthStart"] = pd.to_datetime(ms.MonthStart)
    piv = ms.pivot_table(index="MonthStart", columns="SalesChannel", values="NetSales", aggfunc="sum").fillna(0).sort_index()
    orders_m = ms.groupby("MonthStart").OrderCount.sum()
    for ch in ("In-Store", "Online"):
        if ch not in piv.columns:
            piv[ch] = 0.0
    piv["Total"] = piv["In-Store"] + piv["Online"]
    piv["Orders"] = orders_m
    a["monthly"] = piv
    a["peak_month"], a["peak_value"] = piv.Total.idxmax(), piv.Total.max()
    a["low_month"], a["low_value"] = piv.Total.idxmin(), piv.Total.min()
    first, last = piv.index[0], piv.index[-1]
    a["first_month"], a["first_value"] = first, piv.Total.iloc[0]
    a["last_month"], a["last_value"] = last, piv.Total.iloc[-1]
    a["last_vs_prev"] = piv.Total.iloc[-1] / piv.Total.iloc[-2] - 1 if len(piv) > 1 else 0
    half = len(piv) // 2
    a["h1_avg"], a["h2_avg"] = piv.Total.iloc[:half].mean(), piv.Total.iloc[half:].mean()
    aug, jul, sep = (pd.Timestamp(a["period_end"].year, m, 1) for m in (8, 7, 9))
    a["aug_lift"] = (piv.Total[aug] / piv.Total[jul] - 1) if aug in piv.index and jul in piv.index else None
    a["aug_is_local_peak"] = bool(a["aug_lift"] and sep in piv.index and piv.Total[aug] > piv.Total[sep] and a["aug_lift"] > 0)

    ch = ms.groupby("SalesChannel").agg(net=("NetSales", "sum"), orders=("OrderCount", "sum"))
    ch["aov"] = ch.net / ch.orders
    a["channel"] = ch
    a["instore_share"] = ch.net.get("In-Store", 0) / ch.net.sum()

    # products
    genre = active.groupby("Genre").agg(net=("NetAmount", "sum"), units=("Qty", "sum")).sort_values("net", ascending=False)
    a["genre"] = genre
    a["genre_share_top"] = genre.net.iloc[0] / genre.net.sum()
    a["genre_share_top4"] = genre.net.iloc[:4].sum() / genre.net.sum()
    titles = active.groupby("Title").agg(net=("NetAmount", "sum"), units=("Qty", "sum")).sort_values("net", ascending=False)
    a["titles"] = titles
    cum = titles.net.cumsum() / titles.net.sum()
    a["titles_for_half"] = int((cum < 0.5).sum() + 1)
    a["title_count"] = len(bp)

    # customers
    seg = cs.groupby("CustomerSegment").agg(customers=("CustomerID", "count"), spend=("LifetimeSpend", "sum"))
    a["segments"] = seg
    total_spend = seg.spend.sum()
    a["vip_n"] = int(seg.customers.get("VIP", 0))
    a["vip_spend_share"] = seg.spend.get("VIP", 0) / total_spend if total_spend else 0
    a["vip_cust_share"] = a["vip_n"] / a["buyers"] if a["buyers"] else 0
    a["never_bought"] = int(seg.customers.get("No Purchases", 0))

    # membership: order-level average value by program held at purchase
    orders_lvl = active.groupby(["OrderID", "MembershipAtPurchase"]).agg(net=("NetAmount", "sum"),
                                                                         disc=("AllocatedDiscount", "sum")).reset_index()
    mem = orders_lvl.groupby("MembershipAtPurchase").agg(orders=("OrderID", "count"), net=("net", "sum"),
                                                          disc=("disc", "sum"))
    mem["aov"] = mem.net / mem.orders
    a["membership"] = mem.sort_values("aov", ascending=False)
    is_member = orders_lvl.MembershipAtPurchase != "No Membership"
    a["aov_member"] = orders_lvl[is_member].net.mean()
    a["aov_nonmember"] = orders_lvl[~is_member].net.mean()
    a["member_order_share"] = is_member.mean()
    a["member_discounts"] = orders_lvl[is_member].disc.sum()
    disc_by_prog = mem.disc.drop("No Membership", errors="ignore")
    a["top_disc_prog"], a["top_disc_val"] = disc_by_prog.idxmax(), disc_by_prog.max()
    eligible = mem[(mem.orders >= 10) & (mem.index != "No Membership")]
    a["low_aov_prog"], a["low_aov_val"] = eligible.aov.idxmin(), eligible.aov.min()

    # inventory & suppliers
    a["inventory"] = inv
    a["status_counts"] = inv.StockStatus.value_counts()
    watch = inv[inv.StockStatus != "Healthy"].copy()
    watch["ratio"] = watch.InventoryQty / watch.MinimumQty.replace(0, 1)
    a["watch"] = watch.sort_values(["ratio", "InventoryQty"])
    reorder = inv[inv.StockStatus.isin(["Reorder Now", "Out of Stock"])]
    a["reorder_without_po"] = int((reorder.QtyOnOrder == 0).sum())
    a["reorder_titles"] = list(reorder.Title)
    a["retail_value"] = inv.RetailValue.sum()
    sup = sp[sp.TotalSpend > 0].sort_values("TotalSpend", ascending=False)
    a["suppliers"] = sup
    a["top_supplier"], a["top_supplier_share"] = sup.SupplierName.iloc[0], sup.TotalSpend.iloc[0] / sup.TotalSpend.sum()
    a["po_spend"] = sup.TotalSpend.sum()
    a["top_supplier_titles"] = int(sup.TitlesSupplied.iloc[0])
    a["pending_pos"] = int(sp.PendingOrders.sum())
    return a


# ---------------------------------------------------------------- charts
def build_charts(a: dict) -> dict:
    piv = a["monthly"]
    months = [m.strftime("%b") for m in piv.index]
    peak_i = list(piv.index).index(a["peak_month"])
    charts = {}

    def monthly(width, height):
        return stacked_columns(months, [list(piv["In-Store"]), list(piv["Online"])], ["In-store", "Online"],
                               [BLUE, ORANGE], width=width, height=height, label_idx={0, peak_i},
                               label="Net sales by month and channel")
    charts["monthly_sales"] = monthly(700, 250)
    charts["monthly_sales_dash"] = monthly(700, 200)

    g = a["genre"]
    charts["genre_sales"] = hbar_chart([(k, v) for k, v in g.net.items()], usd, width=700, label_w=150,
                                       label="Net sales by genre")
    top = g.head(7)
    rest = g.net.iloc[7:].sum()
    rows = [(k, v) for k, v in top.net.items()] + ([(f"Other ({len(g) - 7} genres)", rest)] if rest else [])
    charts["genre_sales_dash"] = hbar_chart(rows, usd, width=340, label_w=120, bar_h=12, gap=8,
                                            colors=[BLUE] * len(top) + [MUTED], label="Net sales by genre")

    t = a["titles"].head(10)
    charts["top_titles"] = hbar_chart([(k, v) for k, v in t.net.items()], usd, width=700, label_w=230,
                                      label="Top 10 titles by net sales")

    mem = a["membership"]
    mem = mem[mem.orders >= 10]
    rows = [(k, v) for k, v in mem.aov.items()]
    colors = [BLUE if k == "No Membership" else MUTED for k in mem.index]
    charts["membership_aov"] = hbar_chart(rows, lambda v: usd(v, True), width=700, label_w=150,
                                          colors=colors, label="Average order value by membership at purchase")
    charts["membership_aov_dash"] = hbar_chart(rows, lambda v: usd(v, True), width=340, label_w=110, bar_h=12,
                                               gap=8, colors=colors, label="Average order value by membership")

    seg = a["segments"]
    total = seg.spend.sum()
    parts = [(s, seg.spend.get(s, 0), *TIER[s], pct(seg.spend.get(s, 0) / total)) for s in ("VIP", "Regular", "Occasional")]
    charts["segment_spend"] = segmented_bar(parts, width=700, label="Share of customer spend by segment")

    sc = a["status_counts"]
    order = ["Healthy", "Low", "Reorder Now", "Out of Stock"]
    parts = [(s, int(sc.get(s, 0)), STATUS[s], STATUS_TEXT[s], f"{int(sc.get(s, 0))}") for s in order]
    charts["stock_status"] = segmented_bar(parts, width=700, label="Titles by stock status")
    charts["stock_status_dash"] = segmented_bar(parts, width=340, label="Titles by stock status")

    sup = a["suppliers"]
    charts["supplier_spend"] = hbar_chart([(r.SupplierName, r.TotalSpend) for r in sup.itertuples()], usd,
                                          width=700, label_w=230, label="Purchase spend by supplier")
    return charts


# ---------------------------------------------------------------- HTML
CSS = """
@page { size: Letter; margin: 0.55in 0.6in; }
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', system-ui, sans-serif; color: #191919; font-size: 10.5pt; line-height: 1.45; margin: 0; background: #fff; }
h1 { font-size: 22pt; font-weight: 600; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 14pt; font-weight: 600; margin: 0 0 6px; }
h3 { font-size: 10.5pt; font-weight: 600; margin: 14px 0 4px; }
p { margin: 0 0 8px; }
.sub { color: #666; font-size: 10pt; margin-bottom: 16px; }
.page { page-break-after: always; }
.page:last-child { page-break-after: auto; }
.kpis { display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr 1fr; gap: 10px; margin: 10px 0 14px; }
.tile { border: 1px solid rgba(11,11,11,0.10); border-radius: 8px; padding: 10px 12px; }
.tile .label { color: #666; font-size: 9pt; }
.tile .value { font-size: 18pt; font-weight: 600; line-height: 1.2; }
.tile.hero .value { font-size: 30pt; }
.tile .note { color: #666; font-size: 8.5pt; }
.delta-up { color: #006c10; font-weight: 600; }
.card { border: 1px solid rgba(11,11,11,0.10); border-radius: 8px; padding: 10px 12px 8px; margin-bottom: 10px; break-inside: avoid; }
.card .title { font-weight: 600; font-size: 10pt; }
.card .caption { color: #666; font-size: 8.5pt; margin-bottom: 6px; }
.card svg { display: block; max-width: 100%; height: auto; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.findings { margin: 6px 0 4px; padding-left: 18px; }
.findings li { margin-bottom: 4px; }
.reco { background: #f4f8fe; border-radius: 8px; padding: 8px 12px; margin: 6px 0 10px; }
.reco b { font-weight: 600; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 4px 0 8px; }
th { text-align: left; font-weight: 600; color: #666; border-bottom: 1px solid #c2c2c2; padding: 3px 6px; }
td { border-bottom: 1px solid #e7e7e7; padding: 3px 6px; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.status { display: inline-flex; align-items: center; gap: 5px; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.note { color: #666; font-size: 8.5pt; }
.shot { width: 100%; border: 1px solid rgba(11,11,11,0.10); border-radius: 6px; margin: 6px 0 4px; }
code { font-family: Consolas, monospace; font-size: 9pt; }
"""


def po_phrase(a: dict) -> str:
    n, total = a["reorder_without_po"], a["reorder_now"]
    if total == 0:
        return "no titles are at or below their minimum stock"
    if n == 0:
        return "every one of them already has a purchase order open"
    return f"{n} of them {'has' if n == 1 else 'have'} no purchase order open"


def card(title, caption, svg) -> str:
    cap = f'<div class="caption">{caption}</div>' if caption else ""
    return f'<div class="card"><div class="title">{esc(title)}</div>{cap}{svg}</div>'


def status_cell(s: str) -> str:
    return f'<span class="status"><span class="dot" style="background:{STATUS[s]}"></span>{esc(s)}</span>'


def build_html(a: dict, ch: dict, shots: list[Path], server: str) -> str:
    fmt_m = lambda m: m.strftime("%B")
    period = f"{a['period_start']:%B %d, %Y} to {a['period_end']:%B %d, %Y}".replace(" 0", " ")
    piv = a["monthly"]

    kpis = f"""
    <div class="kpis">
      <div class="tile hero"><div class="label">Net sales</div><div class="value">{compact_usd(a['net_sales'])}</div>
        <div class="note">{fmt_m(a['last_month'])} {usd(a['last_value'])}, <span class="delta-up">{a['last_vs_prev']:+.0%}</span> vs {fmt_m(piv.index[-2])}</div></div>
      <div class="tile"><div class="label">Orders</div><div class="value">{a['orders']:,}</div><div class="note">{a['cancelled']} cancelled, excluded</div></div>
      <div class="tile"><div class="label">Avg order value</div><div class="value">{usd(a['aov'], True)}</div><div class="note">after discounts, before tax</div></div>
      <div class="tile"><div class="label">Active customers</div><div class="value">{a['buyers']}</div><div class="note">of {a['customers']} registered</div></div>
      <div class="tile"><div class="label">Titles to reorder</div><div class="value">{a['reorder_now']}</div><div class="note">at or below minimum stock</div></div>
    </div>"""

    # ---- page 1: summary
    best = a["titles"].index[0]
    best_txt = f", including the best seller <i>{esc(best)}</i>" if best in a["reorder_titles"] else ""
    dash_note = " (three Power BI report pages)" if shots else ""
    aug_txt = (f" with a back-to-school lift in August (+{a['aug_lift']:.0%} on July)" if a["aug_is_local_peak"] else "")
    summary = f"""
    <section class="page">
      <h1>Bookstore Operations Dashboard</h1>
      <div class="sub">Visualization report &middot; Group 5 &middot; BookstoreDB &middot; sales period {period}</div>
      {kpis}
      <h2>Summary</h2>
      <ul class="findings">
        <li><b>Sales are growing into the holidays.</b> Monthly net sales rose from {usd(a['first_value'])} in {fmt_m(a['first_month'])}
            to {usd(a['last_value'])} in {fmt_m(a['last_month'])}{aug_txt}. The second half of the period averaged
            {usd(a['h2_avg'])} a month against {usd(a['h1_avg'])} in the first.</li>
        <li><b>The store is still mainly a walk-in business.</b> In-store orders bring in {pct(a['instore_share'])} of net sales.</li>
        <li><b>A few genres and customers carry the business.</b> {esc(a['genre'].index[0])} alone is {pct(a['genre_share_top'])} of sales and the
            top four genres are {pct(a['genre_share_top4'])}. {a['vip_n']} VIP customers ({pct(a['vip_cust_share'])} of buyers) account for
            {pct(a['vip_spend_share'])} of customer spend.</li>
        <li><b>Membership discounts are not buying bigger baskets.</b> Member orders average {usd(a['aov_member'], True)} against
            {usd(a['aov_nonmember'], True)} for non-members, while members received {usd(a['member_discounts'])} in discounts.</li>
        <li><b>{a['reorder_now']} titles need reordering now</b> going into the busiest month of the year{best_txt}; {po_phrase(a)}.</li>
      </ul>
      <h2>What this report contains</h2>
      <p>The dashboard comes next{dash_note}. It is followed by one section per area (sales, products, customers and
         membership, inventory and suppliers) with the chart, the findings and a recommendation. The last page shows how
         the dashboard is built from the database: which view feeds which visual and the measures used.</p>
      <p class="note">Data source: SQL Server database <code>BookstoreDB</code>, read through the reporting views created in
         <code>psm_script.sql</code>. Cancelled orders are excluded from sales figures. Net sales = order line amounts less
         member discounts, before sales tax. See the data notes on the last page.</p>
    </section>"""

    # ---- page 2: dashboard (Power BI screenshots if provided)
    if shots:
        imgs = "".join(
            f'<img class="shot" src="data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}" alt="{esc(p.stem)}"/>'
            f'<div class="note">Power BI page {i}: {esc(p.stem.split("_", 1)[-1].replace("_", " "))}</div>'
            for i, p in enumerate(shots, 1))
        dashboard = f"""<section class="page"><h2>Power BI dashboard</h2>
          <div class="sub">Power BI Desktop report <code>visualization_files/powerbi/Bookstore_Dashboard.pbix</code> on the BookstoreDB reporting views,
          exported with File &gt; Export &gt; PDF. Month, channel and genre slicers filter the sales visuals.</div>{imgs}</section>"""
    else:
        dashboard = f"""
    <section class="page">
      <h2>Dashboard</h2>
      <div class="sub">One-page overview. Each visual is driven by a reporting view; the Power BI build in
        <code>visualization_files/powerbi</code> uses the same views, measures and layout.</div>
      {kpis}
      {card('Net sales by month and channel', 'Stacked: in-store and online. Totals labelled for the first and the peak month.', ch['monthly_sales_dash'])}
      <div class="grid2">
        {card('Net sales by genre', 'Top 7 genres, the rest grouped', ch['genre_sales_dash'])}
        <div>
          {card('Titles by stock status', f"{a['title_count']} titles; minimum stock set per title", ch['stock_status_dash'])}
          {card('Average order value by membership', 'Membership held on the order date; programs with 10+ orders', ch['membership_aov_dash'])}
        </div>
      </div>
    </section>"""

    # ---- page 3: sales
    rows = "".join(
        f"<tr><td>{m:%b %Y}</td><td class='num'>{int(r.Orders)}</td><td class='num'>{usd(r['In-Store'])}</td>"
        f"<td class='num'>{usd(r.Online)}</td><td class='num'><b>{usd(r.Total)}</b></td></tr>"
        for m, r in piv.iterrows())
    chn = a["channel"]
    sales = f"""
    <section class="page">
      <h2>1. Sales trend and channel</h2>
      {card('Net sales by month and channel', 'Net sales (after member discounts, before tax), cancelled orders excluded', ch['monthly_sales'])}
      <ul class="findings">
        <li>{fmt_m(a['peak_month'])} was the strongest month at {usd(a['peak_value'])}; {fmt_m(a['low_month'])} the weakest at {usd(a['low_value'])}.
            {fmt_m(a['last_month'])} sales were {a['last_vs_prev']:+.0%} on {fmt_m(piv.index[-2])}, so December, the main gifting month, should be planned as the peak.</li>
        <li>In-store orders average {usd(chn.aov.get('In-Store', 0), True)} and online orders {usd(chn.aov.get('Online', 0), True)};
            the channels differ in volume ({pct(a['instore_share'])} of sales in store), not in basket size.</li>
      </ul>
      <div class="reco"><b>Recommendation:</b> set December stock levels and staff shifts from the November run-rate rather than the yearly
        average, and use the slower {fmt_m(a['low_month'])} period for promotions or events.</div>
      <h3>Monthly figures</h3>
      <table><tr><th>Month</th><th class='num'>Orders</th><th class='num'>In-store</th><th class='num'>Online</th><th class='num'>Net sales</th></tr>{rows}</table>
    </section>"""

    # ---- page 4: products
    g = a["genre"]
    weakest = ", ".join(g.index[-3:])
    products = f"""
    <section class="page">
      <h2>2. Product mix</h2>
      <div class="grid2" style="grid-template-columns: 1fr;">
      {card('Net sales by genre', 'All genres, ranked', ch['genre_sales'])}
      {card('Top 10 titles by net sales', f"Of {a['title_count']} titles in the catalog", ch['top_titles'])}
      </div>
      <ul class="findings">
        <li>{esc(g.index[0])} leads with {usd(g.net.iloc[0])} ({pct(a['genre_share_top'])} of sales); the top four genres
            ({esc(', '.join(g.index[:4]))}) make up {pct(a['genre_share_top4'])}.</li>
        <li>Sales are spread across the catalog: it takes the top {a['titles_for_half']} titles to reach half of net sales.
            The best seller, <i>{esc(a['titles'].index[0])}</i>, sold {int(a['titles'].units.iloc[0])} copies.</li>
        <li>The smallest genres are {esc(weakest)}.</li>
      </ul>
      <div class="reco"><b>Recommendation:</b> keep deeper stock and front-of-store space for the top four genres, and review whether the
        smallest genres earn their shelf space or move to order-on-demand.</div>
    </section>"""

    # ---- page 5: customers & membership
    mem = a["membership"]
    mem_rows = "".join(
        f"<tr><td>{esc(k)}</td><td class='num'>{int(r.orders)}</td><td class='num'>{usd(r.net)}</td>"
        f"<td class='num'>{usd(r.aov, True)}</td><td class='num'>{usd(r.disc)}</td></tr>" for k, r in mem.iterrows())
    seg = a["segments"]
    seg_rows = "".join(
        f"<tr><td>{s}</td><td class='num'>{int(seg.customers.get(s, 0))}</td><td class='num'>{usd(seg.spend.get(s, 0))}</td></tr>"
        for s in ("VIP", "Regular", "Occasional", "No Purchases"))
    customers = f"""
    <section class="page">
      <h2>3. Customers and membership</h2>
      {card('Share of customer spend by segment', 'Segments by lifetime spend: VIP $500+, Regular $250-499, Occasional under $250', ch['segment_spend'])}
      <div class="grid2">
        <table><tr><th>Segment</th><th class='num'>Customers</th><th class='num'>Lifetime spend</th></tr>{seg_rows}</table>
        <p class="note" style="margin-top:6px">Lifetime spend includes sales tax. "No Purchases" are registered customers who have not ordered yet.</p>
      </div>
      {card('Average order value by membership at purchase', 'Non-members highlighted; programs with fewer than 10 orders omitted from the chart', ch['membership_aov'])}
      <table><tr><th>Membership at purchase</th><th class='num'>Orders</th><th class='num'>Net sales</th><th class='num'>Avg order</th><th class='num'>Discounts</th></tr>{mem_rows}</table>
      <ul class="findings">
        <li>{a['vip_n']} VIP customers generate {pct(a['vip_spend_share'])} of customer spend. {a['never_bought']} registered customers have never ordered.</li>
        <li>{pct(a['member_order_share'])} of orders come from members, yet member orders are smaller on average
            ({usd(a['aov_member'], True)} vs {usd(a['aov_nonmember'], True)}). {esc(a['top_disc_prog'])} costs the most in discounts
            ({usd(a['top_disc_val'])}); {esc(a['low_aov_prog'])} members place the smallest orders ({usd(a['low_aov_val'], True)}).</li>
      </ul>
      <div class="reco"><b>Recommendation:</b> tie percentage discounts to a minimum basket (or replace them with perks such as events and
        free shipping), start a retention offer for the VIP group, and send a first-purchase offer to registered customers who have not ordered.</div>
    </section>"""

    # ---- page 6: inventory & suppliers
    best = a["titles"].index[0]
    best_txt = f", including the best seller <i>{esc(best)}</i>" if best in a["reorder_titles"] else ""
    watch_rows = "".join(
        f"<tr><td>{esc(r.Title)}</td><td>{status_cell(r.StockStatus)}</td><td class='num'>{int(r.InventoryQty)}</td>"
        f"<td class='num'>{int(r.MinimumQty)}</td><td class='num'>{int(r.QtyOnOrder)}</td>"
        f"<td class='num'>{int(r.UnitsSoldLast90Days)}</td><td class='num'>{'' if pd.isna(r.DaysOfCover) else f'{r.DaysOfCover:.0f}'}</td></tr>"
        for r in a["watch"].itertuples())
    inventory = f"""
    <section class="page">
      <h2>4. Inventory and suppliers</h2>
      {card('Titles by stock status', 'Reorder Now = at or below minimum; Low = within twice the minimum', ch['stock_status'])}
      <table><tr><th>Title</th><th>Status</th><th class='num'>In stock</th><th class='num'>Minimum</th><th class='num'>On order</th>
        <th class='num'>Sold, 90 days</th><th class='num'>Days of cover</th></tr>{watch_rows}</table>
      {card('Purchase spend by supplier', f"Received and pending purchase orders; {a['pending_pos']} still pending", ch['supplier_spend'])}
      <ul class="findings">
        <li>{a['reorder_now']} titles are at or below their minimum{best_txt}; {po_phrase(a)}.
            Stock on hand is worth {usd(a['retail_value'])} at list price.</li>
        <li>{esc(a['top_supplier'])} takes {pct(a['top_supplier_share'])} of purchasing spend ({usd(a['po_spend'])} in total) and supplies
            {a['top_supplier_titles']} of the {a['title_count']} titles, more than any single publisher.</li>
      </ul>
      <div class="reco"><b>Recommendation:</b> raise minimum stock for the fastest sellers before December, chase the open purchase orders,
        and compare distributor unit costs with ordering direct from publishers for planned (non-urgent) orders.</div>
    </section>"""

    # ---- page 7: how it is built
    build = f"""
    <section class="page">
      <h2>How the dashboard is built</h2>
      <p>The report is <code>visualization_files/powerbi/Bookstore_Dashboard.pbix</code> (three pages, data included).
         Power BI connects to SQL Server (<code>{esc(server)}</code>, database <code>BookstoreDB</code>) in Import mode and loads only the
         reporting views, so all joins and business rules live in the database. <code>vw_SalesDetail</code> (one row per order line) is the
         fact table; a DAX <code>Date</code> table, <code>vw_CustomerSummary</code>, <code>vw_BookPerformance</code> and
         <code>vw_InventoryStatus</code> relate to it, so the month, channel and genre slicers filter every sales visual. CSV extracts of
         the same views are in <code>visualization_files/data</code>.</p>
      <table>
        <tr><th>Visual</th><th>Source view</th><th>Fields / measure</th></tr>
        <tr><td>KPI cards</td><td>vw_SalesDetail, vw_CustomerSummary, vw_InventoryStatus</td><td>[Net Sales], [Orders], [Avg Order Value], [Active Customers], [Titles To Reorder]</td></tr>
        <tr><td>Net sales by month and channel</td><td>vw_SalesDetail + Date table</td><td>Date[Month Start] (axis), SalesChannel (legend), [Net Sales]</td></tr>
        <tr><td>Monthly figures table</td><td>vw_MonthlySalesSummary</td><td>MonthStart, SalesChannel, OrderCount, NetSales</td></tr>
        <tr><td>Net sales by genre / top 10 titles</td><td>vw_SalesDetail</td><td>Genre, [Net Sales (Top 8 Genres)] / Title, [Net Sales (Top 10 Titles)]</td></tr>
        <tr><td>Customer segments / top customers</td><td>vw_CustomerSummary</td><td>CustomerSegment, [Customer Spend], [Top 10 Customer Spend]</td></tr>
        <tr><td>Average order value by membership</td><td>vw_SalesDetail</td><td>MembershipAtPurchase, [Avg Order Value (10+ orders)], bar color [AOV Bar Color]</td></tr>
        <tr><td>Membership programs table</td><td>vw_MembershipProgramPerformance</td><td>ProgramName, DiscountRate, ActiveMembers, MemberOrders, MemberNetSales, DiscountsGiven</td></tr>
        <tr><td>Stock status</td><td>vw_InventoryStatus</td><td>StockStatus, [Titles], bar color [Status Color]</td></tr>
        <tr><td>Reorder watch list</td><td>vw_InventoryStatus</td><td>Title, StockStatus, [Watch List In Stock], MinimumQty, QtyOnOrder, DaysOfCover</td></tr>
        <tr><td>Supplier spend</td><td>vw_SupplierPurchaseSummary</td><td>SupplierName, [Purchase Spend]</td></tr>
      </table>
      <h3>Key measures (DAX)</h3>
      <table>
        <tr><th>Measure</th><th>Definition</th></tr>
        <tr><td>Net Sales</td><td><code>CALCULATE(SUM(vw_SalesDetail[NetAmount]), vw_SalesDetail[OrderStatus] &lt;&gt; "Cancelled")</code></td></tr>
        <tr><td>Orders</td><td><code>CALCULATE(DISTINCTCOUNT(vw_SalesDetail[OrderID]), vw_SalesDetail[OrderStatus] &lt;&gt; "Cancelled")</code></td></tr>
        <tr><td>Avg Order Value</td><td><code>DIVIDE([Net Sales], [Orders])</code></td></tr>
      </table>
      <p class="note">The full measure list (<code>measures.dax</code>), theme and a manual build guide are also in
         <code>visualization_files/powerbi</code>.</p>
      <h3>Data notes</h3>
      <ul class="findings note">
        <li>Reference data (programs, suppliers, employees, terminals, shifts) and the first 15 customers, 15 books and 12 orders come from the
            P4 dataset. January to November 2026 activity was added in P5 with a deterministic simulation
            (<code>extras/generate_insert_script.py</code>) so that trends can be analysed. The findings describe this sample data.</li>
        <li>Inventory is consistent with its history: every title's stock equals the sum of its StockChange rows (opening balance, sales,
            returns, trade-ins and received purchase orders).</li>
        <li>Customer phone numbers and employee wages are encrypted in the database and are not used in this report; customer emails are
            removed from the CSV extracts.</li>
        <li>Report generated {date.today():%B} {date.today().day}, {date.today().year} by <code>visualization_files/report/build_report.py</code>.</li>
      </ul>
    </section>"""

    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Bookstore Operations Dashboard</title>"
            f"<style>{CSS}</style></head><body>{summary}{dashboard}{sales}{products}{customers}{inventory}{build}</body></html>")


# ---------------------------------------------------------------- PDF
def find_edge() -> str | None:
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if Path(p).exists():
            return p
    return shutil.which("msedge") or shutil.which("google-chrome") or shutil.which("chrome")


def print_pdf(html_path: Path, pdf_path: Path) -> bool:
    browser = find_edge()
    if not browser:
        return False
    if pdf_path.exists():
        pdf_path.unlink()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}", html_path.as_uri()],
                       timeout=180, capture_output=True)
        for _ in range(30):  # the browser can return before the file is flushed
            if pdf_path.exists() and pdf_path.stat().st_size > 0:
                break
            time.sleep(1)
    return pdf_path.exists()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", default="localhost")
    ap.add_argument("--database", default="BookstoreDB")
    ap.add_argument("--user")
    ap.add_argument("--password")
    ap.add_argument("--out", type=Path, default=DEFAULT_PDF)
    args = ap.parse_args()

    conn = connect(args)
    data = {v: query(conn, f"SELECT * FROM dbo.{v}") for v in VIEWS}
    conn.close()

    (ROOT / "data").mkdir(exist_ok=True)
    for name, df in data.items():
        df.drop(columns=[c for c in df.columns if c in PII_COLUMNS]).to_csv(ROOT / "data" / f"{name}.csv", index=False)

    a = analyse(data)
    charts = build_charts(a)
    (ROOT / "charts").mkdir(exist_ok=True)
    for name, svg in charts.items():
        if not name.endswith("_dash"):
            (ROOT / "charts" / f"{name}.svg").write_text(svg, encoding="utf-8")

    shots = sorted((ROOT / "powerbi" / "screenshots").glob("*.png"))
    html_path = HERE / "report.html"
    html_path.write_text(build_html(a, charts, shots, args.server), encoding="utf-8")
    print(f"wrote {html_path}")
    if print_pdf(html_path, args.out.resolve()):
        print(f"wrote {args.out.resolve()}")
    else:
        print("Edge/Chrome not found: open report.html in a browser and print it to PDF.")


if __name__ == "__main__":
    main()
