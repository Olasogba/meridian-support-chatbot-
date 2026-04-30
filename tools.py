"""Session-aware function tools that wrap the Meridian MCP server.

Design: privileged tools (orders, account) NEVER accept a customer_id
parameter from the LLM. They read it from the session set during login.
This puts the auth boundary in code, not in a prompt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from agents import RunContextWrapper, function_tool
from pydantic import BaseModel, Field

from mcp_client import call_tool


class OrderItem(BaseModel):
    """A single line item the customer wants to order."""

    sku: str = Field(description="Product SKU, e.g. 'MON-0054'.")
    quantity: int = Field(gt=0, description="Number of units; must be > 0.")

UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


@dataclass
class Session:
    """Per-conversation auth + checkout state. Held in Gradio gr.State."""

    customer_id: str | None = None
    customer_email: str | None = None
    pending_items: list[dict[str, Any]] = field(default_factory=list)
    pending_summary: str | None = None

    @property
    def authenticated(self) -> bool:
        return self.customer_id is not None

    def reset_pending(self) -> None:
        self.pending_items = []
        self.pending_summary = None


def _need_auth(ctx: RunContextWrapper[Session]) -> str | None:
    if not ctx.context.authenticated:
        return (
            "I can't do that yet — you need to log in first. "
            "Please share your email and 4-digit PIN."
        )
    return None


# ---------- Public catalog tools ----------


@function_tool
async def list_products(
    ctx: RunContextWrapper[Session],
    category: str | None = None,
) -> str:
    """List products, optionally filtered by category. Only active products are shown.

    Args:
        category: Optional category like 'Computers', 'Monitors', 'Keyboards'.
    """
    return await call_tool(
        "list_products",
        {"category": category, "is_active": True},
    )


@function_tool
async def search_products(ctx: RunContextWrapper[Session], query: str) -> str:
    """Search products by free-text keyword across name and description.

    Args:
        query: Search term, e.g. '4k monitor', 'mechanical keyboard'.
    """
    return await call_tool("search_products", {"query": query})


@function_tool
async def get_product(ctx: RunContextWrapper[Session], sku: str) -> str:
    """Look up a product's current price and stock by SKU.

    Args:
        sku: Product SKU like 'MON-0054'.
    """
    return await call_tool("get_product", {"sku": sku})


# ---------- Auth tools ----------


@function_tool
async def login(
    ctx: RunContextWrapper[Session], email: str, pin: str
) -> str:
    """Authenticate a returning customer with email + 4-digit PIN.

    On success, the session remembers the customer for the rest of the chat.

    Args:
        email: Customer email address.
        pin: 4-digit PIN code.
    """
    try:
        result = await call_tool(
            "verify_customer_pin", {"email": email, "pin": pin}
        )
    except RuntimeError:
        return "Login failed. The email or PIN didn't match. Please try again."

    match = UUID_RE.search(result)
    if not match:
        return (
            "Login response could not be parsed. Please try again or contact "
            "support."
        )
    ctx.context.customer_id = match.group(0)
    ctx.context.customer_email = email
    ctx.context.reset_pending()
    return (
        f"Logged in as {email}. Here are your account details:\n\n{result}"
    )


@function_tool
async def logout(ctx: RunContextWrapper[Session]) -> str:
    """End the current session and clear authentication."""
    ctx.context.customer_id = None
    ctx.context.customer_email = None
    ctx.context.reset_pending()
    return "You have been logged out."


# ---------- Privileged tools ----------


@function_tool
async def my_orders(
    ctx: RunContextWrapper[Session], status: str | None = None
) -> str:
    """List the logged-in customer's orders.

    Args:
        status: Optional filter: draft, submitted, approved, fulfilled, cancelled.
    """
    if msg := _need_auth(ctx):
        return msg
    return await call_tool(
        "list_orders",
        {"customer_id": ctx.context.customer_id, "status": status},
    )


@function_tool
async def my_order_details(
    ctx: RunContextWrapper[Session], order_id: str
) -> str:
    """Get line items for one of the logged-in customer's own orders.

    The order is verified to belong to the logged-in customer before details
    are returned.

    Args:
        order_id: The order UUID, taken from a prior my_orders result.
    """
    if msg := _need_auth(ctx):
        return msg
    own = await call_tool(
        "list_orders", {"customer_id": ctx.context.customer_id}
    )
    if order_id not in own:
        return (
            "That order isn't on your account. I can only show details for "
            "orders you placed."
        )
    return await call_tool("get_order", {"order_id": order_id})


# ---------- Order placement (two-phase confirmation) ----------


@function_tool
async def prepare_order(
    ctx: RunContextWrapper[Session],
    items: list[OrderItem],
) -> str:
    """Stage an order for confirmation. Re-fetches the current price and stock
    for every SKU and stores a pending order on the session. Does NOT charge.

    Always call this before place_order, and always show the returned summary
    to the customer and ask them to confirm before calling place_order.

    Args:
        items: One entry per product the customer wants, each with sku and quantity.
    """
    if msg := _need_auth(ctx):
        return msg
    if not items:
        return "I need at least one item to prepare an order."

    priced: list[dict[str, Any]] = []
    lines: list[str] = []
    total = 0.0
    for item in items:
        sku = item.sku.strip()
        qty = item.quantity
        info = await call_tool("get_product", {"sku": sku})
        price = _extract_price(info)
        if price is None:
            return f"Couldn't read a price for {sku}. Please double-check the SKU."
        line_total = price * qty
        total += line_total
        priced.append(
            {
                "sku": sku,
                "quantity": qty,
                "unit_price": f"{price:.2f}",
                "currency": "USD",
            }
        )
        lines.append(f"  • {qty} × {sku} @ ${price:,.2f} = ${line_total:,.2f}")

    summary = (
        "Pending order — please confirm before I submit:\n"
        + "\n".join(lines)
        + f"\n\nTotal: ${total:,.2f} USD"
    )
    ctx.context.pending_items = priced
    ctx.context.pending_summary = summary
    return summary


@function_tool
async def place_order(ctx: RunContextWrapper[Session]) -> str:
    """Submit the pending order that was staged with prepare_order.

    Only call this after the customer has explicitly confirmed (e.g. 'yes',
    'place it', 'go ahead'). Takes no arguments — uses the pending order on
    the session.
    """
    if msg := _need_auth(ctx):
        return msg
    if not ctx.context.pending_items:
        return (
            "There's no pending order to place. Please use prepare_order "
            "first so the customer can review the totals."
        )
    try:
        result = await call_tool(
            "create_order",
            {
                "customer_id": ctx.context.customer_id,
                "items": ctx.context.pending_items,
            },
        )
    except RuntimeError as e:
        ctx.context.reset_pending()
        return f"Order could not be placed: {e}"
    ctx.context.reset_pending()
    return result


# ---------- helpers ----------

_PRICE_RE = re.compile(r"\$\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)")


def _extract_price(formatted: str) -> float | None:
    match = _PRICE_RE.search(formatted)
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


ALL_TOOLS = [
    list_products,
    search_products,
    get_product,
    login,
    logout,
    my_orders,
    my_order_details,
    prepare_order,
    place_order,
]
