# merge_datasets.py
# Combine historical data (12k rows, HuggingFace) with fresh scraped data (~1k rows).
#
# The two sources have different formats that we align before cleaning:
#   HuggingFace tags: "['python', 'sql', 'aws']"  — string that looks like a list
#   Fresh scrape tags: "python, sql, aws"          — plain comma string
#   HuggingFace dates: "2023-06-16 13:44:15"       — datetime with time
#   Fresh scrape dates: "2024-01-15"               — date only
#
# Run: python src/merge_datasets.py
# Output: data/raw/jobs_merged_raw.csv

import pandas as pd
import ast
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import RAW_HISTORICAL_PATH, RAW_JOBS_PATH, RAW_MERGED_PATH


def normalize_tags(tags_value):
    # HuggingFace stores tags as "['python', 'sql', 'aws']" — a string that looks like a list.
    # We need to turn that into "python, sql, aws" to match the fresh scrape format.

    if pd.isna(tags_value):
        return ""

    text = str(tags_value).strip()

    if text == "" or text == "nan":
        return ""

    if text.startswith("["):
        # Parse it as a Python literal, then rejoin as a comma string
        try:
            parsed_list = ast.literal_eval(text)
            clean_tags  = []
            for tag in parsed_list:
                clean_tags.append(str(tag).lower().strip())
            return ", ".join(clean_tags)
        except:
            return ""

    # Already a comma string — just lowercase it
    return text.lower().strip()


def normalize_date(date_value):
    # Both sources should end up as YYYY-MM-DD.
    # pd.to_datetime handles any format; we then just take the date part.
    parsed = pd.to_datetime(date_value, errors="coerce")
    if pd.isna(parsed):
        return "unknown"
    return parsed.strftime("%Y-%m-%d")


def run():
    print("Loading datasets...")

    df_hist  = pd.read_csv(RAW_HISTORICAL_PATH)
    df_fresh = pd.read_csv(RAW_JOBS_PATH)

    print(f"  Historical: {len(df_hist):,} rows")
    print(f"  Fresh scrape: {len(df_fresh):,} rows")

    df = pd.concat([df_hist, df_fresh], ignore_index=True)
    print(f"\nCombined: {len(df):,} rows")

    # Fix tags format — both sources end up as "python, sql, aws"
    print("Normalizing tags...")
    df["tags"] = df["tags"].apply(normalize_tags)

    # Fix date format — both sources end up as "2024-01-15"
    print("Normalizing dates...")
    df["date"] = df["date"].apply(normalize_date)

    # Remove duplicates that appear in both datasets
    before        = len(df)
    title_lower   = df["title"].str.lower().str.strip().fillna("")
    company_lower = df["company"].str.lower().str.strip().fillna("")
    duplicate_key = title_lower + "|" + company_lower
    is_duplicate  = duplicate_key.duplicated(keep="first")
    df = df[~is_duplicate].reset_index(drop=True)
    print(f"Removed {before - len(df)} duplicates across datasets")

    print(f"\nFinal shape: {df.shape}")
    print(f"\nSource breakdown:")
    print(df["source"].value_counts().to_string())
    print(f"\nDate range: {df['date'].min()} to {df['date'].max()}")
    print(f"Salary coverage: {df['salary_mid'].notna().mean():.1%}")

    os.makedirs(os.path.dirname(RAW_MERGED_PATH), exist_ok=True)
    df.to_csv(RAW_MERGED_PATH, index=False)
    print(f"\nSaved to {RAW_MERGED_PATH}")

    return df


if __name__ == "__main__":
    run()
