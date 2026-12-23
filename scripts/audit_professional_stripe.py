"""Private read-only Professional Stripe structural audit.

No writes, mail, deployment, or automatic release; never use the routine sender
key. Set a separately authorized read-only credential in the private process
environment. No customer IDs, addresses, secrets or raw responses are printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, Mapping

import send_alert_digests as sender
import setup_alert_billing as billing

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_PRODUCT = "prod_VK6Evr0VfNOZfD"
LANGS = ("en", "ja", "zh-Hans")
ROLES = ("alert_monthly", "alert_yearly")
AMOUNTS = {"alert_monthly": ("month", 1900), "alert_yearly": ("year", 19000)}


def configured_links():
    source = (ROOT / "docs/alerts-config.js").read_text(encoding="utf-8")
    urls = re.findall(r'(?:monthly|yearly): "(https://buy[.]stripe[.]com/[A-Za-z0-9]+)"', source)
    portal = re.findall(r'manageSubscriptionUrl: "(https://billing[.]stripe[.]com/p/login/[A-Za-z0-9]+)"', source)
    if len(urls) != 6 or len(set(urls)) != 6 or len(portal) != 1:
        raise ValueError("configuration shape mismatch")
    return dict(zip(((lang, role) for lang in LANGS for role in ROLES), urls)), portal[0]


def audit(http, key: str, links: Mapping[tuple[str, str], str], portal_url: str) -> dict[str, Any]:
    result: dict[str, Any] = {"structural_pass": False, "release_authorized": False,
                              "checks": {}, "checkout": [], "manual_review": [
        "actual checkout total, currency/adaptive pricing and tax",
        "promotion eligibility and terms/copy after coordinated legal publication",
        "current subscription entitlements and test-mode delivery",
    ]}
    checks = result["checks"]
    get = lambda path, params=(): sender._stripe_get(http, key, path, params)
    listing = lambda path, params=(): list(sender._stripe_list(http, key, path, params))
    try:
        product = get("/v1/products/" + EXPECTED_PRODUCT)
        checks["product_identity"] = (product.get("id") == EXPECTED_PRODUCT
                                      and product.get("active") is True
                                      and product.get("livemode") is True)
        if not checks["product_identity"]:
            return result
        prices = listing("/v1/prices", [("product", EXPECTED_PRODUCT), ("active", "true")])
        price_ids = {}
        for role, (interval, amount) in AMOUNTS.items():
            found = [p["id"] for p in prices if p.get("product") == EXPECTED_PRODUCT
                     and p.get("active") is True and p.get("livemode") is True
                     and p.get("currency") == "usd" and p.get("unit_amount") == amount
                     and p.get("type") == "recurring"
                     and isinstance(p.get("recurring"), dict)
                     and p["recurring"].get("interval") == interval
                     and p["recurring"].get("interval_count") == 1]
            checks[role + "_price"] = len(found) == 1
            if len(found) == 1:
                price_ids[role] = found[0]
        if len(price_ids) != 2 or len(set(price_ids.values())) != 2:
            return result
        rows = listing("/v1/payment_links", [("active", "true")])
        for (lang, role), url in links.items():
            report = {"language": lang, "role": role, "unique": False}
            result["checkout"].append(report)
            found = [p for p in rows if p.get("url") == url]
            report["unique"] = len(found) == 1
            if len(found) != 1:
                continue
            link = found[0]
            meta = link.get("metadata") or {}
            expected = billing.payment_link_params(role, price_ids[role], lang)
            fields = link.get("custom_fields") or []
            area = [f for f in fields if isinstance(f, dict) and f.get("key") == "area"]
            wanted = expected["custom_fields"][0]
            field = area[0] if len(area) == 1 else {}
            options = (field.get("dropdown") or {}).get("options")
            # Compare stored values AND localized labels; do not rewrite options.
            report.update({
                "active_live": link.get("active") is True and link.get("livemode") is True,
                "metadata": all(meta.get(k) == v for k, v in expected["metadata"].items()),
                "area": (len(area) == 1 and field.get("type") == "dropdown"
                         and field.get("optional") is False
                         and options == wanted["dropdown"]["options"]
                         and field.get("label") == wanted["label"]),
                "redirect": link.get("after_completion") == expected["after_completion"],
                "terms_required": (link.get("consent_collection") or {}).get("terms_of_service") == "required",
                "subscription_role": ((link.get("subscription_data") or {}).get("metadata") or {}).get("jlrw_role") == "alert_digest",
                "no_trial": (link.get("subscription_data") or {}).get("trial_period_days") is None,
            })
            items = listing("/v1/payment_links/" + link["id"] + "/line_items")
            report["line_item"] = (len(items) == 1 and items[0].get("quantity") == 1
                                   and (items[0].get("price") or {}).get("id") == price_ids[role])
            report["automatic_tax_observed"] = (link.get("automatic_tax") or {}).get("enabled")
            report["promotions_observed"] = link.get("allow_promotion_codes")
        fields = ("unique", "active_live", "metadata", "area", "redirect", "terms_required",
                  "subscription_role", "no_trial", "line_item")
        checks["six_links"] = (len(result["checkout"]) == 6
                               and all(all(row.get(k) is True for k in fields) for row in result["checkout"]))
        portals = listing("/v1/billing_portal/configurations", [("active", "true")])
        match = [p for p in portals if (p.get("metadata") or {}).get("jlrw_role") == "alert_portal"]
        checks["unique_portal"] = len(match) == 1
        if len(match) == 1:
            p = match[0]
            features = p.get("features") or {}
            cancel = features.get("subscription_cancel") or {}
            update = features.get("subscription_update") or {}
            customer = features.get("customer_update") or {}
            login = p.get("login_page") or {}
            plans = [x for x in update.get("products", []) if x.get("product") == EXPECTED_PRODUCT]
            checks["portal"] = (p.get("livemode") is True and p.get("active") is True
                                and login.get("enabled") is True and login.get("url") == portal_url
                                and cancel.get("enabled") is True and cancel.get("mode") == "at_period_end"
                                and customer.get("enabled") is True and "email" in customer.get("allowed_updates", [])
                                and update.get("enabled") is True and "price" in update.get("default_allowed_updates", [])
                                and len(plans) == 1 and set(plans[0].get("prices", [])) == set(price_ids.values())
                                and (features.get("invoice_history") or {}).get("enabled") is True
                                and (features.get("payment_method_update") or {}).get("enabled") is True)
            result["portal_proration_observed"] = update.get("proration_behavior")
        result["structural_pass"] = bool(checks) and all(checks.values())
    except (sender.StripeUnavailable, OSError, ValueError, TypeError, AttributeError, KeyError):
        # An incomplete or wrong-account response is never a successful audit.
        # Only a fixed error label is printed, never provider error bodies.
        result["error"] = "read_failed_or_unexpected_response"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-only-live", action="store_true", help="explicit private live GET audit")
    args = parser.parse_args(argv)
    if not args.read_only_live:
        print(json.dumps({"mode": "not_run", "release_authorized": False}))
        return 2
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        print("Private audit only; CI execution refused.")
        return 2
    key = os.environ.get("STRIPE_PROFESSIONAL_READ_KEY", "").strip()
    if not key.startswith("rk_live_") or key == os.environ.get("STRIPE_ALERTS_API_KEY", "").strip():
        print("Separate restricted live read credential required; no requests made.")
        return 2
    try:
        links, portal = configured_links()
        result = audit(sender.default_http, key, links, portal)
    except Exception:
        print("Audit blocked; review configuration privately.")
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["structural_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
