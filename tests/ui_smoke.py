"""Optional Chromium checks against a running local Twiggy instance."""

import os
import sys
from datetime import UTC, datetime

from playwright.sync_api import expect, sync_playwright


def check(browser, url):
    page = browser.new_page(
        viewport={"width": 1440, "height": 960}, reduced_motion="reduce"
    )
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install()
    page.goto(url, wait_until="domcontentloaded")
    heading = page.locator('.dsh-hd[aria-hidden="false"]')
    expect(heading).to_be_visible(timeout=30000)
    page.evaluate("document.fonts.ready")

    # Resize a mounted carousel to catch stale animation transforms.
    for width in (1440, 1280, 1150, 1024, 941, 940, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        page.evaluate(
            "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
            width
        )
        assert page.evaluate("""() => {
          const title = document.querySelector('.dsh-hd[aria-hidden=false] .dsh-t2');
          return title.getBoundingClientRect().bottom < document.querySelector('.dsh-acts').getBoundingClientRect().top;
        }"""), width
    print("Layout checks passed")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    for name in ("Restaurants", "Group order", "My orders"):
        button(name).focus()
        page.keyboard.press("Enter")
        dialog = page.get_by_role("dialog", name=name)
        expect(dialog).to_be_focused()
        page.keyboard.press("Shift+Tab")
        assert dialog.evaluate("el => el.contains(document.activeElement)")
        page.keyboard.press("Escape")
        expect(button(name)).to_be_focused()

    # Exercise the delivery form without creating a registered account.
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation({"latitude": 19.076, "longitude": 72.8777})
    button("Log in").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Password", exact=True)).to_have_attribute(
        "type", "password"
    )
    dialog.get_by_role("button", name="Create account", exact=True).click()
    for field in ("Full name", "Email address", "Password", "City", "Delivery address"):
        control = (
            dialog.get_by_role("combobox", name="City")
            if field == "City"
            else dialog.get_by_label(field, exact=True)
        )
        expect(control).to_be_visible()
        assert control.evaluate("el => el.required")
    button("Use my location").click()
    expect(dialog.get_by_role("combobox", name="City")).to_have_value("Mumbai")
    button("Remove pin").click()
    expect(button("Use my location")).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    print("Account and optional GPS checks passed")

    first = heading.inner_text()
    page.get_by_role("tab", name="Overview").press("ArrowRight")
    expect(page.get_by_role("tab", name="Diet & allergens")).to_have_attribute(
        "aria-selected", "true"
    )
    assert heading.inner_text() == first
    button("Next dish").click()
    assert heading.inner_text() != first
    print("Navigation and carousel checks passed")

    page.locator(".add-orbit").click()
    page.locator(".toast button").click()
    button("Review order").click()
    expect(button("Yes, confirm")).to_be_enabled(timeout=30000)
    page.clock.fast_forward(301000)
    expect(button("Yes, confirm")).to_have_count(0)
    # The application server still runs on wall time when the browser jumps forward.
    page.clock.set_fixed_time(datetime.now(UTC))
    button("Review cart again").click()
    expect(button("No thanks")).to_be_enabled(timeout=30000)
    button("No thanks").click()
    expect(page.get_by_text("No order placed.", exact=False)).to_be_visible(
        timeout=30000
    )
    button("Your cart, 1 item").click()
    expect(button("Review order")).to_be_visible()
    assert not errors, errors
    print("Preview expiry and decline checks passed")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            check(
                browser, sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
            )
        finally:
            browser.close()
