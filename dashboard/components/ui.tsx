import type { ReactNode } from "react";
import type { Snapshot } from "@/lib/data";

export function Shell({ title, snap, children }: { title: string; snap: Snapshot; children: ReactNode }) {
  return (<main>
    <h1>{title}</h1>
    {snap.isSample && <div className="banner">SAMPLE DATA: the trading pipeline is not connected to Supabase yet, so none of these numbers are real.</div>}
    {snap.halted && <div className="banner warn">Trading halted: portfolio drawdown reached 5%. Exits only.</div>}
    {children}
  </main>);
}
export const Card = ({ label, value, sub }: { label: string; value: string; sub?: string }) =>
  <div className="card"><div className="label">{label}</div><div className="value">{value}</div>{sub && <div className="sub">{sub}</div>}</div>;
export const Section = ({ title, children }: { title: string; children: ReactNode }) => <section><h2>{title}</h2>{children}</section>;

export function Curve({ data }: { data: { d: string; nav: number; spy: number }[] }) {
  if (data.length < 2) return <p className="muted">Not enough data yet for a curve.</p>;
  const W = 640, H = 200, P = 28, all = data.flatMap((p) => [p.nav, p.spy]);
  const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const x = (i: number) => P + (i * (W - 2 * P)) / (data.length - 1), y = (v: number) => H - P - ((v - lo) / span) * (H - 2 * P);
  const line = (k: "nav" | "spy") => data.map((p, i) => `${x(i)},${y(p[k])}`).join(" ");
  return (<svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Equity curve versus SPY" className="curve">
    <polyline points={line("spy")} fill="none" stroke="#8a94a6" strokeWidth="2" strokeDasharray="5 4" />
    <polyline points={line("nav")} fill="none" stroke="#0b6bcb" strokeWidth="2.5" />
    <text x={P} y={14} fontSize="11" fill="#0b6bcb">Portfolio</text><text x={P + 70} y={14} fontSize="11" fill="#667">SPY</text>
    <text x={P} y={H - 6} fontSize="10" fill="#667">{data[0].d}</text><text x={W - P} y={H - 6} fontSize="10" fill="#667" textAnchor="end">{data[data.length - 1].d}</text>
  </svg>);
}
