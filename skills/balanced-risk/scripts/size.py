#!/usr/bin/env python3
"""Position sizing for the balanced core/satellite strategy. Standard library only. Long trades only."""
import argparse, math, json, os

PROFILES = {
    # growth (default): more aggressive than "balanced", far less than intraday day trading
    "growth": {
        "core": {"risk_pct": 0.75, "max_pos_pct": 15.0},
        "satellite": {"risk_pct": 1.50, "max_pos_pct": 8.0},
        "max_open_risk_pct": 6.0, "min_cash_pct": 5.0,
        "max_positions": {"core": 6, "satellite": 8},
        "daily_loss_limit_pct": 3.0, "max_trades_per_day": 3,
    },
    "balanced": {
        "core": {"risk_pct": 0.50, "max_pos_pct": 12.0},
        "satellite": {"risk_pct": 1.00, "max_pos_pct": 6.0},
        "max_open_risk_pct": 4.0, "min_cash_pct": 10.0,
        "max_positions": {"core": 8, "satellite": 5},
        "daily_loss_limit_pct": 2.0, "max_trades_per_day": 2,
    },
}

# Index funds / ETFs / leveraged / volatility products are not allowed.
BLOCKED_FUNDS = set("""
SPY VOO IVV VTI SPLG ITOT QQQ QQQM ONEQ DIA IWM IWB IWF IWD IWN IWO MDY IJH IJR VB VO VV VUG VTV VGT VHT
VFH VIS VNQ VOX VPU VAW VDE VCR VDC XLK XLF XLE XLV XLY XLP XLI XLU XLB XLRE XLC XBI XOP XME XRT XHB KRE
SMH SOXX IGV IBB ARKK ARKG ARKW ARKF TQQQ SQQQ QLD QID SPXL SPXS UPRO SPXU SSO SDS UDOW SDOW TNA TZA
SOXL SOXS FNGU FNGD LABU LABD TECL TECS FAS FAZ NUGT DUST JNUG JDST UVXY VXX SVXY VIXY SH PSQ DOG
EFA EEM VEA VWO IEFA IEMG ACWI VT VXUS AGG BND TLT IEF SHY LQD HYG JNK TIP GLD IAU SLV USO UNG DBC GDX
SCHD VYM VIG DGRO SCHB SCHX SCHG SCHV RSP MTUM QUAL USMV IBIT FBTC GBTC ETHE BITO BITX
""".split())


def resolve_limits(profile, cli_loss=None, cli_trades=None, config_path=None, env=None):
    """Daily loss limit (% of start-of-day equity; 0 = off) and max new entries per day.
    Precedence: command line > environment (TRADER_DAILY_LOSS_LIMIT_PCT, TRADER_MAX_TRADES_PER_DAY)
    > trader/config.json ("daily_loss_limit_pct", "max_trades_per_day") > profile default."""
    env = os.environ if env is None else env
    prof, cfg = PROFILES[profile], {}
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path) as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    def pick(cli, env_key, cfg_key, default, cast):
        if cli is not None:
            return cast(cli), "command line"
        if env.get(env_key) not in (None, ""):
            return cast(env[env_key]), "environment"
        if cfg.get(cfg_key) is not None:
            return cast(cfg[cfg_key]), "config.json"
        return default, "%s default" % profile

    loss, ls = pick(cli_loss, "TRADER_DAILY_LOSS_LIMIT_PCT", "daily_loss_limit_pct", prof["daily_loss_limit_pct"], float)
    trades, ts = pick(cli_trades, "TRADER_MAX_TRADES_PER_DAY", "max_trades_per_day", prof["max_trades_per_day"], int)
    return {"daily_loss_limit_pct": loss, "max_trades_per_day": trades, "sources": (ls, ts)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--equity", type=float, required=True)
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--stop", type=float, required=True)
    p.add_argument("--sleeve", choices=["core", "satellite"], required=True)
    p.add_argument("--ticker", default=None, help="checked against the no-ETF/index-fund rule")
    p.add_argument("--profile", choices=PROFILES, default="growth")
    p.add_argument("--cash", type=float, default=None, help="available cash (default: equity)")
    p.add_argument("--open-risk", type=float, default=0.0, help="$ already at risk in open trades")
    p.add_argument("--target", type=float, default=None, help="first target price")
    p.add_argument("--regime-mult", type=float, default=1.0, help="risk dial from balanced-trend (1.0, 0.5, 0.25)")
    p.add_argument("--daily-loss-limit-pct", type=float, default=None, help="override: stop new entries after this %% daily loss (0 = off)")
    p.add_argument("--max-trades-per-day", type=int, default=None, help="override: max new entries per day")
    p.add_argument("--day-pnl-pct", type=float, default=None, help="today's P&L as %% of start-of-day equity, e.g. -2.4")
    p.add_argument("--trades-today", type=int, default=0, help="new entries already made today")
    p.add_argument("--config", default=os.path.join("trader", "config.json"))
    p.add_argument("--risk-pct", type=float, default=None, help="override base risk %% of equity")
    a = p.parse_args()

    if a.ticker and a.ticker.upper().replace(".", "-") in BLOCKED_FUNDS:
        print(json.dumps({"ticker": a.ticker.upper(), "shares": 0,
                          "checks": {"single_stock_only": "BLOCK"},
                          "note": "Index funds / ETFs / leveraged or volatility products are excluded by rule."}, indent=2))
        return
    if a.stop >= a.entry:
        raise SystemExit("This script sizes long trades: stop must be below entry.")

    prof = PROFILES[a.profile]
    lim = prof[a.sleeve]
    risk_pct = (a.risk_pct if a.risk_pct is not None else lim["risk_pct"]) * a.regime_mult
    cash = a.cash if a.cash is not None else a.equity
    r = a.entry - a.stop
    by_risk = math.floor(a.equity * risk_pct / 100 / r)
    by_cap = math.floor(a.equity * lim["max_pos_pct"] / 100 / a.entry)
    by_cash = math.floor(max(0.0, cash - a.equity * prof["min_cash_pct"] / 100) / a.entry)
    shares = max(0, min(by_risk, by_cap, by_cash))
    limiter = {by_risk: "risk limit", by_cap: "position cap", by_cash: "cash reserve"}[min(by_risk, by_cap, by_cash)]
    pos, loss = shares * a.entry, shares * r
    open_after = (a.open_risk + loss) / a.equity * 100
    out = {
        "profile": a.profile, "ticker": a.ticker.upper() if a.ticker else None,
        "regime_mult": a.regime_mult, "risk_pct_used": round(risk_pct, 4),
        "shares": shares, "limited_by": limiter,
        "position_value": round(pos, 2), "position_pct_equity": round(pos / a.equity * 100, 2),
        "risk_per_share": round(r, 4), "max_loss_at_stop": round(loss, 2),
        "max_loss_pct_equity": round(loss / a.equity * 100, 3),
        "total_open_risk_pct_after": round(open_after, 3),
        "checks": {
            "single_stock_only": "PASS",
            "per_trade_risk": "PASS" if loss <= a.equity * risk_pct / 100 + 1e-9 else "BLOCK",
            "position_cap": "PASS" if pos <= a.equity * lim["max_pos_pct"] / 100 + 1e-9 else "BLOCK",
            "open_risk_cap": "PASS" if open_after <= prof["max_open_risk_pct"] else "BLOCK",
            "cash_reserve": "PASS" if cash - pos >= a.equity * prof["min_cash_pct"] / 100 else "BLOCK",
        },
    }
    if a.target is not None:
        rr = (a.target - a.entry) / r
        out["reward_to_risk"] = round(rr, 2)
        out["checks"]["reward_to_risk"] = "PASS" if rr >= 1.5 else "BLOCK"
    lim_ = resolve_limits(a.profile, a.daily_loss_limit_pct, a.max_trades_per_day, a.config)
    out["limits_used"] = {"daily_loss_limit_pct": lim_["daily_loss_limit_pct"], "max_trades_per_day": lim_["max_trades_per_day"], "from": list(lim_["sources"])}
    if a.day_pnl_pct is not None:
        out["checks"]["daily_loss_limit"] = "BLOCK" if lim_["daily_loss_limit_pct"] > 0 and a.day_pnl_pct <= -lim_["daily_loss_limit_pct"] else "PASS"
    out["checks"]["trades_per_day"] = "BLOCK" if a.trades_today >= lim_["max_trades_per_day"] else "PASS"
    if shares == 0:
        out["note"] = "Zero shares fit the limits. Tighten the stop, raise equity/cash, or skip."
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
