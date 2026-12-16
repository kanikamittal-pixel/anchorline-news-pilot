export const dynamic = "force-dynamic";

// Public landing page for evaluators. Tokens come from server env (never from the repo).
export default function Home() {
  const views = [
    { name: "Karthik view (full detail)", path: "k", token: process.env.KARTHIK_TOKEN, note: "All trades, equity curve vs SPY, rule changes, source trust, daily AI costs, ignored emails." },
    { name: "Family view (Family 07)", path: "f", token: process.env.FAMILY07_TOKEN, note: "One representative family: its share of NAV, its P&L, simple trade list." },
    { name: "Mr Anand view (one screen)", path: "a", token: process.env.ANAND_TOKEN, note: "NAV, return vs SPY, number of trades, win rate, today's status." },
  ];
  return (
    <main>
      <h1>Anchorline News Pilot</h1>
      <p className="muted">Autonomous, news-driven, long-only PAPER trading pilot (14-18 Dec 2026). Live data from Supabase.</p>
      <section>
        <h2>Dashboards</h2>
        {views.map(v => v.token && (
          <p key={v.path}><a href={`/${v.path}/${v.token}`}><b>{v.name}</b></a><br /><span className="muted">{v.note}</span></p>
        ))}
      </section>
      <p className="muted">Source code: <a href="https://github.com/kanikamittal-pixel/anchorline-news-pilot">github.com/kanikamittal-pixel/anchorline-news-pilot</a></p>
    </main>
  );
}
