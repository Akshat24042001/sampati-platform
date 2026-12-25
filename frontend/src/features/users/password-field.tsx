"use client";

import { useState } from "react";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { t, tf } from "@/lib/i18n";
import { MAX_PASSWORD, MIN_PASSWORD } from "./logic";

export function PasswordField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const [show, setShow] = useState(false);
  return (
    <div className="flex flex-col gap-2">
      <label className="flex flex-col gap-1 text-sm font-semibold">
        {label}
        <Input
          type={show ? "text" : "password"}
          autoComplete="new-password"
          maxLength={MAX_PASSWORD}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      </label>
      <p className="text-sm text-soft">{tf("users.passwordHelp", { count: MIN_PASSWORD })}</p>
      <Checkbox checked={show} onChange={setShow}>{t("users.showPassword")}</Checkbox>
    </div>
  );
}
