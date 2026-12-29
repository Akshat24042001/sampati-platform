"use client";

import { Checkbox } from "@/components/ui/checkbox";
import { Segmented } from "@/components/ui/segmented";
import { t, tf, type TextKey } from "@/lib/i18n";
import type { AccessChoices, FeatureChoice } from "./logic";

export type Levels = Record<string, string>;

const OWN_NAME: Record<string, TextKey> = { detection: "users.access.detection" };
export const featureName = (name: string): string => t(OWN_NAME[name] ?? (`nav.${name}` as TextKey));
const top = (c: FeatureChoice): string => c.levels[c.levels.length - 1] ?? "off";

function FeatureRow({ choice, level, onChange }: { choice: FeatureChoice; level: string; onChange: (level: string) => void }) {
  const name = featureName(choice.name);
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="text-sm font-semibold">{name}</span>
      <Segmented
        label={name}
        value={level}
        onChange={onChange}
        options={choice.levels.map((value) => ({ value, label: t(`users.access.level.${value}` as TextKey) }))}
      />
    </div>
  );
}

function Cameras({ choices, ids, onChange }: { choices: AccessChoices; ids: string[] | null; onChange: (ids: string[] | null) => void }) {
  const flip = (id: string, on: boolean): void => {
    const now = ids ?? [];
    onChange(on ? [...now, id] : now.filter((other) => other !== id));
  };
  return (
    <div className="flex flex-col gap-3">
      <Checkbox checked={ids === null} onChange={(all) => onChange(all ? null : [])}>
        {t("users.access.allCameras")}
      </Checkbox>
      {ids === null ? null : (
        <div className="flex flex-col gap-2 pl-8">
          {choices.cameras.map((c) => (
            <Checkbox key={c.id} checked={ids.includes(c.id)} onChange={(on) => flip(c.id, on)}>{c.name}</Checkbox>
          ))}
          <p className="text-sm text-soft">{ids.length === 0 ? t("users.access.noCameras") : t("users.access.camerasHelp")}</p>
        </div>
      )}
    </div>
  );
}

/** Which parts of Sampati and which cameras one person gets. Only what the site and the role have is listed. */
export function AccessFields({ role, choices, features, cameraIds, onFeatures, onCameras }: {
  role: string;
  choices: AccessChoices | undefined;
  features: Levels;
  cameraIds: string[] | null;
  onFeatures: (features: Levels) => void;
  onCameras: (ids: string[] | null) => void;
}) {
  const parts = choices?.features[role] ?? [];
  const cameras = choices?.camera_roles.includes(role) ?? false;
  if (!choices || (parts.length === 0 && !cameras)) return null;
  // The highest level is what the role gives, so only a lower one is kept.
  const set = (choice: FeatureChoice, level: string): void => {
    const rest = Object.fromEntries(Object.entries(features).filter(([name]) => name !== choice.name));
    onFeatures(level === top(choice) ? rest : { ...rest, [choice.name]: level });
  };
  return (
    <fieldset className="flex flex-col gap-3 border-t border-line pt-4">
      <legend className="float-left mb-1 w-full text-sm font-semibold">{t("users.access.title")}</legend>
      <p className="text-sm text-soft">{tf("users.access.help", { role: t(`users.roles.${role}` as TextKey) })}</p>
      {parts.map((c) => (
        <FeatureRow key={c.name} choice={c} level={c.levels.includes(features[c.name] ?? "") ? (features[c.name] ?? "") : top(c)} onChange={(level) => set(c, level)} />
      ))}
      {cameras ? <Cameras choices={choices} ids={cameraIds} onChange={onCameras} /> : null}
    </fieldset>
  );
}
