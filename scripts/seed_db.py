"""Apply supabase/migrations/*.sql and seed rules v1, 14 families (ownership %), and the starting equity row.

Usage: SUPABASE_DB_PASSWORD=... SUPABASE_URL=https://<ref>.supabase.co python scripts/seed_db.py
Writes per-family dashboard tokens to family_tokens.local.txt (gitignored). Idempotent: re-running keeps tokens.
"""
import dataclasses, json, os, pathlib, secrets, sys
import psycopg
from anchorline.risk.gate import RuleParams

root = pathlib.Path(__file__).resolve().parent.parent
ref = os.environ["SUPABASE_URL"].split("//")[1].split(".")[0]
conn = psycopg.connect(host=f"db.{ref}.supabase.co", port=5432, dbname="postgres", user="postgres",
                       password=os.environ["SUPABASE_DB_PASSWORD"], sslmode="require", autocommit=True)
for f in sorted((root / "supabase" / "migrations").glob("*.sql")):
    conn.execute(f.read_text())
params = {k: v for k, v in dataclasses.asdict(RuleParams(version=1)).items() if k != "version"}
conn.execute("insert into rules(version, params, note, source) values (1, %s, 'Seed rules', 'seed') on conflict do nothing",
             (json.dumps(params),))
# 14 families; ownership placeholders (13 x 7% + Family 07 x 9% = 100%). Edit the families table to change.
tok_file = root / "family_tokens.local.txt"
f07 = os.environ.get("FAMILY07_TOKEN") or secrets.token_hex(16)
lines = []
for i in range(1, 15):
    fid = f"F{i:02d}"
    row = conn.execute("select token from families where id=%s", (fid,)).fetchone()
    tok = row[0] if row else (f07 if i == 7 else secrets.token_hex(16))
    conn.execute("insert into families(id,name,ownership_pct,token) values (%s,%s,%s,%s) on conflict (id) do nothing",
                 (fid, f"Family {i:02d}", 9 if i == 7 else 7, tok))
    lines.append(f"{fid} {tok}")
tok_file.write_text("\n".join(lines) + "\n")
conn.execute("insert into equity_snapshots(day, nav, spy_nav) values ('2026-12-16', 100000, 100000) on conflict do nothing")
print("tables:", [r[0] for r in conn.execute("select table_name from information_schema.tables where table_schema='public' order by 1")])
print("rules:", conn.execute("select count(*) from rules").fetchone()[0], "families:", conn.execute("select count(*), sum(ownership_pct) from families").fetchone())
