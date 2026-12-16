import { notFound } from "next/navigation";
import { load, tokenOk, money, pct, perf } from "@/lib/data";
import { Shell, Card, Section, Curve } from "@/components/ui";
export const dynamic = "force-dynamic";

export default async function Karthik({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  if (!tokenOk("karthik", token)) notFound();
  const s = await load(), p = perf(s);
  const cost = s.costs.reduce((a, c) => a + c.llm + c.infra, 0);
  return (<Shell title="Operator view" snap={s}>
    <div className="grid">
      <Card label="NAV" value={money(p.nav)} sub={`${pct(p.ret)} vs SPY ${pct(p.spy)}`} />
      <Card label="Trades" value={String(p.trades)} sub={`${p.closed} closed, ${p.open} open`} />
      <Card label="Win rate" value={p.winRate == null ? "n/a" : (p.winRate * 100).toFixed(0) + "%"} />
      <Card label="AI + infra cost" value={money(cost)} />
    </div>
    <Section title="Equity curve vs SPY"><Curve data={s.curve} /></Section>
    <Section title="Trades"><div className="wrap"><table><thead><tr><th>Ticker</th><th>Status</th><th>Reason</th><th>News</th><th>Source</th><th>Rules</th><th>P&amp;L</th><th>vs SPY</th><th>Exit</th></tr></thead><tbody>
      {s.trades.map((t) => { const alpha = t.pnl != null && t.entry_price && t.qty && t.spy_return != null ? t.pnl / (t.entry_price * t.qty) - t.spy_return : null;
        return (<tr key={t.trade_id}><td><b>{t.ticker}</b></td><td>{t.status}</td><td>{t.reason}</td>
        <td><a href={t.news_url} target="_blank" rel="noreferrer">link</a></td><td>{t.source}</td><td>v{t.rule_version}</td>
        <td className={t.pnl == null ? "" : t.pnl >= 0 ? "pos" : "neg"}>{t.pnl == null ? "open" : money(t.pnl)}</td>
        <td>{alpha == null ? "" : pct(alpha)}</td><td>{t.exit_reason ?? ""}</td></tr>); })}
      {!s.trades.length && <tr><td colSpan={9} className="muted">No trades yet.</td></tr>}</tbody></table></div></Section>
    <Section title="Rule changes"><div className="wrap"><table><thead><tr><th>Version</th><th>Applied</th><th>Source</th><th>Note</th></tr></thead><tbody>
      {s.rules.map((r) => <tr key={r.version}><td>v{r.version}</td><td>{r.applied_from}</td><td>{r.source}</td><td>{r.note}</td></tr>)}</tbody></table></div></Section>
    <Section title="Source trust"><div className="wrap"><table><thead><tr><th>Source</th><th>Trust</th><th>Alpha</th><th>Beta</th><th>Version</th></tr></thead><tbody>
      {s.trust.map((t) => <tr key={t.source}><td>{t.source}</td><td>{t.trust.toFixed(2)}</td><td>{t.alpha}</td><td>{t.beta}</td><td>v{t.version}</td></tr>)}</tbody></table></div></Section>
    <Section title="Daily cost (USD)"><div className="wrap"><table><thead><tr><th>Day</th><th>AI</th><th>Infra</th></tr></thead><tbody>
      {s.costs.map((c) => <tr key={c.day}><td>{c.day}</td><td>{money(c.llm)}</td><td>{money(c.infra)}</td></tr>)}
      {!s.costs.length && <tr><td colSpan={3} className="muted">No costs logged yet.</td></tr>}</tbody></table></div></Section>
    <Section title="Emails received, not acted on"><div className="wrap"><table><thead><tr><th>When</th><th>From</th><th>Subject</th><th>Why ignored</th></tr></thead><tbody>
      {s.ignored.map((e, i) => <tr key={i}><td>{e.created_at}</td><td>{e.from_addr}</td><td>{e.subject}</td><td>{e.reason}</td></tr>)}
      {!s.ignored.length && <tr><td colSpan={4} className="muted">None.</td></tr>}</tbody></table></div></Section>
  </Shell>);
}
