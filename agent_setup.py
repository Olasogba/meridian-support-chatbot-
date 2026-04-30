"""Agent factory for the Meridian support chatbot."""
from __future__ import annotations

from agents import Agent

from config import MODEL
from prompts import SYSTEM_PROMPT
from tools import ALL_TOOLS, Session


def build_agent() -> Agent[Session]:
    return Agent[Session](
        name="Meri",
        instructions=SYSTEM_PROMPT,
        model=MODEL,
        tools=ALL_TOOLS,
    )
