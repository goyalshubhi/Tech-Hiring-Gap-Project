# scraper_supply.py
# Scrape StackOverflow tag pages to get a "supply" proxy for each skill.
# More SO questions = larger developer community for that skill.
#
# This is a proxy — not perfect, but publicly available and consistent.
# Limitation: question count measures ecosystem activity, not hireable talent.
#
# Run: python src/scraper_supply.py
# Output: data/raw/supply_raw.csv

import requests
import time
import re
import pandas as pd
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from constants import HEADERS, DELAY_SECONDS, SKILL_TO_SO_TAG, RAW_SUPPLY_PATH


def get_so_stats(skill, so_tag):
    # Wait between requests so we don't get blocked
    time.sleep(DELAY_SECONDS)

    url = f"https://stackoverflow.com/tags/{so_tag}/info"
    response = requests.get(url, headers=HEADERS, timeout=15)
    page_text = response.text

    # Pull question count from the page text using regex
    # The page usually says something like "1,234,567 questions tagged"
    questions = None
    q_match = re.search(r"([\d,]+)\s+question", page_text, re.IGNORECASE)
    if q_match:
        number_str = q_match.group(1).replace(",", "")
        questions = int(number_str)

    # Pull follower count the same way
    followers = None
    f_match = re.search(r"([\d,]+)\s+follower", page_text, re.IGNORECASE)
    if f_match:
        number_str = f_match.group(1).replace(",", "")
        followers = int(number_str)

    status = "ok" if questions else "parse_failed"
    print(f"  {skill:20s} questions: {str(questions):>12}  followers: {str(followers):>10}  [{status}]")

    return {
        "skill":      skill,
        "so_tag":     so_tag,
        "questions":  questions,
        "followers":  followers,
        "status":     status,
    }


def run():
    print(f"Scraping {len(SKILL_TO_SO_TAG)} StackOverflow tag pages...")
    print(f"Estimated time: ~{len(SKILL_TO_SO_TAG) * DELAY_SECONDS} seconds\n")

    rows = []
    for skill, so_tag in SKILL_TO_SO_TAG.items():
        row = get_so_stats(skill, so_tag)
        rows.append(row)

    df = pd.DataFrame(rows)

    success_rate = (df["status"] == "ok").mean()
    print(f"\nSuccess rate: {success_rate:.0%}")
    print(f"Skills with missing data: {df['questions'].isna().sum()}")

    os.makedirs(os.path.dirname(RAW_SUPPLY_PATH), exist_ok=True)
    df.to_csv(RAW_SUPPLY_PATH, index=False)
    print(f"\nSaved to {RAW_SUPPLY_PATH}")
    return df


if __name__ == "__main__":
    run()
