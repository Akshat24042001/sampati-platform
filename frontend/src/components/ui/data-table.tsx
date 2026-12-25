"use client";

import { useMemo, useState, type ReactNode } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, ArrowUpDown, Search } from "lucide-react";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import {
  DEFAULT_PAGE_SIZE,
  clampPage,
  filterRows,
  pageCount,
  pageRange,
  pageSlice,
  sortRows,
  type SortDir,
  type SortValue,
} from "./data-table-helpers";

export interface Column<T> {
  key: string;
  header: string;
  cell: (row: T) => ReactNode;
  /** Gives the column a sortable header. */
  sortValue?: (row: T) => SortValue;
  className?: string;
  /** Left out of the stacked card on phones. */
  hideOnPhone?: boolean;
  /** Long text: on phones it takes the full width of the card, without its label. */
  stack?: boolean;
}

interface Props<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  /** Name of the table for screen readers. */
  label: string;
  title?: ReactNode;
  /** Given: a search box appears. `query` is already trimmed and lower case. */
  search?: (row: T, query: string) => boolean;
  pageSize?: number;
  defaultSort?: { key: string; dir: SortDir };
  loading?: boolean;
  empty?: ReactNode;
  onRowClick?: (row: T) => void;
  toolbar?: ReactNode;
  /** Extra classes for a row, for example to highlight the one being edited. */
  rowClassName?: (row: T) => string | undefined;
}

const LOADING_ROWS = 3;

function SortIcon({ dir }: { dir: SortDir | null }) {
  const Icon = dir === "asc" ? ChevronUp : dir === "desc" ? ChevronDown : ArrowUpDown;
  return <Icon aria-hidden className={cn("size-3.5", dir ? "text-ink" : "text-soft")} />;
}

/** Search, sort and pages on the rows it is given. A table on wide screens, stacked cards on phones. */
export function DataTable<T>(p: Props<T>) {
  const size = p.pageSize ?? DEFAULT_PAGE_SIZE;
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: SortDir } | null>(p.defaultSort ?? null);
  const [page, setPage] = useState(1);

  const visible = useMemo(() => {
    const found = filterRows(p.rows, query, p.search);
    const col = p.columns.find((c) => c.key === sort?.key);
    return sortRows(found, col?.sortValue, sort?.dir ?? "asc");
  }, [p.rows, p.columns, p.search, query, sort]);

  const current = clampPage(page, visible.length, size);
  const shown = pageSlice(visible, current, size);
  const pages = pageCount(visible.length, size);
  const range = pageRange(current, visible.length, size);

  function toggle(key: string): void {
    setPage(1);
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }

  const ariaSort = (c: Column<T>) =>
    !c.sortValue ? undefined : sort?.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none";

  return (
    <section className="overflow-hidden rounded-card border border-line bg-card shadow-card">
      {(p.title || p.search || p.toolbar) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
          {p.title && <h2 className="flex items-center gap-2 text-[15px] font-semibold">{p.title}</h2>}
          <div className="flex min-w-0 flex-1 flex-wrap items-center justify-end gap-2">
            {p.toolbar}
            {p.search && (
              <label className="relative w-full sm:w-64">
                <span className="sr-only">{t("common.search")}</span>
                <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-soft" />
                <input
                  type="search"
                  value={query}
                  placeholder={t("common.search")}
                  onChange={(e) => { setQuery(e.target.value); setPage(1); }}
                  className="h-9 w-full rounded-control border border-line bg-card pl-8 pr-3 text-sm text-ink placeholder:text-soft hover:border-line-strong focus:border-forest focus:outline-none focus-visible:ring-2 focus-visible:ring-short/60"
                />
              </label>
            )}
          </div>
        </header>
      )}
      {/* Scrolls sideways instead of cutting off the last columns on a narrow window. */}
      <div className="overflow-x-auto">
      <table aria-label={p.label} className="w-full text-left text-sm max-sm:block">
        <thead className="bg-paper text-xs font-semibold tracking-wide text-soft max-sm:hidden">
          <tr>
            {p.columns.map((c) => (
              <th key={c.key} scope="col" aria-sort={ariaSort(c)} className={cn("px-5 py-2.5 font-semibold", c.className)}>
                {c.sortValue ? (
                  <button
                    type="button"
                    onClick={() => toggle(c.key)}
                    aria-label={tf("common.sortBy", { name: c.header })}
                    className="inline-flex cursor-pointer items-center gap-1 font-semibold hover:text-ink"
                  >
                    {c.header}
                    <SortIcon dir={sort?.key === c.key ? sort.dir : null} />
                  </button>
                ) : (
                  c.header
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="max-sm:block">
          {p.loading &&
            Array.from({ length: LOADING_ROWS }, (_, i) => (
              <tr key={i} aria-hidden className="border-t border-line max-sm:block max-sm:p-3">
                <td colSpan={p.columns.length} className="px-5 py-3 max-sm:block max-sm:px-0">
                  <span className="block h-4 w-2/3 animate-pulse rounded bg-unknown-bg" />
                </td>
              </tr>
            ))}
          {!p.loading &&
            shown.map((row) => (
              <tr
                key={p.rowKey(row)}
                onClick={p.onRowClick ? () => p.onRowClick?.(row) : undefined}
                // The row can be reached by keyboard, and gets focus back when its panel closes.
                tabIndex={p.onRowClick ? 0 : undefined}
                onKeyDown={p.onRowClick ? (e) => { if (e.key === "Enter" && e.target === e.currentTarget) { e.preventDefault(); p.onRowClick?.(row); } } : undefined}
                className={cn(
                  "border-t border-line first:border-t-0 hover:bg-paper max-sm:block max-sm:space-y-1 max-sm:px-4 max-sm:py-3",
                  p.onRowClick && "cursor-pointer",
                  p.rowClassName?.(row),
                )}
              >
                {p.columns.map((c, i) => (
                  <td
                    key={c.key}
                    className={cn(
                      "px-5 py-2.5 align-middle max-sm:flex max-sm:items-center max-sm:justify-between max-sm:gap-3 max-sm:px-0 max-sm:py-0.5",
                      c.hideOnPhone && "max-sm:hidden",
                      c.stack && "max-sm:block",
                      c.className,
                    )}
                  >
                    {i > 0 && c.header && !c.stack && <span className="text-xs text-soft sm:hidden">{c.header}</span>}
                    <span className={cn("min-w-0", c.stack ? "max-sm:block" : "max-sm:text-right")}>{c.cell(row)}</span>
                  </td>
                ))}
              </tr>
            ))}
        </tbody>
      </table>
      </div>
      {!p.loading && visible.length === 0 && (
        <div className="px-4 py-8 text-center text-sm text-soft">{p.empty ?? t("common.noResults")}</div>
      )}
      {!p.loading && visible.length > size && (
        <nav aria-label={tf("common.page", { page: current, pages })} className="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-sm text-soft sm:px-5">
          <span>{tf("common.rows", { from: range.from, to: range.to, total: visible.length })}</span>
          <span className="flex items-center gap-1.5">
            <button type="button" aria-label={t("common.prev")} disabled={current <= 1} onClick={() => setPage(current - 1)}
              className="flex size-9 cursor-pointer items-center justify-center rounded-control border border-line bg-card text-ink disabled:cursor-not-allowed disabled:opacity-50">
              <ChevronLeft aria-hidden className="size-4" />
            </button>
            <button type="button" aria-label={t("common.next")} disabled={current >= pages} onClick={() => setPage(current + 1)}
              className="flex size-9 cursor-pointer items-center justify-center rounded-control border border-line bg-card text-ink disabled:cursor-not-allowed disabled:opacity-50">
              <ChevronRight aria-hidden className="size-4" />
            </button>
          </span>
        </nav>
      )}
    </section>
  );
}
