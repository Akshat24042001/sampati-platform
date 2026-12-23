import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { ZonesScreen } from "@/features/zones/zones-screen";

export default function ZonesPage() {
  return (
    <AppShell>
      {/* The screen reads the address, which a static export only knows in the browser. */}
      <Suspense>
        <ZonesScreen />
      </Suspense>
    </AppShell>
  );
}
