/**
 * Picks a persona's expressive character (D-043). Revenge Trader is the approved-for-review
 * prototype; the other seven keep their particle avatars until Ali approves the direction.
 */
import { PersonaAvatar } from "../PersonaAvatar";
import { RevengeTrader } from "./RevengeTrader";
import type { CharacterProps } from "./types";

export const HAS_CHARACTER = new Set(["revenge_trader"]);

export function PersonaCharacter({ persona, ...p }: CharacterProps & { persona: string }) {
  if (persona === "revenge_trader") return <RevengeTrader {...p} />;
  return <PersonaAvatar persona={persona} size={Math.round(p.size * 0.6)} />;
}
