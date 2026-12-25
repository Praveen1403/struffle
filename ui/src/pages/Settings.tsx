import { Check, Eye, KeyRound, Loader2, Search, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, cn, Input, Label, Notice, PageTitle, Textarea } from "@/components/ui";
import { api, type NewSettings, type Provider, type Settings as Saved } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const ABOUT: Record<string, string> = {
  "claude-cli": "Uses your Claude plan. No key.",
  anthropic: "Claude models with your own key.",
  openai: "GPT models with your own key.",
  gemini: "Gemini models with your own key.",
  openrouter: "Many models with one key.",
  ollama: "Free. Runs on this computer.",
  custom: "LM Studio or any OpenAI-style server.",
};
const VOICE_NAMES: Record<string, string> = { english: "English", hindi: "Hindi" };

const Section = ({ title, sub, children }: { title: string; sub?: ReactNode; children: ReactNode }) => (
  <section className="grid gap-x-10 gap-y-4 border-t border-line pt-8 lg:grid-cols-[240px_1fr]">
    <div><h2 className="text-lg font-semibold">{title}</h2>{sub && <p className="mt-1 text-sm text-muted">{sub}</p>}</div>
    <div className="space-y-4">{children}</div>
  </section>
);

/** Type a key, replace it or remove it. A saved key never comes back to this page. */
function KeyField({ title, saved, hint, value, onChange, onRemove }: { title: string; saved: boolean; hint?: ReactNode; value: string; onChange: (v: string) => void; onRemove: () => void }) {
  return (
    <Label title={title} hint={hint}>
      <span className="flex items-center gap-2">
        <Input type="password" autoComplete="off" spellCheck={false} value={value} placeholder={saved ? "A key is saved. Type a new one to replace it." : "Paste your key"} onChange={(e) => onChange(e.target.value)} />
        {saved && <Button variant="danger" onClick={(e) => { e.preventDefault(); onRemove(); }}>Remove</Button>}
      </span>
    </Label>
  );
}

/** The provider's own live list, with a search. An id that is not listed can be typed in. */
function ModelPicker({ provider, value, onChange }: { provider: Provider; value: string; onChange: (id: string) => void }) {
  const { data, error } = useApi(() => api.models(provider.name));
  const [find, setFind] = useState("");
  const list = (data ?? []).filter((m) => m.id.toLowerCase().includes(find.trim().toLowerCase()));
  return (
    <div className="space-y-2">
      <div className="flex items-baseline gap-2 text-sm"><span className="font-medium">Model</span><span className="truncate text-muted">{value || "none picked yet"}</span></div>
      <div className="relative"><Search size={15} className="absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" />
        <Input className="pl-9.5" type="search" aria-label="Search models" placeholder="Search, or type a model id" value={find} onChange={(e) => setFind(e.target.value)} /></div>
      {error ? <Notice>{error}</Notice> : !data ? <p className="flex items-center gap-2 text-sm text-muted"><Loader2 size={14} className="animate-spin" /> Asking {provider.label} for its models…</p> : (
        <div role="group" aria-label="Models" className="max-h-60 overflow-y-auto rounded-xl border border-line bg-bg p-1">
          {list.map((m) => (
            <button key={m.id} type="button" aria-pressed={m.id === value} onClick={() => onChange(m.id)} className={cn("flex w-full cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition hover:bg-raised", m.id === value && "bg-raised")}>
              <span className="mr-auto truncate">{m.id}</span>
              {m.vision && <span title="Can look at images (needed for painting videos)" className="flex items-center gap-1 text-xs text-muted"><Eye size={13} /> images</span>}
              {m.id === value && <Check size={15} className="text-accent" />}
            </button>
          ))}
          {!list.length && !find.trim() && <p className="px-3 py-2 text-sm text-muted">{provider.name === "ollama" ? "No models yet. Pull one in the terminal, for example: ollama pull qwen3.5" : "This server listed no models. Type an id above."}</p>}
        </div>
      )}
      {find.trim() && !data?.some((m) => m.id === find.trim()) && <Button onClick={() => { onChange(find.trim()); setFind(""); }}>Use "{find.trim()}"</Button>}
    </div>
  );
}

function ProviderForm({ provider: p, current, save }: { provider: Provider; current: boolean; save: (body: NewSettings) => Promise<string> }) {
  const [model, setModel] = useState(p.model);
  const [address, setAddress] = useState(p.address);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const cli = p.name === "claude-cli";
  const dirty = !current || model !== p.model || address !== p.address || !!key;
  const listed = cli ? false : p.own_address ? !!p.address && address === p.address : p.has_key || p.name === "anthropic"; // ask for models only once there is something to ask with

  const needs = p.needs_key && !p.own_address && p.name !== "anthropic" && !p.has_key && !key.trim() ? "Paste your key first" : p.own_address && !address.trim() ? "Type the address first" : listed && !model ? "Pick a model first" : "";

  const run = async (body: NewSettings, done: string) => {
    setBusy("save");
    const e = await save(body);
    setError(e);
    if (!e) { setKey(""); toast.success(done); }
    setBusy("");
  };
  const test = async () => {
    setBusy("test"); setError("");
    try { const r = await api.testAI(); toast.success(`${p.label} answered${r.model ? ` with ${r.model}` : ""}.`); } catch (e) { setError((e as Error).message); }
    setBusy("");
  };
  return (
    <Card className="space-y-5">
      {!p.installed && <Notice>The Claude command line is not installed. Get it at code.claude.com, or pick another AI.</Notice>}
      {p.own_address && <Label title="Address" hint={p.name === "ollama" ? "Keep this unless Ollama runs on another computer." : "Ends in /v1 for most servers. Changing it removes the saved key."}><Input value={address} placeholder="http://localhost:1234/v1" onChange={(e) => setAddress(e.target.value)} /></Label>}
      {p.needs_key && <KeyField title={`${p.label} key${p.name === "custom" ? " (if the server needs one)" : ""}`} saved={p.has_key} value={key} onChange={setKey} onRemove={() => run({ provider: p.name, key: "" }, "Key removed")}
        hint={<span className="flex items-center gap-1.5"><KeyRound size={12} className="shrink-0" /> Saved in the .env file on this computer. It is only sent to {p.name === "custom" ? "that address" : p.label} and never shown again.</span>} />}
      {cli ? <Label title="Model (optional)" hint="Leave empty for the one your Claude plan uses."><Input value={model} placeholder="for example claude-opus-5-6" onChange={(e) => setModel(e.target.value)} /></Label>
        : listed ? <ModelPicker key={`${p.address}${p.has_key}`} provider={p} value={model} onChange={setModel} /> : <p className="text-sm text-muted">Save your {p.own_address ? "address" : "key"} first. Then the models show up here.</p>}
      <Notice>{error}</Notice>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" disabled={!!busy || !dirty || !!needs} title={needs} onClick={() => run({ provider: p.name, model, ...(p.own_address ? { address } : {}), ...(key.trim() ? { key: key.trim() } : {}) }, cli || model ? `Struffle now uses ${p.label}` : "Saved. Now pick a model.")}>{busy === "save" ? "Saving…" : current ? "Save" : `Use ${p.label}`}</Button>
        <Button disabled={!!busy || dirty} title={dirty ? "Save first" : ""} onClick={test}>{busy === "test" ? <><Loader2 size={15} className="animate-spin" /> Asking…</> : "Test"}</Button>
        <span className="text-xs text-muted">Test asks one tiny question.</span>
      </div>
    </Card>
  );
}

function AI({ settings, save }: { settings: Saved; save: (body: NewSettings) => Promise<string> }) {
  const [pick, setPick] = useState(settings.provider);
  const provider = settings.providers.find((p) => p.name === pick) ?? settings.providers[0];
  return (
    <Section title="AI for scripts" sub="Writes your scripts and ideas. Painting videos need a model that can look at images.">
      <div role="group" aria-label="AI provider" className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
        {settings.providers.map((p) => (
          <button key={p.name} type="button" aria-pressed={p.name === provider.name} onClick={() => setPick(p.name)} className={cn("flex cursor-pointer flex-col rounded-2xl border border-line bg-panel p-4 text-left transition hover:border-white/20", p.name === provider.name && "border-accent/70 bg-raised")}>
            <span className="flex items-center gap-1.5 text-sm font-semibold">{p.name === settings.provider && <Check size={15} aria-label="In use" className="shrink-0 text-accent" />}{p.label}</span>
            <span className="mt-1 block text-xs text-muted">{p.name === settings.provider ? "In use. " : ""}{ABOUT[p.name]}</span>
          </button>
        ))}
      </div>
      <ProviderForm key={provider.name} provider={provider} current={provider.name === settings.provider} save={save} />
    </Section>
  );
}

function Identity({ settings, save }: { settings: Saved; save: (body: NewSettings) => Promise<string> }) {
  const [c, setC] = useState(settings.channel);
  const [error, setError] = useState("");
  const same = JSON.stringify(c) === JSON.stringify(settings.channel);
  const go = async () => {
    const e = await save({ channel_name: c.name, channel_handle: c.handle, channel_about: c.about });
    setError(e);
    if (!e) toast.success("Channel details saved");
  };
  return (
    <Section title="Your channel" sub="Shapes how scripts are written and what is shown on the video.">
      <Card className="grid gap-4 sm:grid-cols-2">
        <Label title="Name"><Input value={c.name} maxLength={100} placeholder="My Channel" onChange={(e) => setC({ ...c, name: e.target.value })} /></Label>
        <Label title="Handle" hint="Shown small on Shorts. Leave empty for none."><Input value={c.handle} maxLength={100} placeholder="@mychannel" onChange={(e) => setC({ ...c, handle: e.target.value })} /></Label>
        <div className="sm:col-span-2"><Label title="What is it about?" hint="One or two sentences. The AI reads this before every script."><Textarea rows={2} maxLength={500} value={c.about} placeholder="Short science stories for curious beginners." onChange={(e) => setC({ ...c, about: e.target.value.replace(/\n/g, " ") })} /></Label></div>
        <div className="space-y-3 sm:col-span-2"><Notice>{error}</Notice><Button variant="primary" disabled={same} onClick={go}>Save channel</Button></div>
      </Card>
    </Section>
  );
}

function Footage({ settings, save }: { settings: Saved; save: (body: NewSettings) => Promise<string> }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const run = async (value: string, done: string) => { const e = await save({ pexels_key: value }); setError(e); if (!e) { setKey(""); toast.success(done); } };
  return (
    <Section title="Stock footage" sub="Optional. Without a key, scenes use AI images.">
      <Card className="space-y-4">
        <KeyField title="Pexels key" saved={settings.pexels} value={key} onChange={setKey} onRemove={() => run("", "Key removed")} hint="Free at pexels.com/api." />
        <Notice>{error}</Notice>
        <Button variant="primary" disabled={!key.trim()} onClick={() => run(key.trim(), "Pexels key saved")}>Save key</Button>
      </Card>
    </Section>
  );
}

function YouTube() {
  const { data: channels, reload } = useApi(api.channels, [], 2500);
  const [error, setError] = useState("");
  const connect = async (name: string) => {
    setError("");
    try { await api.connect(name); reload(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <Section title="YouTube" sub="Edit channels.toml to add or change a channel. Connecting opens a Google sign-in in your browser.">
      <Notice>{error}</Notice>
      <Card className="divide-y divide-line py-1">
        {channels && !channels.length && <p className="py-4 text-sm text-muted">No channels yet. Run setup, then edit channels.toml.</p>}
        {channels?.map((c) => (
          <div key={c.name} className="flex flex-wrap items-center gap-3 py-4">
            <div className="mr-auto min-w-0">
              <p className="font-medium">{c.name} <span className="text-sm font-normal text-muted">{c.handle || "no handle set"}</span></p>
              <p className="text-xs text-muted">{c.timezone} · {c.language} · made for kids: {c.made_for_kids ? "yes" : "no"}</p>
              {c.auth.error && <p className="mt-1 text-xs text-red-300">{c.auth.error}</p>}
            </div>
            {c.signed_in && <Badge className="bg-emerald-500/15 text-emerald-300"><Check size={12} /> signed in</Badge>}
            <Button disabled={c.auth.running} onClick={() => connect(c.name)}>{c.auth.running ? "Waiting for your browser…" : c.signed_in ? "Reconnect" : "Connect"}</Button>
          </div>
        ))}
      </Card>
    </Section>
  );
}

export function Settings() {
  const { data: settings, error, setData } = useApi(api.settings);
  /** Returns the error text, or "" when saved. */
  const save = async (body: NewSettings) => {
    try { setData(await api.saveSettings(body)); return ""; } catch (e) { return (e as Error).message; }
  };
  return (
    <div className="space-y-10">
      <PageTitle title="Settings" sub="Everything is saved on this computer, and the command line uses it too." />
      <Notice>{error}</Notice>
      {settings && <AI settings={settings} save={save} />}
      {settings && <Identity settings={settings} save={save} />}
      {settings && <Footage settings={settings} save={save} />}
      <YouTube />
      {settings && (
        <Section title="Setup" sub="What this computer has ready.">
          <Card className="divide-y divide-line py-1">
            {settings.checks.map((c) => (
              <div key={c.id} className="flex items-start gap-3 py-3 text-sm">
                {c.ok ? <Check size={17} aria-label="Ready" className="mt-0.5 shrink-0 text-emerald-400" /> : <X size={17} aria-label="Missing" className={cn("mt-0.5 shrink-0", c.needed ? "text-red-400" : "text-muted")} />}
                <span className="min-w-0"><span className="font-medium">{c.label}</span>{!c.ok && <span className="block text-muted">{c.needed ? "" : "Optional: "}{c.fix}</span>}</span>
              </div>
            ))}
          </Card>
        </Section>
      )}
      {settings && (
        <Section title="Voices" sub="Type one of these under Options when you make a video.">
          {Object.entries(settings.voices).map(([lang, names]) => <div key={lang} className="flex flex-wrap items-center gap-1.5"><span className="w-16 text-sm text-muted">{VOICE_NAMES[lang] ?? lang}</span>{names.map((n) => <Badge key={n} className="text-text">{n}</Badge>)}</div>)}
        </Section>
      )}
    </div>
  );
}
