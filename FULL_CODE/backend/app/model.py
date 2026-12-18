import json
import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from uuid import UUID

LOG = logging.getLogger(__name__)
FEATURES = {"SpO2": "%", "pulse": "bpm", "temperature": "°C"}


@dataclass(frozen=True)
class ModelJob:
    visit_id: UUID
    report_id: UUID
    revision: int
    text: str
    readings: tuple
    intake: dict | None = None
    advisory: bool = False
    raw: dict = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class Prediction:
    level: int
    department_id: UUID | None
    version: str
    evaluation_set: str
    uncertainty: float | None = None
    department_name: str | None = None
    flags: str = ""


def manifest_path():
    path = Path(
        os.environ.get("MODEL_MANIFEST")
        or Path(__file__).resolve().parents[1] / "model-output/manifest.json"
    )
    return str(path) if path.is_file() else None


def configured():
    return bool(manifest_path())


def ready():
    return configured() and load_models.cache_info().currsize > 0


@lru_cache(maxsize=1)
def load_models(manifest_path):

    file = Path(manifest_path).resolve()
    manifest = json.loads(file.read_text(encoding="utf-8"))
    if manifest["schema_version"] == 2:
        from .h1 import bundle

        bundle(manifest_path)
        return manifest, None, None, None
    from catboost import CatBoostClassifier
    from sentence_transformers import SentenceTransformer

    if manifest["schema_version"] != 1 or manifest["vital_units"] != FEATURES:
        raise ValueError("Unsupported manifest schema or reading units.")
    for name in ("model_version", "encoder_version", "evaluation_set_id"):
        if not isinstance(manifest[name], str) or not manifest[name].strip():
            raise ValueError("A versioned model and evaluation set are required.")
    if not 0 < manifest["minimum_confidence"] <= 1:
        raise ValueError("Invalid model confidence policy.")
    labels = manifest["urgency_labels"]
    if sorted(labels.values()) != [1, 2, 3, 4, 5]:
        raise ValueError("Model must define all five levels.")
    for department in manifest["department_labels"].values():
        UUID(department)
    encoder = SentenceTransformer(
        str(file.parent / manifest["encoder_path"]),
        device="cpu",
        local_files_only=True,
        trust_remote_code=False,
    )
    expected = [f"text_{index}" for index in range(encoder.get_sentence_embedding_dimension())]
    expected += [feature for name in FEATURES for feature in (name, name + "_missing")]
    if manifest["feature_order"] != expected:
        raise ValueError("Model feature definitions do not match the runtime.")
    urgency = CatBoostClassifier()
    urgency.load_model(str(file.parent / manifest["urgency_path"]))
    department = CatBoostClassifier()
    department.load_model(str(file.parent / manifest["department_path"]))
    for classifier, mapping in ((urgency, labels), (department, manifest["department_labels"])):
        if list(classifier.feature_names_) != expected or set(map(str, classifier.classes_)) != set(
            mapping
        ):
            raise ValueError("Model features or classes do not match the manifest.")
    return manifest, encoder, urgency, department


def top_result(classifier, vector, minimum_confidence):
    scores = classifier.predict_proba([vector], thread_count=1)[0]
    index = max(range(len(scores)), key=scores.__getitem__)
    score = float(scores[index])
    return (str(classifier.classes_[index]), score) if score >= minimum_confidence else None


def predict(job):
    try:
        path = manifest_path()
        if not path:
            return None
        manifest, encoder, urgency, department = load_models(path)
        if manifest["schema_version"] == 2:
            from .h1 import infer

            if not job.intake:
                return None
            result = infer([job.intake], path, explain=True)[0]
            job.raw.update(result["raw"])
            if result["triage_level"] == "ABSTAIN":
                return None
            return Prediction(
                result["triage_level"],
                None,
                manifest["model_version"],
                "chronological",
                1 - result["confidence"],
                result["department"],
                result["red_flags"],
            )
        features = encoder.encode(
            job.text, normalize_embeddings=True, show_progress_bar=False
        ).tolist()
        values = dict(job.readings)
        for name in FEATURES:
            value = values.get(name)
            features.extend([value if value is not None else float("nan"), int(value is None)])
        confidence = manifest["minimum_confidence"]
        level = top_result(urgency, features, confidence)
        route = top_result(department, features, confidence)
        if level is not None and route is not None:
            return Prediction(
                manifest["urgency_labels"][level[0]],
                UUID(manifest["department_labels"][route[0]]),
                manifest["model_version"],
                manifest["evaluation_set_id"],
                1 - min(level[1], route[1]),
            )
    except Exception as error:
        LOG.warning("Model inference unavailable (%s)", type(error).__name__)
    return None
