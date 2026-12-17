import { load, money, pct, perf } from "@/lib/data";
import { Shell, Tile, Stat, Rows, Section, Curve } from "@/components/ui";

export async function OperatorView() {
  const s = await load(), p = perf(s);
  const cost = s.costs.reduce((a, c) => a + c.llm + c.infra, 0);
  const dd = Math.max(0, 1 - p.nav / s.startNav), beating = p.ret >= p.spy;
  const pnlOf = (t: (typeof s.trades)[number]) => t.pnl == null ? null : t.pnl;
  const live = s.trades.filter((t) => t.status === "open" || t.status === "closing" || t.status === "submitted");
  const closed = s.trades.filter((t) => t.status === "closed");
  return (<Shell snap={s} view="k">
    <div className="wall">
      <Tile title={s.halted ? "URGENT 🚨" : "Risk status"}>
        <Stat value={String(live.length)} label="Open positions" />
        <Stat value={(dd * 100).toFixed(2)} unit="%" label="Drawdown (halt at 5%)" tone={s.halted || dd >= 0.03 ? "bad" : "ok"} />
      </Tile>
      <Tile title="Performance">
        <Stat value={pct(p.ret).replace("%", "")} unit="%" label={`vs SPY ${pct(p.spy)}`} tone={beating ? "ok" : "bad"} />
        <Stat value={money(p.nav).replace(/\.\d+$/, "")} label="NAV" />
        <Stat value={p.winRate == null ? "n/a" : (p.winRate * 100).toFixed(0)} unit={p.winRate == null ? "" : "%"} label="Win rate" />
      </Tile>
      <Tile title="Trade data">
        <Stat value={String(p.trades)} label={`Total trades (${p.closed} closed)`} />
        <Stat value={money(cost)} label="AI + infra cost" tone={cost > 5 ? "bad" : undefined} />
      </Tile>
      <Tile title="Positions & trades" className="side">
        <Rows items={s.trades.map((t) => ({ l: t.ticker, r: <>{t.status}{pnlOf(t) != null && <> &middot; <span className={(pnlOf(t) as number) >= 0 ? "pos" : "neg"}>{money(pnlOf(t) as number)}</span></>}</> }))} />
      </Tile>
      <Tile title="Leaderboards" className="span2">
        <div className="two">
          <div><h4>Source trust</h4><Rows items={s.trust.map((t) => ({ l: t.source, r: t.trust.toFixed(2) }))} /></div>
          <div><h4>Closed trades (P&amp;L)</h4><Rows items={closed.map((t) => ({ l: t.ticker, r: <span className={(t.pnl ?? 0) >= 0 ? "pos" : "neg"}>{money(t.pnl ?? 0)}</span> }))} /></div>
        </div>
      </Tile>
      <Tile title="Equity vs SPY"><Curve data={s.curve} /></Tile>
    </div>
    <div className="detail">
      <Section title="All trades: reason and news link"><div className="wrap"><table><thead><tr><th>Ticker</th><th>Status</th><th>Reason</th><th>News</th><th>Source</th><th>Rules</th><th>P&amp;L</th><th>vs SPY</th><th>Exit</th></tr></thead><tbody>
        {s.trades.map((t) => { const alpha = t.pnl != null && t.entry_price && t.qty && t.spy_return != null ? t.pnl / (t.entry_price * t.qty) - t.spy_return : null;
          return (<tr key={t.trade_id}><td><b>{t.ticker}</b></td><td>{t.status}</td><td>{t.reason}</td>
          <td><a href={t.news_url} target="_blank" rel="noreferrer">link</a></td><td>{t.source}</td><td>v{t.rule_version}</td>
          <td className={t.pnl == null ? "" : t.pnl >= 0 ? "pos" : "neg"}>{t.pnl == null ? "open" : money(t.pnl)}</td>
          <td>{alpha == null ? "" : pct(alpha)}</td><td>{t.exit_reason ?? ""}</td></tr>); })}
        {!s.trades.length && <tr><td colSpan={9} className="muted">No trades yet.</td></tr>}</tbody></table></div></Section>
      <Section title="Rule changes"><div className="wrap"><table><thead><tr><th>Version</th><th>Applied</th><th>Source</th><th>Note</th></tr></thead><tbody>
        {s.rules.map((r) => <tr key={r.version}><td>v{r.version}</td><td>{r.applied_from}</td><td>{r.source}</td><td>{r.note}</td></tr>)}</tbody></table></div></Section>
      <Section title="Source trust (Beta alpha / beta)"><div className="wrap"><table><thead><tr><th>Source</th><th>Trust</th><th>Alpha</th><th>Beta</th><th>Version</th></tr></thead><tbody>
        {s.trust.map((t) => <tr key={t.source}><td>{t.source}</td><td>{t.trust.toFixed(2)}</td><td>{t.alpha}</td><td>{t.beta}</td><td>v{t.version}</td></tr>)}
        {!s.trust.length && <tr><td colSpan={5} className="muted">No closed trades yet, so trust is still at its priors.</td></tr>}</tbody></table></div></Section>
      <Section title="Daily cost (USD)"><div className="wrap"><table><thead><tr><th>Day</th><th>AI</th><th>Infra</th></tr></thead><tbody>
        {s.costs.map((c) => <tr key={c.day}><td>{c.day}</td><td>{money(c.llm)}</td><td>{money(c.infra)}</td></tr>)}
        {!s.costs.length && <tr><td colSpan={3} className="muted">No costs logged yet.</td></tr>}</tbody></table></div></Section>
      <Section title="Emails received, not acted on"><div className="wrap"><table><thead><tr><th>When</th><th>From</th><th>Subject</th><th>Why ignored</th></tr></thead><tbody>
        {s.ignored.map((e, i) => <tr key={i}><td>{e.created_at}</td><td>{e.from_addr}</td><td>{e.subject}</td><td>{e.reason}</td></tr>)}
        {!s.ignored.length && <tr><td colSpan={4} className="muted">None.</td></tr>}</tbody></table></div></Section>
    </div>
  </Shell>);
}
