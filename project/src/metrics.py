# metrics.py
# Compute gap scores, salary premiums, HPI rankings, and quadrant labels.
# Every function takes a DataFrame, does one thing, returns a DataFrame.

import pandas as pd
import numpy as np
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import HPI_WEIGHTS


def minmax_scale(series):
    # Rescale a column to [0, 1].
    # Formula: (value - min) / (max - min)
    # We need this so salary and demand counts are on the same scale
    # before adding them together in the HPI formula.
    col_min = series.min()
    col_max = series.max()

    if col_max == col_min:
        # All values are the same — return 0.5 for everyone
        return pd.Series(0.5, index=series.index)

    scaled = (series - col_min) / (col_max - col_min)
    return scaled


def compute_gap(demand_df, supply_df):
    # Merge demand counts (from job postings) with supply counts (from StackOverflow).
    # Compute gap_score = demand_norm - supply_norm.
    #
    # Positive = demand exceeds supply = hard to hire for.
    # Negative = supply exceeds demand = saturated market.

    df = demand_df.merge(
        supply_df[["skill", "questions", "followers"]],
        on="skill",
        how="left",   # keep all demand skills even if SO data is missing
    )

    df["questions"] = df["questions"].fillna(0)
    df["followers"] = df["followers"].fillna(0)

    df["demand_norm"] = minmax_scale(df["demand_count"])
    df["supply_norm"] = minmax_scale(df["questions"])

    df["gap_score"] = df["demand_norm"] - df["supply_norm"]
    df["gap_norm"]  = minmax_scale(df["gap_score"])

    return df


def compute_salary_premium(jobs_df, gap_df):
    # For each skill, find average salary of jobs that require it.
    # Subtract overall average salary to get the premium.
    # Positive premium = that skill pays above average.

    if "salary_mid" not in jobs_df.columns:
        print("  No salary_mid column — skipping salary premium")
        gap_df["avg_salary"]          = np.nan
        gap_df["salary_premium"]      = np.nan
        gap_df["salary_premium_norm"] = 0.0
        return gap_df

    has_salary = jobs_df["salary_mid"].notna().sum()
    if has_salary < 10:
        print("  Not enough salary data — skipping salary premium")
        gap_df["avg_salary"]          = np.nan
        gap_df["salary_premium"]      = np.nan
        gap_df["salary_premium_norm"] = 0.0
        return gap_df

    overall_avg = jobs_df["salary_mid"].mean()
    print(f"  Overall average salary: ${overall_avg:,.0f}")

    rows = []
    for skill in gap_df["skill"]:
        col = "skill_" + skill.replace(" ", "_")

        if col not in jobs_df.columns:
            rows.append({"skill": skill, "avg_salary": np.nan})
            continue

        # Only look at jobs that mention this skill AND have salary data
        has_this_skill  = jobs_df[col] == 1
        has_salary_data = jobs_df["salary_mid"].notna()
        relevant_jobs   = jobs_df[has_this_skill & has_salary_data]

        if len(relevant_jobs) == 0:
            rows.append({"skill": skill, "avg_salary": np.nan})
        else:
            skill_avg = relevant_jobs["salary_mid"].mean()
            rows.append({"skill": skill, "avg_salary": skill_avg})

    salary_df = pd.DataFrame(rows)
    salary_df["salary_premium"] = salary_df["avg_salary"] - overall_avg

    df = gap_df.merge(salary_df, on="skill", how="left")

    if df["salary_premium"].notna().sum() > 0:
        df["salary_premium_norm"] = minmax_scale(df["salary_premium"])
    else:
        df["salary_premium_norm"] = 0.0

    return df


def compute_hpi(df, weights=None):
    # Hiring Priority Index = weighted sum of three normalized scores.
    # Default: demand 50%, gap 30%, salary 20%.
    #
    # We fill NaN with 0 so a skill with no salary data
    # still gets credit for its demand and gap scores.

    if weights is None:
        weights = HPI_WEIGHTS

    demand_score = df["demand_norm"].fillna(0)
    gap_score    = df["gap_norm"].fillna(0)
    salary_score = df["salary_premium_norm"].fillna(0)

    df["hpi"] = (
        weights["demand"] * demand_score +
        weights["gap"]    * gap_score    +
        weights["salary"] * salary_score
    )

    df = df.sort_values("hpi", ascending=False).reset_index(drop=True)
    df["hpi_rank"] = range(1, len(df) + 1)

    return df


def add_quadrant(df):
    # Classify each skill into one of four market positions.
    # We split on the median — above median is "high", below is "low".
    #
    # Shortage  = high demand, low supply  → hardest to hire, act now
    # Balanced  = high demand, high supply → healthy market
    # Saturated = low demand, high supply  → oversupplied
    # Niche     = low demand, low supply   → emerging or fading

    demand_median = df["demand_norm"].median()
    supply_median = df["supply_norm"].median()

    quadrants = []
    for i, row in df.iterrows():
        high_demand = row["demand_norm"] >= demand_median
        high_supply = row["supply_norm"] >= supply_median

        if high_demand and not high_supply:
            quadrants.append("Shortage")
        elif high_demand and high_supply:
            quadrants.append("Balanced")
        elif not high_demand and high_supply:
            quadrants.append("Saturated")
        else:
            quadrants.append("Niche")

    df["quadrant"] = quadrants

    print("Quadrant breakdown:")
    print(df["quadrant"].value_counts().to_string())

    return df


def sensitivity_analysis(gap_df):
    # Re-run HPI with four different weight configurations.
    # If a skill ranks highly in all configs, that finding is robust.
    # If its rank changes a lot, our conclusion depends heavily on our assumptions.

    configs = {
        "Default (0.5/0.3/0.2)":     {"demand": 0.5, "gap": 0.3, "salary": 0.2},
        "Demand-heavy (0.7/0.2/0.1)": {"demand": 0.7, "gap": 0.2, "salary": 0.1},
        "Gap-heavy (0.3/0.6/0.1)":    {"demand": 0.3, "gap": 0.6, "salary": 0.1},
        "Salary-heavy (0.3/0.2/0.5)": {"demand": 0.3, "gap": 0.2, "salary": 0.5},
    }

    # Start with just the skill column, then add one rank column per config
    result_df = gap_df[["skill"]].copy()

    for config_name, weights in configs.items():
        ranked = compute_hpi(gap_df.copy(), weights=weights)

        # Build a lookup: skill name → rank in this config
        rank_lookup = {}
        for i, row in ranked.iterrows():
            rank_lookup[row["skill"]] = row["hpi_rank"]

        # Fill in the rank for each skill
        ranks_for_this_config = []
        for skill in result_df["skill"]:
            ranks_for_this_config.append(rank_lookup.get(skill, None))

        result_df[config_name] = ranks_for_this_config

    return result_df
