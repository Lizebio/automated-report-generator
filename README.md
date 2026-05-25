# Automated MIS Report Generator 📊

A Python CLI tool that takes any CSV file and generates a polished, self-contained HTML report — complete with KPI cards, distribution charts, correlation heatmap, outlier analysis and a data preview. No server, no dashboard tool, no configuration.

**Stack:** Python · pandas · matplotlib · seaborn

---

## Why I built this

As an MIS Analyst, I spent a lot of time building the same report structure over and over — column summary, key metrics, distributions, outliers — for different datasets. This tool automates exactly that. You give it any CSV, it gives you a professional report in seconds that you can email or drop on SharePoint.

At Grupo Elo, creating a new dataset report for a stakeholder took 2-3 hours. With this tool: 10 seconds.

---

## Usage

```bash
pip install -r requirements.txt

# Generate the sample dataset
python sample_data/generate_sample.py

# Run the report
python src/report.py --input sample_data/sales_data.csv --output sample_output/sales_report.html

# Custom title
python src/report.py --input my_data.csv --output report.html --title "Q1 Sales Report"

# Different separator (e.g. semicolon)
python src/report.py --input export.csv --output report.html --sep ";"
```

Output: a single `.html` file — open in any browser, no internet needed.

---

## What's in the Report

| Section | Description |
|---|---|
| **KPI Cards** | Row count, null count, mean/median of key numeric columns |
| **Column Summary** | Type, non-null count, unique count, min/max/mean per column |
| **Distributions** | Histogram for each numeric column (up to 6) with mean/median markers |
| **Correlation Matrix** | Seaborn heatmap of all numeric column correlations |
| **Outlier Analysis** | IQR-based flagging — count and % of outliers per column |
| **Time Series** | If a date column is detected — plots first numeric column over time |
| **Top Categories** | Bar chart of top 10 values for categorical columns (up to 4) |
| **Data Preview** | First 50 rows formatted as a dark-themed table |

---

## Sample Output

See [`sample_output/sales_report.html`](sample_output/sales_report.html) — generated from a synthetic sales dataset with 500 deals (revenue, discount, region, product, rep, days to close).

---

## Design Decisions

**Why a single HTML file (not PDF)?**  
HTML is self-contained when charts are embedded as base64 — no external files, no fonts to load. It opens in any browser, can be emailed as an attachment, and scales to any screen size. PDF generation requires `weasyprint` or `pdfkit` which need system dependencies that vary by OS. HTML works everywhere with zero setup.

**Why not Jupyter notebook?**  
Notebooks need a Python environment to open. An HTML file needs a browser — which every stakeholder has. The goal is zero friction for the person receiving the report.

**Why matplotlib/seaborn and not Plotly?**  
Plotly charts need JavaScript to run. For a static HTML report, `matplotlib` renders to PNG and embeds as base64 — the file is truly self-contained and works offline.

---

*Built by [Lizebio Junior](https://lizebio.github.io/Portfolio-Lizebio/) · Dublin, Ireland*
