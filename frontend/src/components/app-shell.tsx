"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { AuthGuard } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { logout } from "@/lib/api";
import { t, type TextKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const NAV: { href: string; label: TextKey }[] = [
  { href: "/", label: "nav.today" },
  { href: "/live/", label: "nav.live" },
  { href: "/incidents/", label: "nav.incidents" },
  { href: "/cameras/", label: "nav.cameras" },
  { href: "/zones/", label: "nav.zones" },
  { href: "/settings/", label: "nav.settings" },
];

function isActive(path: string, href: string): boolean {
  const p = path.replace(/\/$/, "") || "/";
  const h = href.replace(/\/$/, "") || "/";
  return p === h;
}

export function AppShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();

  async function onSignOut(): Promise<void> {
    await logout();
    router.replace("/login/");
  }

  return (
    <AuthGuard>
      <div className="grid min-h-screen grid-cols-1 md:grid-cols-[var(--spacing-nav)_1fr]">
        <nav aria-label={t("nav.label")} className="flex flex-col gap-0.5 bg-forest px-3 py-[18px] text-on-forest">
          <b className="px-2.5 pb-4 text-[19px] text-white">{t("app.name")}</b>
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive(path, item.href) ? "page" : undefined}
              className={cn(
                "rounded-control px-2.5 py-2",
                isActive(path, item.href) && "bg-forest2 font-semibold text-white",
              )}
            >
              {t(item.label)}
            </Link>
          ))}
          <Button className="mt-auto" onClick={() => void onSignOut()}>
            {t("nav.signOut")}
          </Button>
        </nav>
        <main className="px-[26px] py-6">{children}</main>
      </div>
    </AuthGuard>
  );
}
