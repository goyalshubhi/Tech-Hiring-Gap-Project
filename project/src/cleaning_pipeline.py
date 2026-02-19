# cleaning_pipeline.py
# One function per cleaning step. Call them in order in notebook 02.
# Nothing is hidden — every transformation is visible and explainable.
#
# Correct cleaning order:
#   1.  profile_data             — understand the raw data before touching it
#   2.  fix_dtypes               — convert columns to correct types
#   3.  clean_text_fields        — lowercase, strip whitespace, remove HTML
#   4.  standardize_formats      — remove special characters, fix punctuation
#   5.  clean_missing_values     — drop/fill based on what each column needs
#   6.  remove_duplicates        — same job on multiple boards
#   7.  parse_salary_to_numeric  — freetext "$80k–$120k" → numeric min/max/mid
#   8.  cap_outliers_iqr         — Winsorize extreme salary values
#   9.  scale_salary             — MinMax salary to [0,1] for HPI model
#   10. validate_clean_data      — check output meets expectations before saving
#   11. generate_report          — write markdown audit log

import pandas as pd
import numpy as np
import re
import os


# ── Step 1: Profile ────────────────────────────────────────────────────

def profile_data(df):
    # Run this before touching anything.
    # Documents what the raw data actually looks like so cleaning decisions
    # are driven by observation, not assumption.

    print("=" * 55)
    print("DATA PROFILE")
    print("=" * 55)

    print(f"\nShape: {df.shape[0]:,} rows × {df.shape[1]} columns")

    print("\n── Data types ──────────────────────────────────────")
    print(df.dtypes.to_string())

    print("\n── Missing values ──────────────────────────────────")
    for col in df.columns:
        n   = df[col].isna().sum()
        pct = n / len(df) * 100
        bar = "█" * int(pct / 5)
        print(f"  {col:25s}  {n:>6} ({pct:4.1f}%)  {bar}")

    print("\n── Numeric column ranges ───────────────────────────")
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    for col in numeric_cols:
        non_null = df[col].dropna()
        if len(non_null) == 0:
            print(f"  {col:25s}  all NaN")
        else:
            print(f"  {col:25s}  min={non_null.min():>12,.0f}  max={non_null.max():>12,.0f}  mean={non_null.mean():>12,.0f}")

    print("\n── Text column samples ─────────────────────────────")
    text_cols = ["title", "tags", "salary_raw", "location"]
    for col in text_cols:
        if col not in df.columns:
            continue
        samples = df[col].dropna().head(3).tolist()
        print(f"\n  {col}:")
        for s in samples:
            print(f"    '{str(s)[:70]}'")

    print("\n── Special characters in tags (sample) ─────────────")
    if "tags" in df.columns:
        # Find tags that contain anything other than letters, numbers, commas, spaces, +, #, .
        has_special = df["tags"].str.contains(r"[^a-zA-Z0-9,\s\+\#\.\-\_]", na=False, regex=True)
        special_samples = df.loc[has_special, "tags"].head(5)
        if len(special_samples) > 0:
            print(f"  Found {has_special.sum()} rows with unusual characters:")
            for val in special_samples:
                print(f"    '{val[:80]}'")
        else:
            print("  No unusual characters found in tags.")

    print("\n── Duplicate check ─────────────────────────────────")
    title_lower   = df["title"].str.lower().str.strip().fillna("")
    company_lower = df["company"].str.lower().str.strip().fillna("")
    duplicate_key = title_lower + "|" + company_lower
    n_dupes       = duplicate_key.duplicated().sum()
    print(f"  Exact title+company duplicates: {n_dupes}")

    print("\n── Source breakdown ────────────────────────────────")
    print(df["source"].value_counts().to_string())

    print("\n" + "=" * 55)

    return df   # returns unchanged — profile is read-only


# ── Step 2: Fix data types ─────────────────────────────────────────────

def fix_dtypes(df):
    # Salary columns come in as strings after reading CSV.
    # pd.to_numeric converts them to numbers.
    # errors="coerce" turns anything unparseable into NaN instead of crashing.
    for col in ["salary_min", "salary_max", "salary_mid"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Make sure text columns are proper strings so .str methods work reliably
    for col in ["title", "company", "tags", "description", "salary_raw"]:
        if col in df.columns:
            df[col] = df[col].astype(str).replace("nan", "")

    return df


# ── Step 3: Clean text fields ──────────────────────────────────────────

def clean_text_fields(df):
    # Lowercase tags so "Python" and "python" count as the same skill
    if "tags" in df.columns:
        df["tags"] = df["tags"].str.lower().str.strip()

    if "title" in df.columns:
        df["title"] = df["title"].str.strip()

    # Remove HTML tags from descriptions — some job boards embed them
    if "description" in df.columns:
        df["description"] = df["description"].str.replace(r"<[^>]+>", " ", regex=True)
        df["description"] = df["description"].str.lower().str.strip()

    return df


# ── Step 4: Standardize formats ────────────────────────────────────────

def standardize_formats(df):
    # Clean up tags and titles so they are consistent across sources.
    # Problems we fix here:
    #   "sql.."        → "sql"       (trailing punctuation)
    #   "python!!!"    → "python"    (repeated punctuation)
    #   "aws  cloud"   → "aws cloud" (extra spaces)
    #   "node.js"      → "node.js"   (keep — this is a real name)
    #   "c++"          → "c++"       (keep — this is a real name)
    #   "react, ,vue"  → "react, vue" (empty items from bad splits)

    if "tags" in df.columns:
        tags = df["tags"].copy()

        # Remove HTML entities like &amp; &nbsp; that survived the HTML strip
        tags = tags.str.replace(r"&[a-z]+;", " ", regex=True)

        # Remove characters that are never part of a real skill name
        # We keep: letters, numbers, spaces, commas, +, #, ., -, _
        # We remove: !, @, $, %, ^, *, (, ), =, [, ], {, }, |, \, /, ?, ", '
        tags = tags.str.replace(r"[!@$%^*\(\)=\[\]{}\|\\/?\"']", "", regex=True)

        # Remove repeated punctuation — "sql.." becomes "sql."
        # then we strip trailing dots, colons, semicolons
        tags = tags.str.replace(r"\.{2,}", ".", regex=True)
        tags = tags.str.replace(r"[\.;:]+$", "", regex=True)

        # Collapse multiple spaces into one
        tags = tags.str.replace(r"\s{2,}", " ", regex=True)

        # Clean up empty items from bad splits like "python, , sql"
        # Split on comma, strip each item, remove empties, rejoin
        cleaned_tags = []
        for tag_str in tags:
            items        = [t.strip() for t in str(tag_str).split(",")]
            non_empty    = [t for t in items if len(t) > 0]
            cleaned_tags.append(", ".join(non_empty))

        df["tags"] = cleaned_tags

    if "title" in df.columns:
        title = df["title"].copy()

        # Remove HTML entities
        title = title.str.replace(r"&[a-z]+;", " ", regex=True)

        # Remove characters that don't belong in a job title
        title = title.str.replace(r"[!@$%^*\[\]{}\|\\?]", "", regex=True)

        # Collapse extra whitespace
        title = title.str.replace(r"\s{2,}", " ", regex=True)
        title = title.str.strip()

        df["title"] = title

    if "company" in df.columns:
        company = df["company"].copy()
        company = company.str.replace(r"&[a-z]+;", " ", regex=True)
        company = company.str.replace(r"\s{2,}", " ", regex=True)
        company = company.str.strip()
        df["company"] = company

    # Show what changed — find rows where tags changed
    return df


# ── Step 5: Handle missing values ──────────────────────────────────────

def clean_missing_values(df):
    # Drop rows with no job title — can't analyze them at all
    before = len(df)
    df = df[df["title"].str.strip() != ""]
    df = df.dropna(subset=["title"])
    print(f"  Dropped {before - len(df)} rows with missing title")

    # Fill text fields with empty string
    # Row is still usable — it just won't match any skills
    for col in ["tags", "description", "salary_raw"]:
        if col in df.columns:
            df[col] = df[col].fillna("").replace("nan", "")

    # Fill company so groupby still works on these rows
    if "company" in df.columns:
        df["company"] = df["company"].fillna("Unknown").replace("nan", "Unknown")

    if "date" in df.columns:
        df["date"] = df["date"].fillna("unknown")

    # Salary range filter — null out values that cannot be annual salaries.
    # The HuggingFace dataset contains some salary_year_avg values below $10,000
    # which are likely data entry errors, hourly rates, or non-USD currencies.
    # We treat these as missing rather than letting them distort the analysis.
    for col in ["salary_min", "salary_max", "salary_mid"]:
        if col not in df.columns:
            continue
        has_value    = df[col].notna()
        below_min    = df[col] < 10000
        above_max    = df[col] > 2000000
        out_of_range = has_value & (below_min | above_max)
        if out_of_range.sum() > 0:
            df.loc[out_of_range, col] = np.nan
            print(f"  '{col}': nulled {out_of_range.sum()} out-of-range values (below $10k or above $2M)")

    # Salary: report coverage but do NOT fill
    # Missing salary is not random — companies that hide salary are systematically different.
    # Imputing would make coverage look better than it actually is.
    for col in ["salary_min", "salary_max", "salary_mid"]:
        if col in df.columns:
            missing_pct = df[col].isna().mean() * 100
            print(f"  '{col}' missing: {missing_pct:.1f}% — left as NaN")

    return df


# ── Step 6: Remove duplicates ──────────────────────────────────────────

def remove_duplicates(df):
    # A job can appear on multiple boards.
    # We treat same title + same company as a duplicate.
    # keep="first" keeps the API row, which comes first and has richer data.
    before = len(df)

    title_lower   = df["title"].str.lower().str.strip()
    company_lower = df["company"].str.lower().str.strip()
    duplicate_key = title_lower + "|" + company_lower
    is_duplicate  = duplicate_key.duplicated(keep="first")

    df = df[~is_duplicate]
    df = df.reset_index(drop=True)

    print(f"  Removed {before - len(df)} duplicates. {len(df)} rows remain.")
    return df


# ── Step 7: Parse salary freetext ──────────────────────────────────────

def extract_salary_numbers(text):
    # Pull numbers out of a salary string like "$80k - $120,000".
    # Returns (min_value, max_value) as floats.
    # Returns (NaN, NaN) if no usable numbers found.
    text = str(text).lower()
    text = text.replace(",", "").replace("$", "")

    matches = re.findall(r"(\d+(?:\.\d+)?)([km]?)", text)

    values = []
    for number_str, suffix in matches:
        value = float(number_str)

        if suffix == "k":
            value = value * 1000
        elif suffix == "m":
            value = value * 1000000

        # Skip small numbers — they're probably years (2023) or noise
        # Anything below $10,000 is likely hourly, monthly, or noise — not an annual salary
        if value >= 10000:
            values.append(value)

    if len(values) == 0:
        return np.nan, np.nan

    return min(values), max(values)


def parse_salary_to_numeric(df):
    # Remotive gives salary as a freetext string like "$80k - $120,000".
    # We parse those strings into salary_min and salary_max.
    # Then we compute salary_mid = midpoint, which is the one column we use in the model.

    if "salary_raw" in df.columns:
        has_raw_text     = df["salary_raw"].str.len() > 2
        salary_min_empty = df["salary_min"].isna()
        rows_to_parse    = has_raw_text & salary_min_empty

        if rows_to_parse.sum() > 0:
            salary_texts = df.loc[rows_to_parse, "salary_raw"]

            parsed_mins = []
            parsed_maxs = []
            for text in salary_texts:
                low, high = extract_salary_numbers(text)
                parsed_mins.append(low)
                parsed_maxs.append(high)

            df.loc[rows_to_parse, "salary_min"] = parsed_mins
            df.loc[rows_to_parse, "salary_max"] = parsed_maxs
            print(f"  Parsed {rows_to_parse.sum()} salary strings")

    # Create salary_mid if it doesn't exist
    if "salary_mid" not in df.columns:
        df["salary_mid"] = np.nan

    # Fill salary_mid from min and max wherever it's still empty
    for i in df.index:
        if pd.notna(df.loc[i, "salary_mid"]):
            continue

        low  = df.loc[i, "salary_min"]
        high = df.loc[i, "salary_max"]

        if pd.notna(low) and pd.notna(high):
            df.loc[i, "salary_mid"] = (low + high) / 2
        elif pd.notna(low):
            df.loc[i, "salary_mid"] = low
        elif pd.notna(high):
            df.loc[i, "salary_mid"] = high

    n   = df["salary_mid"].notna().sum()
    pct = n / len(df) * 100
    note = "LOW — salary analysis will be limited" if pct < 30 else "OK"
    print(f"  salary_mid: {n} rows ({pct:.1f}% coverage). {note}")

    return df


# ── Step 8: Cap outliers ───────────────────────────────────────────────

def cap_outliers_iqr(df, columns=None):
    # IQR capping (Winsorization):
    # Anything outside Q1 - 1.5*IQR or Q3 + 1.5*IQR gets clipped to the fence.
    #
    # We cap instead of delete because a $400k FAANG salary is real data.
    # Deleting it loses information. Capping keeps the row but stops that
    # extreme value from pulling the mean too far.

    if columns is None:
        columns = [c for c in ["salary_min", "salary_max", "salary_mid"] if c in df.columns]

    for col in columns:
        non_null_values = df[col].dropna()

        if len(non_null_values) < 10:
            print(f"  Skipped '{col}': only {len(non_null_values)} values")
            continue

        Q1  = non_null_values.quantile(0.25)
        Q3  = non_null_values.quantile(0.75)
        IQR = Q3 - Q1

        lower_fence = Q1 - 1.5 * IQR
        upper_fence = Q3 + 1.5 * IQR

        n_clipped = ((df[col] < lower_fence) | (df[col] > upper_fence)).sum()
        df[col]   = df[col].clip(lower=lower_fence, upper=upper_fence)

        print(f"  '{col}': clipped {n_clipped} values. Fences: [{lower_fence:,.0f} – {upper_fence:,.0f}]")

    return df


# ── Step 9: Scale salary ───────────────────────────────────────────────

def scale_salary(df):
    # Min-max scaling: map salary to a 0–1 range.
    # Formula: (value - min) / (max - min)
    #
    # The HPI model adds salary score + demand score + gap score.
    # Without scaling, salary ($100,000s) would drown out demand counts (100s).
    # Scaling puts everything on the same 0–1 range so the weights actually matter.

    col = "salary_mid"
    if col not in df.columns or df[col].notna().sum() < 5:
        print("  Skipped salary scaling — not enough data")
        return df

    col_min = df[col].min()
    col_max = df[col].max()

    df["salary_mid_norm"] = (df[col] - col_min) / (col_max - col_min)
    print(f"  salary_mid scaled to [0, 1] → stored in 'salary_mid_norm'")

    return df


# ── Step 10: Validate ──────────────────────────────────────────────────

def validate_clean_data(df):
    # Run checks on the cleaned data before saving.
    # Flags anything suspicious so we catch problems now, not in notebook 05.

    print("Running validation checks...\n")

    issues = []

    # Check 1: no empty titles
    empty_titles = (df["title"].str.strip() == "").sum()
    if empty_titles > 0:
        issues.append(f"  ✗  {empty_titles} rows still have empty titles")
    else:
        print("  ✓  No empty titles")

    # Check 2: salary_mid in a sensible range if it exists
    if "salary_mid" in df.columns:
        has_salary = df["salary_mid"].notna()
        if has_salary.sum() > 0:
            below_threshold = (df.loc[has_salary, "salary_mid"] < 10000).sum()
            above_threshold = (df.loc[has_salary, "salary_mid"] > 1000000).sum()
            if below_threshold > 0:
                issues.append(f"  ✗  {below_threshold} salary_mid values below $10,000 — likely hourly/monthly rates slipping through")
            else:
                print("  ✓  All salary_mid values above $10,000")
            if above_threshold > 0:
                issues.append(f"  ✗  {above_threshold} salary_mid values above $1,000,000 — check outlier capping")
            else:
                print("  ✓  All salary_mid values below $1,000,000")

    # Check 3: salary_mid_norm is between 0 and 1
    if "salary_mid_norm" in df.columns:
        out_of_range = ((df["salary_mid_norm"] < 0) | (df["salary_mid_norm"] > 1)).sum()
        if out_of_range > 0:
            issues.append(f"  ✗  {out_of_range} salary_mid_norm values outside [0, 1]")
        else:
            print("  ✓  salary_mid_norm is within [0, 1]")

    # Check 4: no duplicate title+company pairs remain
    title_lower   = df["title"].str.lower().str.strip()
    company_lower = df["company"].str.lower().str.strip()
    duplicate_key = title_lower + "|" + company_lower
    n_dupes       = duplicate_key.duplicated().sum()
    if n_dupes > 0:
        issues.append(f"  ✗  {n_dupes} duplicate title+company pairs remain")
    else:
        print("  ✓  No duplicate title+company pairs")

    # Check 5: tags are lowercase
    if "tags" in df.columns:
        has_uppercase = df["tags"].str.contains(r"[A-Z]", na=False, regex=True).sum()
        if has_uppercase > 0:
            issues.append(f"  ✗  {has_uppercase} rows still have uppercase tags")
        else:
            print("  ✓  All tags are lowercase")

    # Check 6: no obvious special characters remaining in tags
    if "tags" in df.columns:
        has_special = df["tags"].str.contains(r"[!@$%^*\(\)=\[\]{}\|\\/?\"']", na=False, regex=True).sum()
        if has_special > 0:
            issues.append(f"  ✗  {has_special} rows still have special characters in tags")
        else:
            print("  ✓  No invalid special characters in tags")

    # Check 7: source column present and populated
    if "source" not in df.columns or df["source"].isna().all():
        issues.append("  ✗  source column missing or empty")
    else:
        print(f"  ✓  source column present ({df['source'].nunique()} sources)")

    # Summary
    print()
    if len(issues) == 0:
        print("All checks passed. Data is ready to save.")
    else:
        print(f"{len(issues)} issue(s) found:")
        for issue in issues:
            print(issue)

    return df


# ── Step 11: Generate report ───────────────────────────────────────────

def generate_report(df_before, df_after, path="data/processed/cleaning_report.md"):
    from datetime import datetime

    salary_line = ""
    if "salary_mid" in df_after.columns:
        pct = df_after["salary_mid"].notna().mean()
        salary_line = f"\n- **Salary coverage after cleaning:** {pct:.1%}"

    report = f"""# Data Cleaning Report
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

## Before vs After

| | Before | After |
|--|--|--|
| Rows | {len(df_before):,} | {len(df_after):,} |
| Columns | {df_before.shape[1]} | {df_after.shape[1]} |
| Rows removed | — | {len(df_before) - len(df_after):,} |{salary_line}

## Cleaning Steps and Decisions

| Step | Function | Decision | Reason |
|------|----------|----------|--------|
| 1 | profile_data | Read-only audit | Understand data before touching it |
| 2 | fix_dtypes | salary → float, text → str | CSV reads everything as string |
| 3 | clean_text_fields | Lowercase tags, strip HTML | Normalise before format cleaning |
| 4 | standardize_formats | Remove special chars, fix punctuation | Catch sql.. python!!! type noise |
| 5 | clean_missing_values | Drop no-title rows, fill text, leave salary NaN | Missing salary is not random |
| 6 | remove_duplicates | title+company match, keep first | API rows richer than HTML rows |
| 7 | parse_salary_to_numeric | Freetext → salary_min/max/mid | Remotive gives "$80k–$120k" strings |
| 8 | cap_outliers_iqr | IQR Winsorization | Cap not delete — keeps real data |
| 9 | scale_salary | Manual MinMax [0,1] | Needed for HPI weighted sum |
| 10 | validate_clean_data | 7 automated checks | Catch problems before saving |

## Limitations
- Duplicate detection uses title + company match only. Same job with different wording slips through.
- Salary is sparse on free job boards. Treat salary analysis as directional only.
- Special character cleaning is conservative — valid names like c++ and node.js are preserved.
- StackOverflow question count used as supply proxy — measures ecosystem activity, not hireable talent.
"""

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(report)

    print(f"  Report saved to {path}")
    return report
