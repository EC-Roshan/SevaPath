import os
from pathlib import Path
from dotenv import load_dotenv

# Search for .env in current directory or parent directory
env_path = Path(".env")
if not env_path.exists():
    env_path = Path("..") / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    if os.getenv("VERCEL"):
        # Vercel serverless functions have a read-only filesystem except /tmp
        DATABASE_URL = "sqlite:////tmp/sevapath.db"
    else:
        # Always resolve to a consistent database file inside backend/
        base_dir = Path(__file__).resolve().parent
        db_file = (base_dir / "sevapath.db").as_posix()
        DATABASE_URL = f"sqlite:///{db_file}"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
JWT_SECRET = os.getenv("JWT_SECRET", "sevapath_dev_secret_key_change_me_in_prod")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
PORT = int(os.getenv("PORT", "8000"))

# Development-only Admin credentials (override via environment variables)
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@sevapath.org").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "AdminSevaPath123!")
ADMIN_NAME = os.getenv("ADMIN_NAME", "SevaPath System Admin").strip()

# SMS Configuration (Task 9) - Demo mode is default
SMS_ENABLED = os.getenv("SMS_ENABLED", "false").strip().lower() in ("1", "true", "yes")
SMS_MODE = os.getenv("SMS_MODE", "demo").strip().lower()  # "demo" or "live"
SMS_PROVIDER = os.getenv("SMS_PROVIDER", "twilio").strip().lower()
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "").strip()
TWILIO_MESSAGING_SERVICE_SID = os.getenv("TWILIO_MESSAGING_SERVICE_SID", "").strip()
SMS_ALLOWED_RECIPIENTS = [
    p.strip() for p in os.getenv("SMS_ALLOWED_RECIPIENTS", "").split(",") if p.strip()
]

# Development-only attendance window override for live demo without waiting for mission date
ALLOW_DEMO_ATTENDANCE_WINDOW = os.getenv("ALLOW_DEMO_ATTENDANCE_WINDOW", "false").strip().lower() in ("1", "true", "yes")

# Batch 3: Reliability & Experience Thresholds (configurable academic prototype rules)
RELIABILITY_MIN_OUTCOMES = int(os.getenv("RELIABILITY_MIN_OUTCOMES", "3"))

