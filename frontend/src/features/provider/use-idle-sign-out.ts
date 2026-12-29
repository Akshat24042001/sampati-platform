"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { logout } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { IDLE_MS, PROVIDER_PERMISSION } from "./logic";

const TOUCHES = ["pointerdown", "keydown", "wheel"] as const;

/** Signs Aivaura out when the screen is left alone. The client's own people stay signed in. */
export function useIdleSignOut(): void {
  const router = useRouter();
  const aivaura = useAuth((s) => s.user?.permissions.includes(PROVIDER_PERMISSION) ?? false);
  useEffect(() => {
    if (!aivaura) return;
    let timer = 0;
    const leave = (): void => void logout().then(() => router.replace("/login/"));
    const again = (): void => {
      window.clearTimeout(timer);
      timer = window.setTimeout(leave, IDLE_MS);
    };
    again();
    for (const name of TOUCHES) window.addEventListener(name, again, { passive: true });
    return () => {
      window.clearTimeout(timer);
      for (const name of TOUCHES) window.removeEventListener(name, again);
    };
  }, [aivaura, router]);
}
