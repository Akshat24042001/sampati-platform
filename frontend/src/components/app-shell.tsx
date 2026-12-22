"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { AuthGuard } from "@/components/auth-guard";
import { CameraSync } from "@/features/versions/camera-sync";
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
  { href: "/rules/", label: "nav.rules" },
  { href: "/ppe/", label: "nav.ppe" },
  { href: "/settings/", label: "nav.settings" },
];

const TABS = NAV.slice(0, 3);
const MORE = NAV.slice(3);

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

  const [moreOpen, setMoreOpen] = useState(false);
  const moreActive = MORE.some((i) => isActive(path, i.href));
  const tab = "flex min-h-14 flex-1 items-center justify-center border-l-[3px] border-transparent px-1 text-sm text-nav-text";
  const on = "border-l-[3px] border-nav-accent bg-nav-active font-semibold text-white";

  return (
    <AuthGuard>
      <div className="grid min-h-screen grid-cols-1 md:grid-cols-[var(--spacing-nav)_1fr]">
        <nav aria-label={t("nav.label")} className="hidden flex-col gap-0.5 bg-nav px-3 py-[18px] text-nav-text md:flex">
          <b className="px-2.5 pb-4 text-[19px] font-semibold text-white">{t("app.name")}</b>
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive(path, item.href) ? "page" : undefined}
              className={cn("rounded-control border-l-[3px] border-transparent px-2.5 py-2.5", isActive(path, item.href) && on)}
            >
              {t(item.label)}
            </Link>
          ))}
          <Button className="mt-auto" onClick={() => void onSignOut()}>
            {t("nav.signOut")}
          </Button>
        </nav>
        <header className="flex min-h-12 items-center bg-nav px-4 text-white md:hidden">
          <b className="text-[19px]">{t("app.name")}</b>
        </header>
        <main className="min-w-0 px-4 pb-24 pt-4 md:px-[26px] md:py-6">
          <CameraSync />
          {children}
        </main>
        <nav aria-label={t("nav.mobileLabel")} className="fixed inset-x-0 bottom-0 z-40 flex bg-nav md:hidden">
          {TABS.map((item) => (
            <Link key={item.href} href={item.href} aria-current={isActive(path, item.href) ? "page" : undefined} className={cn(tab, isActive(path, item.href) && on)}>
              {t(item.label)}
            </Link>
          ))}
          <button type="button" aria-expanded={moreOpen} onClick={() => setMoreOpen(!moreOpen)} className={cn(tab, (moreOpen || moreActive) && on)}>
            {t("nav.more")}
          </button>
        </nav>
        {moreOpen && (
          <div className="fixed inset-x-0 bottom-14 z-40 flex flex-col gap-1 border-t border-line bg-nav p-3 md:hidden">
            {MORE.map((item) => (
              <Link key={item.href} href={item.href} onClick={() => setMoreOpen(false)} aria-current={isActive(path, item.href) ? "page" : undefined} className={cn("flex min-h-11 items-center rounded-control border-l-[3px] border-transparent px-3 text-nav-text", isActive(path, item.href) && on)}>
                {t(item.label)}
              </Link>
            ))}
            <Button onClick={() => void onSignOut()}>{t("nav.signOut")}</Button>
          </div>
        )}
      </div>
    </AuthGuard>
  );
}
