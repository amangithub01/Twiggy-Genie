"use client";

import React, { useEffect, useState } from "react";
import { Mic, Square } from "lucide-react";
import "./voice.css";

export function AIVoiceInput({ sound, className }) {
  const label = sound.listening ? "Stop listening" : "Voice input";
  return (
    <button
      type="button"
      className={className + " voiceTrigger"}
      title={sound.listening ? label : "Click to speak"}
      aria-label={label}
      aria-pressed={sound.listening}
      onClick={sound.microphone}
    >
      {sound.listening ? (
        <Square size={17} fill="currentColor" aria-hidden />
      ) : (
        <Mic size={21} aria-hidden />
      )}
    </button>
  );
}

function ListeningStrip({ started, visualizerBars }) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!started) return;
    const tick = () =>
      setElapsed(Math.floor((performance.now() - started) / 1000));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [started]);
  const duration = [Math.floor(elapsed / 60), elapsed % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
  return (
    <div className="voiceStrip">
      <span role="status">{started ? "Listening…" : "Starting mic…"}</span>
      <span className="voiceWave" aria-hidden="true">
        {Array.from({ length: visualizerBars }, (_, i) => (
          <i
            key={i}
            style={{
              height: started ? 25 + ((i * 37) % 76) + "%" : "18%",
              animationDelay: -i * 0.13 + "s",
              animationPlayState: started ? "running" : "paused",
            }}
          />
        ))}
      </span>
      <span role="timer">{duration}</span>
    </div>
  );
}

export function SpeechHint({ sound, visualizerBars = 48 }) {
  if (sound.listening)
    return (
      <ListeningStrip started={sound.started} visualizerBars={visualizerBars} />
    );
  if (!sound.problem) return null;
  return (
    <div role="status" className="speechHint">
      {sound.problem}
      <button type="button" onClick={sound.dismiss}>
        Dismiss
      </button>
    </div>
  );
}
