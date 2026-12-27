"""Drive a synthetic speech transcript through the real composer and MCP backend."""

import json
import os
import sys
from time import perf_counter

from playwright.sync_api import expect, sync_playwright


def check(page, url):
    # Supply recognition events only. Do not stub any chat or commerce requests.
    page.add_init_script("""
    window.SpeechRecognition = class {
      start() {
        if (window.deny) return this.onerror({error: 'not-allowed'});
        this.onstart();
        this.onresult({results: [[{transcript: window.nextTranscript}]]});
      }
      stop() {this.onend()}
      abort() {}
    };
    """)
    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(url.rstrip("/") + "/#home", wait_until="domcontentloaded")
    mic = page.get_by_role("button", name="Voice input")
    expect(mic).to_be_visible(timeout=45000)
    page.evaluate("window.deny=true")
    mic.click()
    expect(page.get_by_text("Allow microphone access", exact=False)).to_be_visible()
    page.get_by_role("button", name="Dismiss").click()
    page.evaluate("window.deny=false; window.nextTranscript='Find lunch'")
    mic.click()
    expect(page.get_by_role("timer")).to_have_text("00:01", timeout=4000)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Stop listening").click()
    expect(page.get_by_role("textbox", name="Ask Genie", exact=True)).to_have_value(
        "Find lunch"
    )
    page.get_by_role("textbox", name="Ask Genie", exact=True).fill("")
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(url.rstrip("/") + "/#chat", wait_until="domcontentloaded")
    page.set_default_timeout(50000)

    def speak(text, expected=None):
        page.evaluate("(t) => window.nextTranscript=t", text)
        page.get_by_role("button", name="Voice input").click()
        expect(page.locator(".voiceWave i")).to_have_count(48)
        expect(page.get_by_role("button", name="Send message")).to_be_disabled()
        page.get_by_role("button", name="Stop listening").click()
        expect(page.get_by_role("timer")).to_have_count(0)
        expect(page.get_by_label("Message Genie")).to_have_value(expected or text)
        start = perf_counter()
        with page.expect_response("**/api/chat") as res:
            page.get_by_role("button", name="Send message").click()
        frames = [
            json.loads(line[6:])
            for line in res.value.text().splitlines()
            if line.startswith("data: ")
        ]
        answer = frames[-1]["result"]
        trace = [event["tool"] for event in frames if "tool" in event]
        print(
            answer["metrics"].get("mode"),
            answer["metrics"].get("model"),
            answer["kind"],
            trace,
            round((perf_counter() - start) * 1000),
            "ms",
        )
        return answer, trace

    menu, tools = speak("show the desert menu", "show the dessert menu")
    assert menu["kind"] == "suggest" and "add_to_cart" not in tools
    assert all(
        i["name"].startswith(
            ("Fruit Custard", "Gulab Jamun", "Peanut Chikki", "Rasmalai")
        )
        for i in menu["items"]
    )
    preview, trace = speak("Order a vegetarian dosa under 300 rupees without peanuts")
    assert preview["kind"] == "preview" and trace.count("add_to_cart") == 1
    item = preview["cart"]["items"][0]
    assert (
        item["price"] <= 300
        and "peanut" not in item["allergens"]
        and item["veg_type"] == "veg"
    )
    for text, qty in (("make it twice the order", 2), ("2", 2)):
        edited, tools = speak(text)
        assert edited["cart"]["items"][0]["id"] == item["id"]
        assert (
            edited["cart"]["items"][0]["quantity"] == qty and "place_order" not in tools
        )
    assert speak("No thanks")[0]["kind"] == "declined"
    speak("clear cart")
    assert not speak("view cart")[0]["cart"]["items"]


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            check(
                browser.new_page(),
                sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000",
            )
        finally:
            browser.close()
