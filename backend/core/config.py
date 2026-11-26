import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
LLM_PROVIDER = os.environ["LLM_PROVIDER"]
LLM_MODEL = os.environ["LLM_MODEL"]
IMAGE_MODEL = os.environ["IMAGE_MODEL"]
TTS_MODEL = os.environ["TTS_MODEL"]
ADMIN_EMAILS = [e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()]
MAX_UPLOAD_MB = int(os.environ["MAX_UPLOAD_MB"])
APP_NAME = "slidemind"
