"""Controller-authored intent and preliminary decisions for indexed leads."""
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Purpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=220)]


class IntentArguments(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class LeadDecision(IntentArguments):
    id: Annotated[str, StringConstraints(pattern=r'^lead-[a-f0-9]{12}$')]
    disposition: Literal['promising', 'uncertain', 'irrelevant', 'other_section']
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=100)]
    section: Literal['competitors', 'for_you'] | None = None


class LeadDecisions(IntentArguments):
    decisions: list[LeadDecision] = Field(min_length=1, max_length=24)


def lead_identifier(original_identity):
    platform, identifier = original_identity
    return 'lead-'+sha256(f'{platform}:{identifier}'.encode()).hexdigest()[:12]
