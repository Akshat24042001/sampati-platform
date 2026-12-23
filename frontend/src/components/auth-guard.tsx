"use client";

import { Loading } from "@/components/ui/loading";
import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { restoreSession } from "@/lib/api";
import { t } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";

/** Shows children only when signed in. After a reload it tries the refresh cookie once, then goes to /login.
 * A successful refresh sets the user in the store, which is what shows the children; the effect only
 * handles the failure, so a re-run of the effect cannot leave the page stuck on Loading. */
export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const user = useAuth((s) => s.user);

  useEffect(() => {
    if (user) return;
    let cancelled = false;
    void restoreSession().then((ok) => {
      if (!cancelled && !ok) router.replace("/login/");
    });
    return () => {
      cancelled = true;
    };
  }, [user, router]);

  if (!user) {
    return <Loading label={t("app.loading")} className="p-6" />;
  }
  return <>{children}</>;
}
