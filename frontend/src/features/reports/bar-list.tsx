import { cn } from "@/lib/utils";
import { partPercent } from "./chart-math";

export interface BarItem {
  id: string;
  label: string;
  value: number;
  /** Words read out for the bar, for example "Office floor: 4 alerts". */
  text: string;
}

/** Horizontal bars in one hue with the number at the end. Rows are buttons when `onPick` is given. */
export function BarList({ items, onPick, activeId }: { items: BarItem[]; onPick?: (id: string) => void; activeId?: string | null }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="space-y-1">
      {items.map((i) => {
        const body = (
          <>
            <span className="mb-1 block truncate text-left text-sm">{i.label}</span>
            <span className="flex items-center gap-2">
              <span className="h-2.5 min-w-0 flex-1">
                <span className="block h-full rounded-r-[4px] bg-heat-4" style={{ width: `${Math.max(1, partPercent(i.value, max))}%` }} />
              </span>
              <span className="w-10 shrink-0 text-right font-mono text-sm text-ink">{i.value}</span>
            </span>
          </>
        );
        const row = cn("block w-full rounded-control px-2 py-1.5", i.id === activeId && "bg-paper ring-1 ring-line-strong");
        return (
          <li key={i.id}>
            {onPick ? (
              <button type="button" aria-label={i.text} aria-pressed={i.id === activeId} onClick={() => onPick(i.id)} className={cn(row, "hover:bg-paper")}>
                {body}
              </button>
            ) : (
              <div role="img" aria-label={i.text} className={row}>{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
