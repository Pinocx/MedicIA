"""Tope de gasto mensual de los proveedores externos (ADR-0012)."""
from decimal import Decimal

import psycopg

_CERROJO = 7_021_012  # identifica este cerrojo en PostgreSQL; el numero no significa nada


def gasto_del_mes(conn: psycopg.Connection) -> Decimal:
    """USD desde el dia 1 (UTC). Un envio sin terminar cuenta por su costo maximo."""
    return conn.execute("SELECT coalesce(sum(cost_usd), 0) FROM ai.runs WHERE NOT is_local "
                        "AND created_at >= date_trunc('month', now(), 'UTC')").fetchone()[0]


def motivo_por_tope(conn: psycopg.Connection, limite: Decimal, maximo: Decimal) -> str | None:
    """Llamar dentro de la transaccion que registra el envio: dos a la vez no pueden pasar juntos el tope."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_CERROJO,))
    gastado = gasto_del_mes(conn)
    if gastado + maximo <= limite:
        return None
    return (f"tope de gasto: van USD {gastado:.2f} de {limite:.2f} este mes "
            f"y esta consulta podría costar hasta USD {maximo:.2f}")
