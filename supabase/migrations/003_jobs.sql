-- Columns/tables needed by the scheduled jobs.
alter table trades add column if not exists entry_date date;
alter table trades add column if not exists spy_entry numeric(14,4);
alter table trades add column if not exists conviction real;
alter table trades add column if not exists created_at timestamptz default now();
alter table emails add column if not exists gmail_id text unique;
create table if not exists kv (key text primary key, value jsonb not null);
alter table kv enable row level security;
grant all on kv to service_role;
grant usage, select on all sequences in schema public to service_role;
grant all on trades, events, emails, source_trust, runs, costs, rules, equity_snapshots, news_items to service_role;
