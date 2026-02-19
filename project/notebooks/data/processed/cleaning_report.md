# Data Cleaning Report
**Generated:** 2026-02-19 12:41

## Before vs After

| | Before | After |
|--|--|--|
| Rows | 11,770 | 11,770 |
| Columns | 12 | 13 |
| Rows removed | — | 0 |
- **Salary coverage after cleaning:** 2.8%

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
