import { dateLocale, t, tf, type TextKey } from "@/lib/i18n";
import { stateLabel } from "@/features/today/format";
import { hourSpan, oneDecimal } from "./chart-math";
import type { AlertKind, ReportState } from "./types";

const DAY_FORMAT = { format: (when: Date) => new Intl.DateTimeFormat(dateLocale(), { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(when) };
const SHORT_DAY = { format: (when: Date) => new Intl.DateTimeFormat(dateLocale(), { day: "numeric", month: "short", timeZone: "UTC" }).format(when) };

/** "Thu 3 Dec" for a YYYY-MM-DD day. */
export const dayLabel = (iso: string): string => DAY_FORMAT.format(new Date(`${iso}T00:00:00Z`));
export const shortDay = (iso: string): string => SHORT_DAY.format(new Date(`${iso}T00:00:00Z`));

export const kindLabel = (kind: AlertKind): string => t(`reports.kind.${kind}` as TextKey);

export const reportStateLabel = (state: ReportState): string => stateLabel(state);

export const zoneName = (name: string | null | undefined): string => name || t("today.problems.unknownZone");

/** "Office floor, 14:00 to 15:00: 3.2 people on average", or Can't see. */
export function heatText(zone: string, hour: number, value: number | null): string {
  const span = hourSpan(hour);
  if (value === null) return tf("reports.busy.cellUnknown", { zone, ...span });
  return tf("reports.busy.cell", { zone, ...span, people: oneDecimal(value) });
}

export function minutesText(minutes: number | null): string {
  if (minutes === null) return "-";
  return minutes < 1 ? t("reports.tiles.underMinute") : tf("reports.tiles.minutes", { count: oneDecimal(minutes) });
}
