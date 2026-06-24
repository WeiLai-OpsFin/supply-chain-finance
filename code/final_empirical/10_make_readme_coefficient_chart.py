from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results" / "final_empirical" / "final_regression_key_summary.csv"
FIGURE_DIR = ROOT / "docs" / "figures"
FIGURE_PATH = FIGURE_DIR / "key_coefficients.png"


PLOT_MODELS = [
    ("M05", "Greenwashing"),
    ("M07", "Green talk"),
    ("M08", "Green action"),
]


def main() -> None:
    summary = pd.read_csv(RESULT_PATH)
    rows = []
    for model, display_label in PLOT_MODELS:
        hit = summary[(summary["model"] == model) & (summary["term"] == "L1_Digital_SCF")]
        if hit.empty:
            raise ValueError(f"Missing coefficient for {model} / L1_Digital_SCF")
        row = hit.iloc[0].copy()
        row["display_label"] = display_label
        rows.append(row)

    plot_df = pd.DataFrame(rows)
    plot_df["coef"] = pd.to_numeric(plot_df["coef"], errors="coerce")
    plot_df["se_cluster_firm"] = pd.to_numeric(plot_df["se_cluster_firm"], errors="coerce")
    plot_df["stars"] = plot_df["stars"].fillna("")
    plot_df["ci_low"] = plot_df["coef"] - 1.96 * plot_df["se_cluster_firm"]
    plot_df["ci_high"] = plot_df["coef"] + 1.96 * plot_df["se_cluster_firm"]

    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    y_positions = list(range(len(plot_df)))
    colors = ["#2f6f9f" if row.stars else "#6b7280" for row in plot_df.itertuples()]

    ax.axvline(0, color="#111827", linewidth=1.0, alpha=0.8)
    for idx, row in enumerate(plot_df.itertuples()):
        ax.plot([row.ci_low, row.ci_high], [idx, idx], color=colors[idx], linewidth=2.2)
        ax.scatter(row.coef, idx, s=70, color=colors[idx], zorder=3)
        stars = row.stars if isinstance(row.stars, str) else ""
        label = f"{row.coef:.3f}{stars}"
        ax.text(row.ci_high + 0.012, idx, label, va="center", fontsize=10, color="#111827")

    ax.set_yticks(y_positions)
    ax.set_yticklabels(plot_df["display_label"])
    ax.invert_yaxis()
    ax.set_xlabel("Coefficient on lagged Digital_SCF")
    ax.set_title("Key coefficients from fixed-effect regressions", loc="left", fontsize=15, pad=14)
    ax.set_xlim(min(-0.32, float(plot_df["ci_low"].min()) - 0.04), max(0.18, float(plot_df["ci_high"].max()) + 0.08))
    ax.grid(axis="x", color="#d1d5db", linewidth=0.8, alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#9ca3af")
    ax.spines["bottom"].set_color("#9ca3af")
    ax.tick_params(axis="both", labelsize=10)
    fig.text(
        0.125,
        0.02,
        "Firm and year fixed effects; firm-clustered standard errors; bars show 95% confidence intervals.",
        ha="left",
        va="bottom",
        fontsize=9,
        color="#374151",
    )

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=[0, 0.06, 1, 1])
    fig.savefig(FIGURE_PATH, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Wrote {FIGURE_PATH}")


if __name__ == "__main__":
    main()
