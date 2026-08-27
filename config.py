import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
TOKEN_FILE = "access_token.txt"

if not API_KEY or not API_SECRET or not REDIRECT_URI:
    raise ValueError("Missing values in .env file")