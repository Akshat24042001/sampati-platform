/** Pure helpers behind DataTable: filter, sort, page. No React here, so they are easy to test. */
export type SortDir = "asc" | "desc";
export type SortValue = string | number;

export const DEFAULT_PAGE_SIZE = 10;

export function filterRows<T>(rows: readonly T[], query: string, matches?: (row: T, query: string) => boolean): T[] {
  const q = query.trim().toLowerCase();
  if (!q || !matches) return [...rows];
  return rows.filter((r) => matches(r, q));
}

function compare(a: SortValue, b: SortValue): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

/** A stable sort. Returns a new array. */
export function sortRows<T>(rows: readonly T[], value: ((row: T) => SortValue) | undefined, dir: SortDir): T[] {
  if (!value) return [...rows];
  const sign = dir === "asc" ? 1 : -1;
  return rows
    .map((row, index) => ({ row, index }))
    .sort((x, y) => sign * compare(value(x.row), value(y.row)) || x.index - y.index)
    .map((x) => x.row);
}

export function pageCount(total: number, size: number): number {
  return Math.max(1, Math.ceil(total / Math.max(1, size)));
}

/** The page asked for, kept inside 1..last. */
export function clampPage(page: number, total: number, size: number): number {
  return Math.min(Math.max(1, page), pageCount(total, size));
}

export function pageSlice<T>(rows: readonly T[], page: number, size: number): T[] {
  const p = clampPage(page, rows.length, size);
  return rows.slice((p - 1) * size, p * size);
}

/** "from" and "to" are 1-based and inclusive. Zero rows gives 0 to 0. */
export function pageRange(page: number, total: number, size: number): { from: number; to: number } {
  if (total === 0) return { from: 0, to: 0 };
  const p = clampPage(page, total, size);
  return { from: (p - 1) * size + 1, to: Math.min(total, p * size) };
}
