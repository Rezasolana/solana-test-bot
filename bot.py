import json
import urllib.request
from datetime import datetime, timezone

BASE = "https://api1.tabdeal.org"
SYMBOL_CANDIDATES = ("SOLIRT", "SOL_IRT")
STARTING_TOMAN = 300_000
TAKE_PROFIT = 0.05
STOP_LOSS = -0.03
STATE_FILE = "paper_state.json"

def get_json(path):
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode())

def main():
    info = get_json("/r/api/v1/exchangeInfo")
    markets = info.get("symbols", []) if isinstance(info, dict) else info
    market = next((m for m in markets if m.get("symbol") in SYMBOL_CANDIDATES
                   or m.get("tabdealSymbol") in SYMBOL_CANDIDATES), None)
    if not market:
        raise RuntimeError("SOL/IRT symbol not found in Tabdeal exchangeInfo")
    symbol = market.get("symbol") or market.get("tabdealSymbol")
    if market.get("status") not in (None, "TRADING"):
        raise RuntimeError(f"Market is not trading: {market.get('status')}")
    book = get_json("/r/api/v1/depth?symbol=" + symbol + "&limit=5")
    bids, asks = book.get("bids", []), book.get("asks", [])
    if not bids or not asks:
        raise RuntimeError("Order book is empty")
    price = (float(bids[0][0]) + float(asks[0][0])) / 2

    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        state = {"cash": STARTING_TOMAN, "sol": 0.0, "entry": None, "trades": 0}

    action = "HOLD"
    if state["sol"] == 0 and state["cash"] > 0:
        state["sol"] = state["cash"] / price
        state["entry"] = price
        state["cash"] = 0
        state["trades"] += 1
        action = "PAPER BUY"
    elif state["sol"] > 0:
        change = price / state["entry"] - 1
        if change >= TAKE_PROFIT or change <= STOP_LOSS:
            state["cash"] = state["sol"] * price
            state["sol"] = 0.0
            state["entry"] = None
            state["trades"] += 1
            action = "PAPER SELL (target/stop reached)"
    state["last_price"] = price
    state["updated_utc"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    equity = state["cash"] + state["sol"] * price
    print(f"Market: {symbol}")
    print(f"Mid price: {price:.2f} IRT")
    print(f"Action: {action}")
    print(f"Paper equity: {equity:.0f} IRT")
    print(f"Paper trades: {state['trades']}")
    print("Simulation only. No real orders or withdrawals are possible.")

if __name__ == "__main__":
    main()
