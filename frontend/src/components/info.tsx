/** A small "i" that shows a short explanation on hover or keyboard focus. Keeps the screen quiet. */
export function Info({ text }: { text: string }) {
  return (
    <span className="group relative inline-flex">
      <span
        tabIndex={0}
        role="img"
        aria-label={text}
        className="inline-flex relative h-6 w-6 cursor-help before:absolute before:-inset-2.5 before:content-[''] items-center justify-center rounded-full border border-line text-sm font-semibold text-soft"
      >
        i
      </span>
      <span
        role="tooltip"
        className="pointer-events-none absolute left-1/2 top-full z-20 mt-1 hidden w-56 max-w-[70vw] -translate-x-1/2 rounded-control bg-ink p-2 text-sm font-normal text-white group-focus-within:block group-hover:block"
      >
        {text}
      </span>
    </span>
  );
}
