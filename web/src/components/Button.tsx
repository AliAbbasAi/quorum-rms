/**
 * Tactile button (DESIGN §3): a 4 px darker bottom edge that collapses on press like a
 * physical key, springing back on release. Reduced motion keeps colour feedback only.
 */
import { motion, useReducedMotion } from "motion/react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { useHaptics } from "./HapticProvider";
import { useSound } from "./SoundProvider";

type Variant = "primary" | "secondary" | "ghost" | "buy" | "sell";

const STYLES: Record<Variant, string> = {
  primary: "bg-cyan text-black [--edge:var(--color-cyan-deep)]",
  secondary: "bg-surface-2 text-ink border border-line [--edge:var(--color-line)]",
  ghost: "bg-transparent text-ink [--edge:transparent]",
  buy: "bg-buy text-black [--edge:#1c7a55]", // terminal convention (DESIGN.md §5)
  sell: "bg-sell text-black [--edge:#a8283a]",
};

interface Props extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "onAnimationStart" | "onDrag" | "onDragStart" | "onDragEnd"> {
  variant?: Variant;
  children: ReactNode;
  sound?: "tick" | "confirm" | "reveal" | null;
}

const EDGE = 4;

export function Button({ variant = "primary", className = "", sound = "tick", onClick, disabled, children, ...rest }: Props) {
  const reduce = useReducedMotion();
  const { play } = useSound();
  const { buzz } = useHaptics();
  const raised = variant === "ghost" ? "none" : `0 ${EDGE}px 0 var(--edge)`;

  return (
    <motion.button
      type="button"
      disabled={disabled}
      onClick={(e) => {
        if (sound) play(sound);
        buzz(sound === "confirm" ? "confirm" : "tap");
        onClick?.(e);
      }}
      initial={false}
      style={{ boxShadow: raised }}
      whileTap={
        disabled ? undefined : reduce ? { filter: "brightness(0.9)" } : { y: EDGE, boxShadow: "0 0px 0 var(--edge)" }
      }
      transition={{ type: "spring", stiffness: 500, damping: 30 }}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-5 py-2.5 text-sm font-medium select-none disabled:cursor-not-allowed disabled:opacity-40 ${STYLES[variant]} ${className}`}
      {...rest}
    >
      {children}
    </motion.button>
  );
}
