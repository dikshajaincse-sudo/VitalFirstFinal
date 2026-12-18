"""Chandrapuri synthetic teaching rubric only. No patient identifiers or ML dependencies."""

import math
import re
import unicodedata
from dataclasses import dataclass

EMERGENCY = "Emergency/Casualty"
EMPTY = {
    "",
    "-",
    "--",
    ".",
    "?",
    "??",
    "na",
    "nan",
    "opd",
    "same",
    "check",
    "xx",
    "....",
    "doctor ko dikhana hai",
    "language not understood",
}
VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")


def clean(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"([a-z])\1{2,}", r"\1", text)
    return " ".join(text.split())


def number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else math.nan
    except (TypeError, ValueError):
        return math.nan


@dataclass(frozen=True)
class Assessment:
    limit: int
    reasons: tuple
    flags: tuple
    warnings: tuple
    assessable: bool
    age: float
    vitals: tuple
    pregnant: bool
    guidance: int | None

    @property
    def urgent(self):
        return self.limit <= 2


def assess(row):
    s, d, p, t, o = (number(row.get(k)) for k in VITALS)
    warnings = list(row.get("warnings", ()))
    age = number(row.get("age_years"))
    months = number(row.get("age_months"))
    if 0 <= months < 24:
        age = months / 12
    elif age == 0:
        warnings.append("confirm infant age in months")
    if math.isnan(age):
        warnings.append("age missing")
    if 86 <= t <= 113:
        t = (t - 32) * 5 / 9
        warnings.append("possible Fahrenheit converted")
    if 20 <= s < d <= 260:
        s, d = d, s
        warnings.append("possible reversed BP")

    def valid(x, lo, hi, k):
        if lo <= x <= hi:
            return x
        warnings.append(k + (" missing" if math.isnan(x) else " invalid"))
        return math.nan

    s, d, p, t, o = tuple(
        valid(x, a, b, k)
        for x, a, b, k in zip(
            (s, d, p, t, o), (20, 20, 25, 30, 50), (260, 260, 250, 45, 100), VITALS
        )
    )
    usable = sum(map(math.isfinite, (p, t, o))) + int(math.isfinite(s) and math.isfinite(d))
    text = clean(row.get("chief_complaint"))
    info = text not in EMPTY and any(c.isalpha() for c in text)
    hist = clean(row.get("known_conditions")) + " " + clean(row.get("current_medications"))

    def has(pattern):
        for match in re.finditer(pattern, text):
            if not re.search(
                r"\b(no|denies|without|not having|no history of)\s+$", text[: match.start()]
            ) and not re.match(r"\s+(nahi|nahin|नहीं)\b", text[match.end() :]):
                return True
        return False

    pregnant = (
        row.get("pregnant") == "Y"
        or has(r"\bpregnant\b|pregnancy|garbhvati|गर्भवती")
        or bool(re.search(r"\bpregnant\b|pregnancy", hist))
    )
    diabetic = bool(
        re.search(r"diabet|t2dm|\bdm\b|insulin|sugar|metformin|glimepiride", hist + " " + text)
    )
    fever = has(r"fever|bukha?r|taap|jor hoy|बुखार|జ్వరం")
    altered = has(
        "confus|drows|unresponsive|not responding|not recogni|behosh|hosh nahi|behki|unconscious|बेहोश"
    )
    seizure = has(r"convuls|seizure|\bfits\b|had a fit|jhatke|daura|झटके")
    distress = has(
        "severe breathing difficulty|severe respiratory distress|severe shortness of breath|cannot speak full|struggling to breathe|cannot breathe|can't breathe|gasping|chest indrawing|chest sucking in|choking|saans nahi le|saans ukhad|pasli chal|साँस नहीं|ఊపిరి ఆడటం లేదు"
    )
    cold = has("cold limbs|cold clammy|haath paair thande|very little urine")
    sweating = has("sweat|pasina|paseena")
    flags = []

    def flag(code, condition):
        if condition:
            flags.append("RF_" + code)

    flag("RESP_DISTRESS", distress)
    flag("ALTERED_SENSORIUM", altered)
    flag("SEIZURE", seizure)
    flag("HIGH_FEVER_INFANT", age < 0.25 and t >= 38)
    flag(
        "CHEST_PAIN_CARDIAC",
        (
            has(
                r"chest (?:pain|pressure|tightness|heaviness|mein dard)|pressure in chest|(?:seene|chhati) me(?:in)? dard|सीने में दर्द|छाती में दर्द|ఛాతి నొప్పి|chaati noppi|buke byatha|nenju vali|chhatit dukh"
            )
            and not has("injury|only when coughing|after meals|chest wall")
        )
        or (
            diabetic
            and has("ghabrahat|sudden uneasiness|burning in stomach")
            and (sweating or has("breathless|gas|shortness of br"))
        ),
    )
    flag(
        "STROKE_SIGNS",
        has(
            "face droop|face deviated|mouth tilted|mu[n]?h tedha|slurred|one.side.*weak|one.sided weakness|sudden.*cannot speak|मुँह टेढ़ा"
        ),
    )
    flag(
        "SEVERE_BLEEDING",
        has(
            "vomiting blood|blood in vomit|black (?:tarry )?stool|coughing up (?:large|lots)|khoon ki ulti|kaali tatti"
        ),
    )
    flag(
        "PREGNANCY_BLEEDING",
        (pregnant and has("bleeding|khoon ja|blood from vagina"))
        or has("heavy bleeding after delivery"),
    )
    flag(
        "ECLAMPSIA_SIGNS",
        (pregnant or has("recently delivered|after delivery"))
        and (
            seizure
            or has(
                "severe headache|blurred vision|blurring of vision|upper abdominal pain|swelling of face|swollen hands"
            )
        ),
    )
    flag(
        "REDUCED_FETAL_MOVEMENT",
        has("reduced fetal|absent fetal|baby.*not moving|bachcha hil nahi|baby movements reduced"),
    )
    poison = has(
        r"poisoning|swallowed.*(?:pesticide|kerosene)|consumed insecticide|overdose|zeher|keetnashak|कीटनाशक|rat poison|pesticide.*froth"
    )
    flag("POISONING", poison)
    flag(
        "SNAKEBITE", has(r"snake ?bit|bitten by (?:a )?snake|saan?p\b|paamu|paambu|साँप|सांप|పాము కాటు")
    )
    flag(
        "SCORPION_STING",
        has("scorpion|bichhu|bichhoo|vinchu|बिच्छू")
        and (age < 12 or cold or sweating or has("vomit|breathless")),
    )
    danger = has("letharg|unable to drink|not able to drink|cannot drink|unable to breastfeed")
    flag(
        "SEVERE_DEHYDRATION",
        has("loose motion|diarr|vomit|dast")
        and (danger or has("sunken eyes|faint|skin pinch|very little urine|chakkar khake gir")),
    )
    flag(
        "CHILD_DANGER_SIGNS",
        age < 5 and (danger or seizure or has("vomiting everything|unconscious")),
    )
    heat = has("heat exposure|working in sun|heat stroke") and has("confus|collapse|very hot")
    stiff = has("neck stiffness|stiff neck")
    flag("HEAT_STROKE", heat)
    flag(
        "SEPSIS_SIGNS",
        not heat
        and fever
        and (cold or (age >= 15 and altered and not stiff) or "chemotherapy" in hist + text),
    )
    flag(
        "MENINGITIS_SIGNS",
        not heat and fever and (stiff or (age < 15 and has("confus|unresponsive|behki"))),
    )
    flag(
        "DENGUE_WARNING",
        fever
        and has(r"\b[2-7] (?:days?|din)")
        and not has("loose motion|burning urine|discharge|right lower|pelvic|jaundice")
        and has(
            "abdominal pain|persistent vomiting|vomiting everything|bleeding gums|black stools|letharg|restless|giddiness"
        ),
    )
    flag(
        "SUICIDAL",
        has("suicid|self.harm|end my life|want to die|does not want to live|marne ka")
        or (poison and has("quarrel|godava|jhagda")),
    )
    flag(
        "ACUTE_PSYCHOSIS_AGITATION",
        has("violent behavio|danger to others|acutely agitated|maarne daud"),
    )
    flag(
        "TRAUMA_MAJOR",
        has(
            "hit by (?:a )?(?:truck|bus)|thrown off|fell from (?:a )?(?:roof|tree|height|first floor)|chhat se gir|ped se gir|road accident.*head injury|head injury.*(?:blackout|vomit|confus)"
        ),
    )
    allergic = has(
        "throat closing|gala band|lips and face swollen|hont aur|(?:allerg|reaction).*(?:swelling|swollen|breath|collapse)"
    )
    flag("ANAPHYLAXIS", allergic)
    flag(
        "DKA_SIGNS",
        diabetic
        and has("very high sugar")
        and has("vomit|abdominal pain|deep fast breathing|drows"),
    )
    flag(
        "HYPOGLYCAEMIA",
        diabetic
        and bool(re.search("insulin|sugar tablets|glimepiride|low sugar", hist + text))
        and (sweating or altered or has("shaking|kaanp|odd behav")),
    )
    flag(
        "ACUTE_ABDOMEN",
        has(
            "stuck painful hernia|severe abdominal pain.*(?:hard|distended|no stool|no gas)|missed period.*severe.*one.side|period missed.*severe.*one.side"
        ),
    )
    flag(
        "THUNDERCLAP_HEADACHE",
        has("thunderclap|worst.ever headache|worst headache|sar phat|sudden severe headache"),
    )
    flag("TESTICULAR_TORSION", has("sudden severe testicular pain|andkosh.*achanak"))
    flag(
        "EYE_EMERGENCY",
        has(
            "sudden loss of vision|suddenly cannot see|(?:chemical|lime|acid).*eye|eye.*chemical|aankh.*chuna"
        ),
    )
    flag(
        "BURNS_MAJOR",
        has("large burns|burns (?:of|on) (?:the )?(?:face|chest)|burn.*breathing|bht jal gay"),
    )
    reasons = []

    def check(name, hit):
        if hit:
            reasons.append(name)

    check(
        "Life-threatening signs",
        has(
            "unresponsive|responds only to pain|convulsing now|still convulsing|gasping|blue lips|not breathing|uncontrolled (?:major )?bleeding|bleeding.*(?:will not|won't) stop|throat closing|khoon band nahi"
        )
        or (cold and has("collapse") and has("weak fast pulse"))
        or (allergic and has("collapse"))
        or (poison and has("frothing|heavy secretions"))
        or (diabetic and altered and has("low sugar")),
    )
    # Primer §3 A–D. Use the same comparison and value for the decision and explanation.
    def vital(label, value, op, threshold, unit, group=""):
        if not math.isfinite(value):
            return
        hit = {"<": value < threshold, "≤": value <= threshold,
               ">": value > threshold, "≥": value >= threshold}[op]
        check(f"{label} {value:g} {unit} ({op} {threshold:g}{group})", hit)

    vital("Severe hypoxia · SpO₂", o, "<", 90 if distress else 85, "%",
          " with severe distress" if distress else "")
    if math.isfinite(age):
        bp_limit = 80 if age >= 10 else 70 + 2 * int(age) if age >= 1 else 60 if months == 0 else 70
        vital("Severe hypotension · systolic", s, "<", bp_limit, "mmHg", ", age adjusted")
    if age < 8:
        vital("Child bradycardia · pulse", p, "<", 60, "bpm", ", under 8 years")
    critical = bool(reasons)
    vital("Oxygen danger · SpO₂", o, "<", 92, "%")
    if age < 0.25:
        vital("Infant temperature", t, "<", 36, "°C", ", under 3 months")
        vital("Infant fever", t, "≥", 38, "°C", ", under 3 months")
    else:
        vital("Temperature danger", t, "≤", 35, "°C")
    if age < 0.25 and math.isfinite(months):
        vital("Pulse", p, ">", 180, "bpm", ", under 3 months")
    elif age < 3:
        vital("Pulse", p, ">", 160, "bpm", ", 3 months to under 3 years or months unknown")
    elif age < 8:
        vital("Pulse", p, ">", 140, "bpm", ", 3 to under 8 years")
    else:
        if age < 16:
            vital("Pulse", p, ">", 120, "bpm", ", 8 to under 16 years")
        else:
            vital("Pulse", p, "≥", 131, "bpm")
        vital("Pulse", p, "≤", 40, "bpm")
    if age >= 10 or math.isnan(age):
        vital("Systolic BP", s, "≤", 90, "mmHg")
    if age >= 16 or math.isnan(age):
        vital("Systolic BP", s, "≥", 220, "mmHg")
    if pregnant:
        vital("Pregnancy · systolic", s, "≥", 160, "mmHg")
        vital("Pregnancy · diastolic", d, "≥", 110, "mmHg")
    danger = bool(reasons or flags)
    check(f"Amber SpO₂ {o:g}% (92–93%)", 92 <= o <= 93)
    if age >= 0.25:
        vital("Amber temperature", t, "≥", 39.1, "°C")
    check(f"Amber pulse {p:g} bpm (111–130)", age >= 16 and 111 <= p <= 130)
    if pregnant:
        check(f"Amber pregnancy systolic {s:g} mmHg (140–159)", 140 <= s < 160)
        check(f"Amber pregnancy diastolic {d:g} mmHg (90–109)", 90 <= d < 110)
    limit = 1 if critical else 2 if danger else 3 if reasons else 4 if age < 0.25 else 5
    if limit == 4:
        reasons.append("Infant under 3 months · at least Level 4")
    # Resource guidance only. A clinician must confirm the actual resources needed.
    resources = sum(
        has(pattern)
        for pattern in (
            "blood test|urine test|sputum test",
            "ecg",
            "x.ray",
            "ultrasound|ct scan|mri",
            "iv fluids",
            "injection of rabies|nebulis",
            "stitches|suturing|drainage|nasal packing",
            "supervised ors",
        )
    )
    guidance = (
        3
        if resources >= 2 or has("fracture reduction|appendicitis|pneumonia|deep dog bite")
        else 4
        if resources
        else 5
        if has("refill|certificate|routine check")
        else None
    )
    return Assessment(
        limit,
        tuple(reasons),
        tuple(flags),
        tuple(warnings),
        info or usable > 1,
        age,
        (s, d, p, t, o),
        pregnant,
        guidance,
    )
