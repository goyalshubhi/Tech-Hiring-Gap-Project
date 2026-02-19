# constants.py
# All project-wide settings in one place.
# If you want to change a skill list or file path, change it here only.

# ── File paths ─────────────────────────────────────────────────────────
RAW_JOBS_PATH       = "data/raw/jobs_raw.csv"
RAW_HISTORICAL_PATH = "data/raw/jobs_historical.csv"
RAW_MERGED_PATH     = "data/raw/jobs_merged_raw.csv"
RAW_SUPPLY_PATH     = "data/raw/supply_raw.csv"
PROCESSED_PATH      = "data/processed/jobs_clean.csv"
CLEANING_REPORT     = "data/processed/cleaning_report.md"

# ── Skills to track ────────────────────────────────────────────────────
# We search for these keywords in job titles, tags, and descriptions.
# Kept to 35 so results stay focused — add more if needed.
SKILLS = [
    "python", "sql", "javascript", "typescript", "java", "r",
    "react", "node", "django", "flask", "fastapi",
    "aws", "gcp", "azure", "docker", "kubernetes",
    "machine learning", "deep learning", "tensorflow", "pytorch", "scikit-learn",
    "pandas", "numpy", "spark", "airflow",
    "postgresql", "mysql", "mongodb", "redis",
    "tableau", "power bi", "excel",
    "git", "linux", "graphql",
]

# StackOverflow tag name for each skill (SO uses different naming)
SKILL_TO_SO_TAG = {
    "python":           "python",
    "sql":              "sql",
    "javascript":       "javascript",
    "typescript":       "typescript",
    "java":             "java",
    "r":                "r",
    "react":            "reactjs",
    "node":             "node.js",
    "django":           "django",
    "flask":            "flask",
    "fastapi":          "fastapi",
    "aws":              "amazon-web-services",
    "gcp":              "google-cloud-platform",
    "azure":            "azure",
    "docker":           "docker",
    "kubernetes":       "kubernetes",
    "machine learning": "machine-learning",
    "deep learning":    "deep-learning",
    "tensorflow":       "tensorflow",
    "pytorch":          "pytorch",
    "scikit-learn":     "scikit-learn",
    "pandas":           "pandas",
    "numpy":            "numpy",
    "spark":            "apache-spark",
    "airflow":          "airflow",
    "postgresql":       "postgresql",
    "mysql":            "mysql",
    "mongodb":          "mongodb",
    "redis":            "redis",
    "tableau":          "tableau",
    "power bi":         "powerbi",
    "excel":            "excel",
    "git":              "git",
    "linux":            "linux",
    "graphql":          "graphql",
}

# ── Seniority keywords ─────────────────────────────────────────────────
# We scan job titles for these words to label seniority level.
SENIORITY_KEYWORDS = {
    "intern":   ["intern", "internship", "trainee"],
    "junior":   ["junior", "jr.", "entry level", "entry-level", "graduate"],
    "mid":      ["mid", "mid-level", "intermediate"],
    "senior":   ["senior", "sr.", "lead", "principal", "staff"],
    "manager":  ["manager", "director", "head of", "vp", "chief"],
}

# ── HPI model weights ──────────────────────────────────────────────────
# Hiring Priority Index = weighted sum of three normalized scores.
# Demand gets highest weight because a skill nobody asks for is irrelevant.
# Gap gets second — scarcity is what makes hiring hard.
# Salary gets lowest — useful signal but often missing data.
HPI_WEIGHTS = {
    "demand": 0.5,
    "gap":    0.3,
    "salary": 0.2,
}

# ── Scraping settings ──────────────────────────────────────────────────
DELAY_SECONDS = 2   # wait between HTML requests to be polite
HEADERS = {"User-Agent": "Mozilla/5.0 (StudentResearch/TechHiringEDA)"}
