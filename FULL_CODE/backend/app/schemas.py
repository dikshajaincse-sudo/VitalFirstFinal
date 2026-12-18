from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    StringConstraints,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
LoginName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=256)]
Language = Literal["en", "hi", "te"]
State = Literal[
    "intake", "waiting", "review", "emergency", "consulting", "completed", "cancelled", "no_show"
]
AlertKind = Literal["emergency", "overdue", "staffing", "review"]
Level = Annotated[int, Field(strict=True, ge=1, le=5)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorDetail(BaseModel):
    code: str
    message: str
    field_errors: dict[str, str] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class Credentials(Input):
    login_name: LoginName
    password: Password


class Register(Input):
    registration_id: UUID
    patient_id: UUID | None = None


class Reading(Input):
    vital_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]
    raw_value: Annotated[str, StringConstraints(max_length=100)] | None = None
    unit_text: Annotated[str, StringConstraints(max_length=32)] | None = None
    measured_at: AwareDatetime | None = None


class Report(Input):
    request_id: UUID
    input_mode: Literal["voice", "text", "vitals"]
    language_tag: Language = "en"
    confirmed_text: Text | None = None
    answers: dict[str, StrictStr | StrictBool] = Field(default_factory=dict, max_length=32)
    vitals: list[Reading] = Field(default_factory=list, max_length=32)


class Revision(Input):
    expected_revision: Annotated[int, Field(strict=True, gt=0)]


class Review(Revision):
    reason: Text
    next_state: Literal["review", "waiting", "consulting"] | None = None


class Override(Revision):
    priority_level: Level
    reason: Text


class Availability(Input):
    status: Literal["available", "break", "off"]


class Duty(Input):
    on_duty: StrictBool


class Assignment(Revision):
    department_id: UUID
    doctor_id: UUID
    reason: Text


class Withdrawal(Revision):
    visit_state: Literal["cancelled", "no_show"]
    reason: Text


class Comparison(Input):
    department_queues: bool = False
    volume: int = Field(default=100, ge=25, le=150)
    surge: Literal[1, 2] = 1
    fixture_code: Text
    doctor_counts: list[Annotated[int, Field(strict=True, ge=1, le=10)]] = Field(
        min_length=2, max_length=2
    )
    seed: Annotated[int, Field(strict=True, ge=0, le=2147483647)]


class VisitSummary(BaseModel):
    id: UUID
    token: str
    visit_state: State
    revision_no: int
    arrived_at: AwareDatetime
    estimated_wait_minutes: int | None


class Question(BaseModel):
    key: str
    answer_type: Literal["boolean", "string"]
    prompt: str


class PatientVisit(VisitSummary):
    follow_up_questions: list[Question]


class StaffVisit(VisitSummary):
    priority_level: Level | None
    department_id: UUID | None
    review_due_at: AwareDatetime | None
    doctor_id: UUID | None


class VisitList(BaseModel):
    items: list[VisitSummary]


class StaffList(BaseModel):
    items: list[StaffVisit]


class Queue(BaseModel):
    emergency: list[StaffVisit]
    review: list[StaffVisit]
    intake: list[StaffVisit]
    waiting: list[StaffVisit]
    consulting: list[StaffVisit]


class ReportResult(BaseModel):
    report_id: UUID
    visit_id: UUID
    revision_no: int
    visit_state: State
    follow_up_questions: list[Question]
    field_warnings: list[str]


class OpenAlert(BaseModel):
    id: UUID
    visit_id: UUID
    alert_kind: AlertKind
    reason: str
    opened_at: AwareDatetime
    revision_no: int


class AlertList(BaseModel):
    items: list[OpenAlert]


class StoredReading(Reading):
    validation_state: Literal["valid", "flagged", "missing"]


class StoredReport(BaseModel):
    id: UUID
    confirmed_text: str | None
    reported_at: AwareDatetime
    answers: dict[str, str | bool]
    vitals: list[StoredReading]


class Assessment(BaseModel):
    report_id: UUID
    source_kind: Literal["model", "rules", "nurse", "demo"]
    suggested_level: Level | None
    outcome: Literal["routine", "review", "emergency"]
    reason: str
    assessed_at: AwareDatetime


class ClinicalVisit(StaffVisit):
    reports: list[StoredReport]
    assessments: list[Assessment]
    routing_reason: str | None
