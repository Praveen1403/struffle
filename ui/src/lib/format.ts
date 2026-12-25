import type { Channel, Job } from "./api";

export const clock = (s: number | null) => (s == null ? "" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`);
export const NAMES: Record<string, string> = { short: "Shorts", landscape: "Landscape", "painting-explainer": "Landscape", episode: "Shorts" };
/** The channel whose `templates` in channels.toml name this kind of video, else the first one. */
export const defaultChannel = (channels: Channel[], template: string) => (channels.find((c) => c.templates.includes(template)) ?? channels[0])?.name ?? "";
export const isWide = (j: Job) => j.template === "landscape" || j.template === "painting-explainer";
export const HERE = Intl.DateTimeFormat().resolvedOptions().timeZone;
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
/** The steps each kind of video goes through, in the order the server reports them. */
export const STAGES: Record<string, string[]> = { short: ["script", "voice", "captions", "visuals", "render"], landscape: ["script", "voice", "captions", "visuals", "render"], "painting-explainer": ["script", "voice", "render"], episode: ["join", "captions", "render"] };
