import os
import time
import hmac
import hashlib
import json
import urllib.parse
import urllib.request
import urllib.error

BASE = "https://api1.tabdeal.org"

def main():
    key = os.environ["TABDEAL_API_KEY"].strip()
    secret = os.environ["TABDEAL_API_SECRET"].strip()

    # Match Tabdeal's official Python SDK signing format exactly.
    params = {"timestamp": time.time() * 1000}
    query = urllib.parse.urlencode(params)
    params["signature"] = hmac.new(
        secret.encode("utf-8"),
        query.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    url = BASE + "/r/api/v1/asset/get-funding-asset?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"X-MBX-APIKEY": key, "Accept": "application/json"},
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            body = response.read().decode("utf-8", errors="replace")
            data = json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print("TABDEAL_HTTP_STATUS=" + str(e.code))
        try:
            detail = json.loads(body)
            print("TABDEAL_ERROR_CODE=" + str(detail.get("code", "unknown")))
            print("TABDEAL_ERROR_MESSAGE=" + str(detail.get("msg", detail.get("message", "No message"))))
        except Exception:
            print("TABDEAL_ERROR_MESSAGE=" + body[:500])
        raise SystemExit(1)
    except Exception as e:
        print("TABDEAL_CONNECTION_ERROR=" + type(e).__name__ + ": " + str(e)[:300])
        raise SystemExit(1)

    if isinstance(data, dict) and data.get("code") not in (None, 0, "0"):
        print("TABDEAL_API_ERROR=" + str(data.get("msg", "Unknown API error")))
        raise SystemExit(1)

    print("TABDEAL_API_CHECK=SUCCESS")
    print("Authenticated read-only endpoint responded. No balances or secrets are printed.")

if __name__ == "__main__":
    main()
