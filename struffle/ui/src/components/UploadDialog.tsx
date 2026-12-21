import { useEffect, useState } from "react";
import { api, type Channel, type Job } from "@/lib/api";
import { matches, SORTS, when } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Button, Dialog, Input, Label, Notice, Select, Textarea } from "./ui";

const CATEGORIES: [string, string][] = [["1", "Film & Animation"], ["2", "Autos & Vehicles"], ["10", "Music"], ["15", "Pets & Animals"], ["17", "Sports"], ["19", "Travel & Events"], ["20", "Gaming"], ["22", "People & Blogs"], ["23", "Comedy"], ["24", "Entertainment"], ["25", "News & Politics"], ["26", "Howto & Style"], ["27", "Education"], ["28", "Science & Technology"], ["29", "Nonprofits & Activism"]];
const LANGUAGES: [string, string][] = [["en", "English"], ["hi", "Hindi"], ["bn", "Bengali"], ["gu", "Gujarati"], ["kn", "Kannada"], ["ml", "Malayalam"], ["mr", "Marathi"], ["pa", "Punjabi"], ["ta", "Tamil"], ["te", "Telugu"], ["ur", "Urdu"], ["es", "Spanish"], ["fr", "French"]];
const SHOWN = 30;

type Mode = "now" | "later";
type Fields = { title: string; description: string; tags: string; category: string; language: string; kids: boolean };

/** The two yellow buttons. Without a job, the window starts with a video picker. */
export function UploadButtons({ job, jobs = [], skip, channels, onDone }: { job?: Job; jobs?: Job[]; skip?: Set<number | null>; channels: Channel[]; onDone: (message: string) => void }) {
  const [mode, setMode] = useState<Mode | null>(null);
  const off = !!job && job.status !== "done";
  return (
    <>
      <Button variant="primary" disabled={off} onClick={() => setMode("now")}>Upload</Button>
      <Button variant="primary" disabled={off} onClick={() => setMode("later")}>Schedule and upload</Button>
      {mode && <UploadWindow mode={mode} job={job} jobs={jobs} skip={skip} channels={channels} onClose={() => setMode(null)} onDone={onDone} />}
    </>
  );
}

function UploadWindow({ mode, job: given, jobs, skip, channels, onClose, onDone }: { mode: Mode; job?: Job; jobs: Job[]; skip?: Set<number | null>; channels: Channel[]; onClose: () => void; onDone: (m: string) => void }) {
  const [job, setJob] = useState<Job | null>(given ?? null);
  const [find, setFind] = useState("");
  const title = mode === "now" ? "Upload to YouTube" : "Schedule and upload";
  if (job) return <Form key={job.id} mode={mode} job={job} title={title} channels={channels} onBack={given ? undefined : () => setJob(null)} onClose={onClose} onDone={onDone} />;

  const done = jobs.filter((j) => j.status === "done" && !skip?.has(j.id));
  const list = done.filter((j) => matches(j, find)).sort(SORTS.newest);
  return (
    <Dialog wide title={`${title}: pick a video`} onClose={onClose}>
      <Input autoFocus type="search" placeholder="Search by title, channel or type" aria-label="Search videos" value={find} onChange={(e) => setFind(e.target.value)} />
      <div className="max-h-80 space-y-1.5 overflow-y-auto">
        {list.slice(0, SHOWN).map((j) => (
          <button key={j.id} onClick={() => setJob(j)} className="block w-full rounded-lg border border-line bg-raised px-3 py-2 text-left hover:border-accent">
            <span className="line-clamp-1 text-sm">{j.title}</span>
            <span className="text-xs text-muted">{j.channel || "no channel"} · {when(j.created_at)}</span>
          </button>
        ))}
        {!list.length && <p className="text-sm text-muted">{done.length ? "No videos match your search." : "No finished videos yet."}</p>}
      </div>
      {list.length > SHOWN && <p className="text-xs text-muted">Showing {SHOWN} of {list.length}. Search to narrow it down.</p>}
    </Dialog>
  );
}

function Form({ mode, job, title: heading, channels, onBack, onClose, onDone }: { mode: Mode; job: Job; title: string; channels: Channel[]; onBack?: () => void; onClose: () => void; onDone: (m: string) => void }) {
  const { data: post, error: postError } = useApi(() => api.post(job.id), [job.id]);
  const [channel, setChannel] = useState(job.channel);
  const [f, setF] = useState<Fields | null>(null);
  const [visibility, setVisibility] = useState<"private" | "public">("private");
  const [date, setDate] = useState("");
  const [time, setTime] = useState("");
  const [sure, setSure] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const picked = channels.find((c) => c.name === channel);
  const defaults = (name: string) => { const c = channels.find((x) => x.name === name); return { category: c?.category_id ?? "22", language: c?.language ?? "en", kids: c?.made_for_kids ?? false }; };

  useEffect(() => {
    if (post) setF({ title: post.title, description: post.description, tags: post.tags.join(", "), ...defaults(channel) });
  }, [post]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (patch: Partial<Fields>) => { setF((old) => old && { ...old, ...patch }); setSure(false); };
  const pick = (name: string) => { setChannel(name); set(defaults(name)); }; // a channel brings its own category, language and kids setting

  if (!f) return <Dialog wide title={heading} onClose={onClose}>{postError ? <Notice>{postError}</Notice> : <p className="text-sm text-muted">Loading…</p>}</Dialog>;

  const tags = f.tags.split(",").map((t) => t.trim()).filter(Boolean);
  const tagChars = tags.reduce((n, t) => n + t.length + 1, 0);
  const bytes = new TextEncoder().encode(f.description).length;
  const problem = !channel ? "Choose a channel." : !f.title.trim() ? "The title cannot be empty." : f.title.length > 100 ? "The title is over 100 characters." : bytes > 5000 ? "The description is over 5000 bytes." : tagChars > 500 ? "The tags are over 500 characters." : mode === "later" && !(date && time) ? "Pick a date and a time." : "";

  const send = async () => {
    setBusy(true); setError("");
    try {
      const edits = { title: f.title.trim(), description: f.description, tags, category_id: f.category, language: f.language, made_for_kids: f.kids };
      if (mode === "later") {
        await api.schedule(job.id, { channel, edits, publish_at: `${date}T${time}` });
        onDone("Upload started. It shows on the Calendar and goes public at the time you picked.");
      } else {
        await api.schedule(job.id, { channel, edits, now: visibility, confirm: visibility === "public" });
        onDone(visibility === "public" ? "Upload started: it will be public once YouTube has processed it." : "Upload started as private. Publish it in YouTube Studio when you are ready.");
      }
      onClose();
    } catch (e) { setError((e as Error).message); setSure(false); }
    setBusy(false);
  };
  const go = () => (mode === "now" && visibility === "public" ? setSure(true) : send());

  return (
    <Dialog wide title={heading} onClose={onClose}>
      <p className="line-clamp-1 text-sm text-muted">{job.title}</p>
      <Label title="Title" hint={`${f.title.length}/100`}><Input value={f.title} onChange={(e) => set({ title: e.target.value })} /></Label>
      <Label title="Description" hint={`${bytes}/5000 bytes`}><Textarea rows={6} value={f.description} onChange={(e) => set({ description: e.target.value })} /></Label>
      <Label title="Tags" hint={`${tags.length} tags, ${tagChars}/500 characters. Separate with commas.`}><Input value={f.tags} onChange={(e) => set({ tags: e.target.value })} /></Label>
      <div className="grid gap-3 sm:grid-cols-2">
        <Label title="Category"><Select value={f.category} onChange={(e) => set({ category: e.target.value })}>
          {!CATEGORIES.some(([id]) => id === f.category) && <option value={f.category}>Category {f.category}</option>}
          {CATEGORIES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </Select></Label>
        <Label title="Video language"><Select value={f.language} onChange={(e) => set({ language: e.target.value })}>
          {!LANGUAGES.some(([id]) => id === f.language) && <option value={f.language}>{f.language}</option>}
          {LANGUAGES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </Select></Label>
        <Label title="Channel"><Select value={channel} onChange={(e) => pick(e.target.value)}>
          <option value="">Choose a channel</option>
          {channels.map((c) => <option key={c.name} value={c.name}>{c.name}{c.signed_in ? "" : " (not signed in)"}</option>)}
        </Select></Label>
        {mode === "now" && <Label title="Visibility"><Select value={visibility} onChange={(e) => { setVisibility(e.target.value as "private" | "public"); setSure(false); }}>
          <option value="private">Private (publish later in Studio)</option><option value="public">Public (anyone can watch)</option>
        </Select></Label>}
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={f.kids} onChange={(e) => set({ kids: e.target.checked })} />
        <span>Made for kids<span className="block text-xs text-muted">YouTube requires this answer. Tick it only if the video is made for children.</span></span>
      </label>
      {mode === "later" && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Label title="Date"><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Label>
          <Label title="Time" hint={picked ? `In ${picked.timezone}. At least 15 minutes from now.` : "Choose a channel to see its timezone."}><Input type="time" value={time} onChange={(e) => setTime(e.target.value)} /></Label>
          <p className="text-xs text-muted sm:col-span-2">It uploads now as private. YouTube makes it public at that time.</p>
        </div>
      )}
      {sure && <Notice>Make it public on {channel} right now? Anyone can watch it as soon as YouTube finishes processing.</Notice>}
      <Notice>{error}</Notice>
      <div className="flex flex-wrap items-center justify-end gap-2">
        {onBack && <Button variant="ghost" className="mr-auto" onClick={onBack}>← Pick another video</Button>}
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        {sure ? <Button variant="danger" disabled={busy} onClick={send}>{busy ? "Starting…" : "Yes, make it public"}</Button>
          : <Button variant="primary" disabled={!!problem || busy} title={problem} onClick={go}>{busy ? "Starting…" : mode === "now" ? "Upload" : "Schedule and upload"}</Button>}
      </div>
    </Dialog>
  );
}
