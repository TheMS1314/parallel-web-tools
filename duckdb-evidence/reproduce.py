from unittest.mock import patch

import duckdb

from parallel_web_tools.integrations.duckdb import enrich_table

with (
    duckdb.connect() as c,
    patch("parallel_web_tools.integrations.duckdb.batch.enrich_batch", return_value=[{"label": "a"}, {"label": "b"}]),
):
    c.execute(
        """create table ledger as select n::decimal(12,2) amount, make_timestamp_ns(1735689600000000123+n) as ts from (values (2), (10)) t(n)"""
    )
    enrich_table(c, "ledger", {"amount": "amount", "ts": "ts"}, ["Label"], result_table="enriched")
    print(c.table("enriched").types)
    print(c.sql("select max(amount),count(distinct ts) from enriched").fetchall())
    print("temp tables", c.sql("select count(*) from duckdb_tables() where temporary").fetchone())
    try:
        print("sum", c.sql("select sum(amount) from enriched").fetchone())
    except duckdb.BinderException as e:
        print(str(e).splitlines()[0])
