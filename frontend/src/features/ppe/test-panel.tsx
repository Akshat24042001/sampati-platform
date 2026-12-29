"use client";

import { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Badge, IconBox, Section } from "@/components/ui/section";
import { useCameras } from "@/features/cameras/queries";
import { serverText, t, tf } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { enabledItems } from "./form";
import { ItemIcon } from "./icons";
import { gaveUp, startTest, usePicture, useTest, type PpeItem, type PpeTest } from "./queries";
import { itemName } from "./names";

const TICK_MS = 1000;


/** One card per person, each item with an icon and Wearing or Missing. People are numbers in this picture only. */
export function TestResult({ test, items }: { test: PpeTest; items: PpeItem[] }) {
  const people = test.people ?? [];
  if (people.length === 0) return <p className="text-soft">{t("ppe.nobody")}</p>;
  const find = (id: string): PpeItem | undefined => items.find((i) => i.id === id);
  return (
    <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {people.map((p) => (
        <li key={p.number} className="rounded-card border border-line bg-card p-3 shadow-card">
          <b className="text-[15px]">{tf("ppe.person", { n: p.number })}</b>
          <ul className="mt-2 flex flex-col gap-2">
            {Object.entries(p.items).map(([id, has]) => {
              const item = find(id);
              return (
                <li key={id} className="flex items-center gap-3">
                  <IconBox tone={has ? "ok" : "bad"}>
                    <ItemIcon name={item?.name ?? ""} words={item?.words} className="size-5" />
                  </IconBox>
                  <span className="min-w-0 flex-1 font-semibold">{item?.name ?? id}</span>
                  <Badge tone={has ? "ok" : "bad"}>
                    {has ? <Check className="size-3" aria-hidden /> : <X className="size-3" aria-hidden />}
                    {has ? t("ppe.wearing") : t("ppe.notWearing")}
                  </Badge>
                </li>
              );
            })}
          </ul>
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
  const [shown, setShown] = useState(false);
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
    setTestId(null);
    setShown(true);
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
    <Section title={<>{t("ppe.test")} <Info text={t("ppe.testHelp")} /></>} sub={t("ppe.testSub")}>
      <div className="flex flex-col gap-4">
        <Select aria-label={t("ppe.camera")} className="w-full sm:max-w-sm" value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
          <option value="">{t("ppe.pickCamera")}</option>
          {onCameras.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </Select>
        <fieldset className="flex flex-wrap gap-2">
          <legend className="mb-2 text-sm text-soft">{t("ppe.testItems")}</legend>
          {choices.map((i) => {
            const on = picked.includes(i.id);
            return (
              <button
                key={i.id}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(i.id)}
                className={cn(
                  "inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-full border px-4 text-sm font-semibold",
                  on ? "border-forest bg-forest text-white" : "border-line bg-card text-ink",
                )}
              >
                <ItemIcon name={itemName(i.name)} words={i.words} className="size-4" />
                {itemName(i.name)}
              </button>
            );
          })}
        </fieldset>
        <Button
          variant="primary"
          className="min-h-12 w-full text-base sm:w-auto sm:self-start sm:px-8"
          disabled={cameraId === "" || picked.length === 0 || (waiting && !timedOut)}
          onClick={() => void run()}
        >
          {t("ppe.runTest")}
        </Button>
        <Sheet open={shown} wide title={t("ppe.test")} onClose={() => setShown(false)}>
          <div className="flex flex-col gap-4">
            {testId === null && !error ? <p role="status" className="text-soft">{t("ppe.testing")}</p> : null}
            {waiting && !timedOut ? <p role="status" className="text-soft">{t("ppe.testing")}</p> : null}
            {timedOut ? <p role="alert" className="text-bad-text">{t("ppe.testTimeout")}</p> : null}
            {status === "failed" ? <p role="alert" className="text-bad-text">{test.data?.message ? serverText(test.data.message) : t("ppe.testFailed")}</p> : null}
            {error ? <p role="alert" className="text-bad-text">{error}</p> : null}
            {picture.data ? (
              // eslint-disable-next-line @next/next/no-img-element -- a blob address, not a file Next can optimise
              <img src={picture.data} alt={t("ppe.pictureAlt")} className="w-full rounded-card border border-line" />
            ) : null}
            {status === "done" && test.data ? <TestResult test={test.data} items={items} /> : null}
          </div>
        </Sheet>
      </div>
    </Section>
  );
}
