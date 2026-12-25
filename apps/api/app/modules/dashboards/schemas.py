import uuid
from pydantic import BaseModel

from app.modules.finance.schemas import CampusFinancialRow


class OwnerOverviewOut(BaseModel):
    period_key: str
    campus_id: uuid.UUID | None
    active_enrolments: int
    attendance_present_today: int
    pending_admissions: int
    outstanding_dues_paisa: int
    receipts_paisa: int
    other_income_paisa: int
    expenses_paisa: int
    refunds_paisa: int
    net_paisa: int
    campus_breakdown: list[CampusFinancialRow]


class ReceptionQueueOut(BaseModel):
    open_enquiries: int
    pending_admissions: int
    issued_documents_count: int


class AccountsQueueOut(BaseModel):
    period_key: str
    total_collections_paisa: int
    outstanding_dues_paisa: int
    pending_expense_approvals: int
    unmatched_bank_settlements: int
