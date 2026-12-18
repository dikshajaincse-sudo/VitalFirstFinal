import os
from datetime import timedelta
from uuid import UUID, uuid4

from .auth import PASSWORDS, now
from .config import review_minutes
from .db import Repository, engine

DEPARTMENT_ID = UUID("e1111111-1111-4111-8111-111111111111")
DEMO_TOKEN = "VF-104"


def seed(repo, password):
    if len(password) < 12:
        raise ValueError("Choose a private demo seed password of at least 12 characters.")
    accounts = {}
    for label, role in (
        ("demo_patient", "patient"),
        ("demo_patient_b", "patient"),
        ("demo_nurse", "nurse"),
        ("demo_doctor", "doctor"),
        ("demo_doctor_b", "doctor"),
        ("demo_operator", "operator"),
    ):
        account = repo.one("accounts", login_name=label)
        if not account:
            account = repo.insert(
                "accounts", login_name=label, role_code=role, password_hash=PASSWORDS.hash(password)
            )
        if account["role_code"] != role:
            raise ValueError(f"Unexpected demo role for {label}.")
        accounts[label] = account
    if not repo.one("departments", id=DEPARTMENT_ID):
        repo.insert("departments", id=DEPARTMENT_ID, department_name="Demo OPD")
    for label in ("demo_doctor", "demo_doctor_b"):
        account_id = accounts[label]["id"]
        if not repo.one("doctors", account_id=account_id):
            repo.insert("doctors", account_id=account_id, department_id=DEPARTMENT_ID, on_duty=True)
    if repo.one("visits", token=DEMO_TOKEN):
        return
    stamp = now()
    minutes = review_minutes(3)
    patient = accounts["demo_patient"]
    visit = repo.insert(
        "visits",
        patient_id=patient["id"],
        registration_id=uuid4(),
        token=DEMO_TOKEN,
        arrived_at=stamp,
        visit_state="waiting",
        priority_level=3,
        department_id=DEPARTMENT_ID,
        review_due_at=stamp + timedelta(minutes=minutes) if minutes else None,
    )
    report = repo.insert(
        "reports",
        visit_id=visit["id"],
        submitted_by=patient["id"],
        request_id=uuid4(),
        input_mode="text",
        language_tag="en",
        confirmed_text="Mild discomfort",
        answers={},
        reported_at=stamp,
    )
    repo.insert(
        "assessments",
        report_id=report["id"],
        source_kind="demo",
        suggested_level=3,
        outcome="routine",
        reason="Synthetic baseline for the VF-104 walkthrough.",
        based_on_revision=1,
        assessed_at=stamp,
    )
    repo.insert(
        "audit_events",
        visit_id=visit["id"],
        event_kind="routing_suggested",
        actor_id=None,
        reason="Synthetic fixture uses the Demo OPD department.",
        event_at=stamp,
        details={"department_id": str(DEPARTMENT_ID)},
    )


if __name__ == "__main__":
    with engine().begin() as connection:
        seed(Repository(connection), os.environ["DEMO_SEED_PASSWORD"])
    print("Synthetic accounts and VF-104 are ready.")
