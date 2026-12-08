"""Extractive English analysis. Skill signals are suggestions with their source phrase."""

import re

from .schemas import Analysis, SkillSignal, Story

# No assumed root cause or required programming language. Explicit signal evidence is returned.
SKILL_TERMS = {
    "Reporting": (
        "reporting",
        "monthly report",
        "exported report",
        "export totals",
        "dashboard",
        "financial statements",
    ),
    "Data validation": (
        "discrepancy",
        "reconcile",
        "reconciled",
        "figures agree",
        "totals differ",
        "mismatch",
        "data validation",
    ),
    "Accessibility": (
        "keyboard",
        "screen reader",
        "wcag",
        "focus order",
        "accessibility",
        "assistive technology",
    ),
    "Frontend engineering": (
        "checkout",
        "user interface",
        "form controls",
        "react component",
        "frontend",
    ),
    "Release engineering": ("deployment", "deployments", "pipeline", "ci/cd", "canary", "rollout"),
    "Reliability": ("rollback", "roll back", "recovery", "health check", "incident", "observability"),
    "API engineering": ("api", "endpoint", "webhook", "rest interface"),
    "Data engineering": ("etl", "data warehouse", "ingestion", "data pipeline"),
    "Mobile development": ("android", "ios", "mobile app", "offline sync"),
}
INVESTIGATE = re.compile(
    r"\b(investigat\w*|diagnos\w*|debug\w*|mismatch|discrepanc\w*|incorrect|totals differ)\b", re.I
)


def story_text(story: Story) -> str:
    return "\n".join((story.title, story.description, story.acceptance_criteria))


def analyze(story: Story) -> Analysis:
    text = story_text(story)
    signals = []
    for skill, terms in SKILL_TERMS.items():
        pattern = r"(?<!\w)(" + "|".join(re.escape(x) for x in terms) + r")(?!\w)"
        found = re.search(pattern, text, re.I)
        if found:
            signals.append(SkillSignal(skill=skill, phrase=found.group()))
    investigation = bool(INVESTIGATE.search(text))
    questions = []
    if investigation:
        questions.append(
            "Confirm the cause during investigation and identify who will verify the result."
        )
    if story.effort_hours is None:
        questions.append("Confirm the estimated effort in hours before committing delivery capacity.")
    if not signals:
        questions.append("Which technical skills should the lead confirm for this story?")
    first_sentence = re.split(r"(?<=[.!?])\s+|\n+", story.description.strip())[0]
    if len(first_sentence) > 300:
        first_sentence = first_sentence[:297].rsplit(" ", 1)[0] + "…"
    return Analysis(
        work_type="Investigation" if investigation else "Delivery",
        summary=first_sentence,
        expected_outcome=story.acceptance_criteria,
        signals=signals,
        clarifications=questions,
    )
