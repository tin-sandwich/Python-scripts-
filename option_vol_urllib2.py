from datetime import datetime
import json
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPCookieProcessor, Request, build_opener
from http.cookiejar import CookieJar

# Paste comma-separated tickers here
TICKERS = "XYL,XPO,XOM,XNCR,XENE,XEL,WYNN,WWW,WTRG,WRBY"

MIN_CALL_STRIKE_VOL = 100
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
}


def build_session():
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    opener.addheaders = list(HEADERS.items())

    # Seed cookies from Yahoo Finance
    for seed_url in ("https://fc.yahoo.com", "https://finance.yahoo.com/quote/AAPL/options"):
        try:
            with opener.open(seed_url, timeout=15) as resp:
                resp.read()
        except HTTPError:
            pass

    # Fetch crumb token
    crumb = None
    for crumb_url in (
        "https://query2.finance.yahoo.com/v1/test/getcrumb",
        "https://query1.finance.yahoo.com/v1/test/getcrumb",
    ):
        try:
            with opener.open(crumb_url, timeout=15) as resp:
                text = resp.read().decode("utf-8", errors="replace").strip()
                if text and "<" not in text and len(text) < 40:
                    crumb = text
                    break
        except HTTPError:
            continue

    if not crumb:
        raise RuntimeError("Could not obtain Yahoo Finance crumb (401/403 from IP or consent wall).")
    return opener, crumb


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


def has_call_volume(opener, crumb, symbol, target_ts, min_vol):
    q_crumb = quote(crumb)
    for host in ("query2.finance.yahoo.com", "query1.finance.yahoo.com"):
        url = f"https://{host}/v7/finance/options/{symbol}?date={target_ts}&crumb={q_crumb}"
        try:
            req = Request(url, headers={"Referer": f"https://finance.yahoo.com/quote/{symbol}/options/"})
            with opener.open(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except HTTPError as exc:
            if exc.code in (401, 403) and host == "query2.finance.yahoo.com":
                continue
            raise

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
    opener, crumb = build_session()
    matches = []

    for symbol in tickers:
        try:
            if has_call_volume(opener, crumb, symbol, target_ts, MIN_CALL_STRIKE_VOL):
                matches.append(symbol)
            time.sleep(0.6)
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, RuntimeError) as exc:
            print(f"[SKIP {symbol}] {exc}", file=sys.stderr)

    print(",".join(matches))


if __name__ == "__main__":
    main()
