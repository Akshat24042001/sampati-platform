"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { dateLocale, t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { MAX_WORK, openProblem, QUICK_HOURS, validUntil, type ValidFor } from "./logic";
import { useOpenPermit } from "./queries";

export interface ZoneChoice {
  id: string;
  name: string;
}

const CHIP = "inline-flex min-h-11 cursor-pointer items-center rounded-full border px-3 text-sm font-semibold";
const DEFAULT_HOURS: ValidFor = 8;
const DEFAULT_UNTIL = "18:00";

/** Zone, the work in a few words, and how long the permit is valid for (D43). */
export function OpenPermitForm({ zones, onDone }: { zones: ZoneChoice[]; onDone: () => void }) {
  const [zoneKey, setZoneKey] = useState(zones[0]?.id ?? "");
  const [work, setWork] = useState("");
  const [validFor, setValidFor] = useState<ValidFor>(DEFAULT_HOURS);
  const [until, setUntil] = useState(DEFAULT_UNTIL);
  const open = useOpenPermit();
  const end = validUntil(validFor, until);
  const blocked = openProblem(zoneKey, work, end);
  const zoneName = zones.find((z) => z.id === zoneKey)?.name ?? "";

  function submit(): void {
    if (blocked !== null || end === null) return;
    open.mutate(
      { zone_key: zoneKey, work: work.trim(), valid_until: end.toISOString() },
      {
        onSuccess: () => {
          notify(tf("permits.opened", { zone: zoneName }));
          onDone();
        },
        onError: (e) => notify(e.message, "error"),
      },
    );
  }

  const formId = "permit-open-form";
  const dirty = work.trim() !== "" || zoneKey !== (zones[0]?.id ?? "") || validFor !== DEFAULT_HOURS;
  return (
    <Sheet
      open
      title={t("permits.openNew")}
      description={t("permits.openSheetSub")}
      dirty={dirty}
      onClose={onDone}
      footer={
        <>
          <Button type="button" onClick={onDone}>{t("permits.cancel")}</Button>
          <Button type="submit" form={formId} variant="primary" disabled={blocked !== null || open.isPending}>{open.isPending ? t("common.saving") : t("permits.open")}</Button>
        </>
      }
    >
      <form
        id={formId}
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {t("permits.zone")}
          <Select value={zoneKey} onChange={(e) => setZoneKey(e.target.value)}>
            <option value="">{t("permits.pickZone")}</option>
            {zones.map((z) => (
              <option key={z.id} value={z.id}>{z.name}</option>
            ))}
          </Select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          <span className="flex items-center gap-2">{t("permits.work")} <Info text={t("permits.workHelp")} /></span>
          <Input
            placeholder={t("permits.workPlaceholder")}
            maxLength={MAX_WORK}
            value={work}
            onChange={(e) => setWork(e.target.value)}
          />
        </label>
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t("permits.validFor")}>
          <span className="mr-1 w-full text-sm font-semibold">{t("permits.validFor")}</span>
          {[...QUICK_HOURS, "custom" as const].map((h) => (
            <button
              key={h}
              type="button"
              aria-pressed={validFor === h}
              onClick={() => setValidFor(h)}
              className={cn(CHIP, validFor === h ? "border-forest bg-forest text-white" : "border-line bg-card text-soft hover:text-ink")}
            >
              {h === "custom" ? t("permits.custom") : tf("permits.hours", { h })}
            </button>
          ))}
          {validFor === "custom" ? (
            <input
              type="time"
              aria-label={t("permits.until")}
              className="min-h-11 rounded-control border border-line bg-card px-3 py-2 text-base text-ink"
              value={until}
              onChange={(e) => setUntil(e.target.value)}
            />
          ) : null}
          {end ? <span className="ml-1 w-full text-sm text-soft">{tf("permits.endsAt", { time: end.toLocaleString(dateLocale(), { weekday: "short", hour: "2-digit", minute: "2-digit" }) })}</span> : null}
        </div>
        {blocked ? <p className="text-sm text-soft">{t(blocked)}</p> : null}
      </form>
    </Sheet>
  );
}
