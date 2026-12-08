from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .config import START, END

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
StoryTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=3000)]
Criteria = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1800)]
PositiveHours = Annotated[float, Field(strict=True, gt=0, le=200, multiple_of=0.25, allow_inf_nan=False)]
DailyHours = Annotated[float, Field(strict=True, ge=0, le=8, multiple_of=0.25, allow_inf_nan=False)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Story(Schema):
    title: StoryTitle
    description: Description
    acceptance_criteria: Criteria
    deadline: date
    effort_hours: PositiveHours | None = None

    @field_validator("deadline", mode="before")
    @classmethod
    def iso_date(cls, value):
        if type(value) is date:
            return value
        if not isinstance(value, str):
            raise ValueError("Use a calendar date in YYYY-MM-DD format.")
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Use a valid calendar date in YYYY-MM-DD format.") from None
        if parsed.isoformat() != value:
            raise ValueError("Use YYYY-MM-DD format.")
        return parsed

    @field_validator("deadline")
    @classmethod
    def window(cls, day):
        if not START <= day <= END:
            raise ValueError(f"Use the demo window {START} through {END}.")
        return day


class Experience(Schema):
    source_id: Text
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=1500)]


class SampleStory(Story):
    key: Text
    label: Text
    domain: Text


class Workspace(Schema):
    start: date
    end: date
    samples: list[SampleStory]


class CapacityDay(Schema):
    date: date
    net_hours: DailyHours | None  # Null = unknown. Explicit zero = confirmed fully booked.

    @field_validator("date")
    @classmethod
    def in_window(cls, day):
        if not START <= day <= END:
            raise ValueError("Capacity date is outside the demo window.")
        return day


class Support(Schema):
    mentor_id: Text
    review_date: date
    review_hours: PositiveHours
    ramp_hours: PositiveHours
    confirmed: bool

    @field_validator("review_date")
    @classmethod
    def review_in_window(cls, day):
        if not START <= day <= END or day.weekday() >= 5:
            raise ValueError("The review must fall on a working day in the planning window.")
        return day


class Developer(Schema):
    id: Text
    name: Text
    role: Text
    team: Text
    skills: list[Text]
    learning_goals: list[Text]
    experience: list[Experience] = Field(min_length=1)
    capacity: list[CapacityDay]
    support: Support | None = None

    @model_validator(mode="after")
    def distinct_days(self):
        if len({entry.date for entry in self.capacity}) != len(self.capacity):
            raise ValueError(f"Duplicate capacity date for {self.id}.")
        if self.support and self.support.mentor_id == self.id:
            raise ValueError("A developer cannot review their own learning assignment.")
        return self


class Roster(Schema):
    developers: list[Developer] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def references(self):
        ids = [p.id for p in self.developers]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate developer ID.")
        sources = [e.source_id for p in self.developers for e in p.experience]
        if len(sources) > 500 or len(sources) != len(set(sources)):
            raise ValueError("Use up to 500 globally unique experience source IDs.")
        for p in self.developers:
            if p.support and p.support.mentor_id not in ids:
                raise ValueError(f"Unknown mentor for {p.id}.")
        return self


def capacity_days(person: Developer, through: date) -> list[CapacityDay]:
    if not START <= through <= END:
        raise ValueError("Capacity can be assessed only within the planning window.")
    days = {d.date: d.net_hours for d in person.capacity}
    result = []
    for offset in range((through - START).days + 1):
        day = START + timedelta(days=offset)
        if day.weekday() < 5:
            result.append(CapacityDay(date=day, net_hours=days.get(day)))
    return result


def free_hours(person: Developer, through: date) -> float | None:
    total = 0.0
    for entry in capacity_days(person, through):
        if entry.net_hours is None:
            return None
        total += entry.net_hours
    return total


class SkillSignal(Schema):
    skill: str
    phrase: str


class Analysis(Schema):
    work_type: Literal["Investigation", "Delivery"]
    summary: str
    expected_outcome: str
    signals: list[SkillSignal]
    clarifications: list[str]


class Evidence(Schema):
    source_id: str
    text: str
    cosine: float = Field(ge=-1, le=1)


class Candidate(Schema):
    id: str
    name: str
    role: str
    team: str
    fit: Literal["Direct fit", "Supported growth", "Transferable experience"]
    status: Literal["feasible", "conditional", "constrained"]
    ranking_score: float
    matched_skills: list[str]
    skill_gaps: list[str]
    aligned_goals: list[str]
    # Availability through the QA cutoff; review-day checks are reported separately.
    available_hours: float | None
    capacity_days: list[CapacityDay]
    estimated_hours: float | None
    ramp_hours: float | None
    required_hours: float | None
    balance_hours: float | None
    mentor_note: str | None
    why: str
    checks: list[str]
    evidence: list[Evidence]


class RecommendationResponse(Schema):
    story: Story
    analysis: Analysis
    recommendations: list[Candidate] = Field(max_length=3)
    conditional: list[Candidate]
    constrained: list[Candidate]
    people_considered: int
    relevant_people: int
    feasible_people: int
    snapshot: str
    message: str
