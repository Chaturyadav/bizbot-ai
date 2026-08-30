import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY")
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN")
META_PHONE_NUMBER_ID = os.getenv("META_PHONE_NUMBER_ID")
META_VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", "bizbot_verify_token")
OWNER_PHONE_NUMBER = os.getenv("OWNER_PHONE_NUMBER", "your_owner_number_here")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "10"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_INITIAL_DELAY = float(os.getenv("RETRY_INITIAL_DELAY", "1.0"))
RETRY_BACKOFF_FACTOR = float(os.getenv("RETRY_BACKOFF_FACTOR", "2.0"))



