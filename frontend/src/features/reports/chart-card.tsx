"use client";

import { useState, type ReactNode } from "react";
import { ChartColumn, Table } from "lucide-react";
import { Info } from "@/components/info";
import { Section } from "@/components/ui/section";
import { t } from "@/lib/i18n";

/** A chart in a card: title, a plain-words tip, and a switch to show the same numbers as a table. */
export function ChartCard({ title, tip, chart, table, className }: { title: string; tip: string; chart: ReactNode; table?: ReactNode; className?: string }) {
  const [asTable, setAsTable] = useState(false);
  const action = table ? (
    <button
      type="button"
      aria-pressed={asTable}
      onClick={() => setAsTable(!asTable)}
      className="inline-flex min-h-9 items-center gap-1.5 rounded-control border border-line px-2.5 text-sm font-semibold text-soft hover:text-ink"
    >
      {asTable ? <ChartColumn aria-hidden className="size-4" /> : <Table aria-hidden className="size-4" />}
      {asTable ? t("reports.showChart") : t("reports.showTable")}
    </button>
  ) : undefined;
  return (
    <Section className={className} title={<>{title}<Info text={tip} /></>} action={action}>
      {asTable && table ? table : chart}
    </Section>
  );
}

/** The same numbers as a chart, as a plain table. */
export function NumberTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <div className="max-h-80 overflow-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left text-soft">
            {head.map((h, i) => <th key={h} scope="col" className={i === 0 ? "py-1.5 pr-3 font-semibold" : "py-1.5 pl-3 text-right font-semibold"}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, n) => (
            <tr key={n} className="border-b border-line last:border-b-0">
              {r.map((c, i) => <td key={head[i] ?? i} className={i === 0 ? "py-1.5 pr-3" : "py-1.5 pl-3 text-right font-mono"}>{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ChartSkeleton() {
  return <div role="status" aria-label={t("reports.loading")} className="h-48 animate-pulse rounded-control bg-line" />;
}
