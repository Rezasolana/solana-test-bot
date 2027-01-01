import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN

BASE = "https://api1.tabdeal.org"
SYMBOL = "SOL_IRT"
QUOTE_ASSET = "IRT"
BASE_ASSET = "SOL"
MAX_QUOTE_SPEND = Decimal("300000")
TAKE_PROFIT = Decimal("0.05")
STOP_LOSS = Decimal("-0.03")
STATE_FILE = "live_state.json"
RECV_WINDOW = "5000"


def dec(value, default="0"):
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def public_get(path):
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def signed_request(path, method="GET", params=None):
    key = os.environ.get("TABDEAL_API_KEY", "").strip()
    secret = os.environ.get("TABDEAL_API_SECRET", "").strip()
    if not key or not secret:
        raise RuntimeError("Missing TABDEAL_API_KEY or TABDEAL_API_SECRET GitHub secret")
    data = dict(params or {})
    data["timestamp"] = int(time.time() * 1000)
    data["recvWindow"] = RECV_WINDOW
    query = urllib.parse.urlencode(data)
    data["signature"] = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    encoded = urllib.parse.urlencode(data)
    headers = {"X-MBX-APIKEY": key, "Accept": "application/json"}
    if method == "GET":
        url = BASE + "/r/api/v1/" + path + "?" + encoded
        req = urllib.request.Request(url, headers=headers, method="GET")
    else:
        url = BASE + "/api/v1/" + path
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=encoded.encode(), headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Tabdeal HTTP {exc.code}: {body[:500]}") from None
    if isinstance(result, dict) and result.get("code") not in (None, 0, "0"):
        raise RuntimeError("Tabdeal API error: " + str(result.get("msg", result.get("message", "unknown"))))
    return result


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        state = {"in_position": False, "quantity": "0", "entry_price": "0", "last_order_id": None}
    return state


def save_state(state):
    state["updated_utc"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def free_balance(account, asset):
    for item in account.get("balances", []):
        if item.get("asset") == asset:
            return dec(item.get("free", item.get("available", "0")))
    return Decimal("0")


def market_rules(info):
    symbols = info.get("symbols", []) if isinstance(info, dict) else info
    normalize = lambda value: str(value or "").upper().replace("_", "").replace("-", "")
    market = next((x for x in symbols if normalize(x.get("tabdealSymbol")) == normalize(SYMBOL) or normalize(x.get("symbol")) == normalize(SYMBOL)), None)
    if not market:
        raise RuntimeError(f"{SYMBOL} was not found in Spot exchangeInfo")
    if market.get("status") not in (None, "TRADING"):
        raise RuntimeError("SOL/IRT Spot market is not trading")
    step = Decimal("0.00000001")
    min_qty = Decimal("0")
    for rule in market.get("filters", []):
        if rule.get("filterType") in ("LOT_SIZE", "MARKET_LOT_SIZE"):
            step = max(step, dec(rule.get("stepSize"), "0.00000001"))
            min_qty = max(min_qty, dec(rule.get("minQty")))
    return step, min_qty


def floor_step(value, step):
    if step <= 0:
        return value
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def order_quantity(order):
    qty = dec(order.get("executedQty", order.get("origQty", "0")))
    quote = dec(order.get("cummulativeQuoteQty", order.get("cumulativeQuoteQty", "0")))
    if qty <= 0:
        fills = order.get("fills", [])
        qty = sum((dec(x.get("qty")) for x in fills), Decimal("0"))
        quote = sum((dec(x.get("qty")) * dec(x.get("price")) for x in fills), Decimal("0"))
    if qty <= 0 or quote <= 0:
        raise RuntimeError("Order response did not confirm a filled quantity and quote total; check Tabdeal order history before retrying")
    return qty, quote / qty


def main():
    live = os.environ.get("TABDEAL_LIVE_TRADING", "").strip() == "YES_I_ACCEPT_REAL_ORDERS"
    key_present = bool(os.environ.get("TABDEAL_API_KEY", "").strip())
    secret_present = bool(os.environ.get("TABDEAL_API_SECRET", "").strip())
    if not key_present or not secret_present:
        raise RuntimeError("Add TABDEAL_API_KEY and TABDEAL_API_SECRET as GitHub Actions secrets. Never put them in code.")

    info = public_get("/r/api/v1/exchangeInfo")
    step, min_qty = market_rules(info)
    book = public_get("/r/api/v1/depth?tabdealSymbol=" + urllib.parse.quote(SYMBOL) + "&limit=5")
    bids, asks = book.get("bids", []), book.get("asks", [])
    if not bids or not asks:
        raise RuntimeError("SOL/IRT order book is empty")
    bid, ask = dec(bids[0][0]), dec(asks[0][0])
    if bid <= 0 or ask <= 0:
        raise RuntimeError("Invalid SOL/IRT best bid/ask")
    mid = (bid + ask) / 2

    state = load_state()
    account = signed_request("account")
    free_irt = free_balance(account, QUOTE_ASSET)
    free_sol = free_balance(account, BASE_ASSET)

    print(f"Mode: {'LIVE ORDERS ENABLED' if live else 'SAFE / NO ORDERS'}")
    print(f"Market: {SYMBOL} | bid={bid} | ask={ask}")
    print(f"Available IRT: {free_irt} | Available SOL: {free_sol}")
    print(f"Bot position: {state.get('quantity', '0')} SOL")

    if not state.get("in_position", False):
        budget = min(free_irt, MAX_QUOTE_SPEND)
        qty = floor_step((budget * Decimal("0.998")) / ask, step)
        if budget > 0 and qty >= min_qty and qty > 0:
            print(f"Signal: BUY | estimated spend <= {budget} IRT | quantity={qty}")
            if live:
                order = signed_request("order", "POST", {
                    "tabdealSymbol": SYMBOL, "side": "BUY", "type": "MARKET",
                    "quantity": format(qty, "f"), "price": "0"
                })
                filled_qty, avg_price = order_quantity(order)
                state.update({"in_position": True, "quantity": str(filled_qty),
                              "entry_price": str(avg_price), "last_order_id": order.get("orderId")})
                save_state(state)
                print(f"REAL BUY CONFIRMED | orderId={order.get('orderId')} | qty={filled_qty} | avg={avg_price}")
            else:
                print("No order sent. Set TABDEAL_LIVE_TRADING secret to the exact approval value to enable real orders.")
        else:
            print("Action: HOLD | available IRT is zero or below the market minimum.")
    else:
        entry = dec(state.get("entry_price"))
        qty_owned = min(dec(state.get("quantity")), free_sol)
        change = (bid / entry - 1) if entry > 0 else Decimal("0")
        print(f"Entry: {entry} | change before fees: {change * 100:.3f}%")
        if change >= TAKE_PROFIT or change <= STOP_LOSS:
            qty = floor_step(qty_owned, step)
            if qty >= min_qty and qty > 0:
                print(f"Signal: SELL | reason={'TAKE PROFIT' if change >= TAKE_PROFIT else 'STOP LOSS'} | qty={qty}")
                if live:
                    order = signed_request("order", "POST", {
                        "tabdealSymbol": SYMBOL, "side": "SELL", "type": "MARKET",
                        "quantity": format(qty, "f"), "price": "0"
                    })
                    filled_qty, avg_price = order_quantity(order)
                    remaining = max(Decimal("0"), dec(state.get("quantity")) - filled_qty)
                    if remaining < min_qty:
                        state.update({"in_position": False, "quantity": "0", "entry_price": "0"})
                    else:
                        state["quantity"] = str(remaining)
                    state["last_order_id"] = order.get("orderId")
                    save_state(state)
                    print(f"REAL SELL CONFIRMED | orderId={order.get('orderId')} | qty={filled_qty} | avg={avg_price}")
                else:
                    print("No order sent. Live mode is disabled.")
            else:
                raise RuntimeError("Tracked SOL balance is below the market minimum; manual reconciliation is required.")
        else:
            print("Action: HOLD | take-profit and stop-loss not reached.")

    print("Important: exchange fees and slippage affect realized P/L. This bot uses market orders.")


if __name__ == "__main__":
    main()
