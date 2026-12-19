import { t } from "@/lib/i18n";

interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** The required privacy tick. Used by the wizard and when switching a camera on. */
export function PrivacyBox({ checked, onChange }: Props) {
  return (
    <label className="flex items-start gap-2.5 text-[13px] font-semibold">
      <input
        type="checkbox"
        className="mt-0.5 size-4"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{t("cameras.privacy.confirm")}</span>
    </label>
  );
}
