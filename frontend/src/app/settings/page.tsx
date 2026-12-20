import { AppShell } from "@/components/app-shell";
import { CameraChecks } from "@/features/settings/camera-checks";
import { t } from "@/lib/i18n";

export default function SettingsPage() {
  return (
    <AppShell>
      <h1 className="mb-3.5 text-[25px] font-semibold tracking-tight">{t("settings.title")}</h1>
      <CameraChecks />
    </AppShell>
  );
}
