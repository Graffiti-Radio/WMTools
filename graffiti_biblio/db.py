"""Lecture de la base SQL Server de WinMedia.

Les lectures passent par une connexion en lecture seule. La seule écriture possible est
WinMediaDB.apply_change, sur un serveur déclaré "base de travail" uniquement.
"""
from __future__ import annotations

import re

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
# Copies datées faites par WinMedia (ex. WinMedia261204023000) : jamais d'écriture
DATED_COPY = re.compile(r"\d{12}$")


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
    version: str = ""  # Media.Version : n'apparaît pas dans le RadioText


def pick_driver() -> str:
    names = pyodbc.drivers()
    for wanted in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
                   "ODBC Driver 13 for SQL Server", "ODBC Driver 11 for SQL Server",
                   "SQL Server Native Client 11.0", "SQL Server"):
        if wanted in names:
            return wanted
    raise RuntimeError("Aucun pilote ODBC SQL Server trouvé sur ce PC.")


class ChangedMeanwhile(Exception):
    """La fiche ne correspond plus à ce que l'outil a lu : on n'écrit rien."""


def is_duplicate_error(e: Exception) -> bool:
    """Refus de SQL Server : une autre fiche porte déjà ce nom (contrainte MediaPerformerTitleVersion)."""
    text = str(e)
    return "2627" in text or "2601" in text or "duplicate key" in text.lower()


def _sql_text(s: str) -> str:
    """Texte au format du Journal de WinMedia : N'...' avec les apostrophes doublées."""
    return "N'" + (s or "").replace("'", "''") + "'"


def _connect(server: str, database: str, readonly: bool):
    if pyodbc is None:
        raise RuntimeError("Le module pyodbc n'est pas disponible.")
    driver = pick_driver()
    extra = ";TrustServerCertificate=yes" if driver.startswith("ODBC Driver 18") else ""
    return pyodbc.connect(f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes{extra}",
                          timeout=10, autocommit=readonly, readonly=readonly)


class WinMediaDB:
    def __init__(self, server: str = r".\SQLEXPRESS", database: str = "WinMedia", writable: bool = False):
        """writable : le serveur est déclaré "base de travail" dans la fenêtre Serveurs."""
        self.conn = _connect(server, database, readonly=True)
        self.server = server
        self.database = database
        self.writable = writable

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

    def field_sizes(self) -> dict[str, int | None]:
        """Longueur maximale (en caractères) de Performer, Title et Version dans Media (None : sans limite connue).
        SQL Server refuse d'écrire un texte plus long ("String or binary data would be truncated")."""
        rows = self.conn.cursor().execute(
            "SELECT COLUMN_NAME, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_NAME = 'Media' AND COLUMN_NAME IN ('Performer', 'Title', 'Version')").fetchall()
        sizes = {"Performer": None, "Title": None, "Version": None}
        for name, n in rows:
            for k in sizes:
                if k.lower() == (name or "").lower():
                    sizes[k] = n if n and n > 0 else None  # -1 : nvarchar(max)
        return sizes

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
            f"SELECT b.Media, b.Category, b.Beginning, m.Performer, m.Title, m.Version "
            f"FROM Belong b JOIN Media m ON m.IMedia = b.Media WHERE b.Category IN ({marks}) AND b.{CURRENT}",
            *category_ids).fetchall()
        return [Entry(r[0], r[1], r[2], r[3] or "", r[4] or "", r[5] or "") for r in rows]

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

    # ------------------------------------------------------------ écriture (version 2)

    def can_write(self) -> bool:
        """Écriture permise seulement sur un serveur déclaré "base de travail", jamais sur une copie datée."""
        return self.writable and not DATED_COPY.search(self.database)

    def apply_change(self, media_id: int, expected: dict, new: dict) -> dict:
        """Change l'interprète, le titre et/ou la version d'UNE fiche, comme le fait WinMedia :
        UPDATE de Media (Modify en heure UTC) et une ligne dans Journal.

        expected : {"Performer": ..., "Title": ..., "Version": ...} lus par l'outil (Version facultative).
        Si la fiche a changé depuis (comparaison exacte, majuscules comprises), rien n'est écrit et
        ChangedMeanwhile est levée. Retourne la fiche telle qu'elle était juste avant (Performer, Title, Version).
        """
        if not self.can_write():
            raise PermissionError("Écriture refusée : seulement sur un serveur déclaré \"base de travail\".")
        conn = _connect(self.server, self.database, readonly=False)
        try:
            cur = conn.cursor()
            row = cur.execute("SELECT Performer, Title, Version FROM Media WITH (UPDLOCK, HOLDLOCK) WHERE IMedia = ?",
                              media_id).fetchone()
            if row is None:
                raise ChangedMeanwhile(f"La fiche {media_id} n'existe plus.")
            before = {"Performer": row[0] or "", "Title": row[1] or "", "Version": row[2] or ""}
            for k in ("Performer", "Title", "Version"):
                if k in expected and before[k] != (expected[k] or ""):
                    raise ChangedMeanwhile(f"La fiche {media_id} a été modifiée entre-temps "
                                           f"({k} : \"{before[k]}\" au lieu de \"{expected[k]}\").")
            after = {"Performer": new.get("Performer", before["Performer"]),
                     "Title": new.get("Title", before["Title"])}
            version = new["Version"] if "Version" in new else row[2]  # inchangée : valeur d'origine (NULL compris)
            cur.execute("UPDATE Media SET Performer = ?, Title = ?, Version = ?, Modify = GETUTCDATE() WHERE IMedia = ?",
                        after["Performer"], after["Title"], version, media_id)
            command = (f"update media set performer={_sql_text(after['Performer'])},title={_sql_text(after['Title'])},"
                       f"version={_sql_text(version)} where imedia={int(media_id)}")
            identity = cur.execute("SELECT COLUMNPROPERTY(OBJECT_ID('Journal'), 'IJournal', 'IsIdentity')").fetchone()[0]
            if identity == 1:
                cur.execute("INSERT INTO Journal (Command, Modify) VALUES (?, GETUTCDATE())", command)
            else:
                cur.execute("INSERT INTO Journal (IJournal, Command, Modify) "
                            "SELECT ISNULL(MAX(IJournal), 0) + 1, ?, GETUTCDATE() FROM Journal WITH (TABLOCKX)", command)
            conn.commit()
            return before
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def same_name(self, media_id: int, performer: str, title: str, version: str | None = None) -> list[dict]:
        """Doublon : la fiche media_id et l'autre fiche qui porte déjà ce nom (même version).
        WinMedia interdit deux fiches avec le même interprète, titre et version (casse ignorée).
        version : la version voulue (None : celle de la fiche, inchangée)."""
        cur = self.conn.cursor()
        if version is None:
            rows = cur.execute(
                "SELECT m.IMedia, m.Performer, m.Title, m.Version FROM Media m WHERE m.IMedia = ? OR "
                "(m.Performer = ? AND m.Title = ? AND m.Version = (SELECT Version FROM Media WHERE IMedia = ?) "
                "AND m.IMedia <> ?)", media_id, performer, title, media_id, media_id).fetchall()
        else:
            rows = cur.execute(
                "SELECT m.IMedia, m.Performer, m.Title, m.Version FROM Media m WHERE m.IMedia = ? OR "
                "(m.Performer = ? AND m.Title = ? AND ISNULL(m.Version, '') = ? AND m.IMedia <> ?)",
                media_id, performer, title, version, media_id).fetchall()
        out = []
        for r in sorted(rows, key=lambda r: r[0] != media_id):
            cats = [c[0] for c in cur.execute(
                f"SELECT c.Name FROM Belong b JOIN Category c ON c.ICategory = b.Category "
                f"WHERE b.Media = ? AND b.{CURRENT} ORDER BY c.Name", r[0]).fetchall()]
            last = cur.execute("SELECT MAX(Hour) FROM History WHERE Media = ?", r[0]).fetchone()[0]
            out.append({"fiche": r[0], "Performer": r[1] or "", "Title": r[2] or "", "Version": r[3] or "",
                        "categories": ", ".join(cats), "derniere": last})
        return out

    def close(self):
        self.conn.close()
