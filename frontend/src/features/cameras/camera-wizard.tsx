"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { t, type TextKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { AddressStep } from "./address-step";
import { addressComplete, createBody, emptyForm, formOf, testRequest, updateBody } from "./form";
import { PrivacyStep } from "./privacy-step";
import { runTest, useSaveCamera } from "./queries";
import { TestStep } from "./test-step";
import type { AddressForm, Camera, TestState, WizardStep } from "./types";

const STEPS: { id: WizardStep; label: TextKey }[] = [
  { id: "address", label: "cameras.steps.address" },
  { id: "test", label: "cameras.steps.test" },
  { id: "privacy", label: "cameras.steps.privacy" },
];
const NETWORK_REASON = "network";
const UNKNOWN_REASON = "other";

export function Stepper({ current }: { current: WizardStep }) {
  return (
    <ol aria-label={t("cameras.steps.label")} className="mb-4 flex flex-wrap gap-2 text-[13px]">
      {STEPS.map((s, i) => (
        <li
          key={s.id}
          aria-current={s.id === current ? "step" : undefined}
          className={cn(
            "rounded-control border border-line px-2.5 py-1",
            s.id === current ? "bg-forest font-semibold text-white" : "bg-card text-soft",
          )}
        >
          {i + 1}. {t(s.label)}
        </li>
      ))}
    </ol>
  );
}

interface Props {
  /** A saved camera to edit, or null to add one. */
  camera: Camera | null;
  onDone: () => void;
  onCancel: () => void;
}

export function CameraWizard({ camera, onDone, onCancel }: Props) {
  const editing = camera !== null;
  const [step, setStep] = useState<WizardStep>("address");
  const [form, setForm] = useState<AddressForm>(camera ? formOf(camera) : emptyForm());
  const [test, setTest] = useState<TestState>({ kind: "idle" });
  const [privacy, setPrivacy] = useState(false);
  const save = useSaveCamera();

  function onChange(next: AddressForm): void {
    setForm(next);
    setTest({ kind: "idle" });
  }

  async function onTest(): Promise<void> {
    setTest({ kind: "running" });
    const result = await runTest(testRequest(form, camera?.id ?? null));
    if (!result.ok) return setTest({ kind: "failed", reason: NETWORK_REASON });
    const data = result.data;
    setTest(data.ok ? { kind: "ok", result: data } : { kind: "failed", reason: data.reason ?? UNKNOWN_REASON });
  }

  function onSave(): void {
    save.mutate(
      { id: camera?.id ?? null, create: createBody(form, privacy), update: updateBody(form) },
      { onSuccess: onDone },
    );
  }

  const ready: Record<WizardStep, boolean> = {
    address: addressComplete(form, editing),
    test: test.kind === "ok",
    privacy,
  };
  const index = STEPS.findIndex((s) => s.id === step);
  const last = index === STEPS.length - 1;

  return (
    <Card>
      <Stepper current={step} />
      {step === "address" && <AddressStep form={form} editing={editing} onChange={onChange} />}
      {step === "test" && <TestStep state={test} onTest={() => void onTest()} />}
      {step === "privacy" && <PrivacyStep checked={privacy} failed={save.isError} onChange={setPrivacy} />}
      <div className="mt-4 flex gap-2.5">
        <Button onClick={index === 0 ? onCancel : () => setStep(STEPS[index - 1].id)}>
          {index === 0 ? t("cameras.cancel") : t("cameras.back")}
        </Button>
        {last ? (
          <Button variant="primary" disabled={!ready[step] || save.isPending} onClick={onSave}>
            {save.isPending ? t("cameras.privacy.saving") : t("cameras.privacy.save")}
          </Button>
        ) : (
          <Button variant="primary" disabled={!ready[step]} onClick={() => setStep(STEPS[index + 1].id)}>
            {t("cameras.next")}
          </Button>
        )}
      </div>
    </Card>
  );
}
