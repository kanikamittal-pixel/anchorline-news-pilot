import { notFound } from "next/navigation";
import { load, tokenOk, money, pct, perf } from "@/lib/data";
import { Shell, Card } from "@/components/ui";
export const dynamic = "force-dynamic";

export default async function Anand({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  if (!tokenOk("anand", token)) notFound();
  const s = await load(), p = perf(s);
  return (<Shell title="Portfolio summary" snap={s} view="a">
    <div className="grid">
      <Card label="NAV" value={money(p.nav)} />
      <Card label="Return vs SPY" value={pct(p.ret)} sub={`SPY ${pct(p.spy)}`} />
      <Card label="Trades" value={String(p.trades)} />
      <Card label="Win rate" value={p.winRate == null ? "n/a" : (p.winRate * 100).toFixed(0) + "%"} />
    </div>
    <Card label="Today" value={s.halted ? "Halted (exits only)" : "Trading normally"} sub={s.status} />
  </Shell>);
}
