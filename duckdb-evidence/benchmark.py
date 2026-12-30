"""Run inside the checkout with the project's dev dependencies installed."""

import platform
import statistics
import subprocess
import sys
import time
from types import ModuleType
from unittest.mock import patch

import duckdb

import parallel_web_tools.integrations.duckdb.batch as fixed

base = ModuleType("baseline")
rev = sys.argv[1] if len(sys.argv) > 1 else "ed54129"
exec(subprocess.check_output(["git", "show", rev + ":parallel_web_tools/integrations/duckdb/batch.py"]), base.__dict__)


def enrich(inputs, **kwargs):
    return [{"label": r["id"]} if int(r["id"]) % 17 else {"error": "missing"} for r in inputs]


def run(module, n):
    with duckdb.connect(config={"threads": 4}) as c, patch.object(module, "enrich_batch", enrich):
        c.execute(f"""create table ledger as select i id, (i%100)::decimal(12,2) amount,
            make_timestamp_ns(1735689600000000000+i) ts, i%2=0 is_active from range({n}) t(i)""")
        start = time.perf_counter()
        res = module.enrich_table(
            c, "ledger", {k: k for k in ["id", "amount", "ts", "is_active"]}, ["Label"], result_table="out_tbl"
        )
        elapsed = time.perf_counter() - start
        assert res.error_count == (n + 16) // 17
        stats = c.sql("""select count(*),count(distinct ts),count(*) filter(where label is distinct from
          case when id::bigint%17<>0 then id::varchar end),max(amount) from out_tbl""").fetchone()
        assert stats[0] == n and stats[2] == 0
        if module is fixed:
            assert stats[1] == n and c.table("ledger").types == c.table("out_tbl").types[:-1]
        return elapsed, stats, c.sql("select count(*) from duckdb_tables() where temporary").fetchone()[0]


print(platform.platform(), platform.python_version(), duckdb.__version__, rev, flush=True)
for m in [base, fixed]:
    run(m, 100)
for n in [100, 1000, 5000]:
    samples = {"baseline": [], "patched": []}
    for i in range(3):
        for name, m in [("baseline", base), ("patched", fixed)][:: (-1) ** i]:
            t, stats, temps = run(m, n)
            samples[name].append(t)
            print(n, name, t, stats, temps, flush=True)
    b, f = map(statistics.median, samples.values())
    print("median", n, b, f, b / f, flush=True)
