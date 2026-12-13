#!/usr/bin/env python3
"""Pull PayPal payments into the desk, so money arriving is a fact and not a memory problem.

The site can take payment without us watching. The dangerous version of that is a subscription that
silently stops, or a payment that lands and gets spent before anyone records it. This reads the live
business account's transactions since the last run, appends the new ones to `payments.csv`, and says
out loud what arrived.

Read only: the Reporting API, no money movement, no refunds, no invoices. Credentials come from
`~/.config/goose/paypal.json`, written by `_runs/setup_paypal_token.sh`, mode 600.

  ./pay.py                 pull since the last run (or 30 days back on first run)
  ./pay.py --days 90       pull a wider window
  ./pay.py --dry           pull and print, write nothing
"""
import argparse
import base64
import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
CRED = os.path.expanduser("~/.config/goose/paypal.json")
CSV = os.path.join(BASE, "payments.csv")
STATE = os.path.join(BASE, "pay_state.json")
API = "https://api-m.paypal.com"
# The default client_credentials token does not include the reporting scope even when the app has the
# feature, and the search endpoint answers 403 NOT_AUTHORIZED for it. Asking for the scope explicitly
# is what makes the pull work; learned by watching a token that listed 30 scopes and none of them this.
SCOPE = ("https://uri.paypal.com/services/reporting/search/read "
         "https://uri.paypal.com/services/subscriptions")


def creds():
    if not os.path.exists(CRED):
        sys.exit(f"no credentials at {CRED}: run _runs/setup_paypal_token.sh first")
    return json.load(open(CRED))


def token(c):
    auth = base64.b64encode(f"{c['client_id']}:{c['secret']}".encode()).decode()
    req = urllib.request.Request(
        f"{API}/v1/oauth2/token",
        data=urllib.parse.urlencode({"grant_type": "client_credentials", "scope": SCOPE}).encode(),
        headers={"Authorization": f"Basic {auth}",
                 "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        sys.exit(f"PayPal refused the token: {e.code} {e.read().decode()[:200]}")


def get(tok, path, params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}",
                                              "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:400]
        if e.code == 403:
            sys.exit(f"403 on {path}: the app is missing the Transaction Search feature. {body}")
        sys.exit(f"{e.code} on {path}: {body}")


def rows(tok, start, end):
    out, page = [], 1
    while True:
        d = get(tok, "/v1/reporting/transactions",
                {"start_date": start, "end_date": end, "fields": "transaction_info,payer_info",
                 "page_size": 100, "page": page})
        batch = d.get("transaction_details", [])
        out += batch
        if len(batch) < 100 or page >= 20:
            return out
        page += 1


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--days", type=int, default=0)
    a.add_argument("--dry", action="store_true")
    a.add_argument("--no-ping", action="store_true", help="do not send a Discord message")
    p = a.parse_args()

    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    now = datetime.now(timezone.utc)
    if p.days:
        start = now - timedelta(days=p.days)
    elif st.get("last_end"):
        start = datetime.fromisoformat(st["last_end"]) - timedelta(days=1)
    else:
        start = now - timedelta(days=30)

    tok = token(creds())
    got = rows(tok, start.strftime("%Y-%m-%dT%H:%M:%SZ"), now.strftime("%Y-%m-%dT%H:%M:%SZ"))

    seen = set()
    if os.path.exists(CSV):
        with open(CSV) as f:
            for r in csv.DictReader(f):
                seen.add(r["transaction_id"])

    new = []
    for t in got:
        info = t.get("transaction_info", {})
        payer = t.get("payer_info", {})
        tid = info.get("transaction_id", "")
        if not tid or tid in seen:
            continue
        amt = info.get("transaction_amount", {})
        new.append({
            "date": info.get("transaction_initiation_date", ""),
            "transaction_id": tid,
            "status": info.get("transaction_status", ""),
            "event": info.get("transaction_event_code", ""),
            "amount": amt.get("value", ""),
            "currency": amt.get("currency_code", ""),
            "fee": (info.get("fee_info", {}) or {}).get("paypal_fee", {}).get("value", ""),
            "payer_email": payer.get("email_address", ""),
            "subject": info.get("transaction_subject", "")[:120],
        })

    print(f"window {start.date()} to {now.date()}: {len(got)} transactions, {len(new)} new")
    for r in sorted(new, key=lambda x: x["date"]):
        print(f"  {r['date'][:10]}  {r['amount']:>9} {r['currency']}  event {r['event']}  "
              f"{r['status']:<10} {r['payer_email']}")

    if new and not p.dry and not p.no_ping:
        try:
            from alert import send
            lines = [f"{r['amount']} {r['currency']} from {r['payer_email'] or 'payer'}"
                     f" ({r['status']}) on {r['date'][:10]}" for r in new]
            send("money arrived\n" + "\n".join(lines),
                 key="pay:" + ",".join(sorted(r["transaction_id"] for r in new))[:60])
            print("discord ping sent")
        except Exception as e:
            print(f"discord ping failed: {e}", file=sys.stderr)

    if p.dry:
        print("dry: nothing written")
        return
    if new:
        fields = list(new[0].keys())
        write_header = not os.path.exists(CSV)
        with open(CSV, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            if write_header:
                w.writeheader()
            w.writerows(new)
    json.dump({"last_end": now.strftime("%Y-%m-%dT%H:%M:%SZ")}, open(STATE, "w"), indent=1)
    print(f"wrote {len(new)} row(s) to {CSV}")


if __name__ == "__main__":
    main()
