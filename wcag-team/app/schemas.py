"""Контракти даних між агентами: кожен агент повертає JSON за схемою."""

from typing import Literal

from pydantic import BaseModel, Field


class Finding(BaseModel):
    criterion: str = Field(
        description="WCAG 2.2 success criterion number in X.Y.Z format, e.g. 1.1.1"
    )
    evidence: str = Field(
        description="Exact HTML snippet copied from the input that shows the problem; "
        "empty string if the problem is a missing element"
    )
    problem: str = Field(description="What is wrong and who is affected")
    fix: str = Field(description="Concrete change that fixes the problem")
    severity: Literal["low", "medium", "high"]


class AuditPart(BaseModel):
    findings: list[Finding] = Field(
        description="Violations of your WCAG principle only, at most 6; empty list if none"
    )


class Priority(BaseModel):
    criterion: str = Field(description="X.Y.Z of a criterion that is in the findings")
    reason: str = Field(description="Why this one should be fixed first")


class ReportDraft(BaseModel):
    summary: str = Field(
        description="2-4 sentences: overall accessibility of the screen"
    )
    priorities: list[Priority] = Field(
        description="Up to 5 most important criteria to fix"
    )
    decision: Literal["APPROVE", "REVISE"]
    comments: list[str] = Field(
        description="What the auditors must check again, at most 5; empty if APPROVE"
    )


class SoloResult(BaseModel):
    findings: list[Finding]
    summary: str = Field(
        description="2-4 sentences: overall accessibility of the screen"
    )
    priorities: list[Priority] = Field(
        description="Up to 5 most important criteria to fix"
    )
