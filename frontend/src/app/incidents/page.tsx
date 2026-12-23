import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { IncidentsScreen } from "@/features/incidents/incidents-screen";

export default function IncidentsPage() {
  return (
    <AppShell>
      {/* The screen reads `?id=`, which a static export only knows in the browser. */}
      <Suspense>
        <IncidentsScreen />
      </Suspense>
    </AppShell>
  );
}
