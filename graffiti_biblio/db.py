"""Lecture de la base SQL Server de WinMedia. Version 1 : LECTURE SEULE, aucune requête d'écriture."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

try:
    import pyodbc
except ImportError:  # tests hors Windows
    pyodbc = None


# WinMedia ne supprime jamais une appartenance : quand une fiche quitte une catégorie,
# la ligne reste dans Belong et Ending prend la date de sortie (2078-12-31 = sans fin).
# Une fiche est dans une catégorie seulement si Ending est dans le futur.
CURRENT = "Ending > GETDATE()"

# Serveurs connus de Graffiti Radio
SERVERS = {
    "PC onair (base de diffusion, à jour)": "tcp:192.168.1.11,1433",
    "PC coor (réplique de la nuit)": r".\SQLEXPRESS",
}


@dataclass
class Category:
    id: int
    name: str
    comment: str
    parent: int | None

    @property
    def is_music(self) -> bool:
        return "MUSIC" in (self.comment or "").upper()


@dataclass
class Entry:
    """Une fiche classée dans une catégorie."""
    media_id: int
    category_id: int
    entered: datetime | None  # Belong.Beginning : entrée dans la catégorie
    performer: str
    title: str


def pick_driver() -> str:
    names = pyodbc.drivers()
    for wanted in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
                   "ODBC Driver 13 for SQL Server", "ODBC Driver 11 for SQL Server",
                   "SQL Server Native Client 11.0", "SQL Server"):
        if wanted in names:
            return wanted
    raise RuntimeError("Aucun pilote ODBC SQL Server trouvé sur ce PC.")


class WinMediaDB:
    def __init__(self, server: str = r".\SQLEXPRESS", database: str = "WinMedia"):
        if pyodbc is None:
            raise RuntimeError("Le module pyodbc n'est pas disponible.")
        driver = pick_driver()
        extra = ";TrustServerCertificate=yes" if driver.startswith("ODBC Driver 18") else ""
        self.conn = pyodbc.connect(
            f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes{extra}",
            timeout=10, autocommit=True, readonly=True,
        )
        self.database = database

    @staticmethod
    def list_databases(server: str = r".\SQLEXPRESS") -> list[str]:
        driver = pick_driver()
        extra = ";TrustServerCertificate=yes" if driver.startswith("ODBC Driver 18") else ""
        conn = pyodbc.connect(f"DRIVER={{{driver}}};SERVER={server};DATABASE=master;Trusted_Connection=yes{extra}",
                              timeout=10, autocommit=True, readonly=True)
        try:
            rows = conn.cursor().execute("SELECT name FROM sys.databases WHERE name LIKE 'WinMedia%' ORDER BY name").fetchall()
            names = [r[0] for r in rows]
            # la base de travail d'abord, puis les copies de la nuit (les plus récentes d'abord)
            return [n for n in names if n == "WinMedia"] + sorted((n for n in names if n != "WinMedia"), reverse=True)
        finally:
            conn.close()

    def categories(self) -> list[Category]:
        rows = self.conn.cursor().execute("SELECT ICategory, Name, Comment, Container FROM Category ORDER BY Name").fetchall()
        ids = {r[0] for r in rows}
        return [Category(r[0], r[1] or "", r[2] or "", r[3] if r[3] in ids and r[3] != r[0] else None) for r in rows]

    def category_counts(self) -> dict[int, int]:
        rows = self.conn.cursor().execute(f"SELECT Category, COUNT(*) FROM Belong WHERE {CURRENT} GROUP BY Category").fetchall()
        return {r[0]: r[1] for r in rows}

    def entries(self, category_ids: list[int]) -> list[Entry]:
        if not category_ids:
            return []
        marks = ",".join("?" * len(category_ids))
        rows = self.conn.cursor().execute(
            f"SELECT b.Media, b.Category, b.Beginning, m.Performer, m.Title "
            f"FROM Belong b JOIN Media m ON m.IMedia = b.Media WHERE b.Category IN ({marks}) AND b.{CURRENT}",
            *category_ids).fetchall()
        return [Entry(r[0], r[1], r[2], r[3] or "", r[4] or "") for r in rows]

    def first_entry(self, category_ids: list[int]) -> dict[int, datetime]:
        """Plus ancienne entrée connue de chaque fiche, toutes catégories confondues, anciennes comprises
        (date d'ajout estimée). Seules les fiches actuellement dans les catégories choisies sont retenues."""
        if not category_ids:
            return {}
        marks = ",".join("?" * len(category_ids))
        rows = self.conn.cursor().execute(
            f"SELECT b2.Media, MIN(b2.Beginning) FROM Belong b2 WHERE b2.Media IN "
            f"(SELECT Media FROM Belong WHERE Category IN ({marks}) AND {CURRENT}) GROUP BY b2.Media", *category_ids).fetchall()
        return {r[0]: r[1] for r in rows}

    def broadcast(self, category_ids: list[int]) -> dict[int, datetime]:
        """Dernière diffusion de chaque fiche (absente : jamais diffusée)."""
        if not category_ids:
            return {}
        marks = ",".join("?" * len(category_ids))
        rows = self.conn.cursor().execute(
            f"SELECT h.Media, MAX(h.Hour) FROM History h WHERE h.Media IN "
            f"(SELECT Media FROM Belong WHERE Category IN ({marks}) AND {CURRENT}) GROUP BY h.Media", *category_ids).fetchall()
        return {r[0]: r[1] for r in rows}

    def plays(self, category_ids: list[int]) -> dict[int, int]:
        """Nombre de diffusions de chaque fiche (absente : jamais diffusée)."""
        if not category_ids:
            return {}
        marks = ",".join("?" * len(category_ids))
        rows = self.conn.cursor().execute(
            f"SELECT h.Media, COUNT(*) FROM History h WHERE h.Media IN "
            f"(SELECT Media FROM Belong WHERE Category IN ({marks}) AND {CURRENT}) GROUP BY h.Media", *category_ids).fetchall()
        return {r[0]: r[1] for r in rows}

    def close(self):
        self.conn.close()
