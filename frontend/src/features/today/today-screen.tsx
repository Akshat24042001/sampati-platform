"use client";

import { useState } from "react";
import Link from "next/link";
import { ChartColumn } from "lucide-react";
import { PageHeader } from "@/components/page-header";
import { useAuth } from "@/stores/auth";
import { greetingLine } from "./greeting";
import { t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { NetworkNotice } from "@/features/cameras/network-notice";
import { useCameras, useCameraStatus } from "@/features/cameras/queries";
import { useRulesQuery } from "@/features/live/activity-feed";
import { ProblemsList } from "./problems-list";
import { useAcknowledge, useProblems, useZoneStates } from "./queries";
import { SetupCard, setupSteps } from "./setup-card";
import { ShiftStrip } from "./shift-strip";
import { StatTiles } from "./stat-tiles";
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
  const user = useAuth((st) => st.user);
  const problems = useProblems();
  const zones = useZoneStates();
  const cameras = useCameras();
  const live = useCameraStatus();
  const rules = useRulesQuery();
  const ack = useAcknowledge();
  const [pendingId, setPendingId] = useState<string | null>(null);
  const incidents = problems.data ?? [];

  function onAcknowledge(id: string): void {
    setPendingId(id);
    ack.mutate(id, {
      onSuccess: () => notify(t("incidents.doneAcknowledge")),
      onError: () => notify(t("common.failed"), "error"),
      onSettled: () => setPendingId(null),
    });
  }

  return (
    <>
      <PageHeader title={problems.isSuccess ? headline(incidents.length) : t("today.title")} sub={greetingLine(user?.username, new Date().getHours())}
        actions={<Link href="/reports/" className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-ink underline underline-offset-4 hover:text-soft"><ChartColumn aria-hidden className="size-4" />{t("today.seeReports")}</Link>}
      />
      <NetworkNotice show={live.data?.network_problem ?? false} />
      <StatTiles incidents={problems.data} zones={zones.data} cameras={cameras.data} updatedAt={zones.dataUpdatedAt} />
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
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[1fr_300px]">
        <ShiftStrip status={status(zones)} data={zones.data} onRetry={() => void zones.refetch()} />
        <TrustCard data={zones.data} updatedAt={zones.dataUpdatedAt} />
      </div>
      <p className="mt-4 text-sm text-soft">{t("aidOnly")}</p>
    </>
  );
}
