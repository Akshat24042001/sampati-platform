"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { CheckChip } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Row, Section } from "@/components/ui/section";
import { Segmented } from "@/components/ui/segmented";
import { notify } from "@/lib/notify";
import { CUSTOM, levelsOf, limitOf, planOf, type ProviderState } from "./logic";
import { useSaveFeatures } from "./queries";
import { kitFollowsTicks, soldBody, soldOf, ticksFollowKit, type LibraryItem, type Sold } from "./sold";
import { SoldList } from "./sold-list";
import { FEATURE, LEVEL_NAME, PLAN_NAME, TAB_NAME, TEXT } from "./texts";

const shown = (n: number | null | undefined): string => (n == null ? "" : String(n));

export function FeaturesForm({ state, library }: { state: ProviderState; library: LibraryItem[] }) {
  const [levels, setLevels] = useState(() => levelsOf(state));
  const [cameras, setCameras] = useState(shown(state.limits.cameras));
  const [users, setUsers] = useState(shown(state.limits.users));
  const [endDate, setEndDate] = useState(state.limits.end_date ?? "");
  const [sold, setSold] = useState(() => soldOf(state.use_cases));
  const [hidden, setHidden] = useState(state.hidden_tabs);
  const [password, setPassword] = useState("");
  const save = useSaveFeatures();
  const plan = planOf(levels, state.plans);
  const plans = [...Object.keys(state.plans), ...(plan === CUSTOM ? [CUSTOM] : [])];
  const cameraLimit = limitOf(cameras);
  const userLimit = limitOf(users);
  const soldNow = sold === null ? null : soldBody(sold);
  const ready = password !== "" && soldNow !== undefined && cameraLimit !== undefined && userLimit !== undefined && !save.isPending;

  function changeLevels(next: typeof levels): void {
    setLevels(next);
    setSold((now) => (now === null ? null : ticksFollowKit(now, next, library)));
  }
  function changeSold(next: Sold): void {
    setLevels((now) => kitFollowsTicks(now, sold ?? {}, next, library));
    setSold(next);
  }

  function onSubmit(e: FormEvent<HTMLFormElement>): void {
    e.preventDefault();
    if (!ready || cameraLimit === undefined || userLimit === undefined || soldNow === undefined) return;
    save.mutate(
      { plan, levels, limits: { cameras: cameraLimit, users: userLimit, end_date: endDate || null }, password, use_cases: soldNow ?? undefined, hidden_tabs: hidden },
      { onSuccess: () => { setPassword(""); notify(TEXT.saved); }, onError: (err) => notify(err.message, "error") },
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <SoldList library={library} sold={sold} siteCameras={state.cameras_used} onChange={changeSold} />
      <Section title={TEXT.plan} sub={TEXT.planSub}>
        <Segmented
          label={TEXT.plan}
          value={plan}
          options={plans.map((value) => ({ value, label: PLAN_NAME[value] ?? value }))}
          onChange={(name) => changeLevels(state.plans[name] ?? levels)}
        />
      </Section>
      <Section flush title={TEXT.features}>
        {state.features.map((f) => {
          const words = FEATURE[f.name] ?? { name: f.name, help: "" };
          return (
            <Row key={f.name} title={words.name} sub={words.help}>
              <Segmented
                label={words.name}
                value={levels[f.name] ?? f.level}
                options={f.levels.map((value) => ({ value, label: value === "edit" && f.levels.length === 2 && f.levels[0] === "off" ? "On" : (LEVEL_NAME[value] ?? value) }))}
                onChange={(level) => changeLevels({ ...levels, [f.name]: level })}
              />
            </Row>
          );
        })}
      </Section>
      <Section title={TEXT.tabs} sub={TEXT.tabsSub}>
        <div className="flex flex-wrap gap-2">
          {state.tabs.map((tab) => (
            <CheckChip key={tab} checked={!hidden.includes(tab)} onChange={(on) => setHidden((now) => (on ? now.filter((x) => x !== tab) : [...now, tab]))}>
              {TAB_NAME[tab] ?? tab}
            </CheckChip>
          ))}
        </div>
      </Section>
      <Section title={TEXT.limits} sub={TEXT.limitsSub}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Limit label={TEXT.cameras} used={state.cameras_used} value={cameras} onChange={setCameras} />
          <Limit label={TEXT.users} used={state.users_used} value={users} onChange={setUsers} />
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {TEXT.endDate}
            <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
          </label>
        </div>
      </Section>
      <Section title={TEXT.save} sub={TEXT.confirmHelp}>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-60 flex-1 flex-col gap-1 text-sm font-semibold">
            {TEXT.confirm}
            <Input type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <Button type="submit" variant="primary" disabled={!ready}>{save.isPending ? TEXT.saving : TEXT.save}</Button>
        </div>
      </Section>
    </form>
  );
}

function Limit({ label, used, value, onChange }: { label: string; used: number; value: string; onChange: (value: string) => void }) {
  return (
    <label className="flex flex-col gap-1 text-sm font-semibold">
      {label}
      <Input inputMode="numeric" value={value} aria-invalid={limitOf(value) === undefined} onChange={(e) => onChange(e.target.value)} />
      <span className="font-normal text-soft">{used} {TEXT.used}</span>
    </label>
  );
}
