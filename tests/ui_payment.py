"""Exercise the ₹124 demo flow on a running local instance. No Stripe charge."""

import os
import sys
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import zxingcpp
from PIL import Image
from playwright.sync_api import expect, sync_playwright


def seed_order(page, origin):
    def post(path, **data):
        result = page.request.post(origin + "/api/" + path, data=data, headers=headers)
        assert result.ok, (path, result.status)
        return result.json()

    headers = {}
    token = post("eval/token", city="Bengaluru", diet="veg")["token"]
    headers["Authorization"] = "Bearer " + token
    post("add_to_cart", dish_id="D0753")
    preview = post("preview_order")
    order = post("place_order", confirmation_id=preview["confirmation_id"])
    assert order["total"] == 124
    page.add_init_script(f"localStorage.setItem('twiggy', '{token}')")
    return order["order_id"]


def check(page, origin):
    oid = seed_order(page, origin)
    page.goto(origin + "/#home", wait_until="domcontentloaded")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    button("My orders").click()
    page.route(
        "**/api/stripe/checkout",
        lambda route: route.fulfill(
            status=502, json={"detail": "Stripe checkout — Invalid URL for success_url"}
        ),
    )
    button("Pay ₹124 with Stripe").click()
    expect(page.get_by_role("alert")).to_contain_text("Invalid URL for success_url")
    button("Pay with QR / UPI").click()
    modal = page.get_by_role("dialog", name="Pay with QR / UPI")
    expect(modal).to_contain_text("Demo only")
    expect(modal).to_contain_text("₹124")
    expect(modal).to_contain_text(oid[:8])
    assert modal.evaluate("el => el.scrollWidth <= el.clientWidth")
    pixels = modal.get_by_role("img", name="Demo UPI QR", exact=False).screenshot()
    result = zxingcpp.read_barcode(Image.open(BytesIO(pixels)))
    assert result, "The rendered QR could not be decoded"
    parsed = urlsplit(result.text)
    assert (parsed.scheme, parsed.netloc) == ("upi", "pay")
    assert parse_qs(parsed.query) == {
        "am": ["124"],
        "cu": ["INR"],
        "tn": ["Order-" + oid[:8]],
        "tr": [oid],
        "pa": ["twiggygenie@demo.invalid"],
        "pn": ["TwiggyGenie"],
    }
    button("Back to orders").click()
    button("Pay with QR / UPI").click()
    button("Confirm test payment").click()
    receipt = page.locator(".dialog .receipt")
    expect(receipt).to_contain_text("QR / UPI test payment confirmed")
    page.reload(wait_until="domcontentloaded")
    button("My orders").click()
    expect(receipt).to_contain_text("QR / UPI test payment confirmed")
    expect(receipt).not_to_contain_text("Stripe test payment verified")
    expect(receipt.locator(".payment-options")).to_have_count(0)


if __name__ == "__main__":
    origin = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    assert urlsplit(origin).hostname in ("localhost", "127.0.0.1")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (1440, 390, 320):
            page = browser.new_page(viewport={"width": width, "height": 820})
            check(page, origin)
            page.close()
            print(f"{width}px: error, scan, confirmation and persistence passed")
        browser.close()
