import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
RULES_FILE = BASE_DIR / "reglas_segip.md"

MODEL_ID = "gemini-3.5-flash-lite"
MAX_HISTORY_TURNS = 8
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_REPLY_WORDS = 120
ALLOWED_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp"})

load_dotenv(BASE_DIR / ".env", override=True)


def get_api_key() -> str:
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key.startswith("your-api-key"):
        raise RuntimeError(
            "Falta GOOGLE_API_KEY. Copia .env.example a .env y agrega tu clave de Google AI Studio."
        )
    return api_key


@lru_cache(maxsize=1)
def get_client():
    from google import genai

    return genai.Client(api_key=get_api_key().strip())
