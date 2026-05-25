"""
report.py — Automated MIS Report Generator
==========================================
Takes any CSV as input and generates a self-contained HTML report with:
  - Executive summary (row count, columns, date range if applicable)
  - KPI cards for numeric columns
  - Distribution charts (rendered as inline base64 PNGs)
  - Correlation heatmap (numeric columns)
  - Anomaly / outlier flagging (IQR method)
  - Full data preview table

Usage:
  python src/report.py --input data.csv --output report.html
  python src/report.py --input sales.csv --output sales_report.html --title "Sales Report Q1"

No external server needed — the output is a single .html file you can
email, share on SharePoint, or open in any browser.
"""

import argparse
import base64
import io
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")   # non-interactive backend — no display needed
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns

# ── Plot theme ─────────────────────────────────────────────────────────────
plt.rcParams.update({
    "figure.facecolor":  "#0e1117",
    "axes.facecolor":    "#0e1117",
    "axes.edgecolor":    "#1e2433",
    "axes.labelcolor":   "#e0e6f0",
    "xtick.color":       "#6b7a99",
    "ytick.color":       "#6b7a99",
    "text.color":        "#e0e6f0",
    "grid.color":        "#1e2433",
    "grid.linestyle":    "--",
    "grid.alpha":        0.5,
    "figure.dpi":        110,
})
CYAN   = "#00ffee"
GREEN  = "#00e676"
ORANGE = "#ff9100"
RED    = "#ff5252"


# ── Helpers ────────────────────────────────────────────────────────────────

def fig_to_b64(fig) -> str:
    """Render a matplotlib figure to a base64-encoded PNG string."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor=fig.get_facecolor())
    buf.seek(0)
    encoded = base64.b64encode(buf.read()).decode()
    plt.close(fig)
    return f"data:image/png;base64,{encoded}"


def detect_date_col(df: pd.DataFrame):
    """Try to find a date-like column to use for time-series chart."""
    for col in df.columns:
        if df[col].dtype == "object":
            sample = df[col].dropna().head(20)
            try:
                pd.to_datetime(sample)
                return col
            except Exception:
                pass
    return None


def flag_outliers(df: pd.DataFrame, col: str) -> pd.Series:
    """IQR-based outlier flag. Returns boolean Series."""
    q1, q3 = df[col].quantile(0.25), df[col].quantile(0.75)
    iqr = q3 - q1
    return (df[col] < q1 - 1.5 * iqr) | (df[col] > q3 + 1.5 * iqr)


# ── Chart builders ─────────────────────────────────────────────────────────

def chart_distribution(df: pd.DataFrame, col: str) -> str:
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.hist(df[col].dropna(), bins=30, color=CYAN + "55", edgecolor=CYAN, linewidth=0.8)
    # Mark mean and median
    mean, med = df[col].mean(), df[col].median()
    ax.axvline(mean, color=ORANGE, linestyle="--", linewidth=1.5, label=f"Mean: {mean:.2f}")
    ax.axvline(med,  color=GREEN,  linestyle="--", linewidth=1.5, label=f"Median: {med:.2f}")
    ax.set_title(f"Distribution — {col}", pad=8, fontsize=11)
    ax.set_xlabel(col)
    ax.legend(fontsize=9)
    ax.grid(alpha=0.4)
    return fig_to_b64(fig)


def chart_correlation(df: pd.DataFrame, num_cols: list) -> str:
    if len(num_cols) < 2:
        return None
    corr = df[num_cols].corr()
    fig, ax = plt.subplots(figsize=(max(5, len(num_cols)), max(4, len(num_cols) - 1)))
    mask = np.triu(np.ones_like(corr, dtype=bool))
    sns.heatmap(corr, mask=mask, annot=True, fmt=".2f", ax=ax,
                cmap="coolwarm", center=0, linewidths=0.5,
                linecolor="#1e2433",
                annot_kws={"size": 9},
                cbar_kws={"shrink": 0.8})
    ax.set_title("Correlation Matrix", pad=10, fontsize=11)
    fig.tight_layout()
    return fig_to_b64(fig)


def chart_timeseries(df: pd.DataFrame, date_col: str, num_col: str) -> str:
    try:
        ts = df.copy()
        ts[date_col] = pd.to_datetime(ts[date_col])
        ts = ts.sort_values(date_col).set_index(date_col)[num_col].dropna()
        # Resample to a reasonable frequency
        if len(ts) > 200:
            ts = ts.resample("W").mean()
        fig, ax = plt.subplots(figsize=(9, 3))
        ax.plot(ts.index, ts.values, color=CYAN, linewidth=1.5)
        ax.fill_between(ts.index, ts.values, alpha=0.12, color=CYAN)
        ax.set_title(f"{num_col} over Time", pad=8, fontsize=11)
        ax.grid(alpha=0.4)
        fig.tight_layout()
        return fig_to_b64(fig)
    except Exception:
        return None


def chart_top_categories(df: pd.DataFrame, col: str, n: int = 10) -> str:
    counts = df[col].value_counts().head(n)
    fig, ax = plt.subplots(figsize=(7, max(3, len(counts) * 0.4)))
    colors = [CYAN + "66"] * len(counts)
    ax.barh(counts.index[::-1], counts.values[::-1],
            color=colors, edgecolor=CYAN, linewidth=0.8)
    ax.set_title(f"Top {n} Values — {col}", pad=8, fontsize=11)
    ax.set_xlabel("Count")
    ax.grid(axis="x", alpha=0.4)
    fig.tight_layout()
    return fig_to_b64(fig)


# ── HTML template ──────────────────────────────────────────────────────────

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  :root{{
    --bg:#07090f;--surface:#0e1117;--card:rgba(255,255,255,.04);
    --border:rgba(255,255,255,.08);--cyan:#00ffee;--green:#00e676;
    --orange:#ff9100;--red:#ff5252;--text:#e0e6f0;--muted:#6b7a99;
  }}
  html{{background:var(--bg);color:var(--text);font-family:system-ui,sans-serif;font-size:14px;line-height:1.6}}
  body{{max-width:1200px;margin:0 auto;padding:2rem 1.5rem}}
  h1{{font-size:2rem;font-weight:800;color:var(--cyan);margin-bottom:.25rem}}
  h2{{font-size:1.3rem;font-weight:700;margin:2rem 0 1rem;border-left:3px solid var(--cyan);padding-left:.8rem}}
  h3{{font-size:1rem;font-weight:600;color:var(--muted);margin-bottom:.5rem}}
  .meta{{color:var(--muted);font-size:.85rem;margin-bottom:2rem}}
  .kpi-row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem;margin-bottom:2rem}}
  .kpi{{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.2rem;text-align:center}}
  .kpi-val{{font-size:1.8rem;font-weight:800;color:var(--cyan)}}
  .kpi-lbl{{font-size:.8rem;color:var(--muted);margin-top:.3rem}}
  .kpi-sub{{font-size:.75rem;color:var(--muted)}}
  .grid-2{{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem;margin-bottom:1.5rem}}
  .card{{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.5rem}}
  .card img{{width:100%;border-radius:8px;margin-top:.5rem}}
  .summary-table{{width:100%;border-collapse:collapse;font-size:.85rem}}
  .summary-table th{{text-align:left;color:var(--muted);font-size:.75rem;text-transform:uppercase;
    letter-spacing:.06em;padding:.6rem .8rem;border-bottom:1px solid var(--border)}}
  .summary-table td{{padding:.6rem .8rem;border-bottom:1px solid var(--border)}}
  .summary-table tr:hover td{{background:rgba(255,255,255,.02)}}
  .badge{{display:inline-block;padding:.2rem .6rem;border-radius:4px;font-size:.75rem;font-weight:600}}
  .badge-warn{{background:rgba(255,145,0,.15);color:var(--orange);border:1px solid var(--orange)}}
  .badge-ok{{background:rgba(0,230,118,.10);color:var(--green);border:1px solid var(--green)}}
  .outlier-table{{width:100%;border-collapse:collapse;font-size:.82rem;margin-top:.5rem}}
  .outlier-table th,.outlier-table td{{padding:.5rem .7rem;border-bottom:1px solid var(--border);text-align:left}}
  .outlier-table th{{color:var(--muted);font-size:.75rem;text-transform:uppercase;letter-spacing:.05em}}
  .data-table{{width:100%;border-collapse:collapse;font-size:.82rem;overflow-x:auto;display:block}}
  .data-table th{{background:rgba(0,255,238,.06);color:var(--cyan);padding:.5rem .7rem;
    text-align:left;font-size:.75rem;text-transform:uppercase;letter-spacing:.05em}}
  .data-table td{{padding:.45rem .7rem;border-bottom:1px solid var(--border)}}
  .data-table tr:hover td{{background:rgba(255,255,255,.02)}}
  .wide{{grid-column:1/-1}}
  footer{{margin-top:3rem;padding-top:1rem;border-top:1px solid var(--border);
    font-size:.8rem;color:var(--muted);text-align:center}}
  @media(max-width:700px){{.grid-2{{grid-template-columns:1fr}}.kpi-val{{font-size:1.4rem}}}}
</style>
</head>
<body>
<h1>{title}</h1>
<div class="meta">Generated on {generated} &nbsp;·&nbsp; Source: {source} &nbsp;·&nbsp; {row_count:,} rows · {col_count} columns</div>

<!-- KPI Cards -->
<div class="kpi-row">{kpi_cards}</div>

<!-- Column Summary -->
<h2>Column Summary</h2>
<div class="card">
<table class="summary-table">
<thead><tr><th>Column</th><th>Type</th><th>Non-null</th><th>Nulls</th><th>Unique</th><th>Min</th><th>Max</th><th>Mean / Top Value</th></tr></thead>
<tbody>{col_rows}</tbody>
</table>
</div>

<!-- Distributions -->
{dist_section}

<!-- Correlation -->
{corr_section}

<!-- Outliers -->
{outlier_section}

<!-- Time Series -->
{ts_section}

<!-- Category Charts -->
{cat_section}

<!-- Data Preview -->
<h2>Data Preview (first 50 rows)</h2>
<div class="card" style="overflow-x:auto">
<table class="data-table">
<thead><tr>{data_headers}</tr></thead>
<tbody>{data_rows}</tbody>
</table>
</div>

<footer>Report generated by <strong>Automated Report Generator</strong> ·
<a href="https://github.com/Lizebio/automated-report-generator" style="color:var(--cyan)">GitHub</a> ·
Built by <a href="https://lizebio.github.io/Portfolio-Lizebio/" style="color:var(--cyan)">Lizebio Junior</a></footer>
</body></html>"""


# ── Main report builder ────────────────────────────────────────────────────

def build_report(df: pd.DataFrame, title: str, source: str) -> str:
    num_cols = df.select_dtypes(include="number").columns.tolist()
    cat_cols = [c for c in df.select_dtypes(include="object").columns
                if df[c].nunique() < 50]
    date_col = detect_date_col(df)

    # ── KPI cards ──────────────────────────────────────────────────────
    kpi_cards = f"""
    <div class="kpi"><div class="kpi-val">{len(df):,}</div><div class="kpi-lbl">Total Rows</div></div>
    <div class="kpi"><div class="kpi-val">{len(df.columns)}</div><div class="kpi-lbl">Columns</div></div>
    <div class="kpi"><div class="kpi-val">{df.isnull().sum().sum():,}</div><div class="kpi-lbl">Total Nulls</div><div class="kpi-sub">{df.isnull().sum().sum()/df.size*100:.1f}% of cells</div></div>
    <div class="kpi"><div class="kpi-val">{len(num_cols)}</div><div class="kpi-lbl">Numeric Cols</div></div>
    <div class="kpi"><div class="kpi-val">{len(cat_cols)}</div><div class="kpi-lbl">Categorical Cols</div></div>
    """
    for col in num_cols[:3]:
        kpi_cards += f"""<div class="kpi">
            <div class="kpi-val">{df[col].mean():,.1f}</div>
            <div class="kpi-lbl">Avg {col}</div>
            <div class="kpi-sub">Median: {df[col].median():,.1f}</div>
        </div>"""

    # ── Column summary rows ─────────────────────────────────────────────
    col_rows = ""
    for col in df.columns:
        dtype = str(df[col].dtype)
        non_null = df[col].notna().sum()
        nulls = df[col].isna().sum()
        unique = df[col].nunique()
        null_badge = f'<span class="badge badge-warn">{nulls}</span>' if nulls > 0 else f'<span class="badge badge-ok">0</span>'
        if df[col].dtype in ["int64","float64"]:
            mn  = f"{df[col].min():,.2f}"
            mx  = f"{df[col].max():,.2f}"
            avg = f"{df[col].mean():,.2f}"
        else:
            mn, mx = "—", "—"
            avg = str(df[col].value_counts().index[0]) if non_null > 0 else "—"
        col_rows += f"<tr><td><strong>{col}</strong></td><td>{dtype}</td><td>{non_null:,}</td><td>{null_badge}</td><td>{unique:,}</td><td>{mn}</td><td>{mx}</td><td>{avg}</td></tr>\n"

    # ── Distributions ───────────────────────────────────────────────────
    dist_section = ""
    if num_cols:
        dist_section = '<h2>Distributions</h2><div class="grid-2">'
        for col in num_cols[:6]:
            img = chart_distribution(df, col)
            dist_section += f'<div class="card"><img src="{img}" alt="dist {col}"></div>'
        dist_section += "</div>"

    # ── Correlation ─────────────────────────────────────────────────────
    corr_section = ""
    if len(num_cols) >= 2:
        img = chart_correlation(df, num_cols)
        if img:
            corr_section = f'<h2>Correlation Matrix</h2><div class="card"><img src="{img}" alt="correlation"></div>'

    # ── Outliers ────────────────────────────────────────────────────────
    outlier_section = ""
    if num_cols:
        rows = []
        for col in num_cols:
            mask = flag_outliers(df, col)
            n_out = mask.sum()
            pct   = n_out / len(df) * 100
            q1, q3 = df[col].quantile(0.25), df[col].quantile(0.75)
            iqr = q3 - q1
            rows.append(f"""<tr>
                <td>{col}</td>
                <td>{n_out:,} <span style="color:var(--muted)">({pct:.1f}%)</span></td>
                <td>{df[col].min():,.2f}</td>
                <td>{q1:,.2f}</td>
                <td>{df[col].median():,.2f}</td>
                <td>{q3:,.2f}</td>
                <td>{df[col].max():,.2f}</td>
                <td>{iqr:,.2f}</td>
            </tr>""")
        outlier_section = f"""<h2>Outlier Analysis <span style="font-size:.8rem;font-weight:400;color:var(--muted)">(IQR method)</span></h2>
        <div class="card">
        <table class="outlier-table">
        <thead><tr><th>Column</th><th>Outliers</th><th>Min</th><th>Q1</th><th>Median</th><th>Q3</th><th>Max</th><th>IQR</th></tr></thead>
        <tbody>{"".join(rows)}</tbody></table></div>"""

    # ── Time series ─────────────────────────────────────────────────────
    ts_section = ""
    if date_col and num_cols:
        img = chart_timeseries(df, date_col, num_cols[0])
        if img:
            ts_section = f'<h2>Time Series — {num_cols[0]} by {date_col}</h2><div class="card"><img src="{img}" alt="timeseries"></div>'

    # ── Category charts ─────────────────────────────────────────────────
    cat_section = ""
    if cat_cols:
        cat_section = '<h2>Top Categories</h2><div class="grid-2">'
        for col in cat_cols[:4]:
            img = chart_top_categories(df, col)
            cat_section += f'<div class="card"><img src="{img}" alt="cat {col}"></div>'
        cat_section += "</div>"

    # ── Data preview ────────────────────────────────────────────────────
    preview = df.head(50)
    data_headers = "".join(f"<th>{c}</th>" for c in preview.columns)
    data_rows = ""
    for _, row in preview.iterrows():
        data_rows += "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>\n"

    return HTML_TEMPLATE.format(
        title=title,
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"),
        source=source,
        row_count=len(df),
        col_count=len(df.columns),
        kpi_cards=kpi_cards,
        col_rows=col_rows,
        dist_section=dist_section,
        corr_section=corr_section,
        outlier_section=outlier_section,
        ts_section=ts_section,
        cat_section=cat_section,
        data_headers=data_headers,
        data_rows=data_rows,
    )


# ── CLI ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Automated MIS Report Generator")
    parser.add_argument("--input",  required=True, help="Path to input CSV file")
    parser.add_argument("--output", required=True, help="Path for output HTML report")
    parser.add_argument("--title",  default=None,  help="Report title (default: filename)")
    parser.add_argument("--sep",    default=",",   help="CSV separator (default: comma)")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: file not found — {args.input}")
        sys.exit(1)

    print(f"Loading {input_path.name}...")
    df = pd.read_csv(input_path, sep=args.sep)
    print(f"  {len(df):,} rows · {len(df.columns)} columns")

    title = args.title or f"Report — {input_path.stem}"
    print(f"Building report: {title}")

    html = build_report(df, title=title, source=input_path.name)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")

    size_kb = output_path.stat().st_size / 1024
    print(f"Done → {output_path} ({size_kb:.0f} KB, self-contained HTML)")


if __name__ == "__main__":
    main()
