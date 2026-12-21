import type { Job } from "./api";

export const clock = (s: number | null) => (s == null ? "" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`);
export const NAMES: Record<string, string> = { short: "Short", "painting-explainer": "Painting explainer", "neural-episode": "My Series episode" };
export const DEFAULT_CHANNEL: Record<string, string> = { short: "my-channel", "painting-explainer": "my-paintings", "neural-episode": "my-series" };
const COLOURS = ["#7cc4ff", "#ff8fa3", "#7be0a8", "#c7a6ff"]; // one per channel, in channels.toml order
export const channelColour = (names: string[], name: string) => COLOURS[Math.max(0, names.indexOf(name)) % COLOURS.length];
export const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }); // created_at is local time without an offset
export const SORTS = {
  newest: (a: Job, b: Job) => b.created_at.localeCompare(a.created_at) || b.id - a.id,
  oldest: (a: Job, b: Job) => a.created_at.localeCompare(b.created_at) || a.id - b.id,
  title: (a: Job, b: Job) => a.title.localeCompare(b.title),
  longest: (a: Job, b: Job) => (b.duration_s ?? -1) - (a.duration_s ?? -1),
};
export const matches = (j: Job, text: string) => !text.trim() || `${j.title} ${j.channel} ${NAMES[j.template] ?? j.template}`.toLowerCase().includes(text.trim().toLowerCase());
