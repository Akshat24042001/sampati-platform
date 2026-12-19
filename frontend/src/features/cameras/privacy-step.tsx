import { t } from "@/lib/i18n";
import { PrivacyBox } from "./privacy-box";

interface Props {
  checked: boolean;
  failed: boolean;
  onChange: (checked: boolean) => void;
}

/** Step 3: the privacy confirmation, then save. */
export function PrivacyStep({ checked, failed, onChange }: Props) {
  return (
    <div className="flex flex-col gap-3.5">
      <h2 className="text-[15px] font-semibold">{t("cameras.privacy.title")}</h2>
      <p className="text-[13px] text-soft">{t("cameras.privacy.text")}</p>
      <PrivacyBox checked={checked} onChange={onChange} />
      {failed && (
        <p role="alert" className="rounded-control bg-badbg px-3 py-2 text-bad-text">
          {t("cameras.privacy.saveFailed")}
        </p>
      )}
    </div>
  );
}
