import { Copy, Download, ExternalLink, FolderOpen, RotateCcw, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Poster } from "@/components/Poster";
import { UploadButtons } from "@/components/UploadDialog";
import { Badge, Button, Card, cn, Input, Notice, PageTitle, Select } from "@/components/ui";
import { api, type Channel, type Job } from "@/lib/api";
import { channelColour, clock, isWide, matches, NAMES, SORTS, when } from "@/lib/format";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";
import { useSaved } from "@/lib/useSaved";

function CopyRow({ label, text, children }: { label: string; text: string; children: React.ReactNode }) {
  const copy = () => navigator.clipboard.writeText(text).then(() => toast.success(`${label} copied`), () => toast.error("Your browser blocked copying"));
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between"><h2 className="text-sm text-muted">{label}</h2>
        <button onClick={copy} aria-label={`Copy ${label.toLowerCase()}`} className="flex cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-muted transition hover:bg-raised hover:text-text"><Copy size={13} /> Copy</button></div>
      {children}
    </div>
  );
}

function Detail({ id, channels, onChanged }: { id: number; channels: Channel[]; onChanged: () => void }) {
  const { data: job, error: jobError, reload } = useApi(() => api.job(id), [id], 3000);
  const { data: post, error: postError } = useApi(() => api.post(id), [id, job?.status]);
  const [error, setError] = useState("");
  if (!job) return jobError ? <Notice>{jobError}</Notice> : <p className="text-sm text-muted">Loading…</p>;

  const act = async (fn: () => Promise<unknown>) => {
    setError("");
    try { await fn(); reload(); onChanged(); } catch (e) { setError((e as Error).message); }
  };
  const wide = isWide(job);
  return (
    <div className="space-y-6">
      <Button variant="ghost" className="-ml-3" onClick={() => go("library")}>← All videos</Button>
      <div className={cn("grid items-start gap-8", wide ? "xl:grid-cols-[1.4fr_1fr]" : "lg:grid-cols-[380px_1fr]")}>
        <div className={cn("mx-auto w-full overflow-hidden rounded-3xl bg-black shadow-pop ring-1 ring-line lg:sticky lg:top-9", wide ? "aspect-video" : "aspect-[9/16] max-w-[380px]")}>
          {job.video ? <video key={job.video} src={job.video} poster={job.poster ?? undefined} controls className="size-full" /> : <p className="grid size-full place-items-center text-sm text-muted">No video file yet ({job.status}).</p>}
        </div>
        <div className="space-y-6">
          <div><p className="mb-1.5 text-sm text-muted">{NAMES[job.template]} · {job.channel || "no channel"}{job.duration_s ? ` · ${clock(job.duration_s)}` : ""} · {when(job.created_at)}</p>
            <h1 className="text-3xl font-semibold">{job.title}</h1>
            {job.youtube && <a href={job.youtube} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1.5 text-sm text-accent hover:underline">On YouTube <ExternalLink size={13} /></a>}</div>
          <div className="flex flex-wrap gap-2">
            <UploadButtons job={job} channels={channels} onDone={(m) => { toast.success(m); reload(); onChanged(); }} />
            <Button disabled={job.imported || !["done", "failed"].includes(job.status)} title={job.imported ? "Made outside the app, so its inputs are unknown" : ""}
              onClick={() => act(async () => { await api.rerender(id); go("create", { job: id }); })}><RotateCcw size={15} /> Rerender</Button>
            <Button onClick={() => act(() => api.openFolder(id))}><FolderOpen size={15} /> Open folder</Button>
            {job.status === "queued" && <Button variant="danger" onClick={() => act(async () => { await api.deleteJob(id); go("library"); })}><Trash2 size={15} /> Delete</Button>}
          </div>
          <Notice>{error}</Notice>
          {job.status === "failed" && <Notice>{job.error}</Notice>}
          {post && post.facts.length > 0 && (
            <div className="space-y-2 rounded-2xl border border-accent/40 bg-accent/5 p-5">
              <h2 className="text-sm font-semibold text-accent">Check these facts before publishing</h2>
              <ul className="list-disc space-y-1 pl-5 text-sm">{post.facts.map((f) => <li key={f}>{f}</li>)}</ul>
            </div>
          )}
          <Card className="space-y-5">
            {post ? (<>
              <CopyRow label="Title" text={post.title}><p className="text-lg font-semibold">{post.title}</p></CopyRow>
              <CopyRow label="Description" text={post.description}><p className="max-w-prose text-sm leading-relaxed break-words whitespace-pre-wrap">{post.description}</p></CopyRow>
              <CopyRow label="Tags" text={post.tags.join(", ")}><div className="flex flex-wrap gap-1.5">{post.tags.map((t) => <Badge key={t}>{t}</Badge>)}</div></CopyRow>
            </>) : <p className="text-sm text-muted">{postError || "The title and description are written when the video finishes."}</p>}
          </Card>
          {job.job_dir && <p className="text-xs break-all text-muted">{job.job_dir}</p>}
        </div>
      </div>
    </div>
  );
}

const NO_FILTERS = { status: "", channel: "", find: "", sort: "newest", from: "", to: "" };
const byFolder = (a: Job, b: Job) => (a.to_post ?? "").localeCompare(b.to_post ?? "", undefined, { numeric: true });

export function Library({ jobId }: { jobId: number | null }) {
  const { data: jobs, error, reload } = useApi(api.jobs, [], 3000);
  const { data: channels } = useApi(api.channels);
  const [filters, set] = useSaved("library", NO_FILTERS);
  const { status, channel, find, sort, from, to } = filters;
  const setStatus = (v: string) => set({ status: v, sort: v === "to-post" ? "folder" : sort === "folder" ? "newest" : sort }); // the picks start in the order of their file names
  const names = channels?.map((c) => c.name) ?? [];
  useEffect(() => { // also finds videos uploaded by hand or made public in Studio
    api.findPosted().then((r) => { if (r.errors.length) toast.error(`Could not check YouTube for: ${r.errors.join("; ")}`); if (r.added) reload(); }, (e) => toast.error((e as Error).message));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (jobId) return <Detail id={jobId} channels={channels ?? []} onChanged={reload} />;
  const shown = (jobs ?? [])
    .filter((j) => (!status || (status === "to-post" ? !!j.to_post : status === "posted" ? !!j.youtube : status === "unposted" ? j.status === "done" && !j.youtube : j.status === status)) && (!channel || j.channel === channel))
    .filter((j) => matches(j, find))
    .filter((j) => (!from || j.created_at.slice(0, 10) >= from) && (!to || j.created_at.slice(0, 10) <= to))
    .sort(sort === "folder" ? byFolder : SORTS[sort as keyof typeof SORTS] ?? SORTS.newest);
  const importOld = async () => {
    try { const r = await api.importOld(); toast.success(r.added ? `Added ${r.added} older videos.` : "No new older videos found."); reload(); } catch (e) { toast.error((e as Error).message); }
  };
  return (
    <div className="space-y-6">
      <PageTitle title="Library" sub={jobs && (shown.length === jobs.length ? `${jobs.length} videos` : `${shown.length} of ${jobs.length} videos`)}>
        <Button onClick={importOld}><Download size={15} /> Import old videos</Button>
      </PageTitle>
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full sm:w-60"><Search size={15} className="absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" />
          <Input className="pl-9.5" type="search" placeholder="Search title, channel, type" aria-label="Search" value={find} onChange={(e) => set({ find: e.target.value })} /></div>
        <Select className="w-40" aria-label="Sort" value={sort} onChange={(v) => set({ sort: v })} options={[...(status === "to-post" ? [["folder", "Folder order"] as [string, string]] : []), ["newest", "Newest first"], ["oldest", "Oldest first"], ["title", "Title A to Z"], ["longest", "Longest first"]]} />
        <Select className="w-35" aria-label="Status" value={status} onChange={setStatus} options={[["", "All statuses"], ["queued", "Queued"], ["running", "Running"], ["done", "Done"], ["failed", "Failed"], ["to-post", "To post"], ["posted", "On YouTube"], ["unposted", "Not on YouTube"]]} />
        <Select className="w-40" aria-label="Channel" value={channel} onChange={(v) => set({ channel: v })} options={[["", "All channels"], ...names.map((n): [string, string] => [n, n])]} />
        <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm text-muted">From <Input className="w-36 px-2.5" type="date" value={from} max={to || undefined} onChange={(e) => set({ from: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm text-muted">to <Input className="w-36 px-2.5" type="date" value={to} min={from || undefined} onChange={(e) => set({ to: e.target.value })} /></label>
        </div>
        {(find || status || channel || from || to) && <Button variant="ghost" onClick={() => set({ ...NO_FILTERS, sort: sort === "folder" ? "newest" : sort })}>Clear</Button>}
      </div>
      <Notice>{error}</Notice>
      {jobs && !shown.length && <p className="py-16 text-center text-sm text-muted">{jobs.length ? "No videos match. Try clearing the search or filters." : "Nothing here yet. Make a video, or import the ones you made in the terminal."}</p>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
        {shown.map((j) => <Poster key={j.id} job={j} colour={channelColour(names, j.channel)} />)}
      </div>
    </div>
  );
}
