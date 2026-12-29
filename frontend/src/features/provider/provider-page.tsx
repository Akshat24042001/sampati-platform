"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/app-shell";
import { Brand } from "@/components/brand";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Loading } from "@/components/ui/loading";
import { providerLogin, restoreSession } from "@/lib/api";
import { t } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";
import { Accounts } from "./accounts";
import { AiUseBox } from "./ai-use";
import { FeaturesForm } from "./features-form";
import { Library } from "./library";
import { PROVIDER_PERMISSION } from "./logic";
import { useLibrary, useProviderState } from "./queries";
import { SignInSafety } from "./sign-in-safety";
import { TEXT } from "./texts";

function SignIn() {
  const [form, setForm] = useState({ username: "", password: "", code: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>): Promise<void> {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const result = await providerLogin(form.username.trim(), form.password, form.code.trim());
    setBusy(false);
    if (!result.ok) {
      setError(result.status === 0 ? TEXT.network : TEXT.failed);
      setForm((f) => ({ ...f, code: "" }));
    }
  }

  const field = (key: keyof typeof form, label: string, type: string, autoComplete: string) => (
    <label className="flex flex-col gap-1.5 text-sm font-semibold">
      {label}
      <Input type={type} autoComplete={autoComplete} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} required />
    </label>
  );
  return (
    <main className="mx-auto mt-10 w-full max-w-sm px-4 sm:mt-24">
      <Brand onLight className="mb-5 justify-center text-ink" />
      <Card>
        <h1 className="mb-4 text-[25px] font-semibold tracking-tight">{TEXT.title}</h1>
        <form onSubmit={(e) => void onSubmit(e)} className="flex flex-col gap-3.5">
          {field("username", TEXT.username, "text", "off")}
          {field("password", TEXT.password, "password", "off")}
          {field("code", TEXT.code, "text", "one-time-code")}
          <p className="text-sm text-soft">{TEXT.codeHelp}</p>
          {error && <p role="alert" className="rounded-control bg-badbg px-3 py-2 text-bad-text">{error}</p>}
          <Button type="submit" variant="primary" disabled={busy}>{busy ? TEXT.signingIn : TEXT.signIn}</Button>
        </form>
      </Card>
    </main>
  );
}

function Console() {
  const state = useProviderState();
  const library = useLibrary();
  return (
    <>
      <PageHeader title={TEXT.title} sub={TEXT.sub} />
      {(state.isPending || library.isPending) && <Loading label={t("app.loading")} />}
      {(state.isError || library.isError) && <p role="alert">{TEXT.loadFailed}</p>}
      {state.data && library.data && (
        <div className="flex max-w-3xl flex-col gap-4">
          <FeaturesForm key={state.data.number} state={state.data} library={library.data} />
          <Library items={library.data} />
          <Accounts secrets={state.data.secrets} />
          <AiUseBox />
          <SignInSafety />
        </div>
      )}
    </>
  );
}

/** Not in any menu of the client. A client who opens the address gets only this sign in. */
export function ProviderPage() {
  const user = useAuth((s) => s.user);
  const [looked, setLooked] = useState(false);
  useEffect(() => {
    if (!user && !looked) void restoreSession().finally(() => setLooked(true));
  }, [user, looked]);
  if (user?.permissions.includes(PROVIDER_PERMISSION)) return <AppShell><Console /></AppShell>;
  if (!user && !looked) return <Loading label={t("app.loading")} className="p-6" />;
  return <SignIn />;
}
