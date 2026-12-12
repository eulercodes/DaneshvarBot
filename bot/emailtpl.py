"""Plain-text email drafts. No external services; you edit and send them yourself.

Placeholders in [square brackets] must be filled in by the sender. The templates
are intentionally short, because professors read dozens of these.
"""

from __future__ import annotations

from . import schema as S
from .models import Professor


def _salutation(prof: Professor) -> str:
    last = prof.last_name
    return f"Dear Professor {last}," if last else "Dear Professor,"


def _interest(prof: Professor) -> str:
    area = prof.get(S.COL_AREA)
    keywords = prof.get(S.COL_KEYWORDS)
    if area and keywords:
        return f"your work on {area} ({keywords})"
    if area:
        return f"your work on {area}"
    return "your research"


def first_contact(prof: Professor) -> tuple[str, str]:
    degree = "PhD" if prof.track == "D" else "Master's"
    subject = f"Prospective {degree} student: {prof.get(S.COL_AREA) or 'research interest'}"
    paper = prof.get(S.COL_BEST_PAPER) or prof.get(S.COL_TOP_PAPER)
    paper_line = (
        f'I particularly enjoyed your paper "{paper}" and would like to ask about [a specific question].\n\n'
        if paper
        else "[One sentence about a specific paper of theirs and why it interests you.]\n\n"
    )
    body = (
        f"{_salutation(prof)}\n\n"
        f"My name is [Your name], and I am [your current status, e.g. a final-year electrical "
        f"engineering student at your university]. I am writing because I am very interested in "
        f"{_interest(prof)}.\n\n"
        f"{paper_line}"
        f"[Two sentences on your most relevant project, thesis or experience.]\n\n"
        f"I am planning to apply to the {degree} program at {prof.university or '[university]'} "
        f"for [intake term]. Are you currently accepting students, and would you be open to a "
        f"short conversation?\n\n"
        f"My CV is attached. Thank you for your time.\n\n"
        f"Best regards,\n[Your name]\n[Links: CV, GitHub, Scholar]"
    )
    return subject, body


def follow_up(prof: Professor) -> tuple[str, str]:
    subject = f"Following up: prospective {'PhD' if prof.track == 'D' else 'Master' + chr(39) + 's'} student"
    body = (
        f"{_salutation(prof)}\n\n"
        f"I am following up on my earlier email about {_interest(prof)}. I understand you are "
        f"busy, and I would be grateful for any guidance on whether you are taking students for "
        f"[intake term].\n\n"
        f"[Optional: one new relevant update, e.g. a finished project or paper.]\n\n"
        f"Thank you again.\n\nBest regards,\n[Your name]"
    )
    return subject, body


def thank_you(prof: Professor) -> tuple[str, str]:
    subject = "Thank you"
    body = (
        f"{_salutation(prof)}\n\n"
        f"Thank you very much for your reply. [Answer any question they asked, and confirm your "
        f"next step, e.g. that you will submit your application before the deadline.]\n\n"
        f"Best regards,\n[Your name]"
    )
    return subject, body


TEMPLATES = {"first": first_contact, "follow": follow_up, "thanks": thank_you}
