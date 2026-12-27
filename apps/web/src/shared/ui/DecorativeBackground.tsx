/**
 * Ambient background illustration for the main content area.
 *
 * Education-themed line work (open book, graduation cap, concentric rings,
 * protractor arc) at very low opacity, pinned to the edges and locked behind
 * content with a negative z-index. Purely decorative: aria-hidden, pointer
 * events off, and every animation is gated behind `motion-safe` so the
 * prefers-reduced-motion path renders a completely static layer.
 */
export function DecorativeBackground() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 -z-10 overflow-hidden"
    >
      {/* Top-right concentric rings */}
      <svg
        className="t-float-slow absolute -right-16 -top-20 h-72 w-72 text-sage opacity-[0.07]"
        viewBox="0 0 200 200"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
      >
        <circle cx="100" cy="100" r="40" />
        <circle cx="100" cy="100" r="62" />
        <circle cx="100" cy="100" r="84" />
      </svg>

      {/* Bottom-left open book */}
      <svg
        className="t-float absolute -bottom-10 -left-12 h-64 w-64 text-forest opacity-[0.06]"
        viewBox="0 0 120 120"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M60 32v62" />
        <path d="M14 86a3 3 0 0 1-3-3V24a3 3 0 0 1 3-3h20a16 16 0 0 1 16 13 16 16 0 0 1 16-13h20a3 3 0 0 1 3 3v59a3 3 0 0 1-3 3H78a12 12 0 0 0-12 12 12 12 0 0 0-12-12z" />
      </svg>

      {/* Mid-right graduation cap */}
      <svg
        className="t-float-slow absolute right-8 top-1/2 h-40 w-40 text-sage opacity-[0.05]"
        viewBox="0 0 120 120"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M110 48 60 25 10 48l50 23z" />
        <path d="M110 48v28" />
        <path d="M30 59v18c0 8 13 15 30 15s30-7 30-15V59" />
      </svg>

      {/* Protractor arc, lower right */}
      <svg
        className="t-float absolute -bottom-20 right-1/4 h-56 w-56 text-forest opacity-[0.05]"
        viewBox="0 0 120 120"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
      >
        <path d="M12 72a48 48 0 0 1 96 0" />
        <path d="M28 72a32 32 0 0 1 64 0" />
        <path d="M12 72h96" />
      </svg>
    </div>
  );
}
