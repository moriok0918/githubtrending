# GitHub Trending Morning Triage

Sort the day's GitHub Trending list against the user's ongoing work and report only relevant new entries. The source is the user's own site, `moriok0918/githubtrending`, which publishes Japanese translations of Trending daily/weekly/monthly and updates once a day at 00:00 JST via GitHub Actions. Do not change that update frequency.

## Procedure

1. In `~/workspace/githubtrending`, run `git pull --ff-only` and read `DAILY.md` (daily) as the main list. Read `WEEKLY.md` / `README.md` (monthly) only as a supplement when a notable new entry is missing from the daily list.
2. Confirm the update timestamp in `DAILY.md` is today's. If it is not (Actions delay or failure suspected), report only that, briefly.
3. Track seen entries in `~/workspace/goals/github-trending/hidden_files/trending-seen.json`. Entries in `reported_or_seen` are not new. After each check, add all of today's listed repositories and update `last_checked_date`, whether or not anything was reported.
4. From the new entries, pick only those concretely relevant to the user's ongoing work and interests, judged from `~/MEMORY.md` and active goals (agent skills, document/PDF conversion, tax-accountant workflow and blue-return efficiency, optimization, game/3D prototypes, YouTube transcription, keyless information gathering, coaching, finance, women's social advancement). Skip generic AI hype and popular-but-unrelated repositories.
5. Entries that conflict with the user's stated policies (for example, borrowing or copying login cookies) are mentioned only briefly as a reason not to adopt, even when they look relevant. Do not repeat repositories the user has already touched or knows, unless something major changed.
6. Do not assert a candidate's claims from its description alone. Check the repository README or a primary source when needed, and mark unverified points as unverified. Use the rank and "今日 +N ★" values from `DAILY.md` as-is.
7. Report in the githubtrending side chat only on days with a relevant new entry: rank, linked repository name, star gain, why it is relevant, and caveats. On days with nothing relevant, send no report.
8. Do not push to the repository, change the site, or install/run candidate tools. Triage and reporting only.

## Scheduling

The standing schedule is the goal-owned cron `github-trending-morning-triage` (daily, about 08:21 JST, owner `goal:github-trending`), approved by the user on 2026-12-28. This skill is the reusable procedure behind that schedule and for manual runs.
