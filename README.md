# SwingTrade Pro — Zerodha

Private NSE swing-screening web terminal powered by Zerodha Kite Connect.

Deployment uses Render Blueprint (`render.yaml`). Never commit secrets; configure required environment variables securely in Render.

The terminal uses daily NSE candles, rule-based scoring, 2R/3R planned exits, and a 16:00 Asia/Kolkata weekday scheduler. Kite sessions require daily renewal; scheduled runs require an active session. No automated order placement.

**Status:** Configuration and deployment setup; actual scans require Zerodha API credentials and authentication.
