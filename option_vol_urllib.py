from datetime import datetime
import json
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Paste comma-separated tickers here
TICKERS = "XYL,XPO,XOM,XNCR,XENE,XEL,WYNN,WWW,WTRG,WRBY"

MIN_CALL_STRIKE_VOL = 100
HEADERS = {"User-Agent": "Mozilla/5.0"}


def parse_expiration():
    if len(sys.argv) < 2:
        print("Usage: python screener.py YYYY-MM-DD", file=sys.stderr)
        sys.exit(1)
    date_str = sys.argv[1].strip()
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return date_str, int(dt.timestamp())


def parse_tickers(raw):
    seen, out = set(), []
    for tok in re.split(r"[\s,]+", raw.strip()):
        sym = tok.strip().upper()
        if sym and sym not in seen:
            seen.add(sym)
            out.append(sym)
    return out


def has_call_volume(symbol, target_ts, min_vol):
    url = f"https://query2.finance.yahoo.com/v7/finance/options/{symbol}?date={target_ts}"
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    results = payload.get("optionChain", {}).get("result", [])
    if not results:
        return False

    chain = results[0]
    expirations = chain.get("expirationDates", [])
    if not any(abs(exp - target_ts) <= 86400 for exp in expirations):
        return False

    for block in chain.get("options", []):
        for call in block.get("calls", []):
            if (call.get("volume") or 0) > min_vol:
                return True
    return False


def main():
    _, target_ts = parse_expiration()
    tickers = parse_tickers(TICKERS)
    matches = []

    for symbol in tickers:
        try:
            if has_call_volume(symbol, target_ts, MIN_CALL_STRIKE_VOL):
                matches.append(symbol)
            time.sleep(0.5)
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
            print(f"[SKIP {symbol}] {exc}", file=sys.stderr)

    print(",".join(matches))


if __name__ == "__main__":
    main()
