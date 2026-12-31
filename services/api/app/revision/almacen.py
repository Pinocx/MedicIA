"""Claves, sesiones y respuestas en un archivo SQLite propio, separado de la base de Medic IA."""
import hashlib
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DURACION_SESION = 12 * 3600
ROLES = ("oftalmologo", "residente", "pruebas")
LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin I, O, 0 ni 1, que se confunden al copiar
LARGO_CLAVE = 20  # 100 bits: no se puede adivinar probando

ESQUEMA = """
CREATE TABLE IF NOT EXISTS revisores (
    id integer PRIMARY KEY, rol text NOT NULL, numero integer NOT NULL CHECK (numero BETWEEN 1 AND 99),
    clave_sha text NOT NULL UNIQUE, creado real NOT NULL, revocado real);
CREATE UNIQUE INDEX IF NOT EXISTS un_revisor_vigente ON revisores (rol, numero) WHERE revocado IS NULL;
CREATE TABLE IF NOT EXISTS sesiones (
    sesion_sha text PRIMARY KEY, revisor integer NOT NULL REFERENCES revisores (id), vence real NOT NULL);
CREATE TABLE IF NOT EXISTS respuestas (
    id integer PRIMARY KEY, revisor integer NOT NULL REFERENCES revisores (id), contenido_sha text NOT NULL,
    item text NOT NULL, valor text, comentario text NOT NULL, fecha real NOT NULL);
CREATE INDEX IF NOT EXISTS por_revisor ON respuestas (revisor, contenido_sha, item, id);
CREATE TRIGGER IF NOT EXISTS sin_cambios BEFORE UPDATE ON respuestas
    BEGIN SELECT RAISE(ABORT, 'una respuesta no se modifica: se agrega otra'); END;
CREATE TRIGGER IF NOT EXISTS sin_borrados BEFORE DELETE ON respuestas
    BEGIN SELECT RAISE(ABORT, 'una respuesta no se borra'); END;
"""


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def _normalizar(clave: str) -> str:
    return "".join(c for c in clave.upper() if c.isalnum())


class Almacen:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        with self._abrir() as con:
            con.executescript(ESQUEMA)

    @contextmanager
    def _abrir(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.ruta, timeout=10)
        try:
            con.execute("PRAGMA foreign_keys = ON")
            with con:
                yield con
        finally:
            con.close()

    # --- Claves: las crea el responsable desde la linea de comandos ---

    def crear_clave(self, rol: str, numero: int) -> str:
        """Devuelve la clave una unica vez: se guarda solo su huella."""
        if rol not in ROLES or not 1 <= numero <= 99:
            raise ValueError("rol o numero no valido")
        clave = "".join(secrets.choice(LETRAS) for _ in range(LARGO_CLAVE))
        with self._abrir() as con:
            if con.execute("SELECT 1 FROM revisores WHERE rol = ? AND numero = ? AND revocado IS NULL", (rol, numero)).fetchone():
                raise ValueError(f"{rol} {numero} ya tiene una clave; primero hay que revocarla")
            con.execute("INSERT INTO revisores (rol, numero, clave_sha, creado) VALUES (?, ?, ?, ?)",
                        (rol, numero, _sha(clave), time.time()))
        return "-".join(clave[i:i + 4] for i in range(0, LARGO_CLAVE, 4))

    def revocar(self, rol: str, numero: int) -> bool:
        with self._abrir() as con:
            fila = con.execute("SELECT id FROM revisores WHERE rol = ? AND numero = ? AND revocado IS NULL", (rol, numero)).fetchone()
            if fila is None:
                return False
            con.execute("UPDATE revisores SET revocado = ? WHERE id = ?", (time.time(), fila[0]))
            con.execute("DELETE FROM sesiones WHERE revisor = ?", fila)
        return True

    # --- Sesiones ---

    def entrar(self, clave: str) -> str | None:
        with self._abrir() as con:
            fila = con.execute("SELECT id FROM revisores WHERE clave_sha = ? AND revocado IS NULL",
                               (_sha(_normalizar(clave)),)).fetchone()
            if fila is None:
                return None
            sesion, ahora = secrets.token_urlsafe(32), time.time()
            con.execute("DELETE FROM sesiones WHERE vence < ?", (ahora,))
            con.execute("INSERT INTO sesiones VALUES (?, ?, ?)", (_sha(sesion), fila[0], ahora + DURACION_SESION))
        return sesion

    def quien(self, sesion: str | None) -> tuple[int, str] | None:
        """(id, nombre visible) de una sesion vigente."""
        if not sesion:
            return None
        with self._abrir() as con:
            fila = con.execute("SELECT r.id, r.rol, r.numero FROM sesiones s JOIN revisores r ON r.id = s.revisor "
                               "WHERE s.sesion_sha = ? AND s.vence > ? AND r.revocado IS NULL", (_sha(sesion), time.time())).fetchone()
        return (fila[0], f"{fila[1]} {fila[2]}") if fila else None

    def salir(self, sesion: str) -> None:
        with self._abrir() as con:
            con.execute("DELETE FROM sesiones WHERE sesion_sha = ?", (_sha(sesion),))

    # --- Respuestas: cambiar de opinion agrega una fila; vale la ultima ---

    def responder(self, revisor: int, contenido_sha: str, item: str, valor: str | None, comentario: str) -> None:
        with self._abrir() as con:
            con.execute("INSERT INTO respuestas (revisor, contenido_sha, item, valor, comentario, fecha) VALUES (?, ?, ?, ?, ?, ?)",
                        (revisor, contenido_sha, item, valor, comentario, time.time()))

    def vigentes(self, revisor: int, contenido_sha: str) -> dict[str, dict]:
        with self._abrir() as con:
            filas = con.execute("SELECT item, valor, comentario FROM respuestas WHERE id IN (SELECT max(id) FROM respuestas "
                                "WHERE revisor = ? AND contenido_sha = ? GROUP BY item)", (revisor, contenido_sha)).fetchall()
        return {i: {"valor": v, "comentario": c} for i, v, c in filas}

    def revisores(self) -> list[tuple[int, str]]:
        with self._abrir() as con:
            return [(i, f"{r} {n}") for i, r, n in con.execute("SELECT id, rol, numero FROM revisores ORDER BY id")]
