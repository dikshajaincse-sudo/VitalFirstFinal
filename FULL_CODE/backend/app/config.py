import os

from dotenv import load_dotenv

load_dotenv()


def database_url():
    url = os.environ["DATABASE_URL"]
    if url.startswith(("postgresql://", "postgres://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    if not url.startswith("postgresql+psycopg://"):
        raise ValueError("A backend PostgreSQL connection is required.")
    return url


def positive_setting(name):
    value = os.getenv(name)
    if value is None:
        return None
    result = int(value)
    if result < 1:
        raise ValueError(f"{name} must be positive.")
    return result


def review_minutes(level):
    values = os.getenv("REVIEW_MINUTES")
    if level is None or not values:
        return positive_setting("UNSCORED_REVIEW_MINUTES")
    levels = [int(value) for value in values.split(",")]
    if len(levels) != 5 or min(levels) < 1:
        raise ValueError("REVIEW_MINUTES requires five positive whole-minute intervals.")
    return levels[level - 1]


def allowed_origins():
    return tuple(
        origin.strip()
        for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    )
