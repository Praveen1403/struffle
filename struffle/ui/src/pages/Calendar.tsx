import { ChevronLeft, ChevronRight, ExternalLink, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { UploadButtons } from "@/components/UploadDialog";
import { Button, Dialog, Input, Label, Notice } from "@/components/ui";
import { api, type Upload } from "@/lib/api";
import { addDays, localParts, monthGrid, shiftMonth, today, weekDays } from "@/lib/calendar";
import { channelColour } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const label = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/** Only what YouTube is holding for a publish time. "Refresh from YouTube" (and opening this page) re-checks it. */
export function Calendar() {
  const { data: channels } = useApi(api.channels);
  const { data: jobs, reload: reloadJobs } = useApi(api.jobs);
  const { data: uploads, reload: reloadUploads } = useApi(() => api.uploads("2000-01-01"), [], 3000);
  const [view, setView] = useState<"week" | "month">("week");
  const tzOf = (c: string) => channels?.find((x) => x.name === c)?.timezone ?? "Asia/Kolkata";
  const [anchor, setAnchor] = useState(() => today("Asia/Kolkata"));
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [checking, setChecking] = useState(false);
  const [dragged, setDragged] = useState<{ upload: Upload; time: string } | null>(null);
  const [edit, setEdit] = useState<{ upload: Upload; date: string; time: string } | null>(null);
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
  const titleOf = (u: Upload) => jobs?.find((j) => j.id === u.job_id || j.job_dir === u.job_dir)?.title ?? u.job_dir.split("/").pop() ?? "";
  const everUploaded = new Set((uploads ?? []).filter((u) => u.status !== "failed").map((u) => u.job_id));

  const check = async () => {
    setChecking(true); setError("");
    try {
      const r = await api.syncSchedule();
      if (r.errors.length) setError(`Could not check YouTube for: ${r.errors.join("; ")}`);
      if (r.changed.length) setNote(`Updated from YouTube: ${r.changed.join("; ")}`);
      reloadUploads();
    } catch (e) { setError((e as Error).message); }
    setChecking(false);
  };
  useEffect(() => { check(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setError(""), [!edit, !cancel]); // eslint-disable-line react-hooks/exhaustive-deps -- an error belongs to the window it came from

  const change = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true); setError(""); setNote("");
    try { await fn(); setNote(done); setEdit(null); setCancel(null); reloadUploads(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  const move = (u: Upload, date: string, time: string) => change(() => api.moveUpload(u.id, `${date}T${time}`), `Moved to ${label(date)} at ${time}. YouTube has the new time.`);
  const drop = (day: string) => {
    const d = dragged; setDragged(null);
    if (d && localParts(d.upload.publish_at, tzOf(d.upload.channel)).day !== day) move(d.upload, day, d.time);
  };

  const days = view === "week" ? [weekDays(anchor)] : monthGrid(anchor);
  const step = (n: number) => setAnchor(view === "week" ? addDays(anchor, 7 * n) : shiftMonth(anchor, n));
  const compact = view === "month";
  const now = today("Asia/Kolkata");
  const icon = "text-muted hover:text-white disabled:opacity-40";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-xl font-semibold">Calendar</h1>
        <Button onClick={check} disabled={checking}><RefreshCw size={15} className={checking ? "animate-spin" : ""} /> {checking ? "Checking YouTube…" : "Refresh from YouTube"}</Button>
        <UploadButtons jobs={jobs ?? []} skip={everUploaded} channels={channels ?? []} onDone={(m) => { setNote(m); reloadUploads(); reloadJobs(); }} />
      </div>

      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto whitespace-nowrap text-lg font-semibold">{view === "week" ? `${label(weekDays(anchor)[0])} – ${label(weekDays(anchor)[6])}` : new Date(`${anchor}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</h2>
          <Button onClick={() => step(-1)} aria-label="Previous"><ChevronLeft size={16} /></Button>
          <Button onClick={() => setAnchor(now)}>Today</Button>
          <Button onClick={() => step(1)} aria-label="Next"><ChevronRight size={16} /></Button>
          <Button variant={view === "week" ? "primary" : "outline"} onClick={() => setView("week")}>Week</Button>
          <Button variant={view === "month" ? "primary" : "outline"} onClick={() => setView("month")}>Month</Button>
        </div>
        <Notice>{error}</Notice><Notice tone="info">{note}</Notice>
        {failed.length > 0 && <Notice>{failed.length} upload{failed.length > 1 ? "s" : ""} failed and {failed.length > 1 ? "are" : "is"} not on YouTube: {titleOf(failed[0])}{failed[0].error ? ` (${failed[0].error})` : ""}</Notice>}
        <div className="flex flex-wrap items-center gap-4 text-xs text-muted">{names.map((n) => <span key={n} className="flex items-center gap-1.5"><i className="size-2.5 rounded-full" style={{ background: channelColour(names, n) }} />{n}</span>)}
          <span className="ml-auto">Drag a video to another day to move it. Time stays the same.</span></div>
        <div className="grid grid-cols-7 gap-px overflow-hidden rounded-xl border border-line bg-line">
          {DAY_NAMES.map((d) => <div key={d} className="bg-panel px-2 py-1.5 text-xs text-muted">{d}</div>)}
          {days.flat().map((day) => (
            <div key={day} onDragOver={(e) => dragged && e.preventDefault()} onDrop={() => drop(day)}
              className={`min-w-0 space-y-1 bg-panel p-1.5 ${compact ? "min-h-24" : "min-h-56"} ${day === now ? "ring-1 ring-inset ring-accent" : ""} ${compact && day.slice(0, 7) !== anchor.slice(0, 7) ? "opacity-40" : ""} ${dragged ? "bg-raised" : ""}`}>
              <p className="text-xs text-muted">{label(day)}</p>
              {(placed[day] ?? []).map(({ upload: u, time }) => {
                const ready = u.status === "scheduled";
                return (
                  <div key={u.id} title={titleOf(u)} draggable={ready} onDragStart={() => ready && setDragged({ upload: u, time })} onDragEnd={() => setDragged(null)}
                    className={`rounded-md border-l-4 bg-raised px-1.5 py-1 text-xs ${ready ? "cursor-grab active:cursor-grabbing" : ""}`} style={{ borderColor: channelColour(names, u.channel) }}>
                    <div className="flex flex-wrap items-center gap-x-1.5">
                      <span className="font-medium">{time}</span><span className="text-muted">{u.status}</span>
                      <span className="ml-auto flex items-center gap-1.5">
                        {ready && <button className={icon} aria-label="Change time" title="Change time" onClick={() => setEdit({ upload: u, ...(() => { const p = localParts(u.publish_at, tzOf(u.channel)); return { date: p.day, time: p.time }; })() })}><Pencil size={12} /></button>}
                        {ready && <button className={icon} aria-label="Remove from schedule" title="Remove from schedule" onClick={() => setCancel(u)}><Trash2 size={12} /></button>}
                        {u.studio_url && <a href={u.studio_url} target="_blank" rel="noreferrer" aria-label="Open in YouTube Studio" title="Open in YouTube Studio" className={icon}><ExternalLink size={12} /></a>}
                      </span>
                    </div>
                    {!compact && <p className="line-clamp-2">{titleOf(u)}</p>}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        {!waiting.length && <p className="text-sm text-muted">Nothing is scheduled on YouTube. Use "Schedule and upload" to add a video.</p>}
      </div>

      {edit && (
        <Dialog title="Change time" onClose={() => setEdit(null)}>
          <p className="line-clamp-2 text-sm text-muted">{titleOf(edit.upload)}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <Label title="Date"><Input type="date" value={edit.date} onChange={(e) => setEdit({ ...edit, date: e.target.value })} /></Label>
            <Label title="Time" hint={`In ${tzOf(edit.upload.channel)}. At least 15 minutes from now.`}><Input type="time" value={edit.time} onChange={(e) => setEdit({ ...edit, time: e.target.value })} /></Label>
          </div>
          <Notice>{error}</Notice>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button>
            <Button variant="primary" disabled={busy || !edit.date || !edit.time} onClick={() => move(edit.upload, edit.date, edit.time)}>{busy ? "Saving…" : "Save time"}</Button>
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
