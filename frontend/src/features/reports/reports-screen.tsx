"use client";

import { ChartColumn } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Empty, Section } from "@/components/ui/section";
import { useZoneStates } from "@/features/today/queries";
import { t, tf } from "@/lib/i18n";
import { BarList } from "./bar-list";
import { ChartCard, ChartSkeleton, NumberTable } from "./chart-card";
import { DayChart, SERIES } from "./day-chart";
import { FilterBar } from "./filter-bar";
import { dayCount, type ReportFilter } from "./filters";
import { Heatmap } from "./heatmap";
import { dayLabel, kindLabel, reportStateLabel, zoneName } from "./labels";
import { useInsights } from "./queries";
import { ReportTiles } from "./report-tiles";
import { StateChart, stateShares } from "./state-chart";
import { oneDecimal, percent } from "./chart-math";
import { UptimeList } from "./uptime-list";
import type { Insights } from "./types";
import { useReportFilter } from "./use-report-filter";

const noAlerts = () => <Empty icon={<ChartColumn className="size-6" aria-hidden />} title={t("reports.empty")} sub={t("reports.emptySub")} />;
const noZones = () => <Empty title={t("reports.noZones")} />;

function AlertCharts({ data, filter, onChange }: { data: Insights; filter: ReportFilter; onChange: (f: ReportFilter) => void }) {
  const none = data.totals.alerts === 0;
  const types = data.by_type.map((k) => ({ id: k.kind, label: kindLabel(k.kind), value: k.alerts, text: tf("reports.bars.row", { name: kindLabel(k.kind), count: k.alerts }) }));
  const zones = data.by_zone.map((z) => ({ id: z.zone_key, label: zoneName(z.name), value: z.alerts, text: tf("reports.bars.row", { name: zoneName(z.name), count: z.alerts }) }));
  return (
    <>
      <ChartCard
        className="lg:col-span-2"
        title={t("reports.perDay.title")}
        tip={t("reports.perDay.tipInfo")}
        chart={none ? noAlerts() : <DayChart days={data.per_day} onPickDay={(day) => onChange({ ...filter, from: day, to: day })} />}
        table={<NumberTable head={[t("reports.table.day"), ...SERIES.map((s) => t(s.label))]} rows={data.per_day.map((d) => [dayLabel(d.day), d.high, d.medium, d.low])} />}
      />
      <ChartCard
        title={t("reports.byType.title")}
        tip={t("reports.byType.tip")}
        chart={none ? noAlerts() : <BarList items={types} />}
        table={<NumberTable head={[t("reports.table.kind"), t("reports.table.alerts")]} rows={types.map((i) => [i.label, i.value])} />}
      />
      <ChartCard
        title={t("reports.byZone.title")}
        tip={t("reports.byZone.tip")}
        chart={none ? noAlerts() : <BarList items={zones} activeId={filter.zone} onPick={(zone) => onChange({ ...filter, zone: filter.zone === zone ? null : zone })} />}
        table={<NumberTable head={[t("reports.table.zone"), t("reports.table.alerts")]} rows={zones.map((i) => [i.label, i.value])} />}
      />
    </>
  );
}

function ZoneCharts({ data }: { data: Insights }) {
  const hourHead = [t("reports.table.zone"), t("reports.table.hour"), t("reports.table.people")];
  const hourRows = data.busy_hours.flatMap((z) => z.hours.map((v, h) => [z.name, h, v === null ? t("today.state.unknown") : oneDecimal(v)]));
  return (
    <>
      <ChartCard
        className="lg:col-span-2"
        title={t("reports.busy.title")}
        tip={t("reports.busy.tip")}
        chart={data.busy_hours.length === 0 ? noZones() : <Heatmap zones={data.busy_hours} />}
        table={<NumberTable head={hourHead} rows={hourRows} />}
      />
      <ChartCard
        title={t("reports.states.title")}
        tip={t("reports.states.tip")}
        chart={data.state_time.length === 0 ? noZones() : <StateChart zones={data.state_time} />}
        table={
          <NumberTable
            head={[t("reports.table.zone"), t("reports.table.state"), t("reports.table.share")]}
            rows={data.state_time.flatMap((z) => stateShares(z).map((s) => [z.name, reportStateLabel(s.state), `${percent(s.share) ?? 0}%`]))}
          />
        }
      />
      <ChartCard
        title={t("reports.uptime.title")}
        tip={t("reports.uptime.tip")}
        chart={data.camera_uptime.length === 0 ? <Empty title={t("reports.uptime.none")} /> : <UptimeList cameras={data.camera_uptime} unnamed={t("reports.uptime.unnamed")} />}
      />
    </>
  );
}

export function ReportsBody({ status, data, error, filter, onChange, onRetry }: {
  status: "loading" | "error" | "ready";
  data: Insights | undefined;
  error: string | null;
  filter: ReportFilter;
  onChange: (f: ReportFilter) => void;
  onRetry: () => void;
}) {
  const days = dayCount(filter.from, filter.to);
  if (status === "error" || (status === "ready" && !data)) {
    return (
      <Section title={t("reports.errorTitle")}>
        <div role="alert">
          <p className="mb-2 text-bad-text">{error ?? t("reports.error")}</p>
          <Button onClick={onRetry}>{t("today.problems.retry")}</Button>
        </div>
      </Section>
    );
  }
  return (
    <>
      <ReportTiles totals={data?.totals} previous={data?.previous} days={days} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {!data ? (
          [0, 1, 2, 3].map((i) => <Section key={i} title={t("reports.loading")}><ChartSkeleton /></Section>)
        ) : (
          <>
            <AlertCharts data={data} filter={filter} onChange={onChange} />
            <ZoneCharts data={data} />
          </>
        )}
      </div>
    </>
  );
}

export function ReportsScreen() {
  const [filter, setFilter] = useReportFilter();
  const report = useInsights(filter);
  const zones = useZoneStates();
  const options = (zones.data?.zones ?? []).map((z) => ({ zone_key: z.zone_key, name: z.name }));
  const status = report.isPending ? "loading" : report.isError ? "error" : "ready";
  return (
    <>
      <PageHeader title={t("reports.title")} sub={t("reports.sub")} />
      <FilterBar filter={filter} zones={options} onChange={setFilter} />
      <ReportsBody
        status={status}
        data={report.data}
        error={report.error?.message ?? null}
        filter={filter}
        onChange={setFilter}
        onRetry={() => void report.refetch()}
      />
      <p className="mt-4 text-sm text-soft">{t("reports.privacy")}</p>
    </>
  );
}
