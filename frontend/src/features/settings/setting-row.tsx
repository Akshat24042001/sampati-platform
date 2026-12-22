"use client";

import { useState } from "react";
import { Info } from "@/components/info";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge, Row } from "@/components/ui/section";
import { Switch } from "@/components/ui/switch";
import { Lock } from "lucide-react";
import { t, tf } from "@/lib/i18n";
import { canReset, isChanged, locked, needsReason, parseValue, type Setting } from "./logic";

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

const SELECT = "min-h-11 w-full rounded-control border border-line bg-card px-2 text-sm sm:w-auto";

function Field({ s, text, disabled, onChange }: { s: Setting; text: string; disabled: boolean; onChange: (v: string) => void }) {
  const label = s.label;
  if (s.type === "bool") {
    return <Switch label={label} disabled={disabled} checked={text === "true"} onChange={(on) => onChange(String(on))} />;
  }
  if (s.type === "enum") {
    return (
      <select aria-label={label} disabled={disabled} className={SELECT} value={text} onChange={(e) => onChange(e.target.value)}>
        {s.choices.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    );
  }
  return <Input aria-label={label} className="w-full sm:w-28" disabled={disabled} inputMode={s.type === "str" ? "text" : "decimal"} value={text} onChange={(e) => onChange(e.target.value)} />;
}

/** One setting: label and "i" help on the left, value, range and Save on the right. */
export function SettingRow({ setting: s, role, busy, failed, saved = false, onSave, onReset }: Props) {
  const current = String(s.value ?? "");
  const [text, setText] = useState(current);
  const [reason, setReason] = useState("");
  const readOnly = locked(s, role);
  const parsed = parseValue(s, text);
  const dirty = text !== current;
  const blocked = busy || needsReason(s, reason);
  const hint = s.minimum !== null && s.maximum !== null ? tf("settings.range", { min: s.minimum, max: s.maximum }) : null;
  return (
    <Row
      title={<>{s.label} <Info text={s.help} /></>}
      sub={
        (hint || isChanged(s)) && (
          <span className="flex flex-wrap items-center gap-2">
            {hint}
            {isChanged(s) && <Badge tone="warn">{t("settings.changed")}</Badge>}
          </span>
        )
      }
    >
      <Field s={s} text={text} disabled={readOnly} onChange={setText} />
      {readOnly ? (
        <span className="flex items-center gap-1 text-sm text-soft"><Lock className="size-4" aria-hidden />{t("settings.ownerRow")}</span>
      ) : (
        <>
          {s.risky && (
            <Input aria-label={`${s.label}: ${t("settings.reason")}`} placeholder={t("settings.reason")} className="w-full sm:w-40" value={reason} onChange={(e) => setReason(e.target.value)} />
          )}
          {dirty && <Button variant="primary" disabled={parsed === null || blocked} onClick={() => onSave(parsed, reason)}>{t("settings.save")}</Button>}
          {canReset(s) && <Button disabled={blocked} onClick={() => onReset(reason)}>{t("settings.reset")}</Button>}
        </>
      )}
      {saved && <span role="status"><Badge tone="ok">{t("settings.saved")}</Badge></span>}
      {failed && <span role="alert" className="text-sm text-bad-text">{t("settings.saveFailed")}</span>}
    </Row>
  );
}
