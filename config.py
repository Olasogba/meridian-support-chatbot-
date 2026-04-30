"""Runtime configuration loaded from environment."""
import os

from dotenv import load_dotenv

load_dotenv(override=False)

MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL", "https://order-mcp-74afyau24q-uc.a.run.app/mcp"
)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("MODEL", "gpt-4o-mini")

if not OPENAI_API_KEY:
    raise RuntimeError(
        "OPENAI_API_KEY is not set. Add it to .env or the environment."
    )
