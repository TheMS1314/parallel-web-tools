"""Validate a shuffled workload across row groups with partial errors."""

from unittest.mock import patch

import duckdb

from parallel_web_tools.integrations.duckdb import enrich_table

N = 250_003


def respond(inputs, **kwargs):
    return [{"error": "missing"} if int(r["key"]) % 17 == 0 else {"label": r["key"]} for r in inputs]


with (
    duckdb.connect(config={"threads": 4}) as conn,
    patch("parallel_web_tools.integrations.duckdb.batch.enrich_batch", respond),
):
    conn.execute(f"""CREATE TABLE ledger AS SELECT i AS id, make_timestamp_ns(1735689600000000000+i) AS ts,
        (i%100)::DECIMAL(18,2) amount, [i,NULL,i+1] AS items FROM range({N}) t(i)""")
    result = enrich_table(
        conn, "SELECT * FROM ledger ORDER BY hash(id), id", {"key": "id"}, ["Label"], result_table="saved"
    )
    assert result.error_count == (N + 16) // 17
    assert result.success_count + result.error_count == N
    assert conn.table("ledger").types == conn.table("saved").types[:-1]
    stats = conn.sql("""SELECT count(*), count(DISTINCT ts), count(DISTINCT id),
        count(*) FILTER (WHERE label IS DISTINCT FROM CASE WHEN id%17<>0 THEN id::VARCHAR END),
        count(*) FILTER (WHERE epoch_ns(ts)<>1735689600000000000+id OR amount<>id%100
        OR items IS DISTINCT FROM [id,NULL,id+1]) FROM saved""").fetchone()
    assert stats == (N, N, N, 0, 0), stats
    print("rows, distinct timestamps, distinct IDs, wrong labels, wrong source values", stats)
    print("expected errors", result.error_count)
    assert conn.sql("select count(*) from duckdb_tables() where temporary").fetchone() == (0,)
