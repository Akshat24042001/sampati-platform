"use client";

import { useState } from "react";
import { Check, Lock, RotateCcw } from "lucide-react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { t, tf } from "@/lib/i18n";
import { canReset, choiceLabel, isChanged, locked, needsReason, parseValue, type Setting } from "./logic";

interface Props {
  setting: Setting;
  role: string | undefined;
  busy: boolean;
  failed: boolean;
  /** Show "Saved" for a moment after a successful save. */
  saved?: boolean;
  onSave: (value: unknown, reason: string) => void;
  onReset: (reason: string) => void;
}

/** 44 px on touch screens, compact from the sm breakpoint up. */
const SMALL = "min-h-11 px-3 sm:min-h-9";

function Field({ s, text, hint, disabled, onChange }: { s: Setting; text: string; hint: string | null; disabled: boolean; onChange: (v: string) => void }) {
  const label = s.label;
  if (s.type === "bool") {
    return <Switch label={label} disabled={disabled} checked={text === "true"} onChange={(on) => onChange(String(on))} />;
  }
  if (s.type === "enum") {
    return (
      <Select aria-label={label} disabled={disabled} className="w-44 sm:h-9" value={text} onChange={(e) => onChange(e.target.value)}>
        {s.choices.map((c) => <option key={c} value={c}>{choiceLabel(s.key, c)}</option>)}
      </Select>
    );
  }
  return (
    <Input
      aria-label={label}
      title={hint ?? undefined}
      className="min-h-11 w-24 text-right font-mono sm:h-9 sm:min-h-9"
      disabled={disabled}
      inputMode={s.type === "str" ? "text" : "decimal"}
      value={text}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** One setting on one line: name and help on the left, value on the right. Save appears only after a change. */
export function SettingRow({ setting: s, role, busy, failed, saved = false, onSave, onReset }: Props) {
  const current = String(s.value ?? "");
  const [text, setText] = useState(current);
  const [reason, setReason] = useState("");
  const readOnly = locked(s, role);
  const parsed = parseValue(s, text);
  const dirty = text !== current;
  const blocked = busy || needsReason(s, reason);
  const hint = s.minimum !== null && s.maximum !== null ? tf("settings.range", { min: s.minimum, max: s.maximum }) : null;
  const changed = isChanged(s);
  return (
    <div className="border-t border-line px-4 py-2.5 first:border-t-0">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 text-sm font-medium">
            <span className="min-w-0">{s.label}</span>
            <Info text={s.help} />
            {changed && <span title={t("settings.changed")} aria-label={t("settings.changed")} className="size-1.5 shrink-0 rounded-full bg-short" />}
          </div>
          {(hint || s.risky) && (
            <div className="text-xs text-soft">
              {hint}
              {hint && s.risky && " · "}
              {s.risky && <span className="text-short-text">{t("settings.reasonNeeded")}</span>}
            </div>
          )}
        </div>
        {readOnly ? (
          <div className="flex shrink-0 items-center gap-2">
            <span className="hidden items-center gap-1 text-xs text-soft sm:flex"><Lock className="size-3.5" aria-hidden />{t("settings.ownerRow")}</span>
            <Field s={s} text={text} hint={hint} disabled onChange={setText} />
          </div>
        ) : (
          <div className="flex shrink-0 items-center gap-1.5">
            {changed && canReset(s) && !dirty && (
              <button
                type="button"
                title={t("settings.reset")}
                aria-label={`${s.label}: ${t("settings.reset")}`}
                disabled={blocked}
                onClick={() => onReset(reason)}
                className="flex size-11 items-center justify-center rounded-control sm:size-8 text-soft hover:bg-paper hover:text-ink disabled:opacity-50"
              >
                <RotateCcw className="size-4" aria-hidden />
              </button>
            )}
            <Field s={s} text={text} hint={hint} disabled={readOnly} onChange={setText} />
            {saved && !dirty && <span role="status" aria-label={t("settings.saved")} className="text-ok"><Check className="size-4" aria-hidden /></span>}
          </div>
        )}
      </div>
      {dirty && !readOnly && (
        <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
          {s.risky && (
            <Input aria-label={`${s.label}: ${t("settings.reason")}`} placeholder={t("settings.reason")} className="min-h-11 w-full sm:h-9 sm:min-h-9 sm:w-56" value={reason} onChange={(e) => setReason(e.target.value)} />
          )}
          <Button className={SMALL} onClick={() => setText(current)}>{t("settings.cancel")}</Button>
          <Button variant="primary" className={SMALL} disabled={parsed === null || blocked} onClick={() => onSave(parsed, reason)}>{t("settings.save")}</Button>
        </div>
      )}
      {failed && <p role="alert" className="mt-1 text-right text-xs text-bad-text">{t("settings.saveFailed")}</p>}
    </div>
  );
}
