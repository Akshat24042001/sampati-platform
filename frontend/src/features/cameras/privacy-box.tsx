import { t } from "@/lib/i18n";

interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** The required privacy tick. Used by the wizard and when switching a camera on. */
export function PrivacyBox({ checked, onChange }: Props) {
  return (
    <label className="flex min-h-11 items-center gap-2.5 text-sm font-semibold">
      <input
        type="checkbox"
        className="size-5 shrink-0"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{t("cameras.privacy.confirm")}</span>
    </label>
  );
}
