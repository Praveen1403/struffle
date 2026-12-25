import { ChevronLeft, ChevronRight, ExternalLink, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { UploadButtons } from "@/components/UploadDialog";
import { DateTimePicker } from "@/components/DateTimePicker";
import { saveThumbnail, ThumbnailPicker, type Thumb } from "@/components/ThumbnailPicker";
import { Button, cn, Dialog, Notice, PageTitle, Segmented } from "@/components/ui";
import { api, type Upload } from "@/lib/api";
import { addDays, localParts, monthGrid, shiftMonth, today, weekDays } from "@/lib/calendar";
import { channelColour, HERE } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const label = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/** Only what YouTube is holding for a publish time. "Refresh from YouTube" (and opening this page) re-checks it. */
export function Calendar() {
  const { data: channels } = useApi(api.channels);
  const { data: jobs, reload: reloadJobs } = useApi(api.jobs);
  const { data: uploads, reload: reloadUploads } = useApi(() => api.uploads("2000-01-01"), [], 3000);
  const [view, setView] = useState<"week" | "month">("week");
  const tzOf = (c: string) => channels?.find((x) => x.name === c)?.timezone ?? HERE;
  const [anchor, setAnchor] = useState(() => today(HERE));
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const [dragged, setDragged] = useState<{ upload: Upload; time: string } | null>(null);
  const [edit, setEdit] = useState<{ upload: Upload; date: string; time: string; was: string; thumb: Thumb } | null>(null);
  const [cancel, setCancel] = useState<Upload | null>(null);
  const [busy, setBusy] = useState(false);
  const names = channels?.map((c) => c.name) ?? [];

  const waiting = (uploads ?? []).filter((u) => u.mode === "scheduled" && (u.status === "scheduled" || u.status === "uploading"));
  const failed = (uploads ?? []).filter((u) => u.status === "failed");
  const placed = useMemo(() => { // by channel-local day
    const by: Record<string, { upload: Upload; time: string }[]> = {};
    for (const u of waiting) {
      const { day, time } = localParts(u.publish_at, tzOf(u.channel));
      (by[day] ??= []).push({ upload: u, time });
    }
    return by;
  }, [uploads, channels]); // eslint-disable-line react-hooks/exhaustive-deps
  const jobOf = (u: Upload) => jobs?.find((j) => j.id === u.job_id || j.job_dir === u.job_dir);
  const titleOf = (u: Upload) => jobOf(u)?.title ?? u.job_dir.split("/").pop() ?? "";
  const everUploaded = new Set((uploads ?? []).filter((u) => u.status !== "failed").map((u) => u.job_id));

  const check = async () => {
    setChecking(true); setError("");
    try {
      const r = await api.syncSchedule();
      if (r.errors.length) setError(`Could not check YouTube for: ${r.errors.join("; ")}`);
      if (r.changed.length) toast(`Updated from YouTube: ${r.changed.join("; ")}`);
      reloadUploads();
    } catch (e) { setError((e as Error).message); }
    setChecking(false);
  };
  useEffect(() => { check(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setError(""), [!edit, !cancel]); // eslint-disable-line react-hooks/exhaustive-deps -- an error belongs to the window it came from

  const change = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true); setError("");
    try { await fn(); toast.success(done); setEdit(null); setCancel(null); reloadUploads(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  const move = (u: Upload, date: string, time: string) => change(() => api.moveUpload(u.id, `${date}T${time}`), `Moved to ${label(date)} at ${time}. YouTube has the new time.`);
  const save = () => change(async () => {
    const { upload: u, date, time, was, thumb } = edit!, job = jobOf(u);
    if (job && (await saveThumbnail(job, thumb))) {
      await api.sendThumbnail(u.id);
      setEdit({ ...edit!, thumb: { kind: "keep" } }); // if the time fails next, trying again does not send it twice
      reloadJobs();
    }
    if (`${date}T${time}` !== was) await api.moveUpload(u.id, `${date}T${time}`);
  }, "Saved on YouTube.");
  const drop = (day: string) => {
    const d = dragged; setDragged(null);
    if (d && localParts(d.upload.publish_at, tzOf(d.upload.channel)).day !== day) move(d.upload, day, d.time);
  };

  const days = view === "week" ? [weekDays(anchor)] : monthGrid(anchor);
  const step = (n: number) => setAnchor(view === "week" ? addDays(anchor, 7 * n) : shiftMonth(anchor, n));
  const compact = view === "month";
  const now = today(HERE);
  const icon = "cursor-pointer rounded-md p-1 text-muted transition hover:bg-white/10 hover:text-text";

  return (
    <div className="space-y-6">
      <PageTitle title="Calendar" sub={waiting.length ? `${waiting.length} video${waiting.length > 1 ? "s" : ""} waiting on YouTube` : "Nothing is scheduled on YouTube"}>
        <Button onClick={check} disabled={checking}><RefreshCw size={15} className={checking ? "animate-spin" : ""} /> {checking ? "Checking YouTube…" : "Refresh from YouTube"}</Button>
        <UploadButtons jobs={jobs ?? []} skip={everUploaded} channels={channels ?? []} onDone={(m) => { toast.success(m); reloadUploads(); reloadJobs(); }} />
      </PageTitle>

      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-lg font-semibold whitespace-nowrap">{view === "week" ? `${label(weekDays(anchor)[0])} – ${label(weekDays(anchor)[6])}` : new Date(`${anchor}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</h2>
          <Button className="px-2.5" onClick={() => step(-1)} aria-label="Previous"><ChevronLeft size={16} /></Button>
          <Button onClick={() => setAnchor(now)}>Today</Button>
          <Button className="px-2.5" onClick={() => step(1)} aria-label="Next"><ChevronRight size={16} /></Button>
          <Segmented label="View" value={view} onChange={(v) => setView(v as "week" | "month")} options={[["week", "Week"], ["month", "Month"]]} />
        </div>
        {!edit && !cancel && <Notice>{error}</Notice>}
        {failed.length > 0 && <Notice>{failed.length} upload{failed.length > 1 ? "s" : ""} failed and {failed.length > 1 ? "are" : "is"} not on YouTube: {titleOf(failed[0])}{failed[0].error ? ` (${failed[0].error})` : ""}</Notice>}
        <div className="overflow-x-auto rounded-2xl border border-line shadow-card">
          <div className="grid min-w-[840px] grid-cols-7 gap-px bg-line">
            {DAY_NAMES.map((d) => <div key={d} className="bg-panel px-3 py-2 text-xs text-muted">{d}</div>)}
            {days.flat().map((day) => (
              <div key={day} onDragOver={(e) => dragged && e.preventDefault()} onDrop={() => drop(day)}
                className={cn("min-w-0 space-y-1.5 bg-panel p-2 transition-colors", compact ? "min-h-28" : "min-h-80", dragged && "bg-raised hover:bg-accent/10", compact && day.slice(0, 7) !== anchor.slice(0, 7) && "bg-bg [&>*]:opacity-50")}>
                <p className={cn("num inline-block rounded-full px-1.5 text-xs text-muted", day === now && "bg-accent font-semibold text-black")}>{label(day)}</p>
                {(placed[day] ?? []).map(({ upload: u, time }) => {
                  const ready = u.status === "scheduled";
                  const poster = jobOf(u)?.poster;
                  return (
                    <div key={u.id} title={titleOf(u)} draggable={ready} onDragStart={() => ready && setDragged({ upload: u, time })} onDragEnd={() => setDragged(null)}
                      className={cn("overflow-hidden rounded-xl border-l-3 bg-raised text-xs shadow-card transition hover:brightness-110", ready && "cursor-grab active:cursor-grabbing")} style={{ borderColor: channelColour(names, u.channel) }}>
                      {!compact && poster && <img src={poster} alt="" draggable={false} className="aspect-video w-full object-cover" />}
                      <div className="space-y-1 p-2">
                        <div className="flex flex-wrap items-center gap-x-1.5"><span className="num text-sm font-semibold">{time}</span>{!ready && <span className="text-accent">{u.status}</span>}
                          <span className="-mr-1 ml-auto flex items-center">
                            {ready && <button className={icon} aria-label="Change time or thumbnail" title="Change time or thumbnail" onClick={() => { const p = localParts(u.publish_at, tzOf(u.channel)); setEdit({ upload: u, date: p.day, time: p.time, was: `${p.day}T${p.time}`, thumb: { kind: "keep" } }); }}><Pencil size={13} /></button>}
                            {ready && <button className={icon} aria-label="Remove from schedule" title="Remove from schedule" onClick={() => setCancel(u)}><Trash2 size={13} /></button>}
                            {u.studio_url && <a href={u.studio_url} target="_blank" rel="noreferrer" aria-label="Open in YouTube Studio" title="Open in YouTube Studio" className={icon}><ExternalLink size={13} /></a>}
                          </span>
                        </div>
                        <p className={cn("leading-snug", compact ? "truncate text-muted" : "line-clamp-2")}>{titleOf(u)}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted">{names.map((n) => <span key={n} className="flex items-center gap-1.5"><i className="size-2 rounded-full" style={{ background: channelColour(names, n) }} />{n}</span>)}
          <span className="ml-auto">{waiting.length ? "Drag a video to another day to move it. The time stays the same." : 'Use "Schedule and upload" to add a video.'}</span></div>
      </div>

      {edit && (
        <Dialog title="Change time or thumbnail" onClose={() => setEdit(null)}>
          <p className="line-clamp-2 text-sm text-muted">{titleOf(edit.upload)}</p>
          <DateTimePicker date={edit.date} time={edit.time} tz={tzOf(edit.upload.channel)} hint={`In ${tzOf(edit.upload.channel)}. At least 15 minutes from now.`} onChange={(v) => setEdit({ ...edit, ...v })} />
          {jobOf(edit.upload) && <ThumbnailPicker onYouTube job={jobOf(edit.upload)!} value={edit.thumb} onChange={(thumb) => setEdit({ ...edit, thumb })} />}
          <Notice>{error}</Notice>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button>
            <Button variant="primary" disabled={busy || !edit.date || !edit.time || (edit.thumb.kind === "file" && !edit.thumb.file) || (edit.thumb.kind === "keep" && `${edit.date}T${edit.time}` === edit.was)} onClick={save}>{busy ? "Saving…" : "Save"}</Button>
          </div>
        </Dialog>
      )}
      {cancel && (
        <Dialog title="Remove from schedule?" onClose={() => setCancel(null)}>
          <p className="line-clamp-2 text-sm">{titleOf(cancel)}</p>
          <p className="text-sm text-muted">It leaves the Calendar and will not be published. The video is not deleted: it stays private in YouTube Studio.</p>
          <Notice>{error}</Notice>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCancel(null)}>Keep it</Button>
            <Button variant="danger" disabled={busy} onClick={() => change(() => api.cancelUpload(cancel.id), "Removed from the schedule. The video is still private in YouTube Studio.")}>{busy ? "Removing…" : "Remove from schedule"}</Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
