import { Copy, FolderOpen, Trash2 } from "lucide-react";
import { useState } from "react";
import { ScheduleDialog } from "@/components/ScheduleDialog";
import { Button, Card, Input, Notice, Select, StatusBadge } from "@/components/ui";
import { api, type Channel, type Job } from "@/lib/api";
import { channelColour, clock, NAMES } from "@/lib/format";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";

const copy = (text: string) => navigator.clipboard.writeText(text);
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }); // created_at is local time without an offset
const SORTS = {
  newest: (a: Job, b: Job) => b.created_at.localeCompare(a.created_at) || b.id - a.id,
  oldest: (a: Job, b: Job) => a.created_at.localeCompare(b.created_at) || a.id - b.id,
  title: (a: Job, b: Job) => a.title.localeCompare(b.title),
  longest: (a: Job, b: Job) => (b.duration_s ?? -1) - (a.duration_s ?? -1),
};

function CopyRow({ label, text, children }: { label: string; text: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between"><h3 className="text-sm font-medium text-muted">{label}</h3>
        <button onClick={() => copy(text)} className="flex items-center gap-1 text-xs text-muted hover:text-white"><Copy size={13} /> Copy</button></div>
      {children}
    </div>
  );
}

function Detail({ id, channels, onChanged }: { id: number; channels: Channel[]; onChanged: () => void }) {
  const { data: job, reload } = useApi(() => api.job(id), [id], 3000);
  const { data: post, error: postError } = useApi(() => api.post(id), [id, job?.status]);
  const [dialog, setDialog] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  if (!job) return <Card className="text-sm text-muted">Loading…</Card>;

  const act = async (fn: () => Promise<unknown>, done = "") => {
    setError(""); setNote("");
    try { await fn(); setNote(done); reload(); onChanged(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(280px,380px)_1fr]">
      <Card className="h-fit space-y-4">
        <Button variant="ghost" className="-ml-2 px-2" onClick={() => go("library")}>← All videos</Button>
        {job.video ? <video key={job.video} src={job.video} poster={job.poster ?? undefined} controls className="w-full rounded-lg" /> : <p className="text-sm text-muted">No video file yet ({job.status}).</p>}
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" disabled={job.status !== "done"} onClick={() => setDialog(true)}>Upload to YouTube</Button>
          <Button disabled={job.imported || !["done", "failed"].includes(job.status)} title={job.imported ? "Made outside the app, so its inputs are unknown" : ""}
            onClick={() => act(async () => { await api.rerender(id); go("create", { job: id }); })}>Rerender</Button>
          <Button onClick={() => act(() => api.openFolder(id))}><FolderOpen size={15} /> Open folder</Button>
          {job.status === "queued" && <Button variant="danger" onClick={() => act(async () => { await api.deleteJob(id); go("library"); })}><Trash2 size={15} /> Delete</Button>}
        </div>
        <Notice>{error}</Notice><Notice tone="info">{note}</Notice>
        {job.status === "failed" && <Notice>{job.error}</Notice>}
        <p className="text-xs text-muted">{NAMES[job.template]} · {job.channel || "no channel"} {job.duration_s ? `· ${clock(job.duration_s)}` : ""} · {job.job_dir}</p>
      </Card>
      <Card className="space-y-5">
        {post ? (<>
          <CopyRow label="Title" text={post.title}><p className="text-lg font-semibold">{post.title}</p></CopyRow>
          <CopyRow label="Description" text={post.description}><p className="whitespace-pre-wrap text-sm">{post.description}</p></CopyRow>
          <CopyRow label="Tags" text={post.tags.join(", ")}><div className="flex flex-wrap gap-1.5">{post.tags.map((t) => <span key={t} className="rounded-full bg-raised px-2.5 py-0.5 text-xs">{t}</span>)}</div></CopyRow>
          {post.facts.length > 0 && (
            <div className="space-y-1.5 rounded-lg border border-accent/40 p-4">
              <h3 className="text-sm font-medium text-accent">Check these facts before publishing</h3>
              <ul className="list-disc space-y-1 pl-5 text-sm">{post.facts.map((f) => <li key={f}>{f}</li>)}</ul>
            </div>
          )}
        </>) : <p className="text-sm text-muted">{postError || "The title and description are written when the video finishes."}</p>}
      </Card>
      {dialog && <ScheduleDialog job={job} channels={channels} onClose={() => setDialog(false)} onDone={(m) => { setNote(m); onChanged(); }} />}
    </div>
  );
}

export function Library({ jobId }: { jobId: number | null }) {
  const { data: jobs, error, reload } = useApi(api.jobs, [], 3000);
  const { data: channels } = useApi(api.channels);
  const [status, setStatus] = useState("");
  const [channel, setChannel] = useState("");
  const [find, setFind] = useState("");
  const [sort, setSort] = useState<keyof typeof SORTS>("newest");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [note, setNote] = useState("");
  const names = channels?.map((c) => c.name) ?? [];

  if (jobId) return <Detail id={jobId} channels={channels ?? []} onChanged={reload} />;
  const q = find.trim().toLowerCase();
  const shown = (jobs ?? [])
    .filter((j) => (!status || j.status === status) && (!channel || j.channel === channel))
    .filter((j) => !q || `${j.title} ${j.channel} ${NAMES[j.template] ?? j.template}`.toLowerCase().includes(q))
    .filter((j) => (!from || j.created_at.slice(0, 10) >= from) && (!to || j.created_at.slice(0, 10) <= to))
    .sort(SORTS[sort]);
  const importOld = async () => {
    try { const r = await api.importOld(); setNote(r.added ? `Added ${r.added} older videos.` : "No new older videos found."); reload(); } catch (e) { setNote((e as Error).message); }
  };
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="mr-auto text-xl font-semibold">Library</h1>
        <Button onClick={importOld}>Import old videos</Button>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <Input className="w-64" type="search" placeholder="Search title, channel, type" aria-label="Search" value={find} onChange={(e) => setFind(e.target.value)} />
        <Select className="w-44" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as keyof typeof SORTS)}>
          <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="title">Title A to Z</option><option value="longest">Longest first</option>
        </Select>
        <Select className="w-40" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{["queued", "running", "done", "failed"].map((s) => <option key={s}>{s}</option>)}</Select>
        <Select className="w-44" value={channel} onChange={(e) => setChannel(e.target.value)}><option value="">All channels</option>{names.map((n) => <option key={n}>{n}</option>)}</Select>
        <label className="flex items-center gap-2 text-sm text-muted">From <Input className="w-40" type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="flex items-center gap-2 text-sm text-muted">To <Input className="w-40" type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label>
        {(find || status || channel || from || to) && <Button variant="ghost" onClick={() => { setFind(""); setStatus(""); setChannel(""); setFrom(""); setTo(""); }}>Clear</Button>}
      </div>
      <Notice>{error}</Notice><Notice tone="info">{note}</Notice>
      {jobs && !shown.length && <p className="text-sm text-muted">{jobs.length ? "No videos match. Try clearing the search or filters." : "Nothing here yet. Make a video, or import the ones you made in the terminal."}</p>}
      {jobs && shown.length > 0 && <p className="text-xs text-muted">{shown.length} of {jobs.length} videos</p>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2lg:grid-cols-4">
        {shown.map((j: Job) => (
          <button key={j.id} onClick={() => go("library", { job: j.id })} className="overflow-hidden rounded-xl border border-line bg-panel text-left transition hover:border-muted">
            <div className="flex aspect-video items-center justify-center bg-raised">
              {j.poster ? <img src={j.poster} alt="" loading="lazy" className="h-full w-full object-cover" /> : <span className="text-xs text-muted">{j.status === "running" ? `${j.stage ?? "starting"} ${j.pct}%` : j.status}</span>}
            </div>
            <div className="space-y-2 p-4">
              <p className="line-clamp-2 text-sm font-medium">{j.title}</p>
              <p className="text-xs text-muted">{when(j.created_at)}</p>
              <div className="flex items-center gap-2 text-xs text-muted">
                <StatusBadge status={j.status} />
                {j.channel && <span className="flex items-center gap-1"><i className="inline-block size-2 rounded-full" style={{ background: channelColour(names, j.channel) }} />{j.channel}</span>}
                {j.duration_s ? <span className="ml-auto">{clock(j.duration_s)}</span> : null}
              </div>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
