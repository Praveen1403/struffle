import { Check, X } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

const Yes = ({ ok }: { ok: boolean }) => (ok ? <Check size={16} className="text-emerald-400" /> : <X size={16} className="text-red-400" />);
const KEY_NAMES: Record<string, string> = { PEXELS_API_KEY: "Pexels API key", claude_cli: "Claude command line", google_client_file: "Google client file", whisper_model: "Whisper model" };

export function Settings() {
  const { data: channels, reload } = useApi(api.channels, [], 2500);
  const { data: settings } = useApi(api.settings);
  const [error, setError] = useState("");
  const connect = async (name: string) => {
    setError("");
    try { await api.connect(name); reload(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Settings</h1>
      <Notice>{error}</Notice>
      <Card className="space-y-4">
        <h2 className="font-semibold">Channels</h2>
        <p className="text-sm text-muted">Edit channels.toml to change a channel. Connecting opens a Google sign-in in your browser on this Mac.</p>
        <div className="divide-y divide-line">
          {channels?.map((c) => (
            <div key={c.name} className="flex flex-wrap items-center gap-3 py-3">
              <div className="mr-auto">
                <p className="font-medium">{c.name} <span className="text-sm font-normal text-muted">{c.handle || "no handle set"}</span></p>
                <p className="text-xs text-muted">{c.slots.join(", ")} · {c.timezone} · {c.language} · made for kids: {c.made_for_kids ? "yes" : "no"}</p>
                {c.auth.error && <p className="mt-1 text-xs text-red-300">{c.auth.error}</p>}
              </div>
              {c.signed_in ? <Badge className="bg-emerald-500/15 text-emerald-300">signed in</Badge> : <Badge>not signed in</Badge>}
              <Button disabled={c.auth.running} onClick={() => connect(c.name)}>{c.auth.running ? "Waiting for your browser…" : c.signed_in ? "Reconnect" : "Connect"}</Button>
            </div>
          ))}
        </div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="font-semibold">Set up</h2>
          <p className="text-sm text-muted">Only yes or no. Keys are never shown here.</p>
          {settings && Object.entries(settings.keys).map(([k, ok]) => <div key={k} className="flex items-center justify-between text-sm"><span>{KEY_NAMES[k] ?? k}</span><Yes ok={ok} /></div>)}
        </Card>
        <Card className="space-y-3">
          <h2 className="font-semibold">Voices</h2>
          {settings && Object.entries(settings.voices).map(([lang, names]) => (
            <div key={lang}><p className="mb-1 text-sm capitalize text-muted">{lang}</p><div className="flex flex-wrap gap-1.5">{names.map((n) => <Badge key={n}>{n}</Badge>)}</div></div>
          ))}
        </Card>
      </div>
    </div>
  );
}
