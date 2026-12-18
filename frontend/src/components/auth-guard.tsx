"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { restoreSession } from "@/lib/api";
import { t } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";

/** Shows children only when signed in. After a reload it tries the refresh cookie once, then goes to /login. */
export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const user = useAuth((s) => s.user);
  const [checked, setChecked] = useState(user !== null);

  useEffect(() => {
    if (user) return;
    let cancelled = false;
    void restoreSession().then((ok) => {
      if (cancelled) return;
      if (ok) setChecked(true);
      else router.replace("/login/");
    });
    return () => {
      cancelled = true;
    };
  }, [user, router]);

  if (!user || !checked) {
    return <p className="p-6 text-soft">{t("app.loading")}</p>;
  }
  return <>{children}</>;
}
