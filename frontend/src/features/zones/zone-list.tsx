"use client";

import Link from "next/link";
import { EyeOff, Pencil, Shapes, Trash } from "lucide-react";
import { Badge, Empty } from "@/components/ui/section";
import { t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { listOrder, type Zone } from "./editor";
import { rulesHref } from "./links";

const ICON_BUTTON = "inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-control text-soft hover:bg-paper hover:text-ink disabled:cursor-not-allowed disabled:opacity-50";
const RULE_LINK = "text-xs text-soft underline underline-offset-2 hover:text-ink";

interface Props {
  zones: Zone[];
  /** The camera these zones are on, shown on each row. */
  cameraName: string;
  selectedId: string | null;
  canManage: boolean;
  busy: boolean;
  onSelect: (zone: Zone) => void;
  onDelete: (zone: Zone) => void;
  /** Zone keys with an open permit to work (D43). */
  permitZones?: Set<string>;
  /** How many rules watch each zone. */
  ruleCounts?: Map<string, number>;
}

export function rulesText(n: number): string {
  if (n === 0) return t("zones.noRules");
  return n === 1 ? t("zones.rulesOne") : tf("zones.rulesMany", { n });
}

function RulesLink({ zone, count, canManage }: { zone: Zone; count: number; canManage: boolean }) {
  if (count === 0 && !canManage) return <span className="text-xs text-soft">{rulesText(0)}</span>;
  return (
    <Link href={rulesHref(zone.id, count === 0)} className={RULE_LINK}>
      {count === 0 ? t("zones.addRule") : rulesText(count)}
    </Link>
  );
}

/** The zones of this camera: name, camera and its rules. Ignored areas last, labelled and explained. */
export function ZoneList({ zones, cameraName, selectedId, canManage, busy, onSelect, onDelete, permitZones, ruleCounts }: Props) {
  if (zones.length === 0) {
    return <Empty icon={<Shapes className="size-8" aria-hidden />} title={t("zones.none")} sub={t(canManage ? "zones.noneSub" : "zones.noneSubView")} />;
  }
  const wait = busy ? t("zones.busy") : undefined;
  return (
    <ul className="flex flex-col divide-y divide-line">
      {listOrder(zones).map((z) => (
        <li key={z.id} className={cn("flex items-center gap-2 py-1.5 pl-3 pr-1", selectedId === z.id && "bg-paper")}>
          <div className="min-w-0 flex-1">
            <button type="button" className="block w-full cursor-pointer py-1 text-left disabled:cursor-default" disabled={!canManage} onClick={() => onSelect(z)}>
              <span className="flex items-center gap-2">
                <span className={cn("truncate font-semibold", z.ignored && "text-soft")}>{z.name}</span>
                {z.ignored ? (
                  <Badge tone="dark">
                    <EyeOff className="size-3" aria-hidden />
                    {t("zones.ignored")}
                  </Badge>
                ) : null}
                {permitZones?.has(z.id) ? <Badge tone="dark">{t("permits.zoneBadge")}</Badge> : null}
              </span>
              <span className="block truncate text-xs text-soft">{z.ignored ? t("zones.ignoredNote") : cameraName}</span>
            </button>
            {z.ignored ? null : <RulesLink zone={z} count={ruleCounts?.get(z.id) ?? 0} canManage={canManage} />}
          </div>
          {canManage ? (
            <>
              <button type="button" className={ICON_BUTTON} aria-label={tf("zones.edit", { name: z.name })} title={tf("zones.edit", { name: z.name })} onClick={() => onSelect(z)}>
                <Pencil className="size-4" aria-hidden />
              </button>
              <button type="button" className={ICON_BUTTON} disabled={busy} title={wait ?? tf("zones.deleteNamed", { name: z.name })} aria-label={tf("zones.deleteNamed", { name: z.name })} onClick={() => onDelete(z)}>
                <Trash className="size-4 text-bad" aria-hidden />
              </button>
            </>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
