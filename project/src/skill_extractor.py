# skill_extractor.py
# Find skills in job text and label each job with a seniority level.
# Plain string matching — no ML, no NLP libraries.

import pandas as pd
import re
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import SKILLS, SENIORITY_KEYWORDS


def find_skills_in_text(text):
    # Look for each skill keyword in a block of text.
    # Word boundaries (\b) stop "java" from matching inside "javascript".
    text  = str(text).lower()
    found = []

    for skill in SKILLS:
        if " " in skill:
            # Multi-word skills like "machine learning" — plain substring check is fine
            if skill in text:
                found.append(skill)
        else:
            # Single-word skills — word boundary prevents "r" matching in "react"
            pattern = r"\b" + re.escape(skill) + r"\b"
            if re.search(pattern, text):
                found.append(skill)

    return found


def add_skill_columns(df):
    # For each job, combine tags + title + description into one text block,
    # then check which of our tracked skills appear in it.
    print("Extracting skills from each job...")

    skills_found_list = []
    skill_count_list  = []

    for i, row in df.iterrows():
        tags        = str(row.get("tags", ""))
        title       = str(row.get("title", ""))
        description = str(row.get("description", ""))
        text        = tags + " " + title + " " + description

        found = find_skills_in_text(text)
        skills_found_list.append(found)
        skill_count_list.append(len(found))

    df["skills_found"] = skills_found_list
    df["skill_count"]  = skill_count_list

    # Add one binary column per skill: 1 if mentioned in this job, 0 if not
    for skill in SKILLS:
        col_name     = "skill_" + skill.replace(" ", "_")
        binary_col   = []

        for skills_in_this_job in df["skills_found"]:
            if skill in skills_in_this_job:
                binary_col.append(1)
            else:
                binary_col.append(0)

        df[col_name] = binary_col

    jobs_with_skills = 0
    for count in df["skill_count"]:
        if count > 0:
            jobs_with_skills += 1

    print(f"  Jobs with at least 1 skill matched: {jobs_with_skills} / {len(df)}")
    print(f"  Average skills per job: {df['skill_count'].mean():.1f}")

    return df


def get_seniority(title):
    # Check the job title for seniority keywords.
    # We check manager first so "Senior Manager" → "manager", not "senior".
    title_lower = str(title).lower()

    for level in ["manager", "senior", "mid", "junior", "intern"]:
        for keyword in SENIORITY_KEYWORDS[level]:
            if keyword in title_lower:
                return level

    return "unknown"


def add_seniority_column(df):
    seniority_list = []
    for title in df["title"]:
        seniority_list.append(get_seniority(title))

    df["seniority"] = seniority_list

    print("Seniority distribution:")
    print(df["seniority"].value_counts().to_string())

    return df


def get_skill_demand(df):
    # Count how many jobs mention each skill — this is our demand metric.
    total_jobs = len(df)
    rows = []

    for skill in SKILLS:
        col = "skill_" + skill.replace(" ", "_")
        if col not in df.columns:
            continue

        count = int(df[col].sum())
        pct   = round(count / total_jobs * 100, 1)

        rows.append({
            "skill":        skill,
            "demand_count": count,
            "demand_pct":   pct,
        })

    demand_df = pd.DataFrame(rows)
    demand_df = demand_df.sort_values("demand_count", ascending=False).reset_index(drop=True)

    return demand_df


def get_cooccurrence_matrix(df):
    # Build a matrix showing how often each pair of skills appears together in the same job.
    # Cell [A, B] = number of jobs that mention both skill A and skill B.
    # We use matrix multiplication as a shortcut: binary.T @ binary does this in one step.

    skill_cols = []
    for skill in SKILLS:
        col = "skill_" + skill.replace(" ", "_")
        if col in df.columns:
            skill_cols.append(col)

    binary_matrix = df[skill_cols].values

    # Each row is a job, each column is a skill (1 or 0).
    # Transposing and multiplying gives us co-occurrence counts.
    cooc = binary_matrix.T @ binary_matrix

    # Use readable skill names as axis labels
    labels = []
    for col in skill_cols:
        label = col.replace("skill_", "").replace("_", " ")
        labels.append(label)

    cooc_df = pd.DataFrame(cooc, index=labels, columns=labels)

    return cooc_df
