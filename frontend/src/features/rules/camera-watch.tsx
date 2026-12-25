"use client";

import { VideoOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { IconBox, Row, Section } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { isOn, StatusBadge, type RuleState } from "./rule-status";
import type { Rule, RuleBody } from "./sentence";

export const CAMERA_MEASURE = "camera_health";
/** A short blink of the network is not worth a message. */
export const CAMERA_OFF_SECONDS = 60;
const SECONDS_PER_MINUTE = 60;

/** "Tell me when any of these cameras stops": health below 1 for a minute, high priority. */
export function cameraRuleBody(cameraIds: string[]): RuleBody {
  return {
    name: t("rules.camera.name"),
    measure: CAMERA_MEASURE,
    zone_ids: [],
    camera_ids: cameraIds,
    compare: "lt",
    value: 1,
    for_seconds: CAMERA_OFF_SECONDS,
    severity: "high",
    items: [],
    window: null,
    permit: "any",
  };
}

/** Switched-on cameras the rule does not watch yet, for example one added after the rule. */
export const notCovered = (rule: Rule, cameraIds: string[]): string[] =>
  cameraIds.filter((id) => !(rule.camera_ids ?? []).includes(id));

interface Props {
  rules: Rule[];
  /** Cameras that are switched on. */
  cameraIds: string[];
  states: Map<string, RuleState>;
  blocked: boolean;
  onSave: (id: string | null, body: RuleBody) => void;
  onSwitch: (rule: Rule, enabled: boolean) => void;
}

/** The one rule every site needs: a camera that stops must not look like "all quiet". */
export function CameraWatch({ rules, cameraIds, states, blocked, onSave, onSwitch }: Props) {
  if (cameraIds.length === 0 && rules.length === 0) return null;
  const icon = <IconBox><VideoOff className="size-5" aria-hidden /></IconBox>;
  return (
    <Section title={t("rules.camera.title")} flush>
      {rules.length === 0 ? (
        <Row icon={icon} title={<span>{t("rules.camera.ask")}</span>} sub={t("rules.camera.askSub")}>
          <Switch checked={false} disabled={blocked} label={t("rules.camera.ask")} onChange={() => onSave(null, cameraRuleBody(cameraIds))} />
        </Row>
      ) : (
        rules.map((r) => {
          const state = states.get(r.rule_key);
          const missing = notCovered(r, cameraIds);
          const covered = cameraIds.length - missing.length;
          return (
            <Row
              key={r.rule_key}
              icon={icon}
              title={
                <span className="inline-flex flex-wrap items-center gap-2">
                  {t("rules.camera.ask")}
                  {state && !blocked ? <StatusBadge state={state} /> : null}
                </span>
              }
              sub={tf("rules.camera.sentence", { minutes: r.for_seconds / SECONDS_PER_MINUTE, covered, total: cameraIds.length })}
            >
              {missing.length > 0 && isOn(r) ? (
                <Button disabled={blocked} onClick={() => onSave(r.rule_key, { ...cameraRuleBody(cameraIds), name: r.name })}>
                  {t("rules.camera.coverAll")}
                </Button>
              ) : null}
              <Switch checked={isOn(r)} disabled={blocked} label={tf("rules.switchLabel", { name: r.name })} onChange={(next) => onSwitch(r, next)} />
            </Row>
          );
        })
      )}
    </Section>
  );
}
