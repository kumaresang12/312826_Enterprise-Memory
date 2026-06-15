"""Read-only: dump the dataset_database routing table so we can see which
graph/vector backend cognee registered for the dataset.
"""

import asyncio

import asyncpg

DSN = "postgresql://postgres:postgres123@localhost:5432/cognee_db"


async def main() -> None:
    conn = await asyncpg.connect(DSN)
    try:
        cols = await conn.fetch(
            "select column_name from information_schema.columns "
            "where table_name='dataset_database' order by ordinal_position"
        )
        print("dataset_database columns:", [r["column_name"] for r in cols])
        rows = await conn.fetch("select * from dataset_database")
        print(f"\n{len(rows)} row(s):")
        for r in rows:
            for k, v in dict(r).items():
                print(f"  {k} = {v}")
            print("  ---")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
