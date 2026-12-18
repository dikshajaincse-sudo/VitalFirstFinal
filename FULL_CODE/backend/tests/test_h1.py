import pytest

from app.h1_rules import assess


@pytest.mark.parametrize(
    "values,limit",
    [
        (dict(spo2_pct=84), 1),
        (dict(spo2_pct=85), 2),
        (dict(spo2_pct=91), 2),
        (dict(spo2_pct=92), 3),
        (dict(spo2_pct=94), 5),
        (dict(spo2_pct=999), 5),
        (dict(pulse_bpm=131), 2),
        (dict(pulse_bpm=130), 3),
        (dict(pulse_bpm=40), 2),
        (dict(age_years=15, pulse_bpm=121), 2),
        (dict(age_years=7, pulse_bpm=59), 1),
        (dict(age_months=2, pulse_bpm=180), 4),
        (dict(age_months=3, pulse_bpm=161), 2),
        (dict(age_months=0, bp_systolic=59), 1),
        (dict(age_years=3, bp_systolic=75), 1),
        (dict(bp_systolic=90), 2),
        (dict(bp_systolic=220), 2),
        (dict(bp_systolic=65, bp_diastolic=120), 5),
        (dict(temp_c=35), 2),
        (dict(temp_c=39.1), 3),
        (dict(temp_c=96), 5),
        (dict(temp_c=38, age_months=2), 2),
        (dict(pregnant="Y", bp_diastolic=110), 2),
        (dict(pregnant="Y", bp_systolic=140), 3),
        (dict(chief_complaint="severe breathing difficulty", spo2_pct=89), 1),
        (dict(chief_complaint="No chest pain"), 5),
        (dict(chief_complaint="chest pain"), 2),
        (dict(chief_complaint="fever and neck stiffness"), 2),
    ],
)
def test_primer(values, limit):
    assert assess({"age_years": 32, **values}).limit == limit


def test_quality():
    result = assess(dict(chief_complaint="-", temp_c=96, spo2_pct=999))
    assert result.warnings and not result.assessable
    assert assess(dict(spo2_pct=81)).urgent
    assert assess(dict(pulse_bpm=70, temp_c=37)).assessable
    assert assess(dict(chief_complaint="fever with confusion", age_years=12)).flags == (
        "RF_ALTERED_SENSORIUM",
        "RF_MENINGITIS_SIGNS",
    )


@pytest.mark.parametrize("age,months,field,edge,limit,adjacent,other", [
    (30,None,"spo2_pct",84,1,85,2), (30,None,"spo2_pct",91,2,92,3),
    (30,None,"spo2_pct",93,3,94,5),
    (0,0,"bp_systolic",59,1,60,4), (0,1,"bp_systolic",69,1,70,4),
    (0,11,"bp_systolic",69,1,70,5), (1,12,"bp_systolic",71,1,72,5),
    (9,None,"bp_systolic",87,1,88,5), (10,None,"bp_systolic",79,1,80,2),
    (10,None,"bp_systolic",90,2,91,5), (16,None,"bp_systolic",220,2,219,5),
    (15,None,"bp_systolic",220,5,219,5),
    (0,2,"pulse_bpm",181,2,180,4), (0,3,"pulse_bpm",161,2,160,5),
    (2,None,"pulse_bpm",161,2,160,5), (3,None,"pulse_bpm",141,2,140,5),
    (7,None,"pulse_bpm",59,1,60,5), (8,None,"pulse_bpm",40,2,41,5),
    (8,None,"pulse_bpm",121,2,120,5), (15,None,"pulse_bpm",121,2,120,5),
    (16,None,"pulse_bpm",131,2,130,3), (16,None,"pulse_bpm",111,3,110,5),
    (16,None,"pulse_bpm",40,2,41,5),
    (0,2,"temp_c",35.9,2,36,4), (0,2,"temp_c",38,2,37.9,4),
    (0,3,"temp_c",35,2,35.1,5), (0,3,"temp_c",39.1,3,39,5),
])
def test_primer_edges(age, months, field, edge, limit, adjacent, other):
    for value, expected in ((edge, limit), (adjacent, other)):
        rule = assess({"age_years": age, "age_months": months, field: value})
        assert rule.limit == expected
        if expected < 4:
            assert any(str(value) in reason for reason in rule.reasons)


@pytest.mark.parametrize("field,lower,upper", [("bp_systolic",140,160), ("bp_diastolic",90,110)])
def test_pregnancy_edges(field, lower, upper):
    for x, expected in [(lower-1,5), (lower,3), (upper-1,3), (upper,2)]:
        row = {"age_years": 27, field: x}
        assert assess(dict(row, pregnant="Y")).limit == expected
        assert assess(dict(row, pregnant="N")).limit == 5


def test_safety_normalization_and_distress():
    import math
    from app.h1_intake import intake, message

    invalid = assess(dict(bp_systolic=0, bp_diastolic=0, spo2_pct=999, pulse_bpm="bad"))
    assert all(math.isnan(x) for x in invalid.vitals) and not invalid.assessable
    assert assess(dict(temp_c=101.3)).vitals[3] == pytest.approx(38.5)
    infant = assess(dict(temp_c=101.3, age_years=0, age_months=1))
    assert infant.limit == 2 and "RF_HIGH_FEVER_INFANT" in infant.flags
    for spo, limit in [(89,1), (90,2)]:
        assert assess(dict(spo2_pct=spo, chief_complaint="severe respiratory distress")).limit == limit
    _, rule = intake({"age": 30}, "", [
        dict(vital_name="SpO2", raw_value=x, unit_text="%", measured_at=True)
        for x in ("82", "98")
    ])
    assert rule.limit == 1 and "82 %" in message(rule)


def test_safety_precedes_uncertainty_and_wrong_department():
    """Inject probability vectors at the policy boundary, not model predictions."""
    import numpy as np
    from app.h1 import decide
    from app.h1_rules import EMERGENCY

    policy = dict(departments=["General Medicine", EMERGENCY], codes=[],
                  flag_cut=0, urgent_cut=.9, review_cut=.3)
    critical = assess(dict(age_years=23, spo2_pct=82))
    routine = assess(dict(age_years=23, chief_complaint="refill"))
    probs = (np.array([[.2] * 5, [0, 0, 0, 0, 1], [.2] * 5]),
             np.array([[1, 0]] * 3), np.empty((3, 0)))
    outcomes = decide(probs, [critical, critical, routine], policy)
    for result in outcomes[:2]:
        assert result["triage_level"] == 1 and result["department"] == EMERGENCY
    assert outcomes[2]["triage_level"] == "ABSTAIN"
