/** Quorum's sign: a small cluster of particles (DESIGN.md §1 signature). */
export function Mark({ size = 22 }: { size?: number }) {
  const dots: [number, number, number][] = [
    [16, 9, 2.4], [10, 13, 1.8], [22, 13, 2], [13, 19, 2.2], [19, 19, 1.8], [16, 24, 1.6], [8, 19, 1.2], [24, 20, 1.3],
  ];
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      {dots.map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill="var(--color-cyan)" opacity={0.55 + (i % 3) * 0.15} />
      ))}
    </svg>
  );
}
