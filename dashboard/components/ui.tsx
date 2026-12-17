import type { ReactNode } from "react";
import type { Snapshot } from "@/lib/data";

const VIEWS = [
  { key: "k", label: "Operator (full detail)", token: () => process.env.KARTHIK_TOKEN },
  { key: "f", label: "Family 07", token: () => process.env.FAMILY07_TOKEN },
  { key: "a", label: "Mr Anand (one screen)", token: () => process.env.ANAND_TOKEN },
];

/** View switcher. Tokens are read server-side from env; this page set is intentionally open for evaluators. */
export function Nav({ view }: { view?: string }) {
  return (<nav className="nav"><span className="muted">View as:</span>{VIEWS.map(v => { const t = v.token(); return t ?
    <a key={v.key} href={`/${v.key}/${t}`} className={v.key === view ? "active" : ""}>{v.label}</a> : null; })}</nav>);
}

import Clock from "./Clock";

export function Shell({ snap, children, view }: { title?: string; snap: Snapshot; children: ReactNode; view?: string }) {
  return (<main>
    <Nav view={view} />
    <div className="board">
      {snap.isSample && <div className="banner">SAMPLE DATA: none of these numbers are real.</div>}
      {snap.halted && <div className="banner warn">Trading halted: portfolio drawdown reached 5%. Exits only.</div>}
      {children}
      <div className="foot"><div className="brand"><div className="logo">A</div><span>Anchorline News Pilot (Alpaca paper + Supabase)</span></div><Clock /></div>
    </div>
  </main>);
}

export const Tile = ({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) =>
  <div className={`tile ${className}`}><h3>{title}</h3>{children}</div>;

/** Big number with optional tint (ok = green with check, bad = red with !). */
export function Stat({ value, unit, label, tone }: { value: string; unit?: string; label: string; tone?: "ok" | "bad" }) {
  return (<div className={`stat ${tone ?? ""}`}>
    <div><span className="num">{value}{unit && <small>{unit}</small>}</span> <span className="lab">{label}</span></div>
    {tone && <div className={`badge ${tone}`}>{tone === "ok" ? "\u2713" : "!"}</div>}
  </div>);
}

export const Rows = ({ items }: { items: { l: string; r: ReactNode }[] }) =>
  <div className="rows">{items.map((i, k) => <div className="row" key={k}><span>{i.l}</span><span>{i.r}</span></div>)}
    {!items.length && <div className="row"><span className="muted">Nothing yet</span><span /></div>}</div>;

export const Section = ({ title, children }: { title: string; children: ReactNode }) => <div className="tile"><h3>{title}</h3>{children}</div>;

export function Curve({ data }: { data: { d: string; nav: number; spy: number }[] }) {
  if (data.length < 2) return <p className="muted">Not enough data yet for a curve (needs 2+ days).</p>;
  const W = 520, H = 190, L = 44, R = 10, T = 10, B = 24, all = data.flatMap((p) => [p.nav, p.spy]);
  const lo0 = Math.min(...all), hi0 = Math.max(...all), pad = (hi0 - lo0) * 0.15 || 100, lo = lo0 - pad, hi = hi0 + pad;
  const x = (i: number) => L + (i * (W - L - R)) / (data.length - 1), y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const line = (k: "nav" | "spy") => data.map((p, i) => `${x(i)},${y(p[k])}`).join(" ");
  const ticks = [lo, (lo + hi) / 2, hi];
  return (<svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Equity curve versus SPY" className="chart">
    {ticks.map((t, i) => <g key={i}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#32376b" /><text x={L - 6} y={y(t) + 4} fontSize="11" fill="#a9aed3" textAnchor="end">{Math.round(t).toLocaleString("en-US")}</text></g>)}
    <polyline points={line("spy")} fill="none" stroke="#8a90bd" strokeWidth="2" strokeDasharray="5 4" />
    <polyline points={line("nav")} fill="none" stroke="#5ab8f2" strokeWidth="2.5" />
    <text x={L} y={H - 6} fontSize="11" fill="#a9aed3">{data[0].d}</text><text x={W - R} y={H - 6} fontSize="11" fill="#a9aed3" textAnchor="end">{data[data.length - 1].d}</text>
  </svg>);
}
