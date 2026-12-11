"""Overall score and automatic priority.

Ported from the Daneshvar workbook so numbers match what the sheet used to show.
Components are 0 to 10. Optional components that are blank do not penalise a record.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import schema as S
from .models import parse_float

DEFAULT_WEIGHTS = {"fit": 0.30, "paper": 0.20, "impact": 0.20, "funding": 0.15, "comm": 0.15}
WEIGHT_LABELS = {
    "fit": "Research fit",
    "paper": "Paper relevance",
    "impact": "Academic impact",
    "funding": "Funding",
    "comm": "Communication",
}
HIGH_THRESHOLD = 8.5
MEDIUM_THRESHOLD = 7.0

COMM_SCORES = {
    "No Contact": 0,
    "Waiting": 4,
    "Replied": 7,
    "Positive": 10,
    "Neutral": 6,
    "Negative": 1,
    "Not Accepting Students": 0,
    "Referred Elsewhere": 2,
}


@dataclass(frozen=True)
class Weights:
    fit: float = 0.30
    paper: float = 0.20
    impact: float = 0.20
    funding: float = 0.15
    comm: float = 0.15

    @classmethod
    def from_json(cls, raw: dict | None) -> Weights:
        base = dict(DEFAULT_WEIGHTS)
        for k, v in (raw or {}).items():
            if k in base and isinstance(v, (int, float)) and v >= 0:
                base[k] = float(v)
        return cls(**base)

    def as_json(self) -> dict[str, float]:
        return {k: getattr(self, k) for k in DEFAULT_WEIGHTS}


def impact_score(h_index: float | None) -> float:
    if not h_index:
        return 0.0
    return min(10.0, round(h_index / 3, 1))


def comm_score(status: str) -> float:
    return float(COMM_SCORES.get(status, 0))


def funding_score(data: dict[str, str], track: str) -> float | None:
    if track != "D":
        return None
    fully = data.get(S.COL_FULLY_FUNDED, "")
    avail = data.get(S.COL_FUNDING, "")
    if fully == "Yes":
        return 10.0
    if avail == "Yes":
        return 7.0
    if avail == "Unknown":
        return 4.0
    if avail == "No":
        return 0.0
    return None


def overall(data: dict[str, str], track: str, weights: Weights) -> float | None:
    fit = parse_float(data.get(S.COL_FIT))
    paper = parse_float(data.get(S.COL_PAPER_SCORE))
    impact = impact_score(parse_float(data.get(S.COL_H_INDEX)))
    comm = comm_score(data.get(S.COL_RESPONSE_STATUS, ""))
    funding = funding_score(data, track)
    if fit is None and paper is None and impact == 0 and comm == 0:
        return None
    num = impact * weights.impact + comm * weights.comm
    den = weights.impact + weights.comm
    if fit is not None:
        num += fit * weights.fit
        den += weights.fit
    if paper is not None:
        num += paper * weights.paper
        den += weights.paper
    if funding is not None:
        num += funding * weights.funding
        den += weights.funding
    return round(num / den, 2) if den else None


def priority(score: float | None) -> str:
    if score is None:
        return ""
    if score >= HIGH_THRESHOLD:
        return "High"
    if score >= MEDIUM_THRESHOLD:
        return "Medium"
    return "Low"
