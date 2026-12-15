"use client";
import { useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";

type Props = {
  onTranscript: (text: string) => void;
  lang?: "en" | "bn";
  className?: string;
};

export function VoiceInputButton({ onTranscript, lang = "en", className = "" }: Props) {
  const [listening, setListening] = useState(false);
  const [supported, setSupported] = useState(true);
  const recogRef = useRef<any>(null);

  function start() {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) { setSupported(false); return; }
    const recog = new SR();
    recog.lang = lang === "bn" ? "bn-BD" : "en-US";
    recog.interimResults = false;
    recog.maxAlternatives = 1;
    recog.onresult = (e: any) => {
      const text = e.results[0][0].transcript;
      onTranscript(text);
    };
    recog.onend = () => setListening(false);
    recog.onerror = () => setListening(false);
    recogRef.current = recog;
    setListening(true);
    recog.start();
  }

  function stop() {
    recogRef.current?.stop();
    setListening(false);
  }

  if (!supported) return null;

  return (
    <button
      type="button"
      onClick={listening ? stop : start}
      aria-label={listening ? "Stop voice input" : "Start voice input"}
      className={`inline-flex items-center gap-1.5 rounded-lg border border-[var(--xpay-border)] px-3 py-2 text-sm ${
        listening ? "bg-red-50 text-red-600 border-red-200" : "bg-white text-[var(--xpay-text-muted)] hover:text-[var(--xpay-ink)]"
      } ${className}`}
    >
      {listening ? <MicOff className="w-4 h-4 animate-pulse" /> : <Mic className="w-4 h-4" />}
      {listening ? (lang === "bn" ? "শুনছি…" : "Listening…") : (lang === "bn" ? "বলুন" : "Voice")}
    </button>
  );
}
