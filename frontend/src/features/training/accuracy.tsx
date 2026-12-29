"use client";

import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/section";
import { serverText, t, tf } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { percent } from "./logic";
import { useApplyBest, useLatestCheck, useStartCheck, type CheckResult } from "./queries";
import { itemName } from "@/features/ppe/names";

const CELL = "border-b border-line px-3 py-2 text-left";

export function ResultTable({ result }: { result: CheckResult }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-soft">
          <tr>
            <th className={CELL}>{t("training.item")}</th>
            <th className={CELL}>{t("training.marked")}</th>
            <th className={CELL}>{tf("training.rightNow", { level: result.current_level })}</th>
            <th className={CELL}><span className="flex items-center gap-1">{t("training.missed")} <Info text={t("training.missedHelp")} /></span></th>
            <th className={CELL}><span className="flex items-center gap-1">{t("training.falseAlarms")} <Info text={t("training.falseAlarmsHelp")} /></span></th>
            <th className={CELL}>{t("training.bestLevel")}</th>
          </tr>
        </thead>
        <tbody>
          {result.items.map((i) => (
            <tr key={i.item_id}>
              <td className={CELL}>{itemName(i.name)}</td>
              <td className={CELL}>{i.marked}</td>
              <td className={CELL}>{percent(i.now.right, i.marked)}%</td>
              <td className={CELL}>{i.now.missed}</td>
              <td className={CELL}>{i.now.false_alarms}</td>
              <td className={CELL}>{tf("training.levelRight", { level: i.best.level, right: percent(i.best.right, i.marked) })}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Accuracy({ enabled }: { enabled: boolean }) {
  const check = useLatestCheck(enabled);
  const start = useStartCheck();
  const apply = useApplyBest();
  const latest = check.data ?? null;
  const result = latest?.status === "done" ? latest.result : null;
  const pending = latest?.status === "pending" || start.isPending;

  return (
    <Section
      title={<>{t("training.checkTitle")} <Info text={t("training.checkHelp")} /></>}
      sub={t("training.checkSub")}
      action={
        <Button variant="primary" disabled={pending} onClick={() => start.mutate(undefined, { onError: (e) => notify(e.message, "error") })}>
          {pending ? t("training.checking") : t("training.check")}
        </Button>
      }
    >
      {latest?.status === "failed" ? <p className="text-sm text-bad">{latest.message ? serverText(latest.message) : t("training.checkFailed")}</p> : null}
      {result ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-soft">{tf("training.checkedOn", { n: result.pictures })}</p>
          <ResultTable result={result} />
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm">
              {tf("training.bestOverall", { level: result.best_level, right: percent(result.best_right, result.best_marked) })}
            </p>
            <Info text={t("training.oneLevelHelp")} />
            <Button
              disabled={apply.isPending || result.best_level === result.current_level || latest === null}
              onClick={() =>
                latest && apply.mutate(latest.id, { onSuccess: (level) => notify(tf("training.applied", { level })), onError: (e) => notify(e.message, "error") })
              }
            >
              {t("training.useBest")}
            </Button>
          </div>
        </div>
      ) : latest === null || latest.status === "pending" ? (
        <p className="text-sm text-soft">{pending ? t("training.checkWaiting") : t("training.checkNone")}</p>
      ) : null}
    </Section>
  );
}
