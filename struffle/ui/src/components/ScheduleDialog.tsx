import { useState } from "react";
import { api, type Channel, type Job } from "@/lib/api";
import { cn, Button, Dialog, Input, Label, Notice, Select } from "./ui";

/** Nothing is pre-filled for scheduling: the toggle starts off and the time is empty. */
export function ScheduleDialog({ job, channels, preset, onClose, onDone }: { job: Job; channels: Channel[]; preset?: { channel: string; when: string }; onClose: () => void; onDone: (message: string) => void }) {
  // `preset` comes from dropping a video on a Calendar slot: the slot is filled in, but you still press Schedule
  const [channel, setChannel] = useState(preset?.channel ?? job.channel);
  const [later, setLater] = useState(!!preset);
  const [mode, setMode] = useState<"" | "slot" | "time">(preset ? "time" : "");
  const [when, setWhen] = useState(preset?.when ?? "");
  const [sure, setSure] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const picked = channels.find((c) => c.name === channel);

  const run = async (body: Parameters<typeof api.schedule>[1], message: string) => {
    setBusy(true);
    setError("");
    try {
      await api.schedule(job.id, { channel, ...body });
      onDone(message);
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setSure(false);
    }
    setBusy(false);
  };
  const ready = !!channel && !busy;
  const canSchedule = ready && (mode === "slot" || (mode === "time" && !!when));

  return (
    <Dialog title="Upload to YouTube" onClose={onClose}>
      <Label title="Channel">
        <Select value={channel} onChange={(e) => { setChannel(e.target.value); setSure(false); }}>
          <option value="">Choose a channel</option>
          {channels.map((c) => <option key={c.name} value={c.name}>{c.name}{c.signed_in ? "" : " (not signed in)"}</option>)}
        </Select>
      </Label>

      <button type="button" role="switch" aria-checked={later} onClick={() => { setLater(!later); setSure(false); }} className="flex w-full items-center justify-between rounded-lg border border-line bg-bg px-3 py-2.5 text-sm">
        <span>Schedule for later</span>
        <span className={cn("h-5 w-9 rounded-full p-0.5 transition", later ? "bg-accent" : "bg-raised")}><span className={cn("block size-4 rounded-full bg-white transition", later && "translate-x-4 bg-black")} /></span>
      </button>

      {later ? (
        <>
          <p className="text-sm text-muted">Uploaded now as private. YouTube makes it public at the time you pick.</p>
          <div className="flex gap-2">
            <Button variant={mode === "slot" ? "primary" : "outline"} onClick={() => setMode("slot")}>Next free slot</Button>
            <Button variant={mode === "time" ? "primary" : "outline"} onClick={() => setMode("time")}>Pick a time</Button>
          </div>
          {mode === "time" && (
            <Label title="Date and time" hint={picked ? `In ${picked.timezone}. At least 15 minutes from now.` : "Choose a channel to see its timezone."}>
              <Input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
            </Label>
          )}
          <Notice>{error}</Notice>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button variant="primary" disabled={!canSchedule} onClick={() => run(mode === "slot" ? { next_slot: true } : { publish_at: when }, "Upload started. It shows on the Calendar.")}>
              {busy ? "Starting…" : "Schedule"}
            </Button>
          </div>
        </>
      ) : sure ? (
        <>
          <Notice>Make it public on {channel} right now? Anyone can watch it as soon as YouTube finishes processing.</Notice>
          <Notice>{error}</Notice>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setSure(false)}>Back</Button>
            <Button variant="danger" disabled={!ready} onClick={() => run({ now: "public", confirm: true }, "Upload started: it will be public once YouTube has processed it.")}>{busy ? "Starting…" : "Yes, publish now"}</Button>
          </div>
        </>
      ) : (
        <>
          <p className="text-sm text-muted">Upload right away, with no schedule.</p>
          <Notice>{error}</Notice>
          <div className="flex flex-wrap justify-end gap-2">
            <Button disabled={!ready} onClick={() => run({ now: "private" }, "Upload started as private. Publish it in YouTube Studio when you are ready.")}>Upload private</Button>
            <Button variant="danger" disabled={!ready} onClick={() => setSure(true)}>Upload and publish now</Button>
          </div>
        </>
      )}
    </Dialog>
  );
}
