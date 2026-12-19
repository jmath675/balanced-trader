# Broker setup checklist (Josh)

The bot trades the res_etf_w picks on an **Alpaca paper account (fake money)**. Nothing here touches Robinhood or real money.

## Alpaca (paper)
1. Create an Alpaca account at alpaca.markets.
2. In the Alpaca dashboard, switch to **Paper Trading** (top-left account switcher).
3. Click **Generate API keys**. Paper keys are different from live keys; use the paper ones. Copy the key ID and the secret now (the secret is shown once).
4. In GitHub: repo **Settings > Secrets and variables > Actions > New repository secret**. Make two secrets:
   - `ALPACA_API_KEY_ID`
   - `ALPACA_API_SECRET_KEY`
5. Go to **Actions > "broker (Alpaca paper)" > Run workflow**, leave **submit** unchecked, run it. Open the run: the "check" step should show your account, cash and equity, and the last step should show a plan (written to `trader/live/alpaca/plan_<date>.md`).
6. When the plan looks sane, it trades by itself each weekday at about 9:45 am ET (or run it by hand with submit checked).

## Public (IRA / Roth, read-only)
1. Open the IRA/Roth account on public.com, then **Settings > API** and generate a secret.
2. Save it as the repo secret `PUBLIC_API_SECRET`. Optional: `PUBLIC_ACCOUNT_ID` if you have several accounts.
3. The "check" step then lists that account. Public's portfolio endpoint may not support IRA accounts; if it errors, that is why.

## What it does and does not do
- Does: read the paper account, compute the target mix from the newest picks file, sell first, then buy, once per signal.
- Safety: orders over $1,000 stop the whole run (REVIEW); trades under $5 are skipped; it never trades twice on the same signal; market-closed days are skipped.
- Does not: trade live money, place Public orders, or touch Robinhood. Live trading needs a later code change and your approval.
- Emergency stop: create an empty file `trader/live/KILL` in the repo (GitHub > Add file). Delete it to resume.

## Wash-sale note
If the taxable account and an IRA/Roth both run the same picks, selling at a loss in one and buying the same fund in the other within 30 days can trigger a wash sale (the loss is disallowed, and for IRAs it is lost for good). Do not run the same picks in both within 30 days of a loss sale.

Not financial advice.
