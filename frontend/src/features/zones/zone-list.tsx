"use client";

import { BellPlus, Pencil, Shapes, Trash } from "lucide-react";
import { Badge, Empty } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { listOrder, summary, type Zone } from "./editor";
import { PurposeIcon } from "./purpose-icon";

const ICON_BUTTON = "inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-control text-soft hover:bg-tile hover:text-ink disabled:cursor-not-allowed disabled:opacity-50";
const TONE_TEXT: Record<Zone["purpose"], string> = {
  watch: "text-ok-text", restricted: "text-bad-text", keep_clear: "text-bad-text",
  staffed: "text-short-text", no_lone: "text-short-text", capacity: "text-short-text", ignore: "text-soft",
};

const BADGE: Record<Zone["purpose"], "ok" | "bad" | "warn" | "dark"> = {
  watch: "ok", restricted: "bad", keep_clear: "bad", staffed: "warn", no_lone: "warn", capacity: "warn", ignore: "dark",
};

interface Props {
  zones: Zone[];
  selectedId: string | null;
  canManage: boolean;
  busy: boolean;
  onSelect: (zone: Zone) => void;
  onDelete: (zone: Zone) => void;
  /** Zone keys with an open permit to work (D43). */
  permitZones?: Set<string>;
  /** How many rules watch each zone. */
  ruleCounts?: Map<string, number>;
  /** "Add alert" on a zone. Hidden for Ignore areas. */
  onAddAlert?: (zone: Zone) => void;
}

export function summaryText(zone: Zone): string {
  const s = summary(zone);
  return tf(`zones.summary.${s.key}`, s.vars);
}

function usedText(n: number): string {
  return n === 1 ? t("zones.usedByOne") : tf("zones.usedBy", { n });
}

/** The zones of this camera: purpose, name, people rule and rules using it. Ignore areas last, muted. */
export function ZoneList({ zones, selectedId, canManage, busy, onSelect, onDelete, permitZones, ruleCounts, onAddAlert }: Props) {
  if (zones.length === 0) {
    return <Empty icon={<Shapes className="size-8" aria-hidden />} title={t("zones.none")} sub={canManage ? t("zones.noneSub") : undefined} />;
  }
  return (
    <ul className="flex flex-col divide-y divide-line">
      {listOrder(zones).map((z) => {
        const ignored = z.purpose === "ignore";
        const used = ruleCounts?.get(z.id) ?? 0;
        return (
          <li key={z.id} className={cn("flex items-center gap-2 py-1.5 pl-3 pr-1", selectedId === z.id && "bg-tile", ignored && "opacity-60")}>
            <span className={cn("shrink-0", TONE_TEXT[z.purpose])}><PurposeIcon purpose={z.purpose} /></span>
            <button type="button" className="min-w-0 flex-1 cursor-pointer py-1 text-left" disabled={!canManage} onClick={() => onSelect(z)}>
              <span className="flex items-center gap-2">
                <span className="truncate font-semibold">{z.name}</span>
                <Badge tone={BADGE[z.purpose]}>{t(`zones.purpose.${z.purpose}.name`)}</Badge>
                {permitZones?.has(z.id) ? <Badge tone="dark">{t("permits.zoneBadge")}</Badge> : null}
              </span>
              <span className="block truncate text-xs text-soft">
                {ignored ? t("zones.ignoredNote") : `${summaryText(z)}${used > 0 ? ` · ${usedText(used)}` : ""}`}
              </span>
            </button>
            {canManage && !ignored && used === 0 && onAddAlert ? (
              <button type="button" className={ICON_BUTTON} disabled={busy} aria-label={`${t("zones.addAlert")}: ${z.name}`} title={t("zones.addAlert")} onClick={() => onAddAlert(z)}>
                <BellPlus className="size-4" aria-hidden />
              </button>
            ) : null}
            {canManage ? (
              <>
                <button type="button" className={ICON_BUTTON} aria-label={tf("zones.edit", { name: z.name })} onClick={() => onSelect(z)}>
                  <Pencil className="size-4" aria-hidden />
                </button>
                <button type="button" className={ICON_BUTTON} disabled={busy} aria-label={tf("zones.deleteNamed", { name: z.name })} onClick={() => onDelete(z)}>
                  <Trash className="size-4 text-bad" aria-hidden />
                </button>
              </>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
