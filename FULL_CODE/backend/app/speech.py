import os
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from .errors import ApiError, unavailable

MAX_AUDIO = 10 * 1024 * 1024
MAX_SECONDS = 60
SAMPLE_RATE = 16000


def model_path():
    folder = Path(
        os.getenv("WHISPER_MODEL_PATH")
        or Path(__file__).resolve().parents[1] / "model-output/whisper"
    )
    return str(folder) if (folder / "model.bin").is_file() else None


@lru_cache(maxsize=1)
def whisper_model(name):
    from faster_whisper import WhisperModel

    return WhisperModel(
        name, device="cpu", compute_type="int8", cpu_threads=3, local_files_only=True
    )


def transcribe(content, hint):
    if len(content) > MAX_AUDIO:
        raise ApiError(413, "AUDIO_TOO_LARGE", "Use a shorter recording.")
    if content.startswith(b"RIFF") and content[8:12] == b"WAVE":
        audio_format = "wav"
    elif content.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in content[:256]:
        audio_format = "matroska"
    else:
        raise ApiError(415, "UNSUPPORTED_MEDIA", "Use WAV or WebM audio.")
    model_name = model_path()
    if not model_name:
        raise unavailable(
            "Voice transcription is unavailable. Type the complaint or ask staff for help."
        )
    # PyAV bundles the codecs. Decode only the in-memory recording and bound the PCM.
    try:
        import av
        import numpy as np

        chunks = []
        count = 0
        with av.open(
            BytesIO(content), format=audio_format, options={"protocol_whitelist": "pipe"}
        ) as source:
            resample = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
            for frame in source.decode(audio=0):
                frame.pts = None
                for converted in resample.resample(frame):
                    count += converted.samples
                    if count > MAX_SECONDS * SAMPLE_RATE:
                        raise ApiError(413, "AUDIO_TOO_LARGE", "Use a shorter recording.")
                    chunks.append(converted.to_ndarray().flatten())
            chunks.extend(part.to_ndarray().flatten() for part in resample.resample(None))
        samples = np.concatenate(chunks).astype(np.float32) / 32768
        if len(samples) > MAX_SECONDS * SAMPLE_RATE:
            raise ApiError(413, "AUDIO_TOO_LARGE", "Use a shorter recording.")
    except ApiError:
        raise
    except ImportError as error:
        raise unavailable("Voice dependencies unavailable. Type the complaint.") from error
    except Exception as error:
        raise ApiError(415, "UNSUPPORTED_MEDIA", "The recording cannot be read.") from error
    try:
        model = whisper_model(model_name)
        # A script hint contains no patient words or symptoms.
        prompts = {
            "hi": "\u0939\u093f\u0928\u094d\u0926\u0940 \u092e\u0947\u0902 \u092c\u093e\u0924\u091a\u0940\u0924\u0964"
        }
        segments, info = model.transcribe(
            samples,
            language=hint,
            task="transcribe",
            beam_size=5,
            condition_on_previous_text=False,
            temperature=0.0,
            vad_filter=True,
            no_repeat_ngram_size=5,
            max_new_tokens=256,
        )
        language = info.language
        if language not in ("en", "hi", "te") or (not hint and info.language_probability < 0.5):
            raise unavailable(
                "Language uncertain. Select English, Hindi or Telugu and retry, or type the complaint."
            )
        if language in prompts:
            segments, _ = model.transcribe(
                samples,
                language=language,
                task="transcribe",
                initial_prompt=prompts[language],
                beam_size=5,
                condition_on_previous_text=False,
                temperature=0.0,
                vad_filter=True,
                no_repeat_ngram_size=5,
                max_new_tokens=256,
            )
        parts = list(segments)
        result = " ".join(segment.text.strip() for segment in parts).strip()
        if (
            not parts
            or any(part.avg_logprob < -1 for part in parts)
            or (language in prompts and result.strip("।. ") in prompts[language])
        ):
            raise unavailable("Speech was unclear. Retry in a quiet place or type the complaint.")
    except ApiError:
        raise
    except Exception as error:
        raise unavailable("Voice transcription is unavailable. Type the complaint.") from error
    expected = {"en": r"[A-Za-z]", "hi": r"[\u0904-\u0939]", "te": r"[\u0c05-\u0c39]"}[language]
    if (
        not re.search(expected, result)
        or "\ufffd" in result
        or re.search(r"(.{2,18})\1{4,}", result)
        or any(
            c.isalpha() and not re.match(r"[a-zA-Z\u0900-\u097f\u0c00-\u0c7f]", c) for c in result
        )
    ):
        raise unavailable(
            "Could not verify the original script. Check the language and retry or type the complaint."
        )
    return dict(transcript=result, language_tag=language)
