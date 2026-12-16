import "server-only";
import { timingSafeEqual } from "node:crypto";

export type Trade = { trade_id: string; ticker: string; news_url: string; source: string; reason: string; rule_version: number;
  entry_time: string | null; entry_price: number | null; exit_time: string | null; exit_price: number | null; qty: number | null;
  pnl: number | null; spy_return: number | null; status: string; exit_reason?: string | null };
export type Snapshot = { isSample: boolean; startNav: number; curve: { d: string; nav: number; spy: number }[]; trades: Trade[];
  rules: { version: number; note: string; applied_from: string; source: string }[];
  trust: { source: string; trust: number; alpha: number; beta: number; version: number }[];
  costs: { day: string; llm: number; infra: number }[];
  ignored: { created_at: string; from_addr: string; subject: string; reason: string }[];
  halted: boolean; status: string; families: { id: string; name: string; ownership_pct: number }[] };

const START = 100000;
const SB = process.env.SUPABASE_URL, KEY = process.env.SUPABASE_SERVICE_KEY;

async function q<T>(path: string): Promise<T> {
  const r = await fetch(`${SB}/rest/v1/${path}`, { headers: { apikey: KEY!, Authorization: `Bearer ${KEY}` }, cache: "no-store" });
  if (!r.ok) throw new Error(`supabase ${path}: ${r.status}`);
  return r.json();
}

function sample(): Snapshot {
  // Clearly labelled demo data so every page renders before the live pipeline is connected.
  const days = ["2026-12-14", "2026-12-15", "2026-12-16"], nav = [100000, 100420, 100210], spy = [100000, 100150, 99980];
  return { isSample: true, startNav: START, curve: days.map((d, i) => ({ d, nav: nav[i], spy: spy[i] })),
    trades: [{ trade_id: "SAMPLE-1", ticker: "ACME", news_url: "https://www.sec.gov/", source: "edgar", reason: "Sample trade: example thesis text.",
      rule_version: 1, entry_time: "2026-12-14T19:00:00Z", entry_price: 100, exit_time: "2026-12-15T20:30:00Z", exit_price: 103, qty: 65,
      pnl: 195, spy_return: 0.0015, status: "closed", exit_reason: "day3_exit" }],
    rules: [{ version: 1, note: "Seed rules", applied_from: "2026-12-14", source: "seed" }],
    trust: [{ source: "edgar", trust: 0.8, alpha: 8, beta: 2, version: 1 }, { source: "prnewswire", trust: 0.6, alpha: 6, beta: 4, version: 1 }],
    costs: [{ day: "2026-12-15", llm: 0.42, infra: 0 }], ignored: [], halted: false, status: "Sample data: pipeline not connected yet",
    families: Array.from({ length: 14 }, (_, i) => ({ id: `F${String(i + 1).padStart(2, "0")}`, name: `Family ${String(i + 1).padStart(2, "0")}`, ownership_pct: i === 6 ? 7.5 : 6.5 })) };
}

export async function load(): Promise<Snapshot> {
  if (!SB || !KEY) return sample();
  const [eq, trades, rules, trust, costs, emails, fams, runs] = await Promise.all([
    q<any[]>("equity_snapshots?select=*&order=day"), q<Trade[]>("trades?select=*&order=entry_time.desc.nullslast"),
    q<any[]>("rules?select=*&order=version.desc"), q<any[]>("source_trust?select=*&order=version.desc"),
    q<any[]>("costs?select=*&order=day"), q<any[]>("emails?select=*&direction=eq.in&acted_on=eq.false&order=created_at.desc&limit=50"),
    q<any[]>("families?select=id,name,ownership_pct"), q<any[]>("runs?select=*&order=id.desc&limit=1")]);
  const latest: Record<string, any> = {};
  for (const t of trust) if (!latest[t.source]) latest[t.source] = t;
  const byDay: Record<string, { day: string; llm: number; infra: number }> = {};
  for (const c of costs) { const b = (byDay[c.day] ??= { day: c.day, llm: 0, infra: 0 }); b.llm += +c.llm_usd; b.infra += +c.infra_usd; }
  const last = eq[eq.length - 1];
  return { isSample: false, startNav: START, curve: eq.map((e) => ({ d: e.day, nav: +e.nav, spy: +e.spy_nav })),
    trades: trades.map((t) => ({ ...t, pnl: t.pnl == null ? null : +t.pnl })), rules,
    trust: Object.values(latest).map((t: any) => ({ source: t.source, trust: t.trust, alpha: t.alpha, beta: t.beta, version: t.version })),
    costs: Object.values(byDay), ignored: emails, halted: !!last?.halted,
    status: runs[0] ? `Last run: ${runs[0].job} (${runs[0].status})` : "No runs yet", families: fams.map((f) => ({ ...f, ownership_pct: +f.ownership_pct })) };
}

function same(a: string, b: string) {
  const x = Buffer.from(a), y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}
export function tokenOk(role: "karthik" | "anand", token: string) {
  const env = role === "karthik" ? process.env.KARTHIK_TOKEN : process.env.ANAND_TOKEN;
  return !!env && same(env, token);
}
/** Family tokens live in the families table (live) or FAMILY07_TOKEN (sample). Returns only that family. */
export async function familyForToken(token: string) {
  if (SB && KEY) {
    const rows = await q<any[]>(`families?select=id,name,ownership_pct&token=eq.${encodeURIComponent(token)}`);
    return rows[0] ? { ...rows[0], ownership_pct: +rows[0].ownership_pct } : null;
  }
  const t = process.env.FAMILY07_TOKEN;
  return t && same(t, token) ? { id: "F07", name: "Family 07", ownership_pct: 7.5 } : null;
}

export const money = (n: number) => (n < 0 ? "-" : "") + "$" + Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const pct = (n: number) => (n >= 0 ? "+" : "") + (n * 100).toFixed(2) + "%";
export function perf(s: Snapshot) {
  const l = s.curve[s.curve.length - 1] ?? { nav: s.startNav, spy: s.startNav };
  const closed = s.trades.filter((t) => t.status === "closed" && t.pnl != null);
  const wins = closed.filter((t) => (t.pnl as number) > 0).length;
  return { nav: l.nav, ret: l.nav / s.startNav - 1, spy: l.spy / s.startNav - 1, trades: s.trades.length, closed: closed.length,
    winRate: closed.length ? wins / closed.length : null, open: s.trades.filter((t) => t.status === "open").length };
}
