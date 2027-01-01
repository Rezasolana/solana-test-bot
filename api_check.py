import os, time, hmac, hashlib, urllib.parse, urllib.request, urllib.error, json

BASE = "https://api1.tabdeal.org"

def main():
    key = os.environ["TABDEAL_API_KEY"]
    secret = os.environ["TABDEAL_API_SECRET"]
    params = {"timestamp": int(time.time() * 1000)}
    query = urllib.parse.urlencode(params)
    params["signature"] = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    url = BASE + "/r/api/v1/asset/get-funding-asset?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-MBX-APIKEY": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            data = json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print("TABDEAL_HTTP_STATUS=" + str(e.code))
        try:
            detail = json.loads(body)
            print("TABDEAL_ERROR=" + str(detail.get("msg", detail.get("message", body))))
            if "code" in detail:
                print("TABDEAL_ERROR_CODE=" + str(detail["code"]))
        except Exception:
            print("TABDEAL_ERROR=" + body[:500])
        raise SystemExit(1)
    if isinstance(data, dict) and data.get("code") not in (None, 0, "0"):
        raise RuntimeError("Tabdeal API returned an error")
    print("TABDEAL_API_CHECK=SUCCESS")
    print("Authenticated balance endpoint responded. Balances are intentionally not printed.")

if __name__ == "__main__":
    main()
