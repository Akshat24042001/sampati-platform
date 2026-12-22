"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { MAX_WORK, openProblem, QUICK_HOURS, validUntil, type ValidFor } from "./logic";
import { useOpenPermit } from "./queries";

export interface ZoneChoice {
  id: string;
  name: string;
}

const CHIP = "inline-flex min-h-9 cursor-pointer items-center rounded-full border px-3 text-sm font-semibold";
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

  return (
    <form
      className="flex flex-col gap-3 rounded-card border border-line bg-card p-4"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label={t("permits.zone")} value={zoneKey} onChange={(e) => setZoneKey(e.target.value)}>
          <option value="">{t("permits.pickZone")}</option>
          {zones.map((z) => (
            <option key={z.id} value={z.id}>{z.name}</option>
          ))}
        </Select>
        <Input
          aria-label={t("permits.work")}
          placeholder={t("permits.workPlaceholder")}
          maxLength={MAX_WORK}
          className="min-w-64 flex-1"
          value={work}
          onChange={(e) => setWork(e.target.value)}
        />
        <Info text={t("permits.workHelp")} />
      </div>
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t("permits.validFor")}>
        <span className="mr-1 text-sm text-soft">{t("permits.validFor")}</span>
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
        {end ? <span className="ml-1 text-sm text-soft">{tf("permits.endsAt", { time: end.toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" }) })}</span> : null}
      </div>
      {blocked ? <p className="text-sm text-soft">{t(blocked)}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={blocked !== null || open.isPending}>{open.isPending ? t("common.saving") : t("permits.open")}</Button>
        <Button type="button" onClick={onDone}>{t("rules.cancel")}</Button>
      </div>
    </form>
  );
}
