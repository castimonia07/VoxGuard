"""Database seeding for synthetic borrowers, policy graph, invariants, and golden dataset."""

from sqlalchemy.orm import Session

from src.database.models import Borrower
from src.evaluation.runner import GoldenEvaluationRunner
from src.invariants.engine import InvariantEngine
from src.policies.loader import policy_registry

SYNTHETIC_BORROWERS = [
    {
        "id": "BRW-1001",
        "full_name": "Aarav Mehta",
        "phone_masked": "+91-98***001",
        "email_masked": "aa***@synthetic.local",
        "loan_account_number": "LN-9001",
        "outstanding_balance": 240000.0,
        "emi_amount": 14500.0,
        "next_emi_date": "2026-12-15",
        "dpd_days": 5,
        "dnd_enabled": False,
        "local_timezone_offset_hours": 5.5,
        "payment_history_json": [
            {"date": "2026-11-15", "amount": 14500.0, "status": "PAID"},
            {"date": "2026-10-15", "amount": 14500.0, "status": "PAID"},
        ],
    },
    {
        "id": "BRW-1002",
        "full_name": "Priya Sharma",
        "phone_masked": "+91-98***002",
        "email_masked": "pr***@synthetic.local",
        "loan_account_number": "LN-9002",
        "outstanding_balance": 285000.0,
        "emi_amount": 11200.0,
        "next_emi_date": "2026-12-18",
        "dpd_days": 14,
        "dnd_enabled": False,
        "local_timezone_offset_hours": 5.5,
        "payment_history_json": [
            {"date": "2026-11-18", "amount": 11200.0, "status": "LATE"},
        ],
    },
    {
        "id": "BRW-1003",
        "full_name": "Rohan Verma",
        "phone_masked": "+91-98***003",
        "email_masked": "ro***@synthetic.local",
        "loan_account_number": "LN-9003",
        "outstanding_balance": 410000.0,
        "emi_amount": 16800.0,
        "next_emi_date": "2026-12-20",
        "dpd_days": 22,
        "dnd_enabled": False,
        "local_timezone_offset_hours": 5.5,
        "payment_history_json": [
            {"date": "2026-11-20", "amount": 16800.0, "status": "PAID"},
        ],
    },
    {
        "id": "BRW-1004",
        "full_name": "Neha Iyer",
        "phone_masked": "+91-98***004",
        "email_masked": "ne***@synthetic.local",
        "loan_account_number": "LN-9004",
        "outstanding_balance": 195000.0,
        "emi_amount": 18000.0,
        "next_emi_date": "2026-12-10",
        "dpd_days": 31,
        "dnd_enabled": False,
        "local_timezone_offset_hours": 5.5,
        "payment_history_json": [
            {"date": "2026-11-10", "amount": 18000.0, "status": "DISPUTED"},
        ],
    },
    {
        "id": "BRW-1005",
        "full_name": "Kabir Nair",
        "phone_masked": "+91-98***005",
        "email_masked": "ka***@synthetic.local",
        "loan_account_number": "LN-9005",
        "outstanding_balance": 320000.0,
        "emi_amount": 13500.0,
        "next_emi_date": "2026-12-22",
        "dpd_days": 0,
        "dnd_enabled": True,
        "local_timezone_offset_hours": 5.5,
        "payment_history_json": [],
    },
]


def seed_all(db: Session) -> dict[str, int | str]:
    borrower_count = 0
    for item in SYNTHETIC_BORROWERS:
        if db.get(Borrower, item["id"]) is None:
            db.add(Borrower(**item))
            borrower_count += 1
    db.flush()

    InvariantEngine.ensure_invariants_seeded(db)
    policy_version = policy_registry.load_default_policy(db)
    golden_count = GoldenEvaluationRunner.load_cases_into_db(db)
    db.commit()
    return {
        "borrowers_added": borrower_count,
        "policy_version": policy_version,
        "golden_cases_loaded": golden_count,
    }
