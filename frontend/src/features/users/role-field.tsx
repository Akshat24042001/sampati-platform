"use client";

import { Select } from "@/components/ui/select";
import { t } from "@/lib/i18n";
import { roleHelpKey, roleKey, type Role } from "./logic";

export function RoleField({ value, choices, lockedWhy, onChange }: {
  value: string;
  choices: Role[];
  lockedWhy?: string;
  onChange: (role: Role) => void;
}) {
  // The current role stays in the list even if this user could not give it.
  const options: string[] = choices.includes(value as Role) ? choices : [value, ...choices];
  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1 text-sm font-semibold">
        {t("users.role")}
        <Select value={value} disabled={lockedWhy !== undefined} onChange={(e) => onChange(e.target.value as Role)}>
          {options.map((r) => (
            <option key={r} value={r}>{t(roleKey(r))}</option>
          ))}
        </Select>
      </label>
      <p className="text-sm text-soft">{lockedWhy ?? t(roleHelpKey(value))}</p>
    </div>
  );
}
