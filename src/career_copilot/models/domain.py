from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, field_validator


class ContactInfo(BaseModel):
    email: str
    github: str = ""
    linkedin: str = ""


class Education(BaseModel):
    degree: str
    school: str
    dates: str
    location: str = ""
    gpa: str = ""
    highlights: list[str] = []


class SpokenLanguage(BaseModel):
    language: str
    level: str


class Skills(BaseModel):
    languages: list[str] = []
    frameworks: list[str] = []
    ai_ml: list[str] = []
    databases: list[str] = []
    security: list[str] = []
    tools: list[str] = []


class Experience(BaseModel):
    id: str
    role: str
    company: str
    dates: str
    location: str = ""
    context: str = ""
    bullets: list[str]
    # How many bullets the PDF may use. Fitting to one page never cuts an experience
    # below min_bullets while a less important one can still give up space.
    max_bullets: int = 4
    min_bullets: int = 2


class CV(BaseModel):
    name: str
    contact: ContactInfo
    summary: str = ""
    education: list[Education] = []
    skills: Skills = Skills()
    experience: list[Experience] = []
    projects: list[str] = []
    languages_spoken: list[SpokenLanguage] = []
    interests: list[str] = []


class Project(BaseModel):
    id: str
    title: str
    tech: list[str] = []
    date: str = ""
    description: str = ""


class SourceChunk(BaseModel):
    """A single piece of CV/project data that can be referenced by the LLM."""

    source_id: str
    source_type: str
    content: str


class TailoredBullet(BaseModel):
    text: str
    source_id: str
    relevance: str = "medium"


class CoveredGap(BaseModel):
    """A gap the LLM reported that the candidate's own data already covers."""

    gap: str
    covered_by: str


class RefusedText(BaseModel):
    """What the wording guard didn't let through, and the word that gave it away."""

    text: str
    reason: str
    in_summary: bool = False


class TailoringResult(BaseModel):
    tailored_bullets: list[TailoredBullet]
    why_i_fit: str = ""
    gaps: list[str] = []
    covered_gaps: list[CoveredGap] = []
    refused: list[RefusedText] = []


class ProjectBullet(BaseModel):
    text: str
    topics: list[str] = []


class CVProject(BaseModel):
    """A project as printed on the CV, with more approved bullets than fit."""

    title: str
    tech: str
    topics: list[str] = []
    bullets: list[ProjectBullet]


class ApplicationStatus(StrEnum):
    SAVED = "saved"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFERED = "offered"
    REJECTED = "rejected"


class ApplicationCreate(BaseModel):
    company: str
    role: str
    jd_text: str
    url: str | None = None
    notes: str | None = None


class ApplicationUpdate(BaseModel):
    company: str | None = None
    role: str | None = None
    status: ApplicationStatus | None = None
    jd_text: str | None = None
    url: str | None = None
    notes: str | None = None

    @field_validator("company", "role", "status", "jd_text")
    @classmethod
    def required_fields_not_null(cls, value):
        # Omitting these is fine (partial update); explicitly clearing them is not,
        # because their database columns are NOT NULL.
        if value is None:
            raise ValueError("cannot be null")
        return value


class TailoringVersionResponse(BaseModel):
    id: int
    application_id: int
    version_number: int
    tailoring_result: TailoringResult
    created_at: datetime


class ApplicationResponse(BaseModel):
    id: int
    company: str
    role: str
    status: str
    jd_text: str
    url: str | None
    notes: str | None
    tailoring_result: TailoringResult | None = None
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
