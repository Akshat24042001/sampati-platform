"use client";

import { useSyncExternalStore } from "react";

/** Short messages after an action ("Zone deleted"), with an optional Undo. Kept outside React state on purpose. */
export type NoticeTone = "ok" | "error" | "info";

export interface Notice {
  id: number;
  tone: NoticeTone;
  text: string;
  action?: { label: string; run: () => void | Promise<void> };
  until: number;
}

/** How long a message stays. Messages with an action stay longer, so there is time to press Undo. */
export const NOTICE_MS = 4000;
export const NOTICE_ACTION_MS = 8000;
const MAX = 4;

let notices: Notice[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit(): void {
  for (const l of listeners) l();
}

export function notify(text: string, tone: NoticeTone = "ok", action?: Notice["action"]): number {
  const id = nextId++;
  const until = Date.now() + (action ? NOTICE_ACTION_MS : NOTICE_MS);
  notices = [{ id, tone, text, action, until }, ...notices].slice(0, MAX);
  emit();
  return id;
}

export function dismiss(id: number): void {
  notices = notices.filter((n) => n.id !== id);
  emit();
}

/** Drop messages whose time is up. */
export function expire(now: number = Date.now()): void {
  const kept = notices.filter((n) => n.until > now);
  if (kept.length !== notices.length) {
    notices = kept;
    emit();
  }
}

export function currentNotices(): Notice[] {
  return notices;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const EMPTY: Notice[] = [];

export function useNotices(): Notice[] {
  return useSyncExternalStore(subscribe, currentNotices, () => EMPTY);
}

/* Confirm before a risky action. One question at a time. */
export interface Question {
  title: string;
  body?: string;
  confirm: string;
  danger: boolean;
  answer: (yes: boolean) => void;
}

let question: Question | null = null;
const qListeners = new Set<() => void>();

/** Ask "Delete zone Office floor?" and wait for the answer. Resolves false on Cancel or Esc. */
export function confirmAction(opts: { title: string; body?: string; confirm: string; danger?: boolean }): Promise<boolean> {
  return new Promise((resolve) => {
    question?.answer(false);
    question = {
      ...opts,
      danger: opts.danger ?? true,
      answer: (yes) => {
        question = null;
        for (const l of qListeners) l();
        resolve(yes);
      },
    };
    for (const l of qListeners) l();
  });
}

export function useQuestion(): Question | null {
  return useSyncExternalStore(
    (l) => { qListeners.add(l); return () => qListeners.delete(l); },
    () => question,
    () => null,
  );
}
