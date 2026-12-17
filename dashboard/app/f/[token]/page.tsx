import { notFound } from "next/navigation";
import { load, familyForToken, money, pct, perf } from "@/lib/data";
import { Shell, Tile, Stat, Rows } from "@/components/ui";
export const dynamic = "force-dynamic";

export default async function Family({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const fam = await familyForToken(token);
  if (!fam) notFound();
  const s = await load(), p = perf(s), share = fam.ownership_pct / 100;
  // Only this family's own figures leave this function: no other family, no firm-wide trade detail.
  const mine = s.trades.filter((t) => t.status === "closed" && t.pnl != null && t.entry_price && t.qty);
  const pnl = (p.nav - s.startNav) * share;
  return (<Shell snap={s} view="f">
    <div className="wall">
      <Tile title={fam.name}><Stat value={money(p.nav * share).replace(/\.\d+$/, "")} label={`Your share (${fam.ownership_pct}%)`} />
        <Stat value={money(pnl)} label={`Your P&L (${pct(p.ret)} vs SPY ${pct(p.spy)})`} tone={pnl >= 0 ? "ok" : "bad"} /></Tile>
      <Tile title="Your trades" className="span2">
        <Rows items={mine.map((t) => ({ l: `${t.ticker} · ${t.entry_time?.slice(0, 10)} → ${t.exit_time?.slice(0, 10)}`,
          r: <><span>{pct((t.pnl as number) / (t.entry_price! * t.qty!))}</span> &middot; <span className={(t.pnl as number) >= 0 ? "pos" : "neg"}>{money((t.pnl as number) * share)}</span></> }))} />
      </Tile>
    </div>
  </Shell>);
}
