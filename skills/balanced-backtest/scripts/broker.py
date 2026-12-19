#!/usr/bin/env python3
"""Broker adapters (stdlib only, Python 3.8+): Alpaca (paper trading; live URL exists but execute.py refuses it) and Public (read-only).
Secrets come from the environment and are never printed."""
import json, os, time, urllib.error, urllib.request

ALPACA_PAPER = "https://paper-api.alpaca.markets"
ALPACA_LIVE = "https://api.alpaca.markets"
PUBLIC_HOST = "https://api.public.com"
TIMEOUT = 20
RETRIES = 3
SLEEP = time.sleep


class BrokerError(Exception):
    pass


def http(method, url, headers=None, body=None):
    """JSON request with a 20 s timeout; retries (3 tries, backoff) on 429/5xx and network errors. Returns parsed JSON (or None)."""
    data = json.dumps(body).encode() if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    last = None
    for i in range(RETRIES):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
            return json.loads(raw.decode()) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                last = "HTTP %d" % e.code
            else:
                detail = ""
                try: detail = e.read().decode()[:300]
                except Exception: pass
                raise BrokerError("%s %s -> HTTP %d %s" % (method, url, e.code, detail))
        except (urllib.error.URLError, OSError) as e:
            last = "network error: %s" % getattr(e, "reason", e)
        if i < RETRIES - 1:
            SLEEP(2 ** i)
    raise BrokerError("%s %s failed after %d tries (%s)" % (method, url, RETRIES, last))


def _f(x, default=0.0):
    try: return float(x)
    except (TypeError, ValueError): return default


class AlpacaBroker:
    name = "alpaca"

    def __init__(self, key_id, secret, paper=True):
        self.paper = bool(paper)
        self.base = ALPACA_PAPER if self.paper else ALPACA_LIVE
        self._h = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}

    def _req(self, method, path, body=None):
        return http(method, self.base + path, self._h, body)

    def account(self):
        a = self._req("GET", "/v2/account")
        return {"cash": _f(a.get("cash")), "equity": _f(a.get("equity")), "status": str(a.get("status"))}

    def positions(self, with_prices=False):
        rows = self._req("GET", "/v2/positions") or []
        qty = {p["symbol"]: _f(p.get("qty")) for p in rows}
        if not with_prices:
            return qty
        return qty, {p["symbol"]: _f(p.get("current_price")) for p in rows}

    def clock_open(self):
        return bool(self._req("GET", "/v2/clock").get("is_open"))

    def place(self, symbol, side, qty=None, notional=None, client_order_id=None):
        if (qty is None) == (notional is None):
            raise ValueError("give exactly one of qty or notional")
        body = {"symbol": symbol, "side": side, "type": "market", "time_in_force": "day"}
        if qty is not None:
            body["qty"] = format(round(float(qty), 6), "f").rstrip("0").rstrip(".")
        else:
            body["notional"] = "%.2f" % float(notional)
        if client_order_id:
            body["client_order_id"] = client_order_id
        return self._req("POST", "/v2/orders", body)

    def get_order(self, order_id):
        return self._req("GET", "/v2/orders/%s" % order_id)


class PublicBroker:
    """Read-only. Host/paths/field names confirmed from the publicdotcom-py 0.2.2 SDK source (public_api_sdk/):
    POST /userapiauthservice/personal/access-tokens {secret, validityInMinutes} -> accessToken (async_auth_provider.py);
    GET /userapigateway/trading/account -> {accounts:[{accountId,...}]}; GET /userapigateway/trading/{id}/portfolio/v2
    -> {cash, buyingPower, equity:[{type,value}], positions:[{instrument:{symbol}, quantity, currentValue}], totalAccountValue?}
    (models/portfolio.py). Positions also carry lastPrice:{lastPrice}. The SDK docstring says non-IRA only; Public's docs say all account types."""
    name = "public"

    def __init__(self, secret, account_id=None):
        self._secret = secret
        self.account_id = account_id
        self.paper = False
        self._token = None

    def _auth(self):
        if not self._token:
            r = http("POST", PUBLIC_HOST + "/userapiauthservice/personal/access-tokens", None,
                     {"secret": self._secret, "validityInMinutes": 60})
            self._token = (r or {}).get("accessToken")
            if not self._token:
                raise BrokerError("Public did not return an access token")
        return {"Authorization": "Bearer " + self._token}

    def accounts(self):
        return (http("GET", PUBLIC_HOST + "/userapigateway/trading/account", self._auth()) or {}).get("accounts", [])

    def resolve_account(self):
        """PUBLIC_ACCOUNT_ID if set; else the only account; else raise listing accountId + accountType."""
        if self.account_id:
            return self.account_id
        accs = self.accounts()
        if not accs:
            raise BrokerError("no Public accounts found")
        if len(accs) > 1:
            raise BrokerError("several Public accounts; set PUBLIC_ACCOUNT_ID to one of: " +
                              ", ".join("%s (%s)" % (x.get("accountId"), x.get("accountType")) for x in accs))
        self.account_id = accs[0]["accountId"]
        return self.account_id

    def portfolio(self, account_id=None):
        aid = account_id or self.resolve_account()
        p = http("GET", PUBLIC_HOST + "/userapigateway/trading/%s/portfolio/v2" % aid, self._auth()) or {}
        pos, prices = {}, {}
        for x in p.get("positions", []):
            sym = x["instrument"]["symbol"]; q = _f(x.get("quantity"))
            pos[sym] = q
            px = _f((x.get("lastPrice") or {}).get("lastPrice"))
            if px <= 0 and q > 0:
                px = _f(x.get("currentValue")) / q
            if px > 0:
                prices[sym] = px
        eq = p.get("totalAccountValue")
        if eq is None:
            eq = sum(_f(e.get("value")) for e in p.get("equity", []))
        return {"cash": _f(p.get("cash")), "equity": _f(eq), "positions": pos, "prices": prices}

    def account(self):
        p = self.portfolio()
        return {"cash": p["cash"], "equity": p["equity"], "status": "OK"}

    def positions(self, with_prices=False):
        p = self.portfolio()
        return (p["positions"], p["prices"]) if with_prices else p["positions"]

    def place(self, *a, **k):
        raise NotImplementedError("Public live orders are not enabled")


def from_env(name, env=None):
    """Build a broker from environment variables, or raise BrokerError with a plain message."""
    env = os.environ if env is None else env
    if name == "alpaca":
        k, s = env.get("ALPACA_API_KEY_ID", "").strip(), env.get("ALPACA_API_SECRET_KEY", "").strip()
        if not (k and s):
            raise BrokerError("alpaca secrets not set (ALPACA_API_KEY_ID, ALPACA_API_SECRET_KEY)")
        return AlpacaBroker(k, s, paper=env.get("ALPACA_LIVE") != "I-UNDERSTAND")
    if name == "public":
        s = env.get("PUBLIC_API_SECRET", "").strip()
        if not s:
            raise BrokerError("public secrets not set (PUBLIC_API_SECRET)")
        return PublicBroker(s, env.get("PUBLIC_ACCOUNT_ID", "").strip() or None)
    raise BrokerError("unknown broker %r" % name)
