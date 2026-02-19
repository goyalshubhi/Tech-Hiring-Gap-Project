# load_historical.py
# Download the lukebarousse/data_jobs dataset from HuggingFace.
# Sample 12,000 rows stratified by role so all job types are represented.
#
# Run: python src/load_historical.py
# Output: data/raw/jobs_historical.csv

import pandas as pd
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import RAW_HISTORICAL_PATH

SAMPLE_SIZE = 12000
RANDOM_SEED = 42


def download_dataset():
    print("Downloading lukebarousse/data_jobs from HuggingFace...")

    try:
        from datasets import load_dataset
        ds = load_dataset("lukebarousse/data_jobs", split="train")
        df = ds.to_pandas()
        print(f"Downloaded {len(df):,} rows")
        return df

    except ImportError:
        print("datasets library not found. Run: pip install datasets")
        print("Falling back to direct parquet download...")
        return download_parquet_directly()


def download_parquet_directly():
    import requests
    import io

    # HuggingFace hosts parquet versions of all datasets — no library needed
    url = (
        "https://huggingface.co/datasets/lukebarousse/data_jobs/"
        "resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet"
    )
    print("Downloading parquet file...")
    response = requests.get(url, timeout=120)
    df = pd.read_parquet(io.BytesIO(response.content))
    print(f"Downloaded {len(df):,} rows")
    return df


def sample_by_role(df, n):
    # Sample proportionally from each role type.
    # If Data Engineers are 30% of the full dataset, they're 30% of our sample.
    # This avoids one role type dominating the analysis.

    role_col = "job_title_short"

    if role_col not in df.columns:
        # No role column — just take a flat random sample
        return df.sample(n=min(n, len(df)), random_state=RANDOM_SEED)

    parts = []
    for role in df[role_col].unique():
        role_rows  = df[df[role_col] == role]
        role_share = len(role_rows) / len(df)
        role_n     = max(1, int(n * role_share))
        role_n     = min(role_n, len(role_rows))   # can't sample more than we have

        role_sample = role_rows.sample(n=role_n, random_state=RANDOM_SEED)
        parts.append(role_sample)

    sampled = pd.concat(parts, ignore_index=True)

    # Rounding can leave us a few rows short of n — top up with random rows
    if len(sampled) < n:
        already_picked = set(sampled.index)
        leftover = df[~df.index.isin(already_picked)]
        shortfall = n - len(sampled)
        extra = leftover.sample(n=min(shortfall, len(leftover)), random_state=RANDOM_SEED)
        sampled = pd.concat([sampled, extra], ignore_index=True)

    # Shuffle so rows aren't grouped by role
    sampled = sampled.sample(frac=1, random_state=RANDOM_SEED).reset_index(drop=True)
    return sampled


def rename_columns(df):
    # The HuggingFace dataset uses long descriptive column names.
    # We rename to shorter names that match our project schema.

    renames = {
        "job_title":          "title",
        "job_title_short":    "role_category",
        "company_name":       "company",
        "job_location":       "location",
        "job_posted_date":    "date",
        "salary_year_avg":    "salary_mid",
        "job_skills":         "tags",
        "job_country":        "country",
    }

    # Only rename columns that actually exist in this version of the dataset
    for old_name, new_name in renames.items():
        if old_name in df.columns:
            df = df.rename(columns={old_name: new_name})

    # Add columns our pipeline expects but this dataset doesn't have
    df["salary_min"]  = None
    df["salary_max"]  = None
    df["salary_raw"]  = ""
    df["description"] = ""
    df["source"]      = "huggingface"
    df["id"]          = "hf_" + df.index.astype(str)

    # Keep only the columns our pipeline uses
    columns_to_keep = [
        "id", "title", "company", "tags",
        "salary_min", "salary_max", "salary_mid", "salary_raw",
        "date", "description", "location", "source",
    ]
    existing_columns = [c for c in columns_to_keep if c in df.columns]
    df = df[existing_columns]

    return df


def run():
    # Don't re-download if we already have the file
    if os.path.exists(RAW_HISTORICAL_PATH):
        df = pd.read_csv(RAW_HISTORICAL_PATH)
        print(f"File already exists: {RAW_HISTORICAL_PATH} ({len(df):,} rows)")
        return df

    df_full    = download_dataset()
    df_sample  = sample_by_role(df_full, SAMPLE_SIZE)
    df_renamed = rename_columns(df_sample)

    print(f"\nSample: {len(df_renamed):,} rows")
    print(f"Salary coverage: {df_renamed['salary_mid'].notna().mean():.1%}")

    os.makedirs(os.path.dirname(RAW_HISTORICAL_PATH), exist_ok=True)
    df_renamed.to_csv(RAW_HISTORICAL_PATH, index=False)
    print(f"Saved to {RAW_HISTORICAL_PATH}")

    return df_renamed


if __name__ == "__main__":
    run()
