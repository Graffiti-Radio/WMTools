"""Réglages de WMTools (sélections, graphies volontaires, historique...), dans %APPDATA%\\WMTools.

Les réglages de l'ancien nom (%APPDATA%\\GraffitiBibliotheque) sont recopiés au premier lancement."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path


def folder() -> Path:
    base = Path(os.environ.get("APPDATA") or str(Path.home()))
    p = base / "WMTools"
    if not p.exists():
        old = base / "GraffitiBibliotheque"
        if old.is_dir():  # reprise des réglages de Graffiti Bibliothèque
            shutil.copytree(old, p)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _load(name: str, default):
    f = folder() / name
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(name: str, data):
    (folder() / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def selections() -> dict[str, list[str]]:
    """Nom de la sélection -> noms des catégories."""
    return _load("selections.json", {})


def save_selection(name: str, categories: list[str]):
    s = selections()
    s[name] = categories
    _save("selections.json", s)


def delete_selection(name: str):
    s = selections()
    s.pop(name, None)
    _save("selections.json", s)


def exceptions() -> set[str]:
    """Graphies déclarées volontaires (ex. IAM, mUSIQUE pOST bOURGEOISE)."""
    return set(_load("graphies-volontaires.json", []))


def add_exception(value: str):
    e = exceptions()
    e.add(value)
    _save("graphies-volontaires.json", sorted(e))


def remove_exception(value: str):
    e = exceptions()
    e.discard(value)
    _save("graphies-volontaires.json", sorted(e))


GRAFFITI_SERVERS = [  # installation d'origine (reprise pour les postes déjà utilisés)
    {"nom": "PC onair", "adresse": "tcp:192.168.1.11,1433", "base": "WinMedia", "ecriture": True},
    {"nom": "PC coor", "adresse": r".\SQLEXPRESS", "base": "WinMedia", "ecriture": False},
]


def _legacy(st: dict) -> bool:
    """Poste qui utilisait déjà l'outil (Graffiti Bibliothèque ou WMTools avant la 2.4.0)."""
    return "server" in st or "caps_convention" in st or "regles_desactivees" in st


def servers() -> list[dict]:
    """Serveurs déclarés : nom, adresse, base, ecriture (base de travail)."""
    st = settings()
    if "serveurs" in st:
        return st["serveurs"]
    return [dict(s) for s in GRAFFITI_SERVERS] if _legacy(st) else []


def save_servers(lst: list[dict]):
    st = settings()
    st["serveurs"] = lst
    save_settings(st)


def disabled_rules() -> set[str]:
    """Règles décochées dans l'onglet Règles. Par défaut aucune, sauf sur les postes de Graffiti Radio
    (convention : interprètes en majuscules tant que le RDS n'affiche pas les accents)."""
    st = settings()
    if "regles_desactivees" in st:
        return set(st["regles_desactivees"])
    return {"Interprète en majuscules"} if st.get("caps_convention", _legacy(st)) else set()


def option(name: str, default=None):
    st = settings()
    if name in st:
        return st[name]
    if name == "avertir_accents":  # utile si le RDS affiche mal les accents (cas de Graffiti Radio)
        return _legacy(st)
    if name == "limite_rds":  # Graffiti Radio : RadioText coupé à 62 caractères ; norme RDS : 64
        return 62 if _legacy(st) else 64
    return default


def set_option(name: str, value):
    st = settings()
    st[name] = value
    save_settings(st)


def save_disabled_rules(rules: set[str]):
    st = settings()
    st["regles_desactivees"] = sorted(rules)
    save_settings(st)


def settings() -> dict:
    return _load("reglages.json", {})


def save_settings(d: dict):
    _save("reglages.json", d)


def history() -> list[dict]:
    """Modifications écrites dans WinMedia par l'outil (la plus récente à la fin)."""
    return _load("historique.json", [])


def add_history(entry: dict):
    h = history()
    h.append(entry)
    _save("historique.json", h)


def mark_undone(index: int, when: str):
    h = history()
    h[index]["annule_le"] = when
    _save("historique.json", h)


def todo() -> dict[str, dict]:
    """Lignes cochées "À appliquer" : clé "fiche|problème" -> actuel, proposition, modifiée."""
    return _load("a-appliquer.json", {})


def save_todo(d: dict):
    _save("a-appliquer.json", d)
