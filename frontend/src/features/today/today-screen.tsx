"use client";

import { useState } from "react";
import { t, tf } from "@/lib/i18n";
import { useCameras } from "@/features/cameras/queries";
import { useRulesQuery } from "@/features/live/activity-feed";
import { ProblemsList } from "./problems-list";
import { useAcknowledge, useLive, useProblems, useZoneStates } from "./queries";
import { SetupCard, setupSteps } from "./setup-card";
import { ShiftStrip } from "./shift-strip";
import { TrustCard } from "./trust-card";

function headline(count: number): string {
  if (count === 0) return t("today.headingNone");
  if (count === 1) return t("today.headingOne");
  return tf("today.headingSome", { count });
}

function status(q: { isPending: boolean; isError: boolean }): "loading" | "error" | "ready" {
  if (q.isPending) return "loading";
  return q.isError ? "error" : "ready";
}

export function TodayScreen() {
  useLive();
  const problems = useProblems();
  const zones = useZoneStates();
  const cameras = useCameras();
  const rules = useRulesQuery();
  const ack = useAcknowledge();
  const [pendingId, setPendingId] = useState<string | null>(null);
  const incidents = problems.data ?? [];

  function onAcknowledge(id: string): void {
    setPendingId(id);
    ack.mutate(id, { onSettled: () => setPendingId(null) });
  }

  return (
    <>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">
        {problems.isSuccess ? headline(incidents.length) : t("today.title")}
      </h1>
      {cameras.isSuccess && zones.isSuccess && rules.isSuccess && (
        <SetupCard steps={setupSteps(cameras.data, zones.data.zones, rules.data.length)} />
      )}
      <ProblemsList
        status={status(problems)}
        incidents={incidents}
        zones={zones.data?.zones ?? []}
        pendingId={pendingId}
        failed={ack.isError}
        onAcknowledge={onAcknowledge}
        onRetry={() => void problems.refetch()}
      />
      <div className="mt-[18px] grid grid-cols-1 gap-[18px] lg:grid-cols-[1fr_290px]">
        <ShiftStrip status={status(zones)} data={zones.data} onRetry={() => void zones.refetch()} />
        <TrustCard data={zones.data} updatedAt={zones.dataUpdatedAt} />
      </div>
      <p className="mt-[18px] text-[13px] text-soft">{t("aidOnly")}</p>
    </>
  );
}
