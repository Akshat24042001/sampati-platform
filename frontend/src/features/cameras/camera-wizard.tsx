"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Check } from "lucide-react";
import { Sheet } from "@/components/ui/sheet";
import { t, tf, type TextKey } from "@/lib/i18n";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { AddressStep } from "./address-step";
import { addressComplete, createBody, emptyForm, formOf, testRequest, updateBody, withPaths } from "./form";
import { FindCameras } from "./find-cameras";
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
const UNPROCESSABLE = 422;

export function Stepper({ current }: { current: WizardStep }) {
  const at = STEPS.findIndex((s) => s.id === current);
  return (
    <ol aria-label={t("cameras.steps.label")} className="mb-5 flex flex-wrap gap-2 text-sm">
      {STEPS.map((s, i) => (
        <li
          key={s.id}
          aria-current={s.id === current ? "step" : undefined}
          className={cn(
            "flex items-center gap-1.5 rounded-control border px-3 py-1.5",
            s.id === current && "border-forest bg-forest font-semibold text-white",
            i < at && "border-line bg-okbg font-semibold text-ok-text",
            i > at && "border-line bg-card text-soft",
          )}
        >
          {i < at && <Check aria-hidden className="size-4" />}
          <span>{i + 1}. {t(s.label)}</span>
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
    if (!result.ok) {
      // The server's own sentence, such as an address that is not one, is more use than "no connection".
      const refused = result.status === UNPROCESSABLE ? result.error : undefined;
      return setTest({ kind: "failed", reason: NETWORK_REASON, message: refused });
    }
    const data = result.data;
    if (data.ok && data.sub_path) setForm((f) => withPaths(f, data));
    setTest(data.ok ? { kind: "ok", result: data } : { kind: "failed", reason: data.reason ?? UNKNOWN_REASON });
  }

  function onSave(): void {
    save.mutate(
      { id: camera?.id ?? null, create: createBody(form, privacy), update: updateBody(form) },
      {
        onSuccess: () => {
          notify(tf(editing ? "cameras.savedCamera" : "cameras.addedCamera", { name: form.name.trim() }));
          onDone();
        },
        onError: () => notify(t("common.failed"), "error"),
      },
    );
  }

  const ready: Record<WizardStep, boolean> = {
    address: addressComplete(form, editing),
    test: test.kind === "ok",
    privacy,
  };
  const index = STEPS.findIndex((s) => s.id === step);
  const last = index === STEPS.length - 1;

  const dirty = JSON.stringify(form) !== JSON.stringify(camera ? formOf(camera) : emptyForm()) || privacy;
  const footer = (
    <>
      <Button onClick={index === 0 ? onCancel : () => setStep(STEPS[index - 1].id)}>
        {index === 0 ? t("cameras.cancel") : t("cameras.back")}
      </Button>
      {last ? (
        <Button variant="primary" disabled={!ready[step] || save.isPending} onClick={() => !save.isPending && onSave()}>
          {save.isPending ? t("cameras.privacy.saving") : t("cameras.privacy.save")}
        </Button>
      ) : (
        <Button variant="primary" disabled={!ready[step]} onClick={() => setStep(STEPS[index + 1].id)}>
          {t("cameras.next")}
        </Button>
      )}
    </>
  );

  return (
    <Sheet
      open
      wide
      title={t(editing ? "cameras.editTitle" : "cameras.add")}
      description={tf("cameras.stepOf", { n: index + 1, total: STEPS.length })}
      dirty={dirty}
      onClose={onCancel}
      footer={footer}
    >
      <Stepper current={step} />
      {step === "address" && !editing && <FindCameras chosen={form.host} onPick={(host) => onChange({ ...form, host })} />}
      {step === "address" && <AddressStep form={form} editing={editing} onChange={onChange} />}
      {step === "test" && <TestStep state={test} onTest={() => void onTest()} />}
      {step === "privacy" && <PrivacyStep checked={privacy} failed={save.isError} onChange={setPrivacy} />}
    </Sheet>
  );
}
