import os
from dotenv import load_dotenv
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ops_agent.db")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
MAX_ITERATIONS = int(os.getenv("MAX_ITERATIONS", "8"))
TOKEN_BUDGET = int(os.getenv("TOKEN_BUDGET", "12000"))
