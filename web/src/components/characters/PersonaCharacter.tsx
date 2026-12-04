/**
 * A persona's visual (D-045): the B+ emblem. Kept as the single entry point every screen uses, so
 * callers pass the same props as before; `strength` and the interaction props are accepted and
 * ignored by the emblem, which never expresses a feeling.
 */
import { PersonaMark } from "../PersonaMark";

interface Props {
  persona: string;
  size: number;
  strength?: number | null;
  hovered?: boolean;
  reacting?: boolean;
  look?: { x: number; y: number } | null;
  reduced?: boolean;
}

export function PersonaCharacter({ persona, size, reduced }: Props) {
  return <PersonaMark persona={persona} size={Math.round(size * 0.8)} still={reduced || undefined} />;
}
