import { useState } from "react";
import { api, type Channel, type Job } from "@/lib/api";
import { Button, Dialog, Input, Label, Notice, Select } from "./ui";

export function ScheduleDialog({ job, channels, onClose, onDone }: { job: Job; channels: Channel[]; onClose: () => void; onDone: () => void }) {
  const [channel, setChannel] = useState(job.channel || channels[0]?.name || "");
  const [mode, setMode] = useState<"slot" | "time">("slot");
  const [when, setWhen] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const tz = channels.find((c) => c.name === channel)?.timezone;

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      await api.schedule(job.id, mode === "slot" ? { channel, next_slot: true } : { channel, publish_at: when });
      onDone();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };

  return (
    <Dialog title="Schedule on YouTube" onClose={onClose}>
      <p className="text-sm text-muted">The video is uploaded as private and goes public at the time you pick.</p>
      <Label title="Channel">
        <Select value={channel} onChange={(e) => setChannel(e.target.value)}>
          {channels.map((c) => <option key={c.name} value={c.name}>{c.name}{c.signed_in ? "" : " (not signed in)"}</option>)}
        </Select>
      </Label>
      <div className="flex gap-2">
        <Button variant={mode === "slot" ? "primary" : "outline"} onClick={() => setMode("slot")}>Next free slot</Button>
        <Button variant={mode === "time" ? "primary" : "outline"} onClick={() => setMode("time")}>Pick a time</Button>
      </div>
      {mode === "time" && (
        <Label title="Date and time" hint={tz ? `In ${tz}. At least 15 minutes from now.` : undefined}>
          <Input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        </Label>
      )}
      <Notice>{error}</Notice>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={busy || (mode === "time" && !when)} onClick={submit}>{busy ? "Starting…" : "Schedule"}</Button>
      </div>
    </Dialog>
  );
}
