/**
 * UI sounds synthesised with Web Audio (DESIGN §4): no audio files, so every sound is
 * original by construction. Each sound is < 150 ms at low gain. Off by default; the
 * header toggle is remembered locally.
 */
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

import { STUDY_MODE } from "../lib/study";

export type SoundName = "tick" | "confirm" | "reveal" | "breach";

// [frequency Hz, duration s, wave, second frequency for a short glide or chord]

const SOUNDS: Record<SoundName, [number, number, OscillatorType, number | null]> = {
  tick: [1320, 0.035, "sine", null],
  confirm: [660, 0.11, "triangle", 990],
  reveal: [520, 0.14, "sine", 780],
  breach: [220, 0.14, "square", 165],
};
const GAIN = 0.06; // roughly -18 LUFS on typical laptop speakers
const KEY = "quorum.sound";

interface SoundCtx {
  enabled: boolean;
  setEnabled: (on: boolean) => void;
  play: (name: SoundName) => void;
}

const Ctx = createContext<SoundCtx>({ enabled: false, setEnabled: () => {}, play: () => {} });

export function SoundProvider({ children }: { children: ReactNode }) {
  // study mode (D-044) keeps sounds off whatever was chosen before
  const [enabled, setEnabledState] = useState(() => !STUDY_MODE && localStorage.getItem(KEY) === "on");
  const audio = useRef<AudioContext | null>(null);

  const setEnabled = useCallback((on: boolean) => {
    localStorage.setItem(KEY, on ? "on" : "off");
    setEnabledState(on);
  }, []);

  const play = useCallback(
    (name: SoundName) => {
      if (!enabled || typeof window.AudioContext === "undefined") return;
      audio.current ??= new AudioContext();
      const ac = audio.current;
      const [freq, dur, wave, glide] = SOUNDS[name];
      const t = ac.currentTime;
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = wave;
      osc.frequency.setValueAtTime(freq, t);
      if (glide) osc.frequency.exponentialRampToValueAtTime(glide, t + dur);
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(GAIN, t + 0.008);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(gain).connect(ac.destination);
      osc.start(t);
      osc.stop(t + dur + 0.02);
    },
    [enabled],
  );

  const value = useMemo(() => ({ enabled, setEnabled, play }), [enabled, setEnabled, play]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useSound = () => useContext(Ctx);
