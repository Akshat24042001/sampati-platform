"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useCameras } from "@/features/cameras/queries";
import { CAMERA_MEASURE, CameraWatch } from "@/features/rules/camera-watch";
import { saveRule, switchRule, useRules, useRuleStates } from "@/features/rules/queries";
import type { RuleBody } from "@/features/rules/sentence";
import { notifyApplied, useApply } from "@/features/versions/apply";
import { PendingBanner, usePending } from "@/features/versions/pending-banner";
import { tf } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";

const MANAGE_PERMISSION = "rules.manage";

/** "Tell me when a camera stops": one switch. Behind it is a camera rule, so alerts work as usual. */
export function CameraAlert() {
  const canManage = useAuth((s) => s.user?.permissions.includes(MANAGE_PERMISSION) ?? false);
  if (!canManage) return null;
  return <CameraAlertCard />;
}

function CameraAlertCard() {
  const cameras = useCameras();
  const rules = useRules();
  const client = useQueryClient();
  const pending = usePending();
  const save = useApply(
    (a: { id: string | null; body: RuleBody }) => saveRule(a.id, a.body),
    (a) => tf("rules.saved", { name: a.body.name }),
  );
  const flip = useApply(
    (a: { id: string; name: string; enabled: boolean }) => switchRule(a.id, a.enabled),
    (a) => tf(a.enabled ? "rules.turnedOn" : "rules.turnedOff", { name: a.name }),
  );
  const states = new Map((useRuleStates().data ?? []).map((s) => [s.rule_key, s.state]));
  if (!rules.data) return null;
  const error = save.error?.message ?? flip.error?.message;
  return (
    <div className="mb-4 flex flex-col gap-2">
      <PendingBanner busy={save.isPending || flip.isPending} />
      {error ? <p role="alert" className="text-bad-text">{error}</p> : null}
      <CameraWatch
        rules={rules.data.rules.filter((r) => r.measure === CAMERA_MEASURE)}
        cameraIds={(cameras.data ?? []).filter((c) => c.enabled).map((c) => c.id)}
        states={states}
        blocked={pending || save.isPending || flip.isPending}
        onSave={(id, body) =>
          save.mutate({ id, body }, { onSuccess: (out) => notifyApplied(client, tf("rules.saved", { name: body.name }), out.undoTo) })
        }
        onSwitch={(r, enabled) =>
          flip.mutate({ id: r.rule_key, name: r.name, enabled }, {
            onSuccess: (out) => notifyApplied(client, tf(enabled ? "rules.turnedOn" : "rules.turnedOff", { name: r.name }), out.undoTo),
          })
        }
      />
    </div>
  );
}
