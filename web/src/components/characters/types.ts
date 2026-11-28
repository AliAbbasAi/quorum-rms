/** Presentation props every expressive persona character takes (D-043). No scores, no API types. */
export interface CharacterProps {
  size: number; // width in px; the drawing is 10% taller than wide
  strength: number | null; // the persona's own measured index, 0-1; null = not measured (neutral pose)
  hovered: boolean;
  reacting: boolean; // the one-shot selection reaction is playing
  look: { x: number; y: number } | null; // where the pointer is, -1..1 from the character's centre
  reduced: boolean;
}
