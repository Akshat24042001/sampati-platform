"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  Bell,
  Camera,
  ChartColumn,
  FileCheck,
  GraduationCap,
  HardHat,
  History,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  MonitorPlay,
  Settings,
  Shapes,
  Users,
  type LucideIcon,
} from "lucide-react";
import { AuthGuard } from "@/components/auth-guard";
import { Brand } from "@/components/brand";
import { ConfirmBox, Notices } from "@/components/notices";
import { CameraSync } from "@/features/versions/camera-sync";
import { AlertToasts, useOpenCount } from "@/features/alerts/alert-toasts";
import { useIdleSignOut } from "@/features/provider/use-idle-sign-out";
import { useLive } from "@/features/today/queries";
import { logout } from "@/lib/api";
import { t, type TextKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

interface NavItem {
  href: string;
  label: TextKey;
  icon: LucideIcon;
  /** Shown only to users with this permission. */
  permission?: string;
}

const NAV: NavItem[] = [
  { href: "/", label: "nav.today", icon: LayoutDashboard },
  { href: "/live/", label: "nav.live", icon: MonitorPlay },
  { href: "/incidents/", label: "nav.incidents", icon: Bell },
  { href: "/reports/", label: "nav.reports", icon: ChartColumn, permission: "reports.view" },
  { href: "/cameras/", label: "nav.cameras", icon: Camera },
  { href: "/zones/", label: "nav.zones", icon: Shapes },
  { href: "/rules/", label: "nav.rules", icon: ListChecks },
  { href: "/permits/", label: "nav.permits", icon: FileCheck, permission: "permits.view" },
  { href: "/ppe/", label: "nav.ppe", icon: HardHat, permission: "ppe.manage" },
  { href: "/training/", label: "nav.training", icon: GraduationCap, permission: "training.manage" },
  { href: "/users/", label: "nav.users", icon: Users, permission: "users.manage" },
  { href: "/changes/", label: "nav.changes", icon: History, permission: "audit.view" },
  { href: "/settings/", label: "nav.settings", icon: Settings, permission: "settings.view" },
  { href: "/aivaura/", label: "nav.aivaura", icon: KeyRound, permission: "provider.manage" },
];

const TABS = NAV.slice(0, 3);
const MORE = NAV.slice(3);
const INCIDENTS = "/incidents/";
const BADGE_MAX = 99;
const NOTHING: readonly string[] = [];

function isActive(path: string, href: string): boolean {
  const p = path.replace(/\/$/, "") || "/";
  const h = href.replace(/\/$/, "") || "/";
  return p === h;
}

/** Pages this site was not given are gone from the menu, and their address leads to Today (D73). */
export const isHidden = (path: string, hidden: readonly string[]): boolean => hidden.some((tab) => isActive(path, `/${tab}/`));

function Badge({ count }: { count: number }) {
  if (count === 0) return null;
  return (
    <span className="ml-auto min-w-5 rounded-full bg-bad px-1.5 text-center text-xs font-bold leading-5 text-white">
      {count > BADGE_MAX ? `${BADGE_MAX}+` : count}
    </span>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <Shell>{children}</Shell>
    </AuthGuard>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const open = useOpenCount();
  useLive();
  useIdleSignOut();
  const permissions = useAuth((s) => s.user?.permissions);
  const hidden = useAuth((s) => s.user?.hidden_tabs) ?? NOTHING;
  const shown = (item: NavItem): boolean => !isHidden(item.href, hidden) && (!item.permission || (permissions ?? []).includes(item.permission));
  const away = isHidden(path, hidden);
  useEffect(() => {
    if (away) router.replace("/");
  }, [away, router]);

  async function onSignOut(): Promise<void> {
    await logout();
    router.replace("/login/");
  }

  const [moreOpen, setMoreOpen] = useState(false);
  const moreActive = MORE.some((i) => isActive(path, i.href));
  const tab = "relative flex min-h-16 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium text-nav-text";

  return (
    <>
      <div className="grid min-h-screen grid-cols-1 content-start md:grid-cols-[var(--spacing-nav)_1fr]">
        <nav aria-label={t("nav.label")} className="sticky top-0 hidden h-screen flex-col gap-1 bg-nav px-3 py-5 text-nav-text md:flex">
          <div className="px-2 pb-6"><Brand className="text-white" /></div>
          {NAV.filter(shown).map((item) => {
            const on = isActive(path, item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={on ? "page" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-control px-2.5 py-2 text-[14px] hover:bg-nav-active hover:text-white",
                  on && "bg-nav-active font-semibold text-white",
                )}
              >
                <Icon aria-hidden className={cn("size-[18px]", on ? "text-nav-accent" : "text-nav-text")} />
                {t(item.label)}
                {item.href === INCIDENTS && <Badge count={open} />}
              </Link>
            );
          })}
          <button
            type="button"
            onClick={() => void onSignOut()}
            className="mt-auto flex items-center gap-3 rounded-control px-2.5 py-2 text-[14px] hover:bg-nav-active hover:text-white"
          >
            <LogOut aria-hidden className="size-[18px]" />
            {t("nav.signOut")}
          </button>
        </nav>
        <header className="sticky top-0 z-30 flex min-h-14 items-center justify-between bg-nav px-4 md:hidden">
          <Brand className="text-white" />
          <Link href={INCIDENTS} aria-label={t("nav.incidents")} className="relative -mr-2 flex size-11 items-center justify-center text-white">
            <Bell aria-hidden className="size-5" />
            {open > 0 && <span className="absolute right-0.5 top-0.5 min-w-4 rounded-full bg-bad px-1 text-center text-[10px] font-bold leading-4">{open}</span>}
          </Link>
        </header>
        <main className="min-w-0 px-4 pb-28 pt-4 md:px-8 md:py-7">
          <CameraSync />
          {away ? null : children}
        </main>
        <nav aria-label={t("nav.mobileLabel")} className="fixed inset-x-0 bottom-0 z-40 flex border-t border-white/10 bg-nav pb-[env(safe-area-inset-bottom)] md:hidden">
          {TABS.filter(shown).map((item) => {
            const on = isActive(path, item.href);
            const Icon = item.icon;
            return (
              <Link key={item.href} href={item.href} aria-current={on ? "page" : undefined} className={cn(tab, on && "text-white")}>
                <Icon aria-hidden className={cn("size-5", on && "text-nav-accent")} />
                {t(item.label)}
                {item.href === INCIDENTS && open > 0 && <span className="absolute right-[calc(50%-1.25rem)] top-2 size-2 rounded-full bg-bad" />}
              </Link>
            );
          })}
          <button type="button" aria-expanded={moreOpen} onClick={() => setMoreOpen(!moreOpen)} className={cn(tab, (moreOpen || moreActive) && "text-white")}>
            <Menu aria-hidden className={cn("size-5", (moreOpen || moreActive) && "text-nav-accent")} />
            {t("nav.more")}
          </button>
        </nav>
        {moreOpen && (
          <>
            <button type="button" aria-label={t("live.close")} className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setMoreOpen(false)} />
            <div className="fixed inset-x-0 bottom-16 z-40 grid grid-cols-3 gap-2 rounded-t-2xl bg-nav p-4 pb-[calc(1rem+env(safe-area-inset-bottom))] md:hidden">
              {MORE.filter(shown).map((item) => {
                const on = isActive(path, item.href);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMoreOpen(false)}
                    aria-current={on ? "page" : undefined}
                    className={cn("flex min-h-20 flex-col items-center justify-center gap-1.5 rounded-xl bg-nav-active text-sm text-nav-text", on && "text-white ring-1 ring-nav-accent")}
                  >
                    <Icon aria-hidden className={cn("size-5", on && "text-nav-accent")} />
                    {t(item.label)}
                  </Link>
                );
              })}
              <button type="button" onClick={() => void onSignOut()} className="flex min-h-20 flex-col items-center justify-center gap-1.5 rounded-xl bg-nav-active text-sm text-nav-text">
                <LogOut aria-hidden className="size-5" />
                {t("nav.signOut")}
              </button>
            </div>
          </>
        )}
        <AlertToasts />
        <Notices />
        <ConfirmBox />
      </div>
    </>
  );
}
