from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import StockBalance


def upsert_stock_balance_delta(session: Session, values: dict) -> bool:
    """Apply one signed quantity delta without permitting a negative balance.

    Negative deltas use a guarded UPDATE so the database's CHECK constraint is
    evaluated against the final quantity rather than an invalid upsert proposal.
    """
    dialect = session.get_bind().dialect.name
    table = StockBalance.__table__
    delta = values["quantity"]
    key_filters = (
        table.c.shop_id == values["shop_id"],
        table.c.product_id == values["product_id"],
        table.c.storage_location_id == values["storage_location_id"],
    )

    if delta < 0:
        statement = (
            update(StockBalance)
            .where(*key_filters, table.c.quantity + delta >= 0)
            .values(quantity=table.c.quantity + delta, updated_at=values["updated_at"])
        )
        return session.execute(statement).rowcount == 1

    if dialect == "postgresql":
        insert_statement = pg_insert(StockBalance).values(**values)
    elif dialect == "sqlite":
        insert_statement = sqlite_insert(StockBalance).values(**values)
    else:
        raise RuntimeError(f"Unsupported database dialect for stock posting: {dialect}")

    statement = insert_statement.on_conflict_do_update(
        index_elements=[
            table.c.shop_id,
            table.c.product_id,
            table.c.storage_location_id,
        ],
        set_={
            "quantity": table.c.quantity + insert_statement.excluded.quantity,
            "updated_at": values["updated_at"],
        },
        where=table.c.quantity + insert_statement.excluded.quantity >= 0,
    )
    return session.execute(statement).rowcount == 1
