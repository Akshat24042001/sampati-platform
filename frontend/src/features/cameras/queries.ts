"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiResult } from "@/lib/api";
import type { Camera, CameraCreate, CameraTest, CameraTestRequest, CameraUpdate, FoundCamera } from "./types";

export const CAMERAS_KEY = ["cameras"] as const;
export const TEST_PATH = "/cameras/test";

export class ApiFailure extends Error {}

function need<T>(result: ApiResult<T>): T {
  if (!result.ok) throw new ApiFailure(result.error);
  return result.data;
}

export async function fetchCameras(): Promise<Camera[]> {
  return need(await api<Camera[]>("/cameras"));
}

export async function createCamera(body: CameraCreate): Promise<Camera> {
  return need(await api<Camera>("/cameras", { method: "POST", body }));
}

export async function updateCamera(id: string, body: CameraUpdate): Promise<Camera> {
  return need(await api<Camera>(`/cameras/${id}`, { method: "PATCH", body }));
}

export async function switchCamera(id: string, on: boolean, privacyConfirmed: boolean): Promise<Camera> {
  const path = `/cameras/${id}/${on ? "enable" : "disable"}`;
  return need(await api<Camera>(path, { method: "POST", body: on ? { privacy_confirmed: privacyConfirmed } : undefined }));
}

export async function deleteCamera(id: string): Promise<void> {
  const result = await api<null>(`/cameras/${id}`, { method: "DELETE" });
  // A success carries no data, so only a real failure is an error.
  if (!result.ok && (result.status >= 400 || result.status === 0)) throw new ApiFailure(result.error);
}

export function useDeleteCamera() {
  const client = useQueryClient();
  return useMutation({ mutationFn: deleteCamera, onSuccess: () => client.invalidateQueries({ queryKey: CAMERAS_KEY }) });
}

/** One click, one connection attempt. Failures come back as data, not as an error. */
export async function runTest(body: CameraTestRequest): Promise<ApiResult<CameraTest>> {
  return api<CameraTest>(TEST_PATH, { method: "POST", body });
}

/** Looks for cameras on this computer's network. Only runs on a click. */
export function useFindCameras() {
  return useMutation({ mutationFn: async () => need(await api<FoundCamera[]>("/cameras/find", { method: "POST" })) });
}

export function useCameras() {
  return useQuery({ queryKey: CAMERAS_KEY, queryFn: fetchCameras });
}

export function useSwitchCamera() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; on: boolean }) => switchCamera(v.id, v.on, v.on),
    onSuccess: () => client.invalidateQueries({ queryKey: CAMERAS_KEY }),
  });
}

export function useSaveCamera() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string | null; create: CameraCreate; update: CameraUpdate }) =>
      v.id === null ? createCamera(v.create) : updateCamera(v.id, v.update),
    onSuccess: () => client.invalidateQueries({ queryKey: CAMERAS_KEY }),
  });
}
