"""Rank shortlist alternatives for one story; this endpoint never reserves hours."""

from __future__ import annotations

from collections import defaultdict

from .analysis import analyze, story_text
from .config import MIN_COSINE
from .embedding import Encoder
from .records import Hit, Repository
from .schemas import (
    Analysis,
    Candidate,
    Developer,
    Evidence,
    RecommendationResponse,
    Story,
    capacity_days,
    free_hours,
)


def evaluate(
    story: Story,
    analysis: Analysis,
    person: Developer,
    people: dict[str, Developer],
    evidence: list[Evidence],
) -> Candidate:
    desired = {s.skill for s in analysis.signals}
    skills = set(person.skills)
    matched = sorted(desired & skills)
    gaps = sorted(desired - skills)
    aligned = sorted(desired & set(person.learning_goals))
    growth = bool(gaps) and set(gaps).issubset(person.learning_goals)
    fit = (
        "Supported growth"
        if growth
        else "Transferable experience"
        if gaps or not desired
        else "Direct fit"
    )
    missing, blockers = [], []
    ramp = 0.0
    mentor_note = None
    free = free_hours(person, story.deadline)

    if growth:
        plan = person.support
        if not plan:
            ramp = None
            missing.append("Confirm ramp-up time and a qualified reviewer.")
            mentor_note = "Support plan pending."
        else:
            ramp = plan.ramp_hours
            mentor = people[plan.mentor_id]
            mentor_note = (
                f"{mentor.name} · {plan.review_hours:g} h on {plan.review_date.isoformat()} "
                f"· {'confirmed' if plan.confirmed else 'awaiting confirmation'}."
            )
            if not plan.confirmed:
                missing.append("Confirm the proposed review slot.")
            if not set(gaps).issubset(mentor.skills):
                missing.append("Confirm a reviewer who covers all proposed learning skills.")
            if plan.review_date > story.deadline:
                blockers.append("The planned review falls after the QA cutoff.")
            else:
                mentor_hours = next(
                    (d.net_hours for d in mentor.capacity if d.date == plan.review_date), None
                )
                if mentor_hours is None:
                    missing.append("Reviewer availability on the proposed date is unknown.")
                elif mentor_hours < plan.review_hours:
                    blockers.append("The reviewer has insufficient time on the proposed date.")
    elif gaps:
        missing.append("Confirm coverage of the inferred skill gaps: " + ", ".join(gaps) + ".")
    elif not desired:
        missing.append("Confirm which technical skills this story requires.")

    required = None if story.effort_hours is None or ramp is None else story.effort_hours + ramp
    balance = None if free is None or required is None else free - required
    if story.effort_hours is None:
        missing.append("Confirm effort in hours to assess ownership.")
    if free is None:
        missing.append("Capacity is unknown for at least one working day before the cutoff.")
    if balance is not None and balance < 0:
        blockers.append(f"Short by {-balance:g} h before the QA cutoff.")
    if (
        growth
        and person.support
        and required is not None
        and person.support.review_date < story.deadline
    ):
        by_review = free_hours(person, person.support.review_date)
        if by_review is None:
            missing.append("Confirm the developer's capacity through the review date.")
        elif by_review < required:
            blockers.append("Delivery and learning hours do not fit by the review date.")

    status = "constrained" if blockers else "conditional" if missing else "feasible"
    checks = blockers + missing
    if not checks:
        checks.append(
            "Confirm work and review order on the review day."
            if growth
            else "Confirm investigation scope at stand-up."
            if analysis.work_type == "Investigation"
            else "Confirm the estimate and acceptance criteria with the owner."
        )
    strength = evidence[0].cosine
    coverage = len(matched) / len(desired) if desired else 0.0
    capacity_fit = min(1, free / (2 * required)) if free is not None and required else 0.0
    # This is a sorting value only. Status tiers are compared before this score.
    score = 0.70 * max(0, strength) + 0.18 * coverage + 0.08 * capacity_fit + 0.04 * bool(aligned)
    why = f"Experience record {evidence[0].source_id} is the closest evidence for this story."
    if matched:
        why += " Demonstrated skills include " + ", ".join(matched) + "."
    if growth:
        why += " The proposed assignment also supports a declared learning goal."
    return Candidate(
        id=person.id,
        name=person.name,
        role=person.role,
        team=person.team,
        fit=fit,
        status=status,
        ranking_score=round(score, 6),
        matched_skills=matched,
        skill_gaps=gaps,
        aligned_goals=aligned,
        available_hours=free,
        capacity_days=capacity_days(person, story.deadline),
        estimated_hours=story.effort_hours,
        ramp_hours=ramp,
        required_hours=required,
        balance_hours=balance,
        mentor_note=mentor_note,
        why=why,
        checks=checks,
        evidence=evidence,
    )


def strongest_evidence(hits: list[Hit]) -> dict[str, list[Evidence]]:
    by_person: dict[str, dict[str, Evidence]] = defaultdict(dict)
    for hit in hits:
        item = hit.evidence
        if item.cosine < MIN_COSINE:
            continue
        group = by_person[hit.person_id]
        if item.source_id not in group or item.cosine > group[item.source_id].cosine:
            group[item.source_id] = item
    return {
        key: sorted(items.values(), key=lambda e: (-e.cosine, e.source_id))[:2]
        for key, items in by_person.items()
    }


def recommend(story: Story, repository: Repository, encoder: Encoder) -> RecommendationResponse:
    analysis = analyze(story)
    snapshot = repository.active()
    vector = encoder.encode_many([story_text(story)])[0]
    hits = strongest_evidence(repository.search(snapshot, vector))
    candidates = [
        evaluate(story, analysis, snapshot.people[pid], snapshot.people, items)
        for pid, items in hits.items()
        if pid in snapshot.people
    ]
    ordered = sorted(candidates, key=lambda c: (-c.ranking_score, c.id))
    feasible = [c for c in ordered if c.status == "feasible"]
    conditional = [c for c in ordered if c.status == "conditional"]
    constrained = [c for c in ordered if c.status == "constrained"]
    if feasible:
        n = len(feasible[:3])
        message = f"{n} feasible {'owner' if n == 1 else 'owners'} for the selected cutoff."
    elif not ordered:
        message = "No experience record met the relevance threshold. Clarify the story or add relevant evidence."
    elif conditional:
        message = "No confirmed owner yet. Review the missing inputs below."
    else:
        message = "No feasible owner in this window. Review the capacity or support constraints below."
    return RecommendationResponse(
        story=story,
        analysis=analysis,
        recommendations=feasible[:3],
        conditional=conditional,
        constrained=constrained,
        people_considered=len(snapshot.people),
        relevant_people=len(ordered),
        feasible_people=len(feasible),
        snapshot=snapshot.version[:12],
        message=message,
    )
