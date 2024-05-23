"""Turn Atlassian Document Format (the JSON that API v3 uses for rich text) into plain text."""

from __future__ import annotations

from typing import Any

_BLOCKS = {"paragraph", "heading", "blockquote", "codeBlock", "rule", "panel", "tableRow"}


def to_text(node: Any) -> str:
    """Return the plain text of an ADF document. A plain string is returned as it is."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node.strip()
    lines = _render(node).splitlines()
    return "\n".join(line.rstrip() for line in lines if line.strip())


def _render(node: Any) -> str:
    if not isinstance(node, dict):
        return ""
    kind = node.get("type")
    attrs = node.get("attrs") or {}
    if kind == "text":
        return str(node.get("text", ""))
    if kind == "hardBreak":
        return "\n"
    if kind == "mention":
        return str(attrs.get("text", ""))
    if kind == "emoji":
        return str(attrs.get("text") or attrs.get("shortName", ""))
    if kind in {"inlineCard", "blockCard"}:
        return str(attrs.get("url", ""))
    if kind == "status":
        return f"[{attrs.get('text', '')}]"
    if kind == "date":
        return str(attrs.get("timestamp", ""))

    children = "".join(_render(child) for child in node.get("content") or [])
    if kind == "listItem":
        return "- " + children.strip() + "\n"
    if kind == "tableCell" or kind == "tableHeader":
        return children.strip() + " | "
    if kind in _BLOCKS:
        return children + "\n"
    return children
