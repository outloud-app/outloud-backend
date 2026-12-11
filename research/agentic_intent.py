"""Controller-authored intent and preliminary decisions for indexed leads."""
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=220)]
Identifier = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_-]{1,23}$')]
Community = Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9_]{2,40}$')]


class IntentArguments(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Problem(IntentArguments):
    id: Identifier
    kind: Literal['direct', 'indirect', 'unsupported']
    situation: Short
    brief_evidence: Short
    boundary: Short


class Direction(IntentArguments):
    id: Identifier
    problem_id: Identifier
    audience: Short
    intention: Short
    useful_evidence: Short
    natural_language: Short


class DiscoverySearch(IntentArguments):
    query: Short
    scope: Literal['communities', 'reddit', 'x']
    intent_id: Identifier
    limit: int = Field(default=8, ge=1, le=12)
    community: Community | None = None


class ResearchPlan(IntentArguments):
    product_use: Short
    workflow_and_alternatives: Short
    problems: list[Problem] = Field(min_length=1, max_length=6)
    directions: list[Direction] = Field(min_length=1, max_length=6)
    searches: list[DiscoverySearch] = Field(default_factory=list, max_length=5)


class LeadDecision(IntentArguments):
    id: Annotated[str, StringConstraints(pattern=r'^lead-[a-f0-9]{12}$')]
    disposition: Literal['promising', 'uncertain', 'irrelevant', 'other_section']
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=100)]
    section: Literal['competitors', 'for_you'] | None = None


class LeadDecisions(IntentArguments):
    decisions: list[LeadDecision] = Field(min_length=1, max_length=24)


def grounded_directions(plan, brief):
    fields = [brief.get(key, '') for key in ('name', 'description', 'audience', 'problem', 'category')]
    fields.extend(brief.get('features', []))
    evidence = [' '.join(text.casefold().split()) for text in fields if isinstance(text, str)]
    problems = {problem.id: problem for problem in plan.problems}
    directions = {direction.id: direction for direction in plan.directions}
    if len(problems)!=len(plan.problems) or len(directions)!=len(plan.directions):
        raise ValueError('duplicate_intent_id')
    for problem in problems.values():
        quote = ' '.join(problem.brief_evidence.casefold().split())
        if not any(quote in text for text in evidence):
            raise ValueError('unsupported_brief_evidence')
    for direction in directions.values():
        problem = problems.get(direction.problem_id)
        if not problem or problem.kind=='unsupported':
            raise ValueError('unsupported_research_direction')
    if any(search.intent_id not in directions for search in plan.searches):
        raise ValueError('unknown_intent')
    return directions


def lead_identifier(original_identity):
    platform, identifier = original_identity
    return 'lead-'+sha256(f'{platform}:{identifier}'.encode()).hexdigest()[:12]
