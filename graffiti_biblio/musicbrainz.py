"""Graphie officielle d'un interprète ou d'un titre, d'après MusicBrainz (base musicale libre).

Règle de MusicBrainz : une requête par seconde au plus, avec un User-Agent qui identifie l'outil.
On ne propose une graphie que si elle correspond au même nom (sans tenir compte de la casse,
des accents et de la ponctuation) : MusicBrainz sert à corriger l'écriture, pas à changer d'artiste.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from .rules import norm_key

USER_AGENT = "GraffitiBibliotheque/1.0 ( direction@graffitiradio.fr )"
_last = 0.0


def _get(path: str, params: dict) -> dict:
    global _last
    wait = 1.1 - (time.monotonic() - _last)
    if wait > 0:
        time.sleep(wait)
    url = "https://musicbrainz.org/ws/2/" + path + "?" + urllib.parse.urlencode({**params, "fmt": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))
    finally:
        _last = time.monotonic()


def _quote(s: str) -> str:
    return '"' + s.replace("\\", " ").replace('"', " ") + '"'


def official_artist(name: str) -> str | None:
    data = _get("artist/", {"query": f"artist:{_quote(name)}", "limit": 5})
    key = norm_key(name)
    for a in data.get("artists", []):
        if a.get("score", 0) >= 90 and norm_key(a.get("name", "")) == key:
            return a["name"]
    return None


def official_title(title: str, artist: str) -> str | None:
    data = _get("recording/", {"query": f"recording:{_quote(title)} AND artist:{_quote(artist)}", "limit": 5})
    key = norm_key(title)
    for r in data.get("recordings", []):
        if r.get("score", 0) >= 90 and norm_key(r.get("title", "")) == key:
            return r["title"]
    return None
