"""Validation helpers at the MCP boundary."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse


JsonObject = dict[str, Any]


def required_string(arguments: JsonObject, name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def optional_string(arguments: JsonObject, name: str) -> str | None:
    value = arguments.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string when provided")
    return value.strip()


def positive_number(arguments: JsonObject, name: str) -> float:
    value = arguments.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{name} must be a positive number")
    return float(value)


def product_url(arguments: JsonObject) -> str:
    value = required_string(arguments, "product_url")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("product_url must be an absolute HTTP(S) product link")
    if (not parsed.path or parsed.path == "/") and not parsed.query:
        raise ValueError("product_url must link to a specific product, not a store homepage")
    return value


def unit_price(arguments: JsonObject) -> Decimal:
    raw = arguments.get("unit_price")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("unit_price must be a positive number")
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("unit_price must be a positive number") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError("unit_price must be a positive number")
    return value


def currency(arguments: JsonObject, name: str = "currency") -> str:
    value = required_string(arguments, name).upper()
    if not re.fullmatch(r"[A-Z]{3}", value):
        raise ValueError(f"{name} must be a three-letter ISO currency code")
    return value

