import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { SettingsScreen } from "@/features/settings/settings-screen";

export default function SettingsPage() {
  return (
    <AppShell>
      {/* The screen reads `?tab=`, which a static export only knows in the browser. */}
      <Suspense>
        <SettingsScreen />
      </Suspense>
    </AppShell>
  );
}
