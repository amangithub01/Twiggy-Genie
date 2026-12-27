import { storage } from "./storage";
import { useRef, useState, useEffect } from "react";

// Only repair food and cart vocabulary in the editable draft. Never infer consent.
function foodDraft(transcript) {
  return transcript
    .replace(/\bdesert(s?)\b/gi, "dessert$1")
    .replace(/\b((?:in|to|review|show|view) (?:the |my )?)card\b/gi, "$1cart")
    .replace(/\bchhole bhature\b/gi, "Chole Bhature")
    .replace(/\b(?:pow|pao) bhaji\b/gi, "Pav Bhaji");
}

export function useVoice(text, type, toast) {
  const current = useRef(null),
    micDraft = useRef(false),
    latestText = useRef(text),
    [listening, setListening] = useState(false);
  latestText.current = text;
  const [voice, setVoice] = useState(
    () => storage.getItem("genie-read") === "yes",
  );
  const [started, setStarted] = useState(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    if (!text.trim() && !listening) micDraft.current = false;
  }, [text, listening]);
  function read(text) {
    if (!text || !text.trim()) return false;
    const engine = window.speechSynthesis;
    if (!engine || !window.SpeechSynthesisUtterance) {
      toast("Read aloud is unavailable in this browser. Try Chrome or Safari.");
      return false;
    }
    engine.cancel();
    const speech = new SpeechSynthesisUtterance(
      text.replaceAll("₹", " rupees "),
    );
    speech.lang = "en-IN";
    speech.voice =
      engine.getVoices().find((v) => v.lang === "en-IN") ||
      engine.getVoices().find((v) => v.lang.startsWith("en")) ||
      null;
    if (speech.voice) speech.lang = speech.voice.lang;
    speech.onerror = (e) => {
      if (!["interrupted", "canceled"].includes(e.error))
        toast("Audio blocked. Tap the speaker beside a reply to play it.");
    };
    engine.resume();
    engine.speak(speech);
    return true;
  }
  function toggle() {
    const next = !voice && read("Genie will read replies aloud.");
    if (!next) window.speechSynthesis?.cancel();
    setVoice(next);
    storage.setItem("genie-read", next ? "yes" : "no");
  }
  function stop() {
    const rec = current.current;
    current.current = null;
    rec?.abort();
    setStarted(null);
    setListening(false);
  }
  function microphone() {
    setProblem("");
    if (current.current) {
      const active = current.current;
      if (!started) return stop();
      try {
        active.stop();
      } catch {
        stop();
      }
      return;
    }
    if (!window.isSecureContext)
      return setProblem(
        "Voice input needs HTTPS. On this computer, use http://127.0.0.1:8000. On another device, open the HTTPS deployment.",
      );
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!R)
      return setProblem(
        "This browser has no speech recognition. Open the app directly in Chrome or use keyboard dictation.",
      );
    window.speechSynthesis?.cancel();
    try {
      const rec = new R();
      current.current = rec;
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "en-IN";
      rec.onstart = () => {
        if (current.current === rec) setStarted(performance.now());
      };
      rec.onresult = (e) => {
        if (current.current !== rec) return;
        const next = [
          text,
          ...Array.from(e.results, (r) => foodDraft(r[0].transcript)),
        ]
          .join(" ")
          .trim()
          .slice(0, 600);
        if (next) micDraft.current = true;
        type(next);
      };
      rec.onend = () => {
        if (current.current === rec) {
          current.current = null;
          setStarted(null);
          setListening(false);
        }
      };
      rec.onerror = (e) => {
        if (current.current !== rec) return;
        const issues = {
          "not-allowed":
            "Allow microphone access in site settings and your device privacy settings. Open this page outside embedded previews.",
          "audio-capture":
            "No microphone available. Check your input device and close other recording apps.",
          network:
            "Voice recognition needs a network connection. Check your connection or use keyboard dictation.",
          "no-speech": "No speech detected. Tap the microphone to try again.",
          "service-not-allowed":
            "Speech recognition is disabled in this browser. Try Chrome or keyboard dictation.",
        };
        setProblem(
          issues[e.error] ||
            "Could not start dictation. Try again or type your request.",
        );
        stop();
      };
      setListening(true);
      rec.start();
    } catch {
      stop();
      setProblem(
        "Unable to start dictation. Check your microphone permissions.",
      );
    }
  }
  useEffect(
    () => () => {
      current.current?.abort();
      window.speechSynthesis?.cancel();
    },
    [],
  );
  function consumeMicSubmit(submittedText) {
    const fromMic =
      micDraft.current &&
      submittedText.trim() === (latestText.current || "").trim();
    micDraft.current = false;
    return fromMic;
  }
  return {
    read,
    toggle,
    voice,
    listening,
    started,
    microphone,
    stop,
    consumeMicSubmit,
    problem,
    dismiss: () => setProblem(""),
  };
}
