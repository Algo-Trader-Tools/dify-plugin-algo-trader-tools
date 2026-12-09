"""A short text for each answer, for the chat and for a workflow's `text` output. The full answer is the JSON."""

from __future__ import annotations

from typing import Any


def _money(amount: Any, currency: Any) -> str:
    if not isinstance(amount, int | float):
        return "?"
    return f"{amount:,.2f} {currency or ''}".strip()


def account(item: dict[str, Any]) -> str:
    parts = [str(item.get("id")), str(item.get("name") or item.get("login") or "")]
    platform = str(item.get("platform") or "").upper()
    if item.get("login") is not None:
        parts.append(f"{platform} {item.get('login')} @ {item.get('server') or '?'}".strip())
    parts.append(str(item.get("status") or ""))
    if item.get("role"):
        parts.append(f"role: {item['role']}")
    if item.get("credential_kind") == "investor":
        parts.append("read-only (investor password)")
    figures = item.get("figures")
    if isinstance(figures, dict):
        currency = figures.get("currency")
        parts.append(
            f"balance {_money(figures.get('balance'), currency)}, equity {_money(figures.get('equity'), currency)}"
        )
    if item.get("error"):
        parts.append(f"error: {item['error']}")
    return "  ".join(p for p in parts if p)


def _state(active: Any) -> str:
    return "active" if active else "paused"


def copier(item: dict[str, Any]) -> str:
    master = item.get("master") if isinstance(item.get("master"), dict) else {}
    followers = item.get("followers") if isinstance(item.get("followers"), list) else []
    line = (
        f"{item.get('id')}  {item.get('name')}  {_state(item.get('is_active'))}  "
        f"master: {master.get('name') or item.get('master_id')}  followers: {len(followers)}"
    )
    if isinstance(item.get("open_copies"), int):
        line += f"  open copies: {item['open_copies']}"
    return line


def follower(item: dict[str, Any]) -> str:
    account_ = item.get("account") if isinstance(item.get("account"), dict) else {}
    status = item.get("status") if isinstance(item.get("status"), dict) else {}
    line = (
        f"{item.get('id')}  account: {account_.get('name') or item.get('account_id')}  "
        f"{_state(item.get('is_active'))}  {item.get('lot_mode')} {item.get('lot_value')}"
    )
    if status.get("state"):
        line += f"  engine: {status['state']}"
    if status.get("message"):
        line += f" ({status['message']})"
    return line


def event(item: dict[str, Any]) -> str:
    detail = item.get("detail") if isinstance(item.get("detail"), dict) else {}
    what = " ".join(str(detail[k]) for k in ("side", "volume", "symbol") if detail.get(k) is not None)
    line = f"{item.get('received_at')}  {item.get('action')}  ticket {item.get('master_ticket')}"
    if what:
        line += f"  {what}"
    line += "  ok" if item.get("ok") else "  failed"
    if item.get("message"):
        line += f": {item['message']}"
    return line


def dedicated_ip(item: dict[str, Any]) -> str:
    accounts = item.get("accounts") if isinstance(item.get("accounts"), list) else []
    return f"{item.get('id')}  {item.get('address')}  accounts: {len(accounts)}"


LINES = {
    "account": account,
    "copier": copier,
    "follower": follower,
    "copy_event": event,
    "dedicated_ip": dedicated_ip,
}

NOUNS = {
    "list_accounts": "account",
    "list_copiers": "copier",
    "list_followers": "follower",
    "list_copy_events": "copy event",
    "list_dedicated_ips": "dedicated IP",
}


def _line(item: Any) -> str:
    if not isinstance(item, dict):
        return str(item)
    render = LINES.get(str(item.get("object")))
    return render(item) if render else str(item.get("id") or item)


def describe(operation: str, result: dict[str, Any]) -> str:
    if result.get("deleted") is True and len(result) == 1:
        return "Done: deleted."
    if result.get("object") == "list":
        items = result.get("data") if isinstance(result.get("data"), list) else []
        noun = NOUNS.get(operation, "item")
        if not items:
            return f"No {noun}s."
        lines = [f"{len(items)} {noun}{'s' if len(items) != 1 else ''}:"]
        lines += [_line(item) for item in items]
        if result.get("has_more"):
            lines.append("More on the next page: pass next_cursor as cursor.")
        return "\n".join(lines)
    return _line(result)
