"use client";

import { Pencil, Shapes, Trash } from "lucide-react";
import { Badge, Empty } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { summary, zoneTone, type Zone, type ZoneType } from "./editor";
import { CHIP_CLASS } from "./zone-canvas";

const BADGE: Record<ZoneType, "ok" | "bad" | "warn"> = { normal: "ok", restricted: "bad", staffed: "warn" };
const ICON_BUTTON = "inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-control text-soft hover:bg-tile hover:text-ink disabled:cursor-not-allowed disabled:opacity-50";

interface Props {
  zones: Zone[];
  selectedId: string | null;
  canManage: boolean;
  busy: boolean;
  onSelect: (zone: Zone) => void;
  onDelete: (zone: Zone) => void;
  /** Zone keys with an open permit to work (D43). */
  permitZones?: Set<string>;
}

export function summaryText(zone: Zone): string {
  const s = summary(zone);
  return tf(`zones.summary.${s.key}`, s.vars);
}

/** The zones of this camera: colour, name, type and people rule, with Edit and Delete. */
export function ZoneList({ zones, selectedId, canManage, busy, onSelect, onDelete, permitZones }: Props) {
  if (zones.length === 0) {
    return <Empty icon={<Shapes className="size-8" aria-hidden />} title={t("zones.none")} sub={canManage ? t("zones.noneSub") : undefined} />;
  }
  return (
    <ul className="flex flex-col divide-y divide-line">
      {zones.map((z) => {
        const tone = zoneTone(z);
        return (
          <li key={z.id} className={cn("flex items-center gap-2 py-1.5 pl-3 pr-1", selectedId === z.id && "bg-tile")}>
            <span aria-hidden className={cn("size-3 shrink-0 rounded-full", CHIP_CLASS[tone])} />
            <button type="button" className="min-w-0 flex-1 cursor-pointer py-1 text-left" disabled={!canManage} onClick={() => onSelect(z)}>
              <span className="flex items-center gap-2">
                <span className="truncate font-semibold">{z.name}</span>
                <Badge tone={BADGE[tone]}>{t(`zones.types.${tone}`)}</Badge>
                {permitZones?.has(z.id) ? <Badge tone="dark">{t("permits.zoneBadge")}</Badge> : null}
              </span>
              <span className="block truncate text-xs text-soft">{summaryText(z)}</span>
            </button>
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
