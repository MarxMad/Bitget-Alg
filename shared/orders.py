"""
Order sizing and position reading, shared by every bot.

Bitget rejects quantities that are not a multiple of the contract step, and the
v3 position endpoint returns size (`total`) and `markPrice` but no notional.
Both are easy to get wrong in a way that only shows up with live orders, so they
live here once.
"""

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from typing import Dict, Optional

from shared.bitget_client import unwrap


class BitgetError(RuntimeError):
    """Bitget answered with an error code."""

    def __init__(self, code, msg):
        super().__init__(f"{code}: {msg}")
        self.code = str(code)
        self.msg = msg


def ok(resp: dict) -> dict:
    """Return the response, or raise. An error must never read as 'no positions'."""
    if str(resp.get("code")) != "00000":
        raise BitgetError(resp.get("code"), resp.get("msg"))
    return resp


@dataclass(frozen=True)
class Spec:
    """Contract rules needed to build a valid order."""
    symbol: str
    qty_step: Decimal
    min_qty: Decimal
    min_usdt: Decimal


def load_specs(client) -> Dict[str, Spec]:
    out = {}
    for d in unwrap(ok(client.get_instruments())):
        try:
            step = Decimal(d["quantityMultiplier"])
            out[d["symbol"]] = Spec(d["symbol"], step, Decimal(d["minOrderQty"]),
                                    Decimal(d.get("minOrderAmount") or "5"))
        except (KeyError, ArithmeticError):
            continue
    return out


def qty_for(usdt: float, price: float, spec: Spec, at_least_min: bool = False) -> Optional[str]:
    """
    Quantity in base coin for `usdt`, rounded DOWN to the contract step.
    None when that falls below the exchange minimum, unless at_least_min asks
    for the smallest valid order instead.
    """
    px = Decimal(str(price))
    qty = (Decimal(str(usdt)) / px / spec.qty_step).to_integral_value(ROUND_DOWN) * spec.qty_step
    if qty < spec.min_qty or qty * px < spec.min_usdt:
        if not at_least_min:
            return None
        # 5% of headroom so a price tick down does not push it under the minimum
        need = max(spec.min_qty, spec.min_usdt * Decimal("1.05") / px)
        qty = (need / spec.qty_step).to_integral_value(ROUND_UP) * spec.qty_step
    return format(qty.normalize(), "f")


def signed_notional(p: dict) -> float:
    """USD value of a position: positive when long, negative when short."""
    size = float(p.get("total") or 0)
    px = float(p.get("markPrice") or p.get("avgPrice") or 0)
    side = str(p.get("posSide") or "").lower()
    return -size * px if side == "short" else size * px
