"use client";

import { useEffect, useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useCameras } from "@/features/cameras/queries";
import { t, tf } from "@/lib/i18n";
import { enabledItems } from "./form";
import { gaveUp, startTest, usePicture, useTest, type PpeItem, type PpeTest } from "./queries";

const TICK_MS = 1000;

const SELECT = "min-h-11 rounded-control border border-line bg-card px-2 text-sm font-semibold";

/** Per person, a tick or cross line for each item. People are numbers in this picture only. */
export function TestResult({ test, items }: { test: PpeTest; items: PpeItem[] }) {
  const people = test.people ?? [];
  if (people.length === 0) return <p className="text-soft">{t("ppe.nobody")}</p>;
  const name = (id: string): string => items.find((i) => i.id === id)?.name ?? id;
  return (
    <ul className="flex flex-col gap-2">
      {people.map((p) => (
        <li key={p.number} className="flex flex-wrap gap-x-4 gap-y-1">
          <b>{tf("ppe.person", { n: p.number })}</b>
          {Object.entries(p.items).map(([id, has]) => (
            <span key={id} className={has ? "text-ok-text" : "text-bad-text"}>
              {has ? "✓ " : "✗ "}
              {tf(has ? "ppe.has" : "ppe.missing", { item: name(id) })}
            </span>
          ))}
        </li>
      ))}
    </ul>
  );
}

export function TestPanel({ items }: { items: PpeItem[] }) {
  const cameras = useCameras();
  const onCameras = (cameras.data ?? []).filter((c) => c.enabled);
  const choices = enabledItems(items);
  const [cameraId, setCameraId] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [testId, setTestId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [now, setNow] = useState(0);
  const test = useTest(testId);
  const status = test.data?.status;
  const waiting = testId !== null && (status === undefined || status === "pending");
  const timedOut = waiting && gaveUp(startedAt, now);
  const picture = usePicture(testId, status === "done" && (test.data?.has_picture ?? false));

  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => setNow(Date.now()), TICK_MS);
    return () => clearInterval(timer);
  }, [waiting]);

  async function run(): Promise<void> {
    setError(null);
    setStartedAt(Date.now());
    setNow(Date.now());
    try {
      setTestId((await startTest(cameraId, picked)).id);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("ppe.testFailed"));
    }
  }

  const toggle = (id: string): void => setPicked(picked.includes(id) ? picked.filter((p) => p !== id) : [...picked, id]);
  return (
    <Card className="flex flex-col gap-3">
      <h2 className="flex items-center gap-2 text-[17px] font-semibold">
        {t("ppe.test")} <Info text={t("ppe.testHelp")} />
      </h2>
      <select aria-label={t("ppe.camera")} className={SELECT} value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
        <option value="">{t("ppe.pickCamera")}</option>
        {onCameras.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </select>
      <fieldset className="flex flex-wrap gap-3">
        <legend className="mb-1 text-sm text-soft">{t("ppe.testItems")}</legend>
        {choices.map((i) => (
          <label key={i.id} className="flex min-h-11 items-center gap-2">
            <input type="checkbox" checked={picked.includes(i.id)} onChange={() => toggle(i.id)} />
            {i.name}
          </label>
        ))}
      </fieldset>
      <Button variant="primary" className="self-start" disabled={cameraId === "" || picked.length === 0 || (waiting && !timedOut)} onClick={() => void run()}>
        {t("ppe.runTest")}
      </Button>
      {waiting && !timedOut ? <p role="status">{t("ppe.testing")}</p> : null}
      {timedOut ? <p role="alert" className="text-bad">{t("ppe.testTimeout")}</p> : null}
      {status === "failed" ? <p role="alert" className="text-bad">{test.data?.message ?? t("ppe.testFailed")}</p> : null}
      {error ? <p role="alert" className="text-bad">{error}</p> : null}
      {picture.data ? (
        // eslint-disable-next-line @next/next/no-img-element -- a blob address, not a file Next can optimise
        <img src={picture.data} alt={t("ppe.pictureAlt")} className="max-w-full rounded-card" />
      ) : null}
      {status === "done" && test.data ? <TestResult test={test.data} items={items} /> : null}
    </Card>
  );
}
