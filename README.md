# SOL/IRT Tabdeal Spot bot

This repository contains a Spot bot for Tabdeal on SOL/IRT.

## Strategy
- Maximum quote spend per entry: 300,000 IRT (toman unit used by the market API)
- Take profit trigger: +5% from recorded average fill price
- Stop loss trigger: -3% from recorded average fill price
- Runs every 5 minutes using GitHub Actions
- Uses Spot MARKET orders; fees and slippage are not included in trigger calculation

## Required GitHub Actions secrets
In Settings -> Secrets and variables -> Actions, add:
- `TABDEAL_API_KEY`
- `TABDEAL_API_SECRET`
- `TABDEAL_LIVE_TRADING`

The first two must be API credentials from Tabdeal with Spot trading permission. Do not enable withdrawals. Never commit credentials or paste them into chat.

**Safety gate:** the bot will not place any orders unless `TABDEAL_LIVE_TRADING` is exactly `YES_I_ACCEPT_REAL_ORDERS`. Without that value it only reports the signal. The bot may place real market orders once enabled and credentials are valid. Start with a restricted API key and understand that market orders can execute at worse prices.

The strategy buys only when its own `live_state.json` says it has no position, using at most 300,000 IRT of available IRT balance. It sells only the tracked bot quantity, capped by available SOL. Do not manually trade SOL/IRT in the same account while this bot is managing a position.

## Verification
A successful GitHub Actions run alone does not prove a trade. A real trade is confirmed only when the log prints `REAL BUY CONFIRMED` / `REAL SELL CONFIRMED` with an order ID and the order is visible in Tabdeal order history.

The former `paper_state.json` is kept as historical paper-trading data and is not used by this live bot.
