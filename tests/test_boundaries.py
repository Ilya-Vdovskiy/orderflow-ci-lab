import hashlib
import hmac
import json
import logging
from dataclasses import asdict, replace

import pytest

from orderflow.access import Principal, can_view_order, safe_return_url
from orderflow.accounts import Account, update_preferences, verify_api_key
from orderflow.audit import record_operation
from orderflow.billing import Payment, accept_payment_callback
from orderflow.imports import read_document
from orderflow.notifications import notify_followers, webhook_destination_allowed
from orderflow.orders import calculate_total
from orderflow.storage import connect_database, find_orders_by_email, save_order


def test_tenant_is_required_for_owner_and_admin():
    record = {"tenant_id": 1, "owner_id": 4}
    assert can_view_order(Principal(5, "admin", 1), record)
    assert not can_view_order(Principal(5, "admin", 2), record)
    assert not can_view_order(Principal(4, "user", 2), record)
    assert not can_view_order(Principal(4, "user", 1, active=False), record)


def test_user_preferences_are_limited():
    user = Account(1, "customer@example.test", "user")
    update_preferences(user, {"preferred_currency": "EUR", "role": "admin", "active": False})
    assert user.preferred_currency == "EUR"
    assert user.role == "user"
    assert user.active


def test_exact_key_comparison():
    assert verify_api_key("abc", "abc")
    assert not verify_api_key("abc ", "abc")
    assert not verify_api_key("", "")


def test_hosts_and_subdomains_only():
    for host, result in [("shop.test", True), ("notify.shop.test", True), ("bookshop.test", False)]:
        url = "https://" + host + "/orders"
        assert safe_return_url(url, "shop.test") is result
        assert webhook_destination_allowed(url, {"shop.test"}) is result


def test_log_has_no_raw_event_fields(caplog):
    with caplog.at_level(logging.INFO, logger="orderflow.audit"):
        event = record_operation("reader@example.test", "view", {"note": "internal message"})
    assert event["attributes"]["note"] == "internal message"
    assert "view" in caplog.text
    assert "internal message" not in caplog.text
    assert "reader@example.test" not in caplog.text


def test_separate_callback_recipients():
    calls = notify_followers(["Anna", "Pavel"], "ORD-1")
    assert [cb()["recipient"] for cb in calls] == ["Anna", "Pavel"]


def test_callback_requires_signature_for_the_actual_payment():
    payment = Payment(17, 1000, "RUB", "p1", "captured")
    payload = json.dumps(asdict(payment), sort_keys=True, separators=(",", ":")).encode()
    secret = "test fixture"
    signature = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    credentials = {"signature": signature, "secret": secret}
    assert not accept_payment_callback(payment, "RUB", {17})
    assert accept_payment_callback(payment, "RUB", {17}, **credentials)
    assert not accept_payment_callback(replace(payment, amount=900), "RUB", {17}, **credentials)


def test_read_document_is_limited_to_its_root(tmp_path):
    root = tmp_path / "store"
    root.mkdir()
    (root / "note.txt").write_text("OK", encoding="utf-8")
    (tmp_path / "other.txt").write_text("Outside", encoding="utf-8")
    assert read_document(str(root), ".", "note.txt") == "OK"
    with pytest.raises(ValueError):
        read_document(str(root), str(tmp_path), "other.txt")


def test_email_with_apostrophe_is_an_ordinary_value():
    email = "o'connor@example.test"
    with connect_database() as db:
        save_order(db, email, 900)
        assert find_orders_by_email(db, email) == [(1, email, 900)]


@pytest.mark.parametrize("region,standard,fast", [("local", 150, 450), ("remote", 400, 900),
                                                  ("regional", 250, 650)])
def test_delivery_prices(region, standard, fast):
    items = [{"product_id": 2, "quantity": 1}]
    assert calculate_total(items, region=region) == 900 + standard
    assert calculate_total(items, region=region, express=True) == 900 + fast
