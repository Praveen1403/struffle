import { useState } from "react";
import { Button, Card, Input, Label, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { go } from "@/lib/route";
import { useApi } from "@/lib/useApi";

export function Ideas() {
  const { data, error, reload } = useApi(api.ideas);
  const [n, setN] = useState(30);
  const [theme, setTheme] = useState("");
  const [find, setFind] = useState("");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [fail, setFail] = useState("");

  const generate = async () => {
    setBusy("generate"); setFail(""); setNote("");
    try { const r = await api.generateIdeas(n, theme); setNote(`Added ${r.added} new ideas.`); reload(); } catch (e) { setFail((e as Error).message); }
    setBusy("");
  };
  const queue = async (topic: string) => {
    setBusy(topic); setFail("");
    try { const job = await api.addJob("short", "my-channel", { topic }); go("create", { job: job.id }); } catch (e) { setFail((e as Error).message); setBusy(""); }
  };
  const topics = (data?.topics ?? []).filter((t) => t.toLowerCase().includes(find.toLowerCase()));
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(300px,380px)_1fr]">
      <Card className="h-fit space-y-4">
        <h1 className="text-xl font-semibold">Ideas</h1>
        <p className="text-sm text-muted">Claude writes new Short topics and adds the new ones to topics.txt. This uses your Claude quota.</p>
        <Label title="How many"><Input type="number" min={1} max={60} value={n} onChange={(e) => setN(Number(e.target.value))} /></Label>
        <Label title="Theme (optional)"><Input value={theme} maxLength={60} placeholder="sleep, money, kindness…" onChange={(e) => setTheme(e.target.value)} /></Label>
        <Button variant="primary" className="w-full" disabled={!!busy} onClick={generate}>{busy === "generate" ? "Thinking… (about a minute)" : "Generate ideas"}</Button>
        <Notice>{fail}</Notice><Notice tone="info">{note}</Notice>
      </Card>
      <Card className="space-y-3">
        <div className="flex items-center gap-3">
          <h2 className="mr-auto whitespace-nowrap font-semibold">{data?.topics.length ?? 0} topics</h2>
          <Input className="w-56" placeholder="Search" value={find} onChange={(e) => setFind(e.target.value)} />
        </div>
        <Notice>{error}</Notice>
        <ul className="divide-y divide-line">
          {topics.map((t) => (
            <li key={t} className="flex items-center gap-3 py-2">
              <span className="mr-auto text-sm">{t}</span>
              <Button disabled={!!busy} onClick={() => queue(t)}>{busy === t ? "Queuing…" : "Make Short"}</Button>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
