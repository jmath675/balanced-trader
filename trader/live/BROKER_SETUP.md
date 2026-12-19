# Public.com setup (dry run only)

The bot reads your Public account(s) and writes a weekly plan. It never places an order.

## Steps (all in a web browser)
1. Open your Public account(s): a taxable brokerage and/or a Traditional or Roth IRA.
2. In Public, open Settings > API (account settings, "API" section) and generate a personal secret. Copy it.
3. On GitHub, open this repo > Settings > Secrets and variables > Actions > New repository secret.
   Name `PUBLIC_API_SECRET`, value = the secret. Save.
4. Go to Actions > "broker (Public dry run)" > Run workflow.
5. Open the finished run and read the `check` step log. It lists your accounts (id shown as the last 4 characters, plus type).
   - One account: nothing more to do.
   - Several accounts: the log shows an ERROR line with the full account ids and types. Pick the one you want planned.
     Add a second secret `PUBLIC_ACCOUNT_ID` with that id (same screen as step 3), then run the workflow again.
6. Keep the secret private. Never paste it into chat or a file.

## What it does now
- Every weekday morning (and when you click Run workflow) it reads cash, equity and positions.
- It writes `trader/live/public/plan_<date>.md` (what it would buy/sell) and adds a row to `trader/live/public/ledger.csv`.
- If the secret is missing it skips and the job still succeeds. `--submit` is refused for Public.

## Turning on live orders later
Needs all of: a code change, Josh's explicit yes, a per-order cap, and a KILL file (`trader/live/KILL`) that stops trading.
Public has no paper sandbox, so the first live order is real money.

## Notes
- Public's portfolio endpoint covers every account type including IRAs, per Public's docs
  (https://public.com/api/docs/resources/account-details/get-account-portfolio-v2), even though the SDK docstring says non-IRA only.
- Wash sales: selling at a loss in the taxable account and buying the same thing in an IRA (or the reverse) within 30 days still counts. Plan across both.
- A backdoor Roth conversion is done by Public support, not the API.
- The Alpaca adapter stays in `broker.py`, unused.
