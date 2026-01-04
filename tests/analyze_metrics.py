#!/usr/bin/env python3
"""
Create boxplots with summary stats (min, max, mean, median) for metrics from either:
  1) an Excel file (legacy mode), or
  2) all CSV files in a directory (recommended for test exports).

Typical test usage from the tests/ folder (defaults to run_20):
    python analyze_metrics.py --csv-dir exports/run_20
This will read all *.csv (sep=';'), auto-pick the metric column (value or sub_value),
generate boxplots into exports/run_20/boxplots and write exports/run_20/summary.xlsx.

Legacy Excel mode:
    python analyze_metrics.py --excel path/to/file.xlsx [--sheet Sheet1] [--outdir plots]

Requirements:
    pip install pandas matplotlib openpyxl
"""

import argparse
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec


def coerce_numeric(df: pd.DataFrame, col: str) -> pd.Series:
    """Convert a column to numeric, ignoring non-numeric values."""
    if col not in df.columns:
        raise KeyError(f"Column '{col}' not found in the Excel sheet.")
    return pd.to_numeric(df[col], errors="coerce")


def summarize(series: pd.Series) -> dict:
    """Return min, max, mean, median of a numeric Series (ignoring NaN)."""
    s = series.dropna()
    return {
        "count": int(s.shape[0]),
        "min": float(np.min(s)) if len(s) else np.nan,
        "max": float(np.max(s)) if len(s) else np.nan,
        "mean": float(np.mean(s)) if len(s) else np.nan,
        "median": float(np.median(s)) if len(s) else np.nan,
    }


def format_stats_table(ax, stats: dict, decimals: int = 6, frames_total: int | None = None):
    """
    Render a small stats table on the given axis.
    """
    ax.axis("off")

    # Prepare table data
    headers = ["Count", "Frames", "Coverage %", "Min", "Max", "Mean", "Median"]
    coverage = ""
    frames_disp = ""
    if frames_total is not None and frames_total > 0:
        frames_disp = f"{frames_total}"
        coverage_val = (stats["count"] / frames_total) * 100.0
        coverage = f"{coverage_val:.1f}"
    values = [
        f"{stats['count']}",
        frames_disp or "—",
        coverage or "—",
        f"{stats['min']:.{decimals}f}" if np.isfinite(stats['min']) else "—",
        f"{stats['max']:.{decimals}f}" if np.isfinite(stats['max']) else "—",
        f"{stats['mean']:.{decimals}f}" if np.isfinite(stats['mean']) else "—",
        f"{stats['median']:.{decimals}f}" if np.isfinite(stats['median']) else "—",
    ]

    table = ax.table(
        cellText=[values],
        colLabels=headers,
        loc="center",
        cellLoc="center",
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 1.4)


def boxplot_with_stats(series: pd.Series, title: str, outfile: Path, decimals: int = 6, frames_total: int | None = None):
    """
    Create a figure with a boxplot (top) and a stats table (bottom).
    """
    s = series.dropna()
    fig = plt.figure(figsize=(6, 6))
    gs = GridSpec(nrows=3, ncols=1, height_ratios=[2.5, 0.15, 1.0], figure=fig)

    ax_box = fig.add_subplot(gs[0, 0])
    ax_spacer = fig.add_subplot(gs[1, 0])  # thin spacer
    ax_table = fig.add_subplot(gs[2, 0])

    # Boxplot
    if len(s) == 0:
        ax_box.text(0.5, 0.5, "No numeric data", ha="center", va="center", fontsize=12)
        ax_box.set_xticks([])
        ax_box.set_yticks([])
    else:
        ax_box.boxplot(
            [s.values],  # single box
            vert=True,
            showmeans=True,
            meanline=True,
            labels=[title],
        )
        ax_box.set_ylabel(title)

    ax_box.set_title(f"{title} — Boxplot", pad=10)
    ax_spacer.axis("off")

    # Stats
    stats = summarize(series)
    format_stats_table(ax_table, stats, decimals=decimals, frames_total=frames_total)

    outfile.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(outfile, dpi=150)
    plt.close(fig)


def pick_metric_column(df: pd.DataFrame) -> str:
    """Pick 'value' if it has data; otherwise fall back to 'sub_value'."""
    candidates = ["value", "sub_value"]
    for col in candidates:
        if col in df.columns:
            s = pd.to_numeric(df[col], errors="coerce")
            if s.dropna().shape[0] > 0:
                return col
    return "value"


def analyze_csv_file(csv_path: Path, outdir: Path, decimals: int = 6, sep: str = ";") -> dict:
    """
    Read a single CSV and produce two boxplots (metric + processing_time).
    Return a dict with summary stats for Excel aggregation.
    """
    df = pd.read_csv(csv_path, sep=sep)
    metric_col = pick_metric_column(df)
    metric_series = pd.to_numeric(df.get(metric_col, pd.Series(dtype=float)), errors="coerce")
    proc_series = pd.to_numeric(df.get("processing_time", pd.Series(dtype=float)), errors="coerce")
    # Total frames estimated from max frame_number (CSV per frame)
    frames_total = None
    if "frame_number" in df.columns:
        try:
            frames_total = int(pd.to_numeric(df["frame_number"], errors="coerce").max())
        except Exception:
            frames_total = None

    stem = csv_path.stem
    boxplot_with_stats(metric_series, title=f"{stem}.{metric_col}", outfile=outdir / f"{stem}_{metric_col}.png", decimals=decimals, frames_total=frames_total)
    boxplot_with_stats(proc_series, title=f"{stem}.processing_time", outfile=outdir / f"{stem}_processing_time.png", decimals=decimals, frames_total=frames_total)

    return {
        "file": stem,
        "metric_column": metric_col,
        "frames_total": frames_total if frames_total is not None else np.nan,
        **{f"metric_{k}": v for k, v in summarize(metric_series).items()},
        **{f"processing_time_{k}": v for k, v in summarize(proc_series).items()},
    }


def main():
    parser = argparse.ArgumentParser()
    # CSV directory mode (preferred for runs)
    parser.add_argument("--csv-dir", default="exports/run_20", help="Directory with CSV files (default: exports/run_20)")
    # Excel mode (legacy)
    parser.add_argument("--excel", help="Path to the Excel file")
    parser.add_argument("--sheet", default=None, help="Sheet name (default: first sheet)")
    parser.add_argument("--outdir", help="Output directory for PNGs (default: <csv-dir>/boxplots or ./plots in Excel mode)")
    parser.add_argument("--decimals", type=int, default=6, help="Number of decimals to show in the stats table")
    parser.add_argument("--sep", default=";", help="CSV separator (default: ';')")
    args = parser.parse_args()

    # CSV directory workflow
    if args.csv_dir:
        csv_dir = Path(args.csv_dir)
        if not csv_dir.exists() or not csv_dir.is_dir():
            raise FileNotFoundError(f"CSV directory not found: {csv_dir}")
        outdir = Path(args.outdir) if args.outdir else (csv_dir / "boxplots")
        outdir.mkdir(parents=True, exist_ok=True)

        summaries = []
        for csv_file in sorted(csv_dir.glob("*.csv")):
            try:
                summaries.append(analyze_csv_file(csv_file, outdir=outdir, decimals=args.decimals, sep=args.sep))
            except Exception as e:
                print(f"[WARN] Failed to analyze {csv_file.name}: {e}")

        if summaries:
            df_summary = pd.DataFrame(summaries)
            excel_out = csv_dir / "summary.xlsx"
            with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
                df_summary.to_excel(writer, index=False, sheet_name="summary")
            print(f"Saved summary to: {excel_out.resolve()}")

        print(f"Saved plots to: {outdir.resolve()}")
        for csv_file in sorted(csv_dir.glob('*.csv')):
            stem = csv_file.stem
            print(f" - {stem}_<metric>.png and {stem}_processing_time.png")
        return

    # Legacy Excel workflow
    if not args.excel:
        raise SystemExit("Either --csv-dir (preferred) or --excel must be specified.")

    excel_path = Path(args.excel)
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    df = pd.read_excel(excel_path, sheet_name=args.sheet)
    value_series = coerce_numeric(df, "value")
    proc_series = coerce_numeric(df, "processing_time")

    outdir = Path(args.outdir) if args.outdir else Path("plots")
    outdir.mkdir(parents=True, exist_ok=True)

    boxplot_with_stats(value_series, title="value", outfile=outdir / "boxplot_value.png", decimals=args.decimals)
    boxplot_with_stats(proc_series, title="processing_time", outfile=outdir / "boxplot_processing_time.png", decimals=args.decimals)

    print(f"Saved plots to: {outdir.resolve()}")
    print(" - boxplot_value.png")
    print(" - boxplot_processing_time.png")


if __name__ == "__main__":
    main()
