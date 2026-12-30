import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
SettingKey = Literal[
    "attendance_policy",
    "locale_policy",
    "grading_policy",
    "fee_policy",
    "branding_policy",
    "notification_policy",
    "lesson_plan_policy",
]


class AttendancePolicyValue(BaseModel):
    mode: Literal["daily", "period"] = "daily"
    late_cutoff_minutes: int = Field(default=15, ge=0, le=180)
    notify_on_submit: bool = True
    require_correction_approval: bool = False


class LocalePolicyValue(BaseModel):
    default_locale: Literal["en", "ur"] = "en"
    supported_locales: list[Literal["en", "ur"]] = Field(default_factory=lambda: ["en", "ur"])


class GradingPolicyValue(BaseModel):
    pass_percentage: float = Field(default=40.0, ge=0.0, le=100.0)
    scale_name: str = Field(default="Standard", min_length=2, max_length=64)


class FeePolicyValue(BaseModel):
    currency: Literal["PKR"] = "PKR"
    billing_frequency: Literal["monthly", "quarterly", "annual"] = "monthly"
    allow_sibling_discount: bool = True


class BrandingPolicyValue(BaseModel):
    primary_color: str = Field(default="#0f172a", pattern=r"^#[0-9a-fA-F]{6}$")
    accent_color: str = Field(default="#0284c7", pattern=r"^#[0-9a-fA-F]{6}$")
    logo_url: str | None = Field(default=None, max_length=500)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: str | None = Field(default=None, max_length=255)
    document_header: str | None = Field(default=None, max_length=300)


class NotificationPolicyValue(BaseModel):
    approved_channels: list[Literal["portal", "email", "whatsapp", "sms"]] = Field(
        default_factory=lambda: ["portal", "sms"]
    )
    quiet_hours_start: str = Field(default="21:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str = Field(default="07:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    conceal_sensitive_on_shared_devices: bool = True
    use_simulated_recipients: bool = True


class LessonPlanPolicyValue(BaseModel):
    principal_requires_owner: bool


SETTING_SCHEMA_BY_KEY: dict[str, type[BaseModel]] = {
    "attendance_policy": AttendancePolicyValue,
    "locale_policy": LocalePolicyValue,
    "grading_policy": GradingPolicyValue,
    "fee_policy": FeePolicyValue,
    "branding_policy": BrandingPolicyValue,
    "notification_policy": NotificationPolicyValue,
    "lesson_plan_policy": LessonPlanPolicyValue,
}


def validate_typed_setting(key: str, raw_value: dict[str, Any]) -> dict[str, Any]:
    model_cls = SETTING_SCHEMA_BY_KEY[key]
    return model_cls.model_validate(raw_value).model_dump(mode="json")


class CampusCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=2, max_length=200)
    is_default: bool = False


class YearCreateRequest(BaseModel):
    campus_id: uuid.UUID | None = None
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    starts_on: date
    ends_on: date
    is_current: bool = False

    @model_validator(mode="after")
    def check_dates(self) -> "YearCreateRequest":
        if self.ends_on <= self.starts_on:
            raise ValueError("ends_on must be after starts_on")
        return self


class YearSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    code: str
    name: str
    starts_on: date
    ends_on: date
    is_current: bool


class TermCreateRequest(BaseModel):
    school_year_id: uuid.UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def check_dates(self) -> "TermCreateRequest":
        if self.ends_on <= self.starts_on:
            raise ValueError("ends_on must be after starts_on")
        return self


class TermSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_year_id: uuid.UUID
    code: str
    name: str
    starts_on: date
    ends_on: date


class ClassCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    sort_order: int = 0


class ClassSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    sort_order: int


class SectionCreateRequest(BaseModel):
    campus_id: uuid.UUID
    school_year_id: uuid.UUID
    class_level_id: uuid.UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class SectionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    campus_id: uuid.UUID
    school_year_id: uuid.UUID
    class_level_id: uuid.UUID
    code: str
    name: str


class SubjectCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class SubjectSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str


class HolidayEntry(BaseModel):
    date: date
    label: str = Field(min_length=1, max_length=120)


class CalendarUpsertRequest(BaseModel):
    school_year_id: uuid.UUID
    campus_id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=120)
    working_days: list[Weekday] = Field(min_length=1)
    holidays: list[HolidayEntry] = Field(default_factory=list)
    expected_version: int = Field(default=0, ge=0)


class CalendarSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    school_year_id: uuid.UUID
    campus_id: uuid.UUID | None
    name: str
    working_days: list[str]
    holidays: list[dict[str, Any]]
    version: int


class SchoolSettingUpdateRequest(BaseModel):
    value: dict[str, Any]
    expected_version: int = Field(ge=0)
    reason: str | None = Field(default=None, max_length=500)


class SchoolSettingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    value: dict[str, Any]
    version: int
    updated_at: datetime


class SetupStepStatus(BaseModel):
    key: str
    label: str
    completed: bool
    count: int


class SetupStateResponse(BaseModel):
    school_id: uuid.UUID
    resume_step: str
    all_completed: bool
    steps: list[SetupStepStatus]
    years: list[YearSummary]
    terms: list[TermSummary]
    classes: list[ClassSummary]
    sections: list[SectionSummary]
    subjects: list[SubjectSummary]
    calendars: list[CalendarSummary]
    settings: list[SchoolSettingResponse]
