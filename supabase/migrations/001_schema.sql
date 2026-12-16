-- Anchorline News Pilot schema. Money columns are numeric(14,4) USD.
create table if not exists news_items (
  id text primary key, url text not null, title text, summary text, source text not null,
  published_at timestamptz not null, tickers text[] default '{}', market_wide boolean default false,
  dup_of text, raw jsonb, fetched_at timestamptz default now());
create table if not exists events (
  id bigserial primary key, news_id text references news_items(id), ticker text, event_type text,
  direction text, materiality real, novelty real, horizon_days int, why text,
  source_trust real, conviction real, decision text, block_reason text, created_at timestamptz default now());
create table if not exists rules (
  version int primary key, params jsonb not null, note text, applied_from timestamptz default now(), source text default 'seed');
create table if not exists trades (
  trade_id text primary key, client_order_id text unique, ticker text not null,
  news_url text not null, news_ts timestamptz not null, source text not null, reason text not null,
  rule_version int not null references rules(version),
  entry_time timestamptz, entry_price numeric(14,4), exit_time timestamptz, exit_price numeric(14,4),
  qty int, pnl numeric(14,4), spy_return real, exit_reason text, postmortem text,
  status text not null default 'queued', check (news_url <> ''));
create table if not exists source_trust (
  id bigserial primary key, source text not null, alpha real not null, beta real not null,
  trust real not null, version int not null, trade_id text, created_at timestamptz default now());
create table if not exists emails (
  id bigserial primary key, direction text not null, from_addr text, to_addr text, subject text, body text,
  verified boolean default false, acted_on boolean default false, reason text, created_at timestamptz default now());
create table if not exists costs (
  day date not null, purpose text, input_tokens int default 0, output_tokens int default 0,
  llm_usd numeric(10,4) default 0, infra_usd numeric(10,4) default 0, priced boolean default true);
create table if not exists families (
  id text primary key, name text not null, ownership_pct numeric(6,3) not null, token text unique not null);
create table if not exists runs (
  id bigserial primary key, job text not null, run_key text not null, started_at timestamptz, ended_at timestamptz,
  status text, errors jsonb, unique (job, run_key));
create table if not exists equity_snapshots (
  day date primary key, nav numeric(14,2) not null, spy_nav numeric(14,2) not null, halted boolean default false);
-- Dashboard reads with the service key server-side only. Lock tables from anon access:
alter table trades enable row level security; alter table families enable row level security;
alter table emails enable row level security; alter table costs enable row level security;
alter table rules enable row level security; alter table source_trust enable row level security;
alter table runs enable row level security; alter table equity_snapshots enable row level security;
alter table news_items enable row level security; alter table events enable row level security;
