import { ArrowRight, Check, ChevronDown, Loader2, Upload, Wrench } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Poster } from "@/components/Poster";
import { Preview } from "@/components/Preview";
import { Button, Card, cn, Input, Label, Notice, Progress, Select } from "@/components/ui";
import { api, type Input as Spec, type Job, type Script, type Template } from "@/lib/api";
import { channelColour, clock, defaultChannel, NAMES, SORTS, STAGES } from "@/lib/format";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";

type Value = string | number | string[];
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

function InputField({ name, spec, value, suggestions, onChange }: { name: string; spec: Spec; value: Value | undefined; suggestions?: string[]; onChange: (v: Value) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const title = cap(name) + (spec.required ? "" : " (optional)");
  if (spec.type === "choice") {
    return <Label title={title}><Select aria-label={title} value={String(value ?? "")} onChange={onChange} options={spec.options!.map((o) => [o, cap(o)])} /></Label>;
  }
  if (spec.type === "number") {
    return <Label title={title} hint={`${spec.min} to ${spec.max}`}><Input type="number" step="0.5" min={spec.min} max={spec.max} value={String(value ?? "")} onChange={(e) => onChange(Number(e.target.value))} /></Label>;
  }
  if (spec.type === "text") {
    return (
      <Label title={title} hint={spec.help}>
        <Input value={String(value ?? "")} maxLength={500} list={suggestions && `${name}-list`} placeholder={suggestions?.[0]} onChange={(e) => onChange(e.target.value)} />
        {suggestions && <datalist id={`${name}-list`}>{suggestions.map((s) => <option key={s} value={s} />)}</datalist>}
      </Label>
    );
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
    <div className="space-y-1.5">
      <span className="text-sm font-medium">{title}</span>
      <label className={cn("flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-line bg-bg px-4 py-3 text-sm text-muted transition hover:border-white/25 has-focus-visible:border-accent", done && "border-solid text-text")}>
        {busy ? <Loader2 size={17} className="animate-spin" /> : done ? <Check size={17} className="text-accent" /> : <Upload size={17} />}
        <span className="min-w-0">{busy ? "Uploading…" : done ? `${done} file${done > 1 ? "s" : ""} ready. Click to change.` : `Choose ${many ? "files" : "a file"}${spec.help ? `: ${spec.help}` : ""}`}</span>
        <input type="file" aria-label={title} multiple={many} onChange={(e) => pick(e.target.files)} className="sr-only" />
      </label>
      <Notice>{error}</Notice>
    </div>
  );
}

/** One video: its progress, then the video itself, with the script beside it. */
function JobView({ id, templates }: { id: number; templates: Template[] | null }) {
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

  if (!job) return error ? <Notice>{error}</Notice> : <p className="text-sm text-muted">Loading…</p>;
  const running = job.status === "queued" || job.status === "running";
  const changed = script ? lines.some((t, i) => t !== script.lines[i]?.text) : false;
  const wide = template?.aspect === "16:9";
  const steps = STAGES[job.template] ?? [];
  const at = steps.indexOf(job.stage ?? "");
  return (
    <div className="space-y-6">
      <Button variant="ghost" className="-ml-3" onClick={() => go("create")}>← New video</Button>
      <div className={cn("grid items-start gap-8", wide ? "xl:grid-cols-[1.4fr_1fr]" : "lg:grid-cols-[340px_1fr]")}>
        <div className={cn("relative mx-auto w-full overflow-hidden rounded-3xl bg-black shadow-pop ring-1 ring-line lg:sticky lg:top-9", wide ? "aspect-video" : "aspect-[9/16] max-w-[340px]")}>
          {job.video && !running ? <video key={job.video + job.updated_at} src={job.video} poster={job.poster ?? undefined} controls className="size-full" /> : (
            <div className="grid size-full place-items-center bg-radial-[at_50%_35%] from-raised to-bg p-8 text-center">
              {job.status === "failed" ? <p className="text-sm text-muted">This video did not finish.</p> : (
                <div className="space-y-2"><p className="num text-6xl font-semibold tracking-tighter">{job.status === "queued" ? "…" : job.pct}{job.status !== "queued" && <span className="text-2xl text-muted">%</span>}</p>
                  <p className="text-sm text-muted">{job.status === "queued" ? "Waiting for its turn. One video is made at a time." : cap(job.stage ?? "starting")}</p></div>
              )}
            </div>
          )}
        </div>
        <div className="space-y-6">
          <div className="space-y-4">
            <div><p className="mb-1.5 text-sm text-muted">{NAMES[job.template]}{job.channel && ` · ${job.channel}`}{job.duration_s ? ` · ${clock(job.duration_s)}` : ""}</p><h1 className="text-3xl font-semibold">{job.title}</h1></div>
            {running && (
              <div className="space-y-3" aria-live="polite">
                <Progress pct={job.pct} />
                <ol className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
                  {steps.map((s, i) => <li key={s} aria-current={i === at ? "step" : undefined} className={cn("flex items-center gap-1.5", i === at ? "text-text" : i < at ? "text-muted" : "text-muted/50")}>
                    {i < at ? <Check size={14} className="text-accent" /> : i === at ? <Loader2 size={14} className="animate-spin text-accent" /> : <i className="size-1.5 rounded-full bg-current" />}{cap(s)}</li>)}
                </ol>
              </div>
            )}
            {job.status === "failed" && <Notice>{job.error}</Notice>}
            {job.status === "done" && <Button variant="primary" onClick={() => go("library", { job: job.id })}>Open in Library to upload <ArrowRight size={15} /></Button>}
          </div>
          {script && (
            <Card className="space-y-3">
              <h2 className="font-semibold">Script</h2>
              <div className="space-y-1">
                {lines.map((t, i) => (
                  <div key={i} className="flex gap-3 rounded-xl px-2 py-1 transition focus-within:bg-bg">
                    <span className="num w-5 shrink-0 pt-2 text-right text-xs text-muted">{i + 1}</span>
                    <textarea aria-label={`Line ${i + 1}`} value={t} disabled={running} onChange={(e) => setLines(lines.map((x, j) => (j === i ? e.target.value : x)))}
                      className="field-sizing-content min-h-9 w-full resize-none bg-transparent py-1.5 text-[15px] leading-relaxed outline-none disabled:opacity-60" />
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy || running || !changed} onClick={() => save(false)}>Save lines</Button>
                <Button variant={changed ? "primary" : "outline"} disabled={busy || running} onClick={() => save(true)}>{changed ? "Save and re-voice" : "Re-voice and re-render"}</Button>
              </div>
            </Card>
          )}
          <Notice>{error}</Notice>
          {script && (
            <Card><h2 className="mb-3 font-semibold">Look preview</h2><Preview jobId={id} style={String(job.params.style ?? "warm")} version={version} /></Card>
          )}
        </div>
      </div>
    </div>
  );
}

const KINDS = ["short", "landscape"]; // the two on the home page. Landscape with images becomes a painting video
const HINTS: Record<string, string> = { short: "Why we remember songs but forget names", landscape: "How the moon makes the tides", "painting-explainer": "The story of a painting, and who painted it" };
const hello = () => { const h = new Date().getHours(); return h < 5 ? "Still up?" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"; };

export function Create({ jobId, jobs, scheduled }: { jobId: number | null; jobs: Job[]; scheduled: number }) {
  const { data: templates, error } = useApi(api.templates);
  const { data: channels } = useApi(api.channels);
  const { data: settings } = useApi(api.settings);
  const [name, setName] = useState("short");
  const [chosen, setChosen] = useState<string | null>(null); // null: the channel that suits the template
  const [params, setParams] = useState<Record<string, Value | undefined>>({});
  const [more, setMore] = useState(false);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  if (jobId) return <JobView id={jobId} templates={templates} />;

  const painting = name === "landscape" && !!(params.images as string[] | undefined)?.length;
  const kind = painting ? "painting-explainer" : name;
  const template = templates?.find((t) => t.name === kind);
  const images = templates?.find((t) => t.name === "painting-explainer")?.inputs.images;
  const channel = chosen ?? defaultChannel(channels ?? [], kind);
  const inputs = Object.entries(template?.inputs ?? {});
  const missing = inputs.some(([k, s]) => s.required && !(Array.isArray(params[k]) ? (params[k] as string[]).length : String(params[k] ?? "").trim()));
  const todo = settings?.checks.filter((c) => c.needed && !c.ok) ?? [];
  const names = channels?.map((c) => c.name) ?? [];
  const recent = [...jobs].sort(SORTS.newest).slice(0, 12);

  const queue = async () => {
    if (busy || missing || !template) return;
    setBusy(true);
    setFormError("");
    try {
      const values = Object.fromEntries(inputs.map(([k, s]) => [k, params[k] ?? s.default]).filter(([, v]) => v !== undefined && v !== ""));
      const job = await api.addJob(kind, channel, values);
      go("create", { job: job.id });
    } catch (e) {
      setFormError((e as Error).message);
      setBusy(false);
    }
  };
  const field = ([k, spec]: [string, Spec]) => (
    <InputField key={kind + k} name={k} spec={spec} value={params[k] ?? spec.default} onChange={(v) => setParams({ ...params, [k]: v })}
      suggestions={k === "voice" ? settings?.voices[painting ? "hindi" : "english"] : undefined} />
  );
  const make = <Button variant="primary" className="px-6 py-2.5 text-base" disabled={busy || missing || !template} onClick={queue}>{busy ? <><Loader2 size={17} className="animate-spin" /> Queuing…</> : <>Make <ArrowRight size={17} /></>}</Button>;

  return (
    <div className="space-y-12">
      {todo.length > 0 && (
        <Card className="mx-auto max-w-3xl border-accent/40">
          <div className="mb-3 flex items-center gap-2"><Wrench size={17} className="text-accent" /><h2 className="mr-auto font-semibold">Finish setup to make videos</h2><Button onClick={() => go("settings")}>Open Settings</Button></div>
          <ul className="space-y-1.5 text-sm">{todo.map((c) => <li key={c.id}><span className="font-medium">{c.label}</span> <span className="text-muted">{c.fix}</span></li>)}</ul>
        </Card>
      )}
      <section className="mx-auto max-w-3xl space-y-6 pt-2 lg:pt-10">
        <div className="text-center"><p className="mb-2 text-sm text-muted">{hello()}{scheduled ? `. ${scheduled} video${scheduled > 1 ? "s" : ""} scheduled.` : ""}</p>
          <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">What's the video about?</h1></div>
        <Notice>{error}</Notice>
        <div className="rounded-3xl border border-line bg-panel p-3 shadow-pop transition focus-within:border-accent/60">
          <textarea autoFocus aria-label="Topic" rows={2} maxLength={500} placeholder={HINTS[kind]} value={String(params.topic ?? "")}
            onChange={(e) => setParams({ ...params, topic: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); queue(); } }}
            className="field-sizing-content block min-h-20 w-full resize-none bg-transparent px-3 py-2.5 text-lg outline-none placeholder:text-muted/60" />
          <div className="flex flex-wrap items-center gap-2">
            <Select aria-label="Channel" className="w-auto max-w-52 border-transparent bg-raised" value={channel} onChange={setChosen} options={[["", "No channel yet"], ...names.map((n): [string, string] => [n, n])]} />
            <Button variant="ghost" aria-expanded={more} onClick={() => setMore(!more)}>Options <ChevronDown size={15} className={cn("transition", more && "rotate-180")} /></Button>
            <span className="ml-auto">{make}</span>
          </div>
        </div>
        {painting && (
          <Card className="flex flex-wrap items-center gap-3 text-sm"><span className="mr-auto">{(params.images as string[]).length} image{(params.images as string[]).length > 1 ? "s" : ""} added. This will be a Hindi video about the painting.</span>
            <Button onClick={() => setParams({ ...params, images: [], voice: undefined })}>Remove images</Button></Card>
        )}
        {more && <Card className="grid animate-rise gap-4 sm:grid-cols-2">{inputs.filter(([, s]) => !s.required).map(field)}
          {name === "landscape" && !painting && images && <InputField name="images" spec={{ ...images, required: false, help: "add a painting to tell its story in Hindi" }} value={undefined} onChange={(v) => setParams({ ...params, images: v, voice: undefined })} />}</Card>}
        <Notice>{formError}</Notice>
        <div role="group" aria-label="Kind of video" className="flex flex-wrap justify-center gap-3">
          {templates?.filter((t) => KINDS.includes(t.name)).map((t) => (
            <button key={t.name} aria-pressed={t.name === name} onClick={() => { setName(t.name); setParams(params.topic ? { topic: params.topic } : {}); setChosen(null); setFormError(""); }}
              className={cn("flex cursor-pointer items-center gap-3.5 rounded-2xl border border-line bg-panel py-3 pr-5 pl-3.5 text-left transition hover:border-white/20", t.name === name && "border-accent/70 bg-raised")}>
              <span className={cn("grid shrink-0 place-items-end rounded-md bg-linear-to-br from-white/15 to-white/5 p-1", t.aspect === "16:9" ? "h-9 w-16" : "h-14 w-8", t.name === name && "from-accent to-accent/40")}><i className="h-1 w-full rounded-full bg-black/40" /></span>
              <span><span className="block text-sm font-medium">{NAMES[t.name] ?? t.name}</span><span className="text-xs text-muted">{t.aspect}, up to {t.length_s[1] >= 120 ? `${t.length_s[1] / 60} min` : `${t.length_s[1]} s`}</span></span>
            </button>
          ))}
        </div>
      </section>
      {recent.length > 0 && (
        <section className="space-y-4">
          <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Recent</h2><Button variant="ghost" onClick={() => go("library")}>See all <ArrowRight size={14} /></Button></div>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">{recent.map((j) => <Poster key={j.id} job={j} colour={channelColour(names, j.channel)} />)}</div>
        </section>
      )}
    </div>
  );
}
