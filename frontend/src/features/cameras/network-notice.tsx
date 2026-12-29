import { WifiOff } from "lucide-react";
import { t } from "@/lib/i18n";

/** Every camera drops together: one line about the network, not one alarm per camera. */
export function NetworkNotice({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <div role="status" className="mb-4 flex items-start gap-3 rounded-card bg-shortbg p-4 text-short-text">
      <WifiOff className="mt-0.5 size-5 shrink-0" aria-hidden />
      <div>
        <b>{t("cameras.networkTitle")}</b>
        <p className="text-sm">{t("cameras.networkBody")}</p>
      </div>
    </div>
  );
}
