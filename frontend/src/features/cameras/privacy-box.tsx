import { Checkbox } from "@/components/ui/checkbox";
import { t } from "@/lib/i18n";

interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** The required privacy tick. Used by the wizard and when switching a camera on. */
export function PrivacyBox({ checked, onChange }: Props) {
  return (
    <Checkbox checked={checked} onChange={onChange} className="min-h-11 items-center">
      <span className="text-sm font-semibold">{t("cameras.privacy.confirm")}</span>
    </Checkbox>
  );
}
