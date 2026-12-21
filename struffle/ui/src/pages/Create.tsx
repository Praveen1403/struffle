import { useEffect, useRef, useState } from "react";
import { Preview } from "@/components/Preview";
import { Button, Card, Input, Label, Notice, Progress, Select, StatusBadge } from "@/components/ui";
import { api, type Input as Spec, type Job, type Script, type Template } from "@/lib/api";
import { DEFAULT_CHANNEL, NAMES } from "@/lib/format";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";

type Value = string | number | string[];

function InputField({ name, spec, value, onChange }: { name: string; spec: Spec; value: Value | undefined; onChange: (v: Value) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const title = name[0].toUpperCase() + name.slice(1) + (spec.required ? "" : " (optional)");
  if (spec.type === "choice") {
    return <Label title={title}><Select value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>{spec.options!.map((o) => <option key={o}>{o}</option>)}</Select></Label>;
  }
  if (spec.type === "number") {
    return <Label title={title} hint={`${spec.min} to ${spec.max}`}><Input type="number" step="0.5" min={spec.min} max={spec.max} value={String(value ?? "")} onChange={(e) => onChange(Number(e.target.value))} /></Label>;
  }
  if (spec.type === "text") {
    return <Label title={title} hint={spec.help}><Input value={String(value ?? "")} maxLength={500} onChange={(e) => onChange(e.target.value)} /></Label>;
  }
  const many = spec.type !== "file";
  const done = Array.isArray(value) ? value.length : value ? 1 : 0;
  const pick = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setError("");
    try {
      const paths = await Promise.all([...files].map((f) => api.upload(f)));
      onChange(many ? paths : paths[0]);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };
  return (
    <Label title={title} hint={busy ? "Uploading…" : done ? `${done} file${done > 1 ? "s" : ""} ready` : spec.help}>
      <input type="file" multiple={many} onChange={(e) => pick(e.target.files)} className="block w-full text-sm text-muted file:mr-3 file:rounded-lg file:border-0 file:bg-raised file:px-3 file:py-2 file:text-sm file:text-white" />
      <Notice>{error}</Notice>
    </Label>
  );
}

function JobPanel({ id, templates }: { id: number; templates: Template[] | null }) {
  const [job, setJob] = useState<Job | null>(null);
  const [script, setScript] = useState<Script | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const live = useRef<EventSource | null>(null);
  const template = templates?.find((t) => t.name === job?.template);

  const watch = () => {
    live.current?.close();
    const es = new EventSource(`/jobs/${id}/events`);
    live.current = es;
    es.onmessage = (m) => {
      const s = JSON.parse(m.data);
      setJob((j) => (j ? { ...j, ...s } : j));
      if (s.status === "done" || s.status === "failed") {
        es.close();
        api.job(id).then(setJob);
      }
    };
    es.onerror = () => es.close();
  };

  useEffect(() => {
    setJob(null); setScript(null); setError("");
    api.job(id).then((j) => { setJob(j); if (j.status === "queued" || j.status === "running") watch(); }).catch((e: Error) => setError(e.message));
    return () => live.current?.close();
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  const wantsScript = !!template?.script_file;
  const stage = job?.stage;
  useEffect(() => { // the script file appears once the script stage is over
    if (!wantsScript || !job || (job.status !== "done" && job.status !== "failed" && (!stage || stage === "script"))) return;
    api.script(id).then((s) => { setScript(s); setLines(s.lines.map((l) => l.text)); }).catch(() => {});
  }, [id, wantsScript, job?.status, stage]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (rerender: boolean) => {
    setBusy(true);
    setError("");
    try {
      await api.saveScript(id, lines);
      setVersion((v) => v + 1);
      if (rerender) {
        const j = await api.rerender(id);
        setJob(j);
        watch();
      }
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };

  if (!job) return <Card><Notice>{error}</Notice>{!error && <p className="text-sm text-muted">Loading…</p>}</Card>;
  const running = job.status === "queued" || job.status === "running";
  const changed = script ? lines.some((t, i) => t !== script.lines[i].text) : false;
  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="truncate font-semibold">{job.title}</h2>
          <StatusBadge status={job.status} />
        </div>
        {running && <><Progress pct={job.pct} /><p className="text-sm text-muted">{job.status === "queued" ? "Waiting for its turn (one video at a time)" : `Stage: ${job.stage ?? "starting"}`}</p></>}
        {job.status === "failed" && <Notice>{job.error}</Notice>}
        {job.video && <video key={job.video + job.updated_at} src={job.video} poster={job.poster ?? undefined} controls className={job.video && template?.aspect === "16:9" ? "w-full rounded-lg" : "max-h-[60vh] rounded-lg"} />}
        {job.status === "done" && <Button onClick={() => go("library", { job: job.id })}>Open in Library to schedule</Button>}
      </Card>

      {script && (
        <Card className="space-y-3">
          <h3 className="font-semibold">Script</h3>
          {lines.map((t, i) => (
            <textarea key={i} rows={2} value={t} disabled={running} onChange={(e) => setLines(lines.map((x, j) => (j === i ? e.target.value : x)))}
              className="w-full resize-y rounded-lg border border-line bg-bg px-3 py-2 text-sm outline-none focus:border-accent disabled:opacity-50" />
          ))}
          <Notice>{error}</Notice>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || running || !changed} onClick={() => save(false)}>Save lines</Button>
            <Button variant="primary" disabled={busy || running} onClick={() => save(true)}>{changed ? "Save and re-voice" : "Re-voice and re-render"}</Button>
          </div>
        </Card>
      )}
      {script && (job.template === "short" || job.template === "painting-explainer") && (
        <Card><h3 className="mb-3 font-semibold">Look preview</h3><Preview jobId={id} style={String(job.params.style ?? "warm")} version={version} /></Card>
      )}
    </div>
  );
}

export function Create({ jobId }: { jobId: number | null }) {
  const { data: templates, error } = useApi(api.templates);
  const { data: channels } = useApi(api.channels);
  const [name, setName] = useState("short");
  const [channel, setChannel] = useState("");
  const [params, setParams] = useState<Record<string, Value>>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const template = templates?.find((t) => t.name === name);

  const pick = (n: string) => { setName(n); setParams({}); setChannel(DEFAULT_CHANNEL[n] ?? ""); setFormError(""); };
  useEffect(() => { setChannel(DEFAULT_CHANNEL[name] ?? ""); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const queue = async () => {
    setBusy(true);
    setFormError("");
    try {
      const values = Object.fromEntries(Object.entries(template!.inputs).map(([k, s]) => [k, params[k] ?? s.default]).filter(([, v]) => v !== undefined && v !== ""));
      const job = await api.addJob(name, channel, values);
      go("create", { job: job.id });
    } catch (e) {
      setFormError((e as Error).message);
    }
    setBusy(false);
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(320px,400px)_1fr]">
      <Card className="h-fit space-y-4">
        <h1 className="text-xl font-semibold">New video</h1>
        <Notice>{error}</Notice>
        <Label title="Template">
          <Select value={name} onChange={(e) => pick(e.target.value)}>{templates?.map((t) => <option key={t.name} value={t.name}>{NAMES[t.name] ?? t.name}</option>)}</Select>
        </Label>
        {template && <p className="text-xs text-muted">{template.aspect} · {template.length_s[0]}–{template.length_s[1]} s · captions: {template.captions}</p>}
        <Label title="Channel">
          <Select value={channel} onChange={(e) => setChannel(e.target.value)}><option value="">(choose later)</option>{channels?.map((c) => <option key={c.name}>{c.name}</option>)}</Select>
        </Label>
        {template && Object.entries(template.inputs).map(([k, spec]) => (
          <InputField key={name + k} name={k} spec={spec} value={params[k] ?? spec.default} onChange={(v) => setParams({ ...params, [k]: v })} />
        ))}
        <Notice>{formError}</Notice>
        <Button variant="primary" className="w-full" disabled={busy || !template} onClick={queue}>{busy ? "Queuing…" : "Make video"}</Button>
      </Card>
      {jobId ? <JobPanel id={jobId} templates={templates} /> : (
        <Card className="flex min-h-48 items-center justify-center text-sm text-muted">Fill in the form and press Make video. Progress, script and preview show up here.</Card>
      )}
    </div>
  );
}
