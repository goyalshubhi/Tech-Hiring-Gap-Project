# scraper_jobs.py
# Fetch fresh job postings from five public sources.
# Actual yield: ~167 jobs total (free boards cap listings and fluctuate daily).
# The historical 12k carries the analysis — fresh scrape demonstrates live scraping.
#   1. RemoteOK   — public JSON API
#   2. Remotive   — public JSON API
#   3. The Muse   — public JSON API
#   4. Jobicy     — public JSON API
#   5. Python.org — HTML scrape (BeautifulSoup)
#
# Sources evaluated but rejected:
#   Wellfound (AngelList) — login required since 2022, no public API
#   WeWorkRemotely        — moved to JS rendering, BeautifulSoup gets empty page
#   GitHub Jobs           — shut down 2021
#
# Run: python src/scraper_jobs.py
# Output: data/raw/jobs_raw.csv

import requests
import time
import pandas as pd
from bs4 import BeautifulSoup
from datetime import datetime
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import HEADERS, DELAY_SECONDS, RAW_JOBS_PATH


# ── Source 1: RemoteOK ─────────────────────────────────────────────────

def scrape_remoteok():
    print("Fetching RemoteOK API...")

    response = requests.get("https://remoteok.com/api", headers=HEADERS, timeout=15)
    data = response.json()

    # Index 0 is a legal notice — skip any item without "position"
    rows = []
    for item in data:
        if "position" not in item:
            continue

        # Date comes as an epoch timestamp — convert to readable string
        epoch = item.get("date", 0)
        try:
            date_str = datetime.fromtimestamp(int(epoch)).strftime("%Y-%m-%d")
        except:
            date_str = ""

        tags_list = item.get("tags", [])
        tags_str  = ", ".join(tags_list)

        rows.append({
            "id":          str(item.get("id", "")),
            "title":       item.get("position", ""),
            "company":     item.get("company", ""),
            "tags":        tags_str,
            "salary_min":  item.get("salary_min", None),
            "salary_max":  item.get("salary_max", None),
            "salary_raw":  "",
            "date":        date_str,
            "description": item.get("description", ""),
            "location":    "Remote",
            "source":      "remoteok",
        })

    df = pd.DataFrame(rows)
    print(f"  RemoteOK: {len(df)} jobs")
    return df


# ── Source 2: Remotive ─────────────────────────────────────────────────
# Board volume fluctuates — sometimes 18 jobs, sometimes 300.
# No category filter — pull everything available in one request.

def scrape_remotive():
    print("Fetching Remotive API...")

    response = requests.get(
        "https://remotive.com/api/remote-jobs",
        params={"limit": 500},
        headers=HEADERS,
        timeout=15,
    )
    data = response.json()
    jobs = data.get("jobs", [])

    rows = []
    for job in jobs:
        tags_list = job.get("tags", [])
        tags_str  = ", ".join(tags_list)

        date_full = job.get("publication_date", "")
        date_str  = date_full[:10]

        # Salary is freetext like "$80k - $120,000" — messy on purpose
        # Stored in salary_raw, parsed in cleaning step
        rows.append({
            "id":          "remotive_" + str(job.get("id", "")),
            "title":       job.get("title", ""),
            "company":     job.get("company_name", ""),
            "tags":        tags_str,
            "salary_min":  None,
            "salary_max":  None,
            "salary_raw":  job.get("salary", ""),
            "date":        date_str,
            "description": job.get("description", ""),
            "location":    job.get("candidate_required_location", "Remote"),
            "source":      "remotive",
        })

    print(f"  Remotive: {len(rows)} jobs (board total: {data.get('job-count', '?')})")
    return pd.DataFrame(rows)


# ── Source 3: The Muse ─────────────────────────────────────────────────
# Free public API, no authentication needed.
# Returns tech job listings with category, location, and company info.

THE_MUSE_CATEGORIES = [
    "Software Engineer",
    "Data Science",
    "DevOps",
    "Product Management",
    "IT",
]

def scrape_the_muse():
    print("Fetching The Muse API...")

    all_rows = []

    for category in THE_MUSE_CATEGORIES:
        time.sleep(1)

        response = requests.get(
            "https://www.themuse.com/api/public/jobs",
            params={"category": category, "page": 0, "api_version": 2},
            headers=HEADERS,
            timeout=15,
        )

        if response.status_code != 200:
            print(f"  The Muse '{category}': failed (status {response.status_code})")
            continue

        data = response.json()
        jobs = data.get("results", [])

        for job in jobs:
            locations    = job.get("locations", [])
            location_str = locations[0].get("name", "Remote") if locations else "Remote"

            company_obj  = job.get("company", {})
            company_name = company_obj.get("name", "")

            pub_date = job.get("publication_date", "")
            date_str = pub_date[:10] if pub_date else ""

            cat_list = job.get("categories", [])
            tags_str = ", ".join(c.get("name", "") for c in cat_list).lower()

            all_rows.append({
                "id":          "muse_" + str(job.get("id", "")),
                "title":       job.get("name", ""),
                "company":     company_name,
                "tags":        tags_str,
                "salary_min":  None,
                "salary_max":  None,
                "salary_raw":  "",
                "date":        date_str,
                "description": job.get("contents", "")[:500],
                "location":    location_str,
                "source":      "themuse",
            })

        print(f"  The Muse '{category}': {len(jobs)} jobs")

    df = pd.DataFrame(all_rows) if all_rows else pd.DataFrame(columns=[
        "id", "title", "company", "tags", "salary_min", "salary_max",
        "salary_raw", "date", "description", "location", "source"
    ])
    print(f"  The Muse total: {len(df)} jobs")
    return df


# ── Source 4: Jobicy ───────────────────────────────────────────────────
# Jobicy is a remote-only job board with a clean free public JSON API.
# One request returns up to 50 jobs — no pagination, no auth needed.
# API docs: https://jobicy.com/?feed=job_feed

def scrape_jobicy():
    print("Fetching Jobicy API...")

    response = requests.get(
        "https://jobicy.com/api/v0/remote-jobs",
        params={"count": 50, "industrySlug": "engineering"},
        headers=HEADERS,
        timeout=15,
    )

    if response.status_code != 200:
        print(f"  Jobicy: request failed (status {response.status_code})")
        return pd.DataFrame(columns=[
            "id", "title", "company", "tags", "salary_min", "salary_max",
            "salary_raw", "date", "description", "location", "source"
        ])

    data  = response.json()
    jobs  = data.get("jobs", [])

    rows = []
    for job in jobs:
        # jobSkills is a comma string already — just lowercase it
        tags_raw = job.get("jobSkills", "") or ""
        tags_str = tags_raw.lower()

        # Salary comes as separate min/max fields — already numeric or empty string
        sal_min_raw = job.get("annualSalaryMin", None)
        sal_max_raw = job.get("annualSalaryMax", None)

        # Only keep salary if it looks like an annual figure
        # Jobicy sometimes returns hourly or monthly rates as small numbers
        sal_min = float(sal_min_raw) if sal_min_raw and float(sal_min_raw) >= 10000 else None
        sal_max = float(sal_max_raw) if sal_max_raw and float(sal_max_raw) >= 10000 else None

        pub_date = job.get("pubDate", "")
        date_str = pub_date[:10] if pub_date else ""

        rows.append({
            "id":          "jobicy_" + str(job.get("id", "")),
            "title":       job.get("jobTitle", ""),
            "company":     job.get("companyName", ""),
            "tags":        tags_str,
            "salary_min":  sal_min,
            "salary_max":  sal_max,
            "salary_raw":  "",
            "date":        date_str,
            "description": job.get("jobExcerpt", ""),
            "location":    job.get("jobGeo", "Remote"),
            "source":      "jobicy",
        })

    df = pd.DataFrame(rows)
    print(f"  Jobicy: {len(df)} jobs")
    return df


# ── Source 5: Python.org Job Board ────────────────────────────────────
# Python.org hosts a public job board — no login, clean HTML, stable structure.
# Only Python-related jobs, which is fine — Python is our highest-demand skill.
# We scrape the listing page and pull title, company, and location.

def scrape_python_jobs():
    print("Scraping Python.org job board...")

    time.sleep(DELAY_SECONDS)

    response = requests.get(
        "https://www.python.org/jobs/",
        headers=HEADERS,
        timeout=15,
    )
    soup = BeautifulSoup(response.text, "html.parser")

    # Python.org job listings sit inside <ol class="list-recent-jobs">
    job_list = soup.find("ol", class_="list-recent-jobs")

    if not job_list:
        print("  Python.org: could not find job list — HTML may have changed")
        return pd.DataFrame(columns=[
            "id", "title", "company", "tags", "salary_min", "salary_max",
            "salary_raw", "date", "description", "location", "source"
        ])

    rows = []
    for li in job_list.find_all("li"):
        # Title is in an <h2> tag inside each list item
        title_el = li.find("h2")
        if not title_el:
            continue

        title = title_el.get_text(strip=True)

        # Company and location are in <span> tags with specific classes
        company_el  = li.find("span", class_="company-name")
        location_el = li.find("span", class_="job-location")

        company  = company_el.get_text(strip=True)  if company_el  else ""
        location = location_el.get_text(strip=True) if location_el else "Remote"

        # Date is in a <time> tag with a datetime attribute
        time_el  = li.find("time")
        date_str = time_el.get("datetime", "")[:10] if time_el else ""

        row_id = "python_" + str(abs(hash(title + company)))

        rows.append({
            "id":          row_id,
            "title":       title,
            "company":     company,
            "tags":        "python",   # all jobs here require python by definition
            "salary_min":  None,
            "salary_max":  None,
            "salary_raw":  "",
            "date":        date_str,
            "description": "",
            "location":    location,
            "source":      "python.org",
        })

    df = pd.DataFrame(rows)
    print(f"  Python.org: {len(df)} jobs")
    return df


# ── Combine and save ───────────────────────────────────────────────────

def run():
    df_remoteok = scrape_remoteok()
    df_remotive = scrape_remotive()
    df_muse     = scrape_the_muse()
    df_jobicy   = scrape_jobicy()
    df_python   = scrape_python_jobs()

    df = pd.concat([df_remoteok, df_remotive, df_muse, df_jobicy, df_python], ignore_index=True)
    print(f"\nTotal before dedup: {len(df)}")

    # Remove the same job appearing across multiple boards
    title_lower   = df["title"].str.lower().str.strip()
    company_lower = df["company"].str.lower().str.strip()
    duplicate_key = title_lower + "|" + company_lower
    is_duplicate  = duplicate_key.duplicated(keep="first")
    df = df[~is_duplicate].reset_index(drop=True)
    print(f"Total after dedup:  {len(df)}")

    print(f"\nSource breakdown:\n{df['source'].value_counts().to_string()}")

    os.makedirs(os.path.dirname(RAW_JOBS_PATH), exist_ok=True)
    df.to_csv(RAW_JOBS_PATH, index=False)
    print(f"\nSaved to {RAW_JOBS_PATH}")
    return df


if __name__ == "__main__":
    run()
