import { Info } from "@/components/info";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { t, type TextKey } from "@/lib/i18n";
import type { AddressForm } from "./types";

interface Props {
  form: AddressForm;
  editing: boolean;
  onChange: (next: AddressForm) => void;
}

interface Field {
  key: keyof AddressForm;
  label: TextKey;
  help?: TextKey;
  type?: "password" | "number";
  autoComplete?: string;
}

const WIDE: (keyof AddressForm)[] = ["name", "host", "subPath"];

const FIELDS: Field[] = [
  { key: "name", label: "cameras.address.name" },
  { key: "host", label: "cameras.address.host", help: "cameras.address.hostHelp", autoComplete: "off" },
  { key: "port", label: "cameras.address.port", help: "cameras.address.portHelp", type: "number" },
  { key: "subPath", label: "cameras.address.subPath", help: "cameras.address.subPathHelp", autoComplete: "off" },
  { key: "mainPath", label: "cameras.address.mainPath", help: "cameras.address.mainPathHelp", autoComplete: "off" },
  { key: "username", label: "cameras.address.username", autoComplete: "off" },
  { key: "password", label: "cameras.address.password", type: "password", autoComplete: "new-password" },
];

/** Step 1: address and login. */
export function AddressStep({ form, editing, onChange }: Props) {
  return (
    <div className="flex flex-col gap-3.5">
      <h3 className="text-[15px] font-semibold">{t("cameras.address.title")}</h3>
      <div className="grid gap-3.5 sm:grid-cols-2">
      {FIELDS.map((f) => (
        <div key={f.key} className={`flex flex-col gap-1.5 ${WIDE.includes(f.key) ? "sm:col-span-2" : ""}`}>
          <span className="flex items-center gap-2">
            <Label htmlFor={`cam-${f.key}`}>{t(f.label)}</Label>
            {f.help && <Info text={t(f.help)} />}
          </span>
          <Input
            id={`cam-${f.key}`}
            type={f.type}
            autoComplete={f.autoComplete}
            value={form[f.key]}
            placeholder={f.key === "password" && editing ? t("cameras.address.passwordKeep") : undefined}
            onChange={(e) => onChange({ ...form, [f.key]: e.target.value })}
          />
        </div>
      ))}
      </div>
    </div>
  );
}
