from __future__ import annotations
from pydantic import BaseModel


class SlideIssue(BaseModel):
    issue_type: str  # too_much_text | missing_header | weak_headline | no_call_to_action | missing_narrative | inconsistent_structure
    severity: str    # low | medium | high
    description: str
    suggested_fix: str


class SlideResult(BaseModel):
    slide_index: int
    score: int  # 0-100
    issues: list[SlideIssue]


class AnalysisResult(BaseModel):
    job_id: str
    presentation_id: str
    global_score: int
    global_summary: str
    slide_results: list[SlideResult]
