/** Typed calls to the Struffle API. Errors carry the server's own message. */

export type Input = { type: "text" | "choice" | "number" | "file" | "images" | "clips"; required?: boolean; min?: number; max?: number; default?: string | number; options?: string[]; help?: string };
export type Template = { name: string; aspect: string; composition: string; length_s: [number, number]; voice: string | null; captions: string; script_file: string | null; inputs: Record<string, Input> };
export type Job = {
  id: number; template: string; channel: string; params: Record<string, unknown>; status: "queued" | "running" | "done" | "failed";
  stage: string | null; pct: number; job_dir: string | null; error: string | null; duration_s: number | null; created_at: string; updated_at: string;
  video: string | null; poster: string | null; thumbnail: string | null; title: string; imported: boolean;
  youtube: string | null; // the public video, if it is posted
  to_post: string | null; // its file name in library/_to-post, posted or not
};
export type Upload = { id: number; job_id: number | null; job_dir: string; channel: string; video_id: string | null; publish_at: string; mode: "scheduled" | "private" | "public"; status: "uploading" | "scheduled" | "published" | "failed"; error: string | null; studio_url: string | null };
export type Channel = { name: string; handle: string; timezone: string; category_id: string; made_for_kids: boolean; language: string; slots: string[]; templates: string[]; signed_in: boolean; auth: { running: boolean; error: string | null } };
export type Edits = { title?: string; description?: string; tags?: string[]; category_id?: string; language?: string; made_for_kids?: boolean };
export type SyncResult = { changed: string[]; errors: string[] };
export type Post = { title: string; description: string; tags: string[]; facts: string[] };
export type Script = { title?: string; hook?: string; lines: { text: string }[] };
export type Provider = { name: string; label: string; needs_key: boolean; has_key: boolean; model: string; address: string; own_address: boolean; installed: boolean };
export type Check = { id: string; label: string; ok: boolean; needed: boolean; fix: string };
export type Settings = { provider: string; providers: Provider[]; pexels: boolean; channel: { name: string; handle: string; about: string }; checks: Check[]; voices: Record<string, string[]> };
/** Keys go in here and never come back: Settings only says whether one is saved. */
export type NewSettings = { provider?: string; model?: string; address?: string; key?: string; pexels_key?: string; channel_name?: string; channel_handle?: string; channel_about?: string };
export type Candidate = { video_id: string; query: string; title: string; url: string; owner: string; views_per_day: number; rights: "claimed" | "standard" | "cc-by"; verdict: "remake" | "skip" | null; reason: string | null; topic: string | null; added: boolean };
export type OwnVideo = { id: string; title: string; views: number; views_per_day: number; averageViewPercentage: number | null };
export type Ranked = { best: OwnVideo[]; worst: OwnVideo[] };
export type Strategy = { start: string; end: string; shorts: Ranked; long: Ranked; pattern: string; topics: string[] };
export type Model = { id: string; vision: boolean | null };

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(path, init);
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* keep the status text */ }
    throw new Error(msg);
  }
  return r.json();
}
const send = <T,>(method: string, path: string, body?: unknown) =>
  req<T>(path, { method, ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });

export const api = {
  templates: () => req<Template[]>("/templates"),
  channels: () => req<Channel[]>("/channels"),
  settings: () => req<Settings>("/settings"),
  saveSettings: (body: NewSettings) => send<Settings>("PUT", "/settings", body),
  models: (provider: string) => req<Model[]>(`/ai/models?provider=${provider}`),
  testAI: () => send<{ provider: string; model: string }>("POST", "/ai/test"),
  jobs: () => req<Job[]>("/jobs"),
  job: (id: number) => req<Job>(`/jobs/${id}`),
  addJob: (template: string, channel: string, params: Record<string, unknown>) => send<Job>("POST", "/jobs", { template, channel, params }),
  deleteJob: (id: number) => send<unknown>("DELETE", `/jobs/${id}`),
  rerender: (id: number) => send<Job>("POST", `/jobs/${id}/rerender`),
  script: (id: number) => req<Script>(`/jobs/${id}/script`),
  saveScript: (id: number, lines: string[]) => send<Script>("PUT", `/jobs/${id}/script`, { lines }),
  post: (id: number) => req<Post>(`/jobs/${id}/post`),
  look: (id: number, style: string) => req<Record<string, any>>(`/jobs/${id}/look?style=${encodeURIComponent(style)}`),
  setThumbnail: (id: number, body: { path: string } | { second: number }) => send<Job>("PUT", `/jobs/${id}/thumbnail`, body),
  removeThumbnail: (id: number) => send<Job>("DELETE", `/jobs/${id}/thumbnail`), // YouTube picks one; the old file is kept in library/_previous
  openFolder: (id: number) => send<unknown>("POST", `/jobs/${id}/open`),
  importOld: () => send<{ added: number }>("POST", "/jobs/import"),
  schedule: (id: number, body: { channel?: string; publish_at?: string; now?: "private" | "public"; confirm?: boolean; edits?: Edits }) => send<Upload>("POST", `/jobs/${id}/schedule`, body),
  findPosted: () => send<{ added: number; errors: string[] }>("POST", "/jobs/posted"),
  syncSchedule: () => send<SyncResult>("POST", "/schedule/sync"),
  moveUpload: (id: number, publish_at: string) => send<Upload>("PATCH", `/schedule/${id}`, { publish_at }),
  sendThumbnail: (id: number) => send<Upload>("POST", `/schedule/${id}/thumbnail`), // the one saved with setThumbnail
  cancelUpload: (id: number) => send<Upload>("DELETE", `/schedule/${id}`), // takes it off the schedule; the video stays private on YouTube
  uploads: (from: string, to?: string) => req<Upload[]>(`/schedule?from=${from}${to ? `&to=${to}` : ""}`),
  ideas: () => req<{ topics: string[] }>("/ideas"),
  generateIdeas: (n: number, theme: string) => send<{ added: number }>("POST", "/ideas/generate", { n, theme }),
  scout: (channel: string, query: string) => send<{ found: number; problem: string | null }>("POST", "/scout", { channel, query }),
  candidates: (channel: string) => req<Candidate[]>(`/candidates?channel=${channel}`),
  approve: (channel: string, video_id: string) => send<{ added: boolean; topic: string }>("POST", `/candidates/${video_id}/approve`, { channel }),
  ideasFromChannel: (channel: string) => send<Strategy>("POST", "/ideas/from-channel", { channel }),
  connect: (channel: string) => send<unknown>("POST", `/channels/${channel}/auth`),
  async upload(file: File): Promise<string> {
    const r = await req<{ path: string }>(`/uploads?name=${encodeURIComponent(file.name)}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
    return r.path;
  },
};
