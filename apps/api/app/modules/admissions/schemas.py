from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator, AwareDatetime


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PageContent(Input):
    information: str = Field(min_length=1, max_length=4000)
    facilities: str = Field(max_length=2000)
    fees: str = Field(max_length=2000)
    notices: str = Field(max_length=2000)
    contact: str = Field(min_length=1, max_length=1000)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class Version(Input):
    expected_version: int = Field(ge=0)


class Draft(Version):
    content: PageContent


class Editor(BaseModel):
    version: int
    draft: PageContent | None
    published: bool


class Contact(Input):
    name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^\+?[0-9 ()-]{7,30}$")
    consent: bool

    @field_validator("phone")
    @classmethod
    def normalize(cls, value: str) -> str:
        digits = "".join(c for c in value if c.isdigit())
        if not 7 <= len(digits) <= 15:
            raise ValueError("Enter 7 to 15 digits")
        return value


class Message(Contact):
    message: str = Field(min_length=1, max_length=1500)


class OfficeMessage(Message):
    source: Literal["call", "visit", "referral"]


class Assignment(Version):
    owner_id: UUID | None
    follow_up: date | None


class Reference(BaseModel):
    reference: UUID


class Officer(BaseModel):
    id: UUID
    name: str


class Note(BaseModel):
    source: str
    message: str
    reference: UUID


class Lead(Contact):
    id: UUID
    owner_id: UUID | None
    follow_up: date | None
    version: int
    stage: str
    notes: list[Note]


class Queue(BaseModel):
    officers: list[Officer]
    items: list[Lead]
    total: int
    applied: int
    enrolled: int
    next_cursor: UUID | None


class PublicSite(BaseModel):
    name: str
    page: PageContent


class FormField(Input):
    label: str = Field(min_length=1, max_length=100)
    kind: Literal["text","date","checkbox","dropdown"]
    required: bool
    options: list[str] = Field(default_factory=list, max_length=50)


class FormDefinition(Input):
    fields: list[FormField] = Field(max_length=40)
    documents: list[str] = Field(max_length=15)
    review_days: int = Field(ge=1,le=180)

    @model_validator(mode="after")
    def unique_labels(self):
        labels = self.documents + [f.label for f in self.fields]
        if len(set(labels)) != len(labels) or any(not k or len(k)>100 for k in labels):
            raise ValueError("Use unique, non-empty labels up to 100 characters")
        for field in self.fields:
            if (field.kind == "dropdown") != bool(field.options) or any(
                    not opt or len(opt)>100 for opt in field.options):
                raise ValueError("Only dropdowns require choices")
        return self


class FormConfig(Input):
    version: int
    definition: FormDefinition


class Submission(Contact):
    form_version: int
    answers: dict[str, str | bool] = Field(max_length=40)
    enquiry_reference: UUID | None = None


class Upload(Input):
    label: str = Field(min_length=1, max_length=100)
    filename: str = Field(min_length=1,max_length=255)
    content_type: Literal["application/pdf","image/png","image/jpeg"]
    content_base64: str = Field(min_length=1,max_length=14000000)


class Scan(BaseModel):
    label: str
    status: str


class Document(Scan):
    id: UUID


class Assessment(Version):
    assessment_at: AwareDatetime | None
    note: str = Field(max_length=1000)


class Admission(Version):
    admission_no: str = Field(min_length=1,max_length=64)
    section_id: UUID
    starts_on: date
    roll_no: str = Field(min_length=1,max_length=32)


class Candidate(Contact):
    id: UUID
    version: int
    reference: UUID
    answers: dict[str,str | bool]
    documents: list[Document]
    missing: list[str]
    review_at: AwareDatetime
    assessment_at: AwareDatetime | None
    assessment_note: str | None
    status: str
    request_id: UUID | None
    student_id: UUID | None


class SectionOption(BaseModel):
    class_id: UUID
    class_name: str
    id: UUID
    label: str


class Applications(BaseModel):
    items: list[Candidate]
    sections: list[SectionOption]
    next_cursor: UUID | None


class Converted(BaseModel):
    student_id: UUID
