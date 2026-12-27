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
      start() {this.onresult({results: [[{transcript: window.nextTranscript}]]}); this.onend()}
      abort() {}
    };
    """)
    page.goto(url.rstrip("/") + "/#chat", wait_until="domcontentloaded")
    page.set_default_timeout(50000)

    def speak(text):
        page.evaluate("(t) => window.nextTranscript=t", text)
        page.get_by_role("button", name="Voice input").click()
        expect(page.get_by_label("Message Genie")).to_have_value(text)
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
