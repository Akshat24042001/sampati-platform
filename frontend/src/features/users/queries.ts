"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiResult } from "@/lib/api";
import type { AccessChoices, NewPerson, Person, PersonChange } from "./logic";

export const USERS_PERMISSION = "users.manage";
const USERS_KEY = ["users"] as const;

export class UserFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new UserFailure(result.error);
  return result.data;
}

export const fetchPeople = async (): Promise<Person[]> => need(await api<Person[]>("/users"));
export const addPerson = async (body: NewPerson): Promise<Person> =>
  need(await api<Person>("/users", { method: "POST", body }));
export const changePerson = async ({ id, change }: { id: string; change: PersonChange }): Promise<Person> =>
  need(await api<Person>(`/users/${id}`, { method: "PATCH", body: change }));
export const resetPassword = async ({ id, password }: { id: string; password: string }): Promise<void> => {
  need(await api<Record<string, never>>(`/users/${id}/reset-password`, { method: "POST", body: { password } }));
};

const fetchChoices = async (): Promise<AccessChoices> => need(await api<AccessChoices>("/users/choices"));
export const useAccessChoices = () => useQuery({ queryKey: [...USERS_KEY, "choices"], queryFn: fetchChoices });

export const usePeople = () => useQuery({ queryKey: USERS_KEY, queryFn: fetchPeople });

function useChanged<A, R>(fn: (arg: A) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => void client.invalidateQueries({ queryKey: USERS_KEY }) });
}

export const useAddPerson = () => useChanged(addPerson);
export const useChangePerson = () => useChanged(changePerson);
export const useResetPassword = () => useChanged(resetPassword);
