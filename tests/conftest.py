"""pytest configuration and shared fixtures."""
import os

# Must be set before truckbot modules are imported
os.environ.setdefault("BOT_TOKEN", "1234567890:AAAAAAAAAAAAAAAAAAAAABBBBBBBBBBBbbbb")
os.environ.setdefault("DATABASE_URL", "postgresql://localhost/truckbot_test")
os.environ.setdefault("ORS_API_KEY", "test_ors_key")
os.environ.setdefault("ALLOWED_IDS", "111222333")
os.environ.setdefault("ORS_BASE_URL", "http://localhost:19191")
os.environ.setdefault("WEBHOOK_SECRET", "")
