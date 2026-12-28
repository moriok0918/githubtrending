#!/usr/bin/env python3
"""Consistency check for the github_trending_triage skill."""
from pathlib import Path

root = Path(__file__).resolve().parent.parent
errors = []

yaml_text = (root / "skill.yaml").read_text(encoding="utf-8")
for needle in ['name: "github_trending_triage"', "include_in_prompt: false"]:
    if needle not in yaml_text:
        errors.append(f"skill.yaml missing: {needle}")

skill = (root / "SKILL.md").read_text(encoding="utf-8")
for needle in ["trending-seen.json", "DAILY.md", "github-trending-morning-triage"]:
    if needle not in skill:
        errors.append(f"SKILL.md missing: {needle}")

if errors:
    print("NG:", "; ".join(errors))
    raise SystemExit(1)
print("OK: github_trending_triage skill files consistent")
