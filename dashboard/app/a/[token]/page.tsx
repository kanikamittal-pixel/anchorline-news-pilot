import { notFound } from "next/navigation";
import { load, tokenOk, money, pct, perf } from "@/lib/data";
import { Shell, Tile, Stat, Curve } from "@/components/ui";
export const dynamic = "force-dynamic";

export default async function Anand({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  if (!tokenOk("anand", token)) notFound();
  const s = await load(), p = perf(s);
  return (<Shell snap={s} view="a">
    <div className="wall">
      <Tile title="Portfolio"><Stat value={money(p.nav).replace(/\.\d+$/, "")} label="NAV" />
        <Stat value={pct(p.ret).replace("%", "")} unit="%" label={`vs SPY ${pct(p.spy)}`} tone={p.ret >= p.spy ? "ok" : "bad"} /></Tile>
      <Tile title="Activity"><Stat value={String(p.trades)} label="Trades" /><Stat value={p.winRate == null ? "n/a" : (p.winRate * 100).toFixed(0)} unit={p.winRate == null ? "" : "%"} label="Win rate" /></Tile>
      <Tile title="Today"><Stat value={s.halted ? "Halted" : "Trading"} label={s.halted ? "exits only" : "normally"} tone={s.halted ? "bad" : "ok"} />
        <p className="muted">{s.status}</p></Tile>
      <Tile title="Equity vs SPY" className="span2"><Curve data={s.curve} /></Tile>
    </div>
  </Shell>);
}
