"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { t, tf } from "@/lib/i18n";
import { canReset, isChanged, locked, needsReason, parseValue, type Setting } from "./logic";

interface Props {
  setting: Setting;
  role: string | undefined;
  busy: boolean;
  failed: boolean;
  onSave: (value: unknown, reason: string) => void;
  onReset: (reason: string) => void;
}

function Field({ s, text, disabled, onChange }: { s: Setting; text: string; disabled: boolean; onChange: (v: string) => void }) {
  const label = s.label;
  if (s.type === "bool") {
    return (
      <select aria-label={label} disabled={disabled} className="min-h-11 w-full rounded-control sm:w-auto border border-line bg-card px-2 text-sm" value={text} onChange={(e) => onChange(e.target.value)}>
        <option value="true">{t("settings.yes")}</option>
        <option value="false">{t("settings.no")}</option>
      </select>
    );
  }
  if (s.type === "enum") {
    return (
      <select aria-label={label} disabled={disabled} className="min-h-11 w-full rounded-control sm:w-auto border border-line bg-card px-2 text-sm" value={text} onChange={(e) => onChange(e.target.value)}>
        {s.choices.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    );
  }
  return <Input aria-label={label} className="w-full sm:w-28" disabled={disabled} inputMode={s.type === "str" ? "text" : "decimal"} value={text} onChange={(e) => onChange(e.target.value)} />;
}

/** One setting: label, "i" help, value, range, Changed badge, Save and Reset. */
export function SettingRow({ setting: s, role, busy, failed, onSave, onReset }: Props) {
  const current = String(s.value ?? "");
  const [text, setText] = useState(current);
  const [reason, setReason] = useState("");
  const readOnly = locked(s, role);
  const parsed = parseValue(s, text);
  const dirty = text !== current;
  const blocked = busy || needsReason(s, reason);
  return (
    <li className="flex flex-wrap items-center gap-3 border-t border-line py-2.5">
      <span className="flex w-full items-center sm:w-auto sm:min-w-56 gap-1.5 text-[15px] font-semibold">
        {s.label} <Info text={s.help} />
      </span>
      <Field s={s} text={text} disabled={readOnly} onChange={setText} />
      {s.minimum !== null && s.maximum !== null && (
        <span className="text-sm text-soft">{tf("settings.range", { min: s.minimum, max: s.maximum })}</span>
      )}
      {isChanged(s) && <span className="rounded-control bg-shortbg px-2 py-0.5 text-sm font-semibold text-short-text">{t("settings.changed")}</span>}
      {readOnly ? (
        <span className="text-sm text-soft">{t("settings.ownerRow")}</span>
      ) : (
        <>
          {s.risky && (
            <Input aria-label={`${s.label}: ${t("settings.reason")}`} placeholder={t("settings.reason")} className="w-full sm:w-40" value={reason} onChange={(e) => setReason(e.target.value)} />
          )}
          <Button variant="primary" disabled={!dirty || parsed === null || blocked} onClick={() => onSave(parsed, reason)}>{t("settings.save")}</Button>
          {canReset(s) && <Button disabled={blocked} onClick={() => onReset(reason)}>{t("settings.reset")}</Button>}
        </>
      )}
      {failed && <span role="alert" className="text-sm text-bad-text">{t("settings.saveFailed")}</span>}
    </li>
  );
}
