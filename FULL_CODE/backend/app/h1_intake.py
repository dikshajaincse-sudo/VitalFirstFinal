"""Map existing portal reports to the H1 intake contract. Never mutate raw records."""

from .h1_rules import EMERGENCY, assess, number


def intake(registration, complaint, readings, context=None):
    registration = registration or {}
    profile = registration.get("nurse_correction") or registration
    context = context or {}
    row = dict(
        age_years=profile.get("age"),
        sex={"male": "M", "female": "F"}.get(profile.get("sex"), "Other"),
        age_months=context.get("age_months"),
        pregnant=context.get("pregnant", "unknown"),
        arrival_mode=context.get("arrival_mode", "walk-in"),
        chief_complaint=" ".join(filter(None, (complaint, context.get("additional_symptoms")))),
        known_conditions=context.get("conditions") or profile.get("conditions") or "",
        current_medications=context.get("medications") or profile.get("medications") or "",
    )
    if (
        row["age_months"] is not None
        and profile.get("age") is not None
        and int(row["age_months"]) // 12 != profile["age"]
    ):
        row["age_months"] = None
        row["age_conflict"] = True
    mapping = {
        "spo2": ("spo2_pct", "%"),
        "blood_pressure": ("bp_systolic", "mmHg"),
        "pulse": ("pulse_bpm", "bpm"),
        "temperature": ("temp_c", "°C"),
    }
    warnings = ["age conflict"] if row.get("age_conflict") else []
    candidates = []
    for reading in readings:
        name = reading["vital_name"].casefold().replace("₂", "2")
        if name not in mapping:
            warnings.append("unrecognised reading")
            continue
        key, unit = mapping[name]
        raw = reading.get("raw_value")
        entered = reading.get("unit_text")
        if not reading.get("measured_at"):
            warnings.append(name + " time missing")
        if entered != unit:
            warnings.append(name + " check unit")
            if entered and not (
                name == "temperature" and entered == "°F" and 86 <= number(raw) <= 113
            ):
                continue
        values = {key: raw}
        if name == "blood_pressure":
            parts = str(raw).split("/")
            if len(parts) != 2:
                warnings.append("BP format")
                continue
            values = {key: parts[0], "bp_diastolic": parts[1]}
        if key in row:
            warnings.append("repeated " + name)
        candidates.append(values)
        row.update(values)
    row["warnings"] = warnings
    rule = assess(row)
    # A subsequent normal reading must not hide a critical duplicate.
    for values in candidates:
        if any(row[k] != v for k, v in values.items()):
            previous = assess({**row, **values})
            if previous.limit < rule.limit:
                rule = previous
                row.update(values)
    return row, rule


def message(rule):
    reasons = list(rule.reasons) + list(rule.flags)
    if rule.urgent:
        reasons.insert(0, f"H1 level {rule.limit} · {EMERGENCY}. Immediate staff review required")
    if rule.warnings:
        reasons.append("Verify " + ", ".join(sorted(set(rule.warnings))))
    return ". ".join(reasons)


def route(repo, name=EMERGENCY):
    dept = repo.one("departments", department_name=name)
    return dept["id"] if dept else None


if __name__ == "__main__":
    # Explicit provisioning only. Existing accounts, assignments and departments are untouched.
    import json
    from pathlib import Path
    from uuid import uuid4

    from sqlalchemy.dialects.postgresql import insert

    from .db import Repository, engine
    from .model import manifest_path

    departments = json.loads(Path(manifest_path()).read_text(encoding="utf8"))["departments"]
    if len(set(departments)) != 13 or EMERGENCY not in departments:
        raise ValueError("Invalid department catalogue")
    with engine().begin() as conn:
        table = Repository(conn).table("departments")
        stmt = insert(table).values(
            [dict(id=uuid4(), department_name=name) for name in departments]
        )
        print(
            "Departments added",
            len(
                conn.execute(
                    stmt.on_conflict_do_nothing(index_elements=[table.c.department_name]).returning(
                        table.c.id
                    )
                ).all()
            ),
        )
