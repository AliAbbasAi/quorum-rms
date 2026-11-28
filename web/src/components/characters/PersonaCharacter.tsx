/**
 * A persona's expressive character (D-043). Presentation only: the caller passes `strength` (the
 * persona's own measured index, 0-1, or null) and, where the character is interactive, hover,
 * reaction and pointer position. Static uses can omit those.
 */
import { useReducedMotion } from "motion/react";
import type { ComponentType } from "react";

import { HesitantPerfectionist } from "./HesitantPerfectionist";
import { HopiumHolder } from "./HopiumHolder";
import { HyperScalper } from "./HyperScalper";
import { MomentumChaser } from "./MomentumChaser";
import { NarrativeMaxi } from "./NarrativeMaxi";
import { PostDrawdownCautious } from "./PostDrawdownCautious";
import { RevengeTrader } from "./RevengeTrader";
import { StableProfessional } from "./StableProfessional";
import type { CharacterProps } from "./types";

export const CHARACTERS: Record<string, ComponentType<CharacterProps>> = {
  revenge_trader: RevengeTrader,
  hopium_holder: HopiumHolder,
  hyper_scalper: HyperScalper,
  momentum_chaser: MomentumChaser,
  hesitant_perfectionist: HesitantPerfectionist,
  post_drawdown_cautious: PostDrawdownCautious,
  narrative_maxi: NarrativeMaxi,
  stable_professional: StableProfessional,
};

type Props = Partial<Omit<CharacterProps, "size">> & { persona: string; size: number };

export function PersonaCharacter({ persona, size, strength = null, hovered = false, reacting = false, look = null, reduced }: Props) {
  const prefersReduced = Boolean(useReducedMotion());
  const Character = CHARACTERS[persona] ?? StableProfessional;
  return <Character size={size} strength={strength} hovered={hovered} reacting={reacting} look={look} reduced={reduced ?? prefersReduced} />;
}
