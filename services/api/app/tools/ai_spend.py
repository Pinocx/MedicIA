"""Muestra el gasto del mes en proveedores externos. No envia nada (ADR-0012).

Uso: python -m app.tools.ai_spend
"""
from ..config import get_settings
from ..db import get_conn
from ..gateway.budget import gasto_del_mes


def main() -> None:
    s = get_settings()
    with get_conn(s) as conn:
        total = gasto_del_mes(conn)
        filas = conn.execute(
            "SELECT provider, model, count(*), coalesce(sum(input_tokens), 0), coalesce(sum(output_tokens), 0), "
            "sum(cost_usd) FROM ai.runs WHERE NOT is_local AND status <> 'blocked' "
            "AND created_at >= date_trunc('month', now(), 'UTC') GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    print(f"Proveedor en uso: {s.ai_provider} ({s.ai_model}). "
          f"Externos: {'encendidos' if s.ai_external_enabled else 'apagados'}")
    for proveedor, modelo, n, entrada, salida, costo in filas:
        print(f"  {proveedor} {modelo}: {n} consultas, {entrada} + {salida} tokens, USD {costo:.4f}")
    print(f"Este mes (UTC): USD {total:.2f} de {s.ai_monthly_limit_usd:.2f}. Es un calculo propio: "
          "la factura la fija el proveedor.")


if __name__ == "__main__":
    main()
