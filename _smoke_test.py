"""End-to-end smoke test: full agent flow against the live MCP server."""
import asyncio

from agents import Runner

from agent_setup import build_agent
from tools import Session


TEST_EMAIL = "donaldgarcia@example.net"
TEST_PIN = "7912"


async def turn(agent, session, msg, history):
    print(f"\n>>> USER: {msg}")
    history.append({"role": "user", "content": msg})
    result = await Runner.run(agent, input=history, context=session, max_turns=8)
    reply = result.final_output or ""
    print(f"<<< MERI: {reply[:600]}")
    print(f"   (auth={session.authenticated}, customer={session.customer_id}, "
          f"pending={len(session.pending_items)} item(s))")
    history.append({"role": "assistant", "content": reply})
    return reply


async def main() -> None:
    agent = build_agent()
    session = Session()
    history: list[dict] = []

    await turn(agent, session, "What monitors do you sell? Just 3 examples.", history)
    await turn(agent, session, "Show me my recent orders", history)
    await turn(agent, session,
               f"I'm a returning customer. My email is {TEST_EMAIL} and my PIN is {TEST_PIN}.",
               history)
    await turn(agent, session, "Now show me my recent orders", history)
    await turn(agent, session,
               "I'd like to buy 1 of MON-0054. Show me the total before placing it.",
               history)
    await turn(agent, session, "Yes please, go ahead and place it.", history)


if __name__ == "__main__":
    asyncio.run(main())
