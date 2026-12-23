import { Suspense } from "react";
import { AppShell } from "@/components/app-shell";
import { RulesScreen } from "@/features/rules/rules-screen";

export default function RulesPage() {
  return (
    <AppShell>
      {/* The screen reads the address, which a static export only knows in the browser. */}
      <Suspense>
        <RulesScreen />
      </Suspense>
    </AppShell>
  );
}
