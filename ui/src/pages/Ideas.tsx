import { ArrowRight, Check, ChartNoAxesColumn, ExternalLink, Loader2, Plus, Search, Sparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, Input, Label, Notice, PageTitle, Segmented, Select } from "@/components/ui";
import { api, type Candidate, type OwnVideo, type Strategy } from "@/lib/api";
import { defaultChannel } from "@/lib/format";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";

const RIGHTS: Record<Candidate["rights"], string> = { claimed: "Claimed: use the idea only", standard: "Use the idea only", "cc-by": "Labelled Creative Commons: check who owns it" };

function Found({ v, busy, onAdd }: { v: Candidate; busy: string; onAdd: () => void }) {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-line bg-panel p-4.5">
      <a href={v.url} target="_blank" rel="noreferrer" className="text-sm text-muted underline-offset-4 break-words hover:text-text hover:underline">{v.title} <ExternalLink size={12} className="inline" aria-label="(opens YouTube)" /></a>
      <div className="flex flex-wrap gap-1.5"><Badge>{v.views_per_day.toLocaleString()} views a day</Badge><Badge>{RIGHTS[v.rights]}</Badge></div>
      {v.topic && <p className="text-[15px] leading-snug">{v.topic}</p>}
      <p className="text-xs text-muted">{v.verdict ? v.reason : "Not judged yet. Search again to judge it."}</p>
      {v.topic && <Button className="mt-auto self-start" disabled={!!busy || v.added} aria-label={v.added ? undefined : `Add to ideas: ${v.topic}`} onClick={onAdd}>{v.added ? <><Check size={14} /> In your ideas</> : <><Plus size={14} /> Add to ideas</>}</Button>}
    </div>
  );
}

const Videos = ({ title, rows }: { title: string; rows: OwnVideo[] }) => rows.length ? (
  <div className="min-w-0 space-y-2">
    <h3 className="text-sm font-medium">{title}</h3>
    <ul className="space-y-1.5 text-sm text-muted">{rows.map((v) => <li key={v.id} className="flex justify-between gap-4"><span className="truncate" title={v.title}>{v.title}</span><span className="shrink-0">{v.views_per_day.toLocaleString()} views a day{v.averageViewPercentage !== null && `, ${Math.round(v.averageViewPercentage)}% watched`}</span></li>)}</ul>
  </div>
) : null;

export function Ideas() {
  const { data, error, reload } = useApi(api.ideas);
  const { data: channels } = useApi(api.channels);
  const { data: settings } = useApi(api.settings);
  const [n, setN] = useState(30);
  const [theme, setTheme] = useState("");
  const [find, setFind] = useState("");
  const [busy, setBusy] = useState("");
  const [fail, setFail] = useState("");
  const [source, setSource] = useState("theme");
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState("");
  const [skipped, setSkipped] = useState(false);
  const [learned, setLearned] = useState<Strategy | null>(null);
  const channel = picked || (channels?.find((c) => c.signed_in) ?? channels?.[0])?.name || "";
  const { data: found, error: foundError, reload: reloadFound } = useApi(() => channel ? api.candidates(channel) : Promise.resolve([]), [channel]);
  const ai = settings?.providers.find((p) => p.name === settings.provider)?.label ?? "your AI";

  const generate = async () => {
    setBusy("generate"); setFail("");
    try { const r = await api.generateIdeas(n, theme); toast.success(`Added ${r.added} new ideas.`); reload(); } catch (e) { setFail((e as Error).message); }
    setBusy("");
  };
  const scout = async () => {
    setBusy("scout"); setFail("");
    try {
      const r = await api.scout(channel, query.trim());
      if (r.problem) setFail(`Found ${r.found} videos, but the AI could not judge them: ${r.problem}`);
      else if (r.found) toast.success(`Found ${r.found} videos.`);
      else toast("No videos found. Try other words.");
      reloadFound();
    } catch (e) { setFail((e as Error).message); }
    setBusy("");
  };
  const approve = async (v: Candidate) => {
    setBusy(v.video_id); setFail("");
    try { await api.approve(channel, v.video_id); toast.success("Added to your ideas."); reloadFound(); reload(); } catch (e) { setFail((e as Error).message); }
    setBusy("");
  };
  const learn = async () => {
    setBusy("learn"); setFail(""); setLearned(null);
    try { const r = await api.ideasFromChannel(channel); setLearned(r); toast.success(`Added ${r.topics.length} new ideas.`); reload(); } catch (e) { setFail((e as Error).message); }
    setBusy("");
  };
  const queue = async (topic: string) => {
    setBusy(topic); setFail("");
    try { const job = await api.addJob("short", defaultChannel(channels ?? [], "short"), { topic }); go("create", { job: job.id }); } catch (e) { setFail((e as Error).message); setBusy(""); }
  };
  const topics = (data?.topics ?? []).filter((t) => t.toLowerCase().includes(find.toLowerCase()));
  const pickChannel = <div className="w-52"><Label title="Channel"><div><Select aria-label="Channel" value={channel} onChange={(c) => { setPicked(c); setLearned(null); setFail(""); }} options={(channels ?? []).map((c) => [c.name, c.name])} /></div></Label></div>;
  const shown = (found ?? []).filter((v) => skipped || v.verdict !== "skip").sort((a, b) => Number(a.verdict === "skip") - Number(b.verdict === "skip")); // most views first within each
  const skips = (found ?? []).filter((v) => v.verdict === "skip").length;
  return (
    <div className="space-y-6">
      <PageTitle title="Ideas" sub={`${data?.topics.length ?? 0} topics for Shorts, saved in topics.txt`}>
        <Input className="w-56" type="search" aria-label="Search topics" placeholder="Search" value={find} onChange={(e) => setFind(e.target.value)} />
      </PageTitle>
      <Segmented label="Where ideas come from" value={source} onChange={(s) => { setSource(s); setFail(""); }} options={[["theme", "From a theme"], ["viral", "Find viral videos"], ["channel", "Learn from my channel"]]} />
      {source === "theme" && <Card className="flex flex-wrap items-end gap-4">
        <div className="min-w-52 flex-1"><Label title="Theme (optional)"><Input value={theme} maxLength={60} placeholder="sleep, money, kindness…" onChange={(e) => setTheme(e.target.value)} /></Label></div>
        <div className="w-24"><Label title="How many"><Input type="number" min={1} max={60} value={n} onChange={(e) => setN(Number(e.target.value))} /></Label></div>
        <Button variant="primary" disabled={!!busy} onClick={generate}>{busy === "generate" ? <><Loader2 size={15} className="animate-spin" /> Thinking…</> : <><Sparkles size={15} /> Get ideas</>}</Button>
        <p className="w-full text-xs text-muted">Written by: {ai}. Takes about a minute, and counts towards your plan or bill if that AI has one.</p>
      </Card>}
      {source === "viral" && <Card>
        <form className="flex flex-wrap items-end gap-4" onSubmit={(e) => { e.preventDefault(); if (!busy && channel && query.trim().length > 1) scout(); }}>
          <div className="min-w-52 flex-1"><Label title="Search YouTube"><Input value={query} maxLength={100} placeholder="morning habits, space facts…" onChange={(e) => setQuery(e.target.value)} /></Label></div>
          {pickChannel}
          <Button type="submit" variant="primary" disabled={!!busy || !channel || query.trim().length < 2}>{busy === "scout" ? <><Loader2 size={15} className="animate-spin" /> Searching…</> : <><Search size={15} /> Find videos</>}</Button>
          <p className="w-full text-xs text-muted">Finds the most viewed videos of the last 30 days, then {ai} says which ideas to remake your own way. Takes about a minute. Nothing is downloaded or posted.</p>
        </form>
      </Card>}
      {source === "channel" && <Card className="space-y-5">
        <div className="flex flex-wrap items-end gap-4">
          {pickChannel}
          <Button variant="primary" disabled={!!busy || !channel} onClick={learn}>{busy === "learn" ? <><Loader2 size={15} className="animate-spin" /> Looking at your videos…</> : <><ChartNoAxesColumn size={15} /> Learn from my videos</>}</Button>
          <p className="w-full text-xs text-muted">Compares your best and worst videos of the last 90 days and adds up to 15 ideas below. Sends your video titles and numbers to {ai}. Needs 10 public videos.</p>
        </div>
        {learned && <>
          <div className="space-y-2"><h2 className="font-medium">What works, {learned.start} to {learned.end}</h2><p className="text-sm">{learned.pattern}</p></div>
          <div className="grid gap-5 lg:grid-cols-2"><Videos title="Best Shorts" rows={learned.shorts.best} /><Videos title="Weakest Shorts" rows={learned.shorts.worst} /><Videos title="Best long videos" rows={learned.long.best} /><Videos title="Weakest long videos" rows={learned.long.worst} /></div>
          {!!learned.topics.length && <div className="space-y-2"><h3 className="text-sm font-medium">Added to your ideas</h3><ul className="list-inside list-disc text-sm text-muted">{learned.topics.map((t) => <li key={t}>{t}</li>)}</ul></div>}
        </>}
      </Card>}
      <Notice>{fail || error || (source === "viral" && foundError)}</Notice>
      {source === "viral" && !!found?.length && <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3"><h2 className="mr-auto text-lg font-semibold">Found in the last 30 days</h2>{!!skips && <Button variant="ghost" aria-pressed={skipped} onClick={() => setSkipped(!skipped)}>{skipped ? "Hide" : "Show"} {skips} skipped</Button>}</div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{shown.map((v) => <Found key={v.video_id} v={v} busy={busy} onAdd={() => approve(v)} />)}</div>
      </section>}
      {source !== "theme" && <h2 className="text-lg font-semibold">Your ideas</h2>}
      {data && !topics.length && <p className="py-12 text-center text-sm text-muted">{data.topics.length ? "No topics match your search." : "No topics yet. Press Get ideas to fill this page."}</p>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {topics.map((t) => (
          <div key={t} className="flex flex-col gap-4 rounded-2xl border border-line bg-panel p-4.5 transition hover:border-white/20">
            <p className="text-[15px] leading-snug">{t}</p>
            <Button className="mt-auto self-start" disabled={!!busy} aria-label={`Make a Short about ${t}`} onClick={() => queue(t)}>{busy === t ? "Queuing…" : <>Make Short <ArrowRight size={14} /></>}</Button>
          </div>
        ))}
      </div>
    </div>
  );
}
