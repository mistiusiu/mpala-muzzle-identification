// Typed calls to the Django API (demo/backend/muzzles/views.py). Same origin, CSRF via cookie.

export type Outcome = "detected" | "matched" | "unknown" | "no_muzzle" | "empty";

export interface Candidate {
  animal_id: string;
  similarity: number;
  crop_url: string | null;
}

export interface Attempt {
  id: number;
  kind: "detect" | "identify";
  outcome: Outcome;
  outcome_label: string;
  muzzle_found: boolean;
  box: [number, number, number, number] | null;
  image_size: [number, number] | null;
  detector_conf: number | null;
  photo_url: string | null;
  crop_url: string | null;
  raw_crop_data?: string;
  animal_id: string | null;
  best_animal_id: string | null;
  similarity: number | null;
  threshold: number | null;
  candidates: Candidate[];
  expected_animal_id: string | null;
  correct: boolean | null;
  elapsed_ms: number | null;
  created_at: string;
}

export interface Status {
  ready: boolean;
  cows: number;
  cows_enrolled_live?: number;
  threshold?: number;
  threshold_mode?: string;
  threshold_rule?: string;
  thresholds?: { strict: number; balanced: number };
  enroll_images?: number;
  embedder?: string;
  test_metrics?: { open_set?: Record<string, number>; "rank1@3-shot"?: number };
  samples?: boolean;
  max_upload_mb?: number;
}

export interface Cow {
  animal_id: string;
  name: string;
  source: "seed" | "enrolled";
  source_label: string;
  photos: number;
  crop_url: string | null;
  created_at: string;
}

export interface EnrolResult {
  filename: string;
  muzzle_found: boolean;
  elapsed_ms: number;
  photo_url: string | null;
  crop_url: string | null;
  box: [number, number, number, number] | null;
  image_size: [number, number] | null;
  detector_conf: number | null;
}

export interface EnrolResponse {
  created: boolean;
  cow: Cow | null;
  results: EnrolResult[];
  lookalike: { animal_id: string; similarity: number; threshold: number } | null;
  error?: string;
}

export interface SampleAnimal {
  animal_id: string;
  in_database: boolean;
  photos: string[];
}

/** A photograph chosen for a step: an upload from the device or a photo from the sample library. */
export interface Picked {
  file: File;
  preview: string | null; // null when the browser cannot show the file (HEIC from disk)
  sample?: { animalId: string; name: string };
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body?: unknown,
  ) {
    super(message);
  }
}

function csrf(): string {
  return document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "";
}

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "X-CSRFToken": csrf(), ...(init?.headers ?? {}) },
    credentials: "same-origin",
  });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok && !(res.status === 422 && body)) {
    throw new ApiError((body as { error?: string } | null)?.error ?? `Request failed (${res.status})`, res.status, body);
  }
  return body as T;
}

function form(fields: Record<string, string | File | File[] | undefined>): FormData {
  const fd = new FormData();
  for (const [k, v] of Object.entries(fields)) {
    if (v === undefined) continue;
    if (Array.isArray(v)) v.forEach((f) => fd.append(k, f));
    else fd.append(k, v);
  }
  return fd;
}

export const api = {
  status: () => call<Status>("/api/status/"),
  cows: () => call<{ cows: Cow[] }>("/api/cows/").then((r) => r.cows),
  removeCow: (animalId: string) => call<void>(`/api/cows/${encodeURIComponent(animalId)}/`, { method: "DELETE" }),
  detect: (p: Picked) => call<Attempt>("/api/detect/", { method: "POST", body: form({ photo: p.file }) }),
  identify: (p: Picked) =>
    call<Attempt>("/api/identify/", {
      method: "POST",
      body: form({ photo: p.file, expected_animal_id: p.sample?.animalId }),
    }),
  enrol: (animalId: string, name: string, photos: Picked[]) =>
    call<EnrolResponse>("/api/cows/", {
      method: "POST",
      body: form({ animal_id: animalId, name, photos: photos.map((p) => p.file) }),
    }),
  samples: () => call<{ enabled: boolean; animals: SampleAnimal[] }>("/api/samples/"),
  sampleUrl: (animalId: string, name: string, thumb = false) =>
    `/api/samples/${encodeURIComponent(animalId)}/${encodeURIComponent(name)}${thumb ? "?thumb=1" : ""}`,
};

/** Fetch a library photograph as a File, so it goes through exactly the same upload path. */
export async function pickSample(animalId: string, name: string): Promise<Picked> {
  const res = await fetch(api.sampleUrl(animalId, name));
  if (!res.ok) throw new ApiError(`Could not load ${name}`, res.status);
  const blob = await res.blob();
  return {
    file: new File([blob], name, { type: blob.type }),
    preview: api.sampleUrl(animalId, name, true),
    sample: { animalId, name },
  };
}

export function pickFile(file: File): Picked {
  const showable = /^image\/(jpeg|png|webp|gif)$/.test(file.type);
  return { file, preview: showable ? URL.createObjectURL(file) : null };
}
