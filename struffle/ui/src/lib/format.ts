export const clock = (s: number | null) => (s == null ? "" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`);
export const NAMES: Record<string, string> = { short: "Short", "painting-explainer": "Painting explainer", "neural-episode": "My Series episode" };
export const DEFAULT_CHANNEL: Record<string, string> = { short: "my-channel", "painting-explainer": "my-paintings", "neural-episode": "my-series" };
const COLOURS = ["#7cc4ff", "#ff8fa3", "#7be0a8", "#c7a6ff"]; // one per channel, in channels.toml order
export const channelColour = (names: string[], name: string) => COLOURS[Math.max(0, names.indexOf(name)) % COLOURS.length];
