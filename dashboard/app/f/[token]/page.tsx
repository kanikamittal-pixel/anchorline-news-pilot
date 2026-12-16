import { notFound } from "next/navigation";
import { load, familyForToken, money, pct, perf } from "@/lib/data";
import { Shell, Card, Section } from "@/components/ui";
export const dynamic = "force-dynamic";

export default async function Family({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const fam = await familyForToken(token);
  if (!fam) notFound();
  const s = await load(), p = perf(s), share = fam.ownership_pct / 100;
  // Only this family's own figures leave this function: no other family, no firm-wide trade detail.
  const mine = s.trades.filter((t) => t.status === "closed" && t.pnl != null && t.entry_price && t.qty);
  return (<Shell title={fam.name} snap={s} view="f">
    <div className="grid">
      <Card label="Your share of NAV" value={money(p.nav * share)} sub={`${fam.ownership_pct}% of the portfolio`} />
      <Card label="Your P&L" value={money((p.nav - s.startNav) * share)} sub={`${pct(p.ret)} vs SPY ${pct(p.spy)}`} />
    </div>
    <Section title="Trades"><div className="wrap"><table><thead><tr><th>Stock</th><th>Opened</th><th>Closed</th><th>Return</th><th>Your P&amp;L</th></tr></thead><tbody>
      {mine.map((t) => <tr key={t.trade_id}><td><b>{t.ticker}</b></td><td>{t.entry_time?.slice(0, 10)}</td><td>{t.exit_time?.slice(0, 10)}</td>
        <td>{pct((t.pnl as number) / (t.entry_price! * t.qty!))}</td><td className={(t.pnl as number) >= 0 ? "pos" : "neg"}>{money((t.pnl as number) * share)}</td></tr>)}
      {!mine.length && <tr><td colSpan={5} className="muted">No closed trades yet.</td></tr>}</tbody></table></div></Section>
  </Shell>);
}
