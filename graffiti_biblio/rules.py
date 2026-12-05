"""Règles de vérification des titres et interprètes (charte d'écriture de Graffiti Radio).

Chaque règle repère un problème et propose une correction. Rien n'est modifié ici :
les propositions sont affichées, et c'est une personne qui décide.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

PERFORMER = "Interprète"
TITLE = "Titre"


@dataclass
class Issue:
    media_id: int
    problem: str
    current: dict  # {"Performer": ..., "Title": ...}
    proposal: dict  # seulement les champs à changer
    note: str = ""
    categories: list = field(default_factory=list)


# ---------------------------------------------------------------- outils

SMALL_WORDS = {
    "de", "du", "des", "la", "le", "les", "et", "à", "a", "au", "aux", "en", "un", "une", "d", "l",
    "of", "the", "and", "in", "on", "to", "for", "at", "by", "or", "feat.",
}

VERSION_WORDS = re.compile(
    r"\b(edit|mix|remix|rmx|version|live|remaster(ed)?|extended|radio|original|acoustic|"
    r"instrumental|dub|club|intro|outro|reprise|cover|session|demo|single|album|clean|explicit)\b",
    re.IGNORECASE,
)

# "feat. X", "ft X", "featuring X", "(feat X)" jusqu'à la fin du champ
FEAT_RE = re.compile(r"\s*[\(\[]?\s*\b(feat\.?|ft\.?|featuring)\s+([^\)\]]+?)\s*[\)\]]?\s*$", re.IGNORECASE)

# Contractions françaises sans apostrophe, fréquentes dans les fiches
CONTRACTIONS = {
    "jai": "j'ai", "cest": "c'est", "jsuis": "j'suis", "jme": "j'me", "jte": "j'te",
    "taime": "t'aime", "jtaime": "j't'aime", "quil": "qu'il", "quelle": None,  # ambigu : ignoré
    "lamour": "l'amour", "jveux": "j'veux", "jpeux": "j'peux", "jsais": "j'sais", "taimes": "t'aimes",
    "naime": "n'aime", "dun": "d'un", "dune": "d'une", "lautre": "l'autre", "lhomme": "l'homme",
}


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm_key(s: str) -> str:
    """Clé de comparaison : sans casse, sans accents, sans ponctuation."""
    s = strip_accents(s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def letters(s: str) -> str:
    return "".join(c for c in s if c.isalpha())


# Initiales : lettres seules séparées par des points (F.U.Y.A, I.T., D.I.Y., J.)
INITIALS_RE = re.compile(r"^[^\W\d_](?:\.[^\W\d_])+\.?$|^[^\W\d_]\.$")
VOWELS = set("aeiouyàâäéèêëîïôöùûüÿAEIOUYÀÂÄÉÈÊËÎÏÔÖÙÛÜŸ")


def _split(tok: str) -> tuple[str, str, str]:
    """Sépare la ponctuation autour d'un mot : '(I.T.)' -> '(', 'I.T.', ')'."""
    m = re.match(r"^([\(\[\"'«]*)(.*?)([\)\]\"',;:!?»]*)$", tok)
    return m.group(1), m.group(2), m.group(3)


def is_initials(core: str) -> bool:
    return bool(INITIALS_RE.match(core))


def is_sigle(core: str, field_caps: bool) -> bool:
    """Sigle à garder en majuscules (NTM, TTC, DJ, MC).

    Dans un champ écrit normalement : tout mot de 2 à 4 lettres en majuscules ("Live at the BBC").
    Dans un champ entièrement en majuscules, on ne peut pas distinguer un sigle d'un mot :
    seuls les mots courts sans voyelle sont gardés ("SUPREME NTM" -> "Supreme NTM", "DJ SHADOW" -> "DJ Shadow")."""
    if not (2 <= len(core) <= 4 and core.isalpha() and core.isupper()):
        return False
    return not field_caps or not (set(core) & VOWELS)


def _protected(tok: str, field_caps: bool) -> str | None:
    """Forme imposée d'un mot (initiales en majuscules, sigle inchangé), ou None."""
    lead, core, trail = _split(tok)
    if is_initials(core):
        return lead + core.upper() + trail
    if is_sigle(core, field_caps):
        return tok
    return None


def _field_caps(s: str) -> bool:
    l = letters(s)
    return bool(l) and l == l.upper() and l != l.lower()


def fix_initials(s: str) -> str:
    """f.u.y.a -> F.U.Y.A (initiales toujours en majuscules)."""
    out = []
    for tok in s.split(" "):
        lead, core, trail = _split(tok)
        out.append(lead + core.upper() + trail if is_initials(core) else tok)
    return " ".join(out)


def is_all_caps(s: str) -> bool:
    """Champ en majuscules à corriger : on ne compte pas les initiales ni les sigles sans voyelle."""
    if not _field_caps(s):
        return False
    rest = "".join(letters(tok) for tok in s.split(" ") if _protected(tok, True) is None)
    return len(rest) >= 4  # sigles courts (IAM, TTC, ZS) : probablement voulus


def join_guests(guests: list[str]) -> str:
    """["X"] -> "X" ; ["X", "Y"] -> "X & Y" ; ["X", "Y", "Z"] -> "X, Y & Z"."""
    guests = [g for g in guests if g]
    if len(guests) <= 1:
        return "".join(guests)
    return ", ".join(guests[:-1]) + " & " + guests[-1]


def cap_word(w: str) -> str:
    """Majuscule initiale d'un mot, en gérant les apostrophes et traits d'union."""
    parts = re.split(r"(['’\-])", w.lower())
    out = []
    for i, p in enumerate(parts):
        if p and p[0].isalpha() and not (i > 0 and parts[i - 1] in "'’" and len(p) <= 2):
            p = p[0].upper() + p[1:]
        out.append(p)
    return "".join(out)


def name_case(s: str) -> str:
    """IGGY POP & NICK CAVE -> Iggy Pop & Nick Cave (pour les interprètes).
    Les initiales (F.U.Y.A) et les sigles (NTM, DJ) restent en majuscules."""
    caps = _field_caps(s)
    out = []
    for i, w in enumerate(s.split(" ")):
        lw = w.lower()
        keep = _protected(w, caps)
        if lw in ("feat.", "feat", "ft.", "ft"):
            out.append("feat.")
        elif keep is not None:
            out.append(keep)
        elif i > 0 and lw in ("&", "et", "and"):
            out.append(lw)
        else:
            out.append(cap_word(w))
    return " ".join(out)


def sentence_case(s: str) -> str:
    """PHILOSOPHY RAW -> Philosophy raw (pour les titres : majuscule au premier mot).
    Les initiales (D.I.Y.) et les sigles (BBC, NTM) restent en majuscules."""
    caps = _field_caps(s)
    out, first_done = [], False
    for w in s.split(" "):
        keep = _protected(w, caps)
        if keep is not None:
            out.append(keep)
            first_done = first_done or any(c.isalpha() for c in w)
            continue
        low = w.lower()
        if not first_done:
            for i, c in enumerate(low):
                if c.isalpha():
                    low = low[:i] + c.upper() + low[i + 1:]
                    first_done = True
                    break
        out.append(low)
    return " ".join(out)


def fix_mojibake(s: str) -> str | None:
    if not re.search(r"Ã.|â€|Â", s):
        return None
    try:
        fixed = s.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            fixed = s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return None
    return fixed if fixed != s else None


# ---------------------------------------------------------------- analyse

def analyze(media_id: int, performer: str, title: str, exceptions: set[str] | None = None,
            disabled: set[str] | None = None) -> list[Issue]:
    """Toutes les remarques pour une fiche. `exceptions` : graphies déclarées volontaires ;
    `disabled` : règles décochées dans l'onglet Règles (noms de RULES)."""
    exceptions = exceptions or set()
    disabled = disabled or set()
    p0 = performer or ""
    t0 = title or ""
    cur = {"Performer": p0, "Title": t0}
    issues: list[Issue] = []

    def add(problem, proposal, note=""):
        if problem in disabled:
            return
        proposal = {k: v for k, v in proposal.items() if v is not None and v != cur[k]}
        if proposal or note:
            issues.append(Issue(media_id, problem, dict(cur), proposal, note))

    if not p0.strip() or not t0.strip():
        add("Champ vide", {}, "Interprète ou titre vide")
        return issues

    # Encodage cassé
    fp, ft = fix_mojibake(p0), fix_mojibake(t0)
    if fp or ft:
        add("Encodage", {"Performer": fp, "Title": ft})

    # Espaces et tirets bas
    def clean_spaces(s):
        return re.sub(r"\s{2,}", " ", s.replace("_", " ")).strip()
    if clean_spaces(p0) != p0 or clean_spaces(t0) != t0:
        prob = "Tiret bas" if "_" in p0 + t0 else "Espaces en trop"
        add(prob, {"Performer": clean_spaces(p0), "Title": clean_spaces(t0)})

    p, t = clean_spaces(p0), clean_spaces(t0)

    # Apostrophe typographique -> droite
    if "’" in p or "’" in t:
        add("Apostrophe courbe", {"Performer": p.replace("’", "'"), "Title": t.replace("’", "'")})

    # Invité·e·s : l'interprète ne contient que l'artiste principal (règle de séparation des artistes
    # de WinMedia), les invité·e·s vont dans le titre, entre parenthèses : "Titre (feat. X)".
    mp = FEAT_RE.search(p)
    mt = FEAT_RE.search(t)
    if mp:
        guest = mp.group(2).strip()
        main = p[: mp.start()].strip(" -,")
        if is_all_caps(guest) and not is_all_caps(t):
            guest = name_case(guest)
        base_t = t[: mt.start()].strip(" -") if mt else t
        guests = [guest] + ([mt.group(2).strip()] if mt and norm_key(mt.group(2)) != norm_key(guest) else [])
        add("feat. dans l'interprète", {"Performer": main, "Title": f"{base_t} (feat. {join_guests(guests)})"})
    elif mt:
        want = f"{t[: mt.start()].strip(' -')} (feat. {mt.group(2).strip()})"
        if want != t:
            add("Écriture de feat.", {"Title": want})

    # " - " ou "/" (coupent l'affichage dans l'appli et sur les lecteurs)
    if " - " in t:
        head, _, tail = t.partition(" - ")
        if VERSION_WORDS.search(tail):
            add("Version avec \" - \"", {"Title": f"{head} ({tail})"})
        else:
            add("\" - \" dans le titre", {"Title": f"{head} : {tail}"}, "Vérifier : \" - \" coupe l'affichage")
    if " - " in p:
        add("\" - \" dans l'interprète", {"Performer": p.replace(" - ", ", ")})
    if "/" in t:
        add("\"/\" dans le titre", {"Title": re.sub(r"\s*/\s*", ", ", t)}, "Vérifier la proposition")
    if "/" in p and p not in exceptions:
        add("\"/\" dans l'interprète", {"Performer": re.sub(r"\s*/\s*", ", ", p)}, "Vérifier : peut faire partie du nom (AC/DC)")

    # Tout en majuscules
    if is_all_caps(p) and p not in exceptions:
        add("Interprète en majuscules", {"Performer": name_case(p)})
    if is_all_caps(t) and t not in exceptions:
        add("Titre en majuscules", {"Title": sentence_case(t)})

    # Initiales écrites en minuscules (f.u.y.a -> F.U.Y.A)
    if (fix_initials(p) != p and p not in exceptions) or (fix_initials(t) != t and t not in exceptions):
        add("Initiales en minuscules", {"Performer": fix_initials(p) if p not in exceptions else None,
                                        "Title": fix_initials(t) if t not in exceptions else None})

    # Titre qui commence par une minuscule (sauf s'il commence par des initiales : règle ci-dessus)
    first = next((c for c in t if c.isalpha()), "")
    starts_initials = bool(t.split(" ")[0]) and is_initials(_split(t.split(" ")[0])[1])
    if first and first.islower() and not starts_initials and not is_all_caps(t) and t not in exceptions:
        i = t.index(first)
        add("Minuscule au début du titre", {"Title": t[:i] + first.upper() + t[i + 1:]})

    # Contractions sans apostrophe (Jai -> J'ai)
    def fix_contr(s):
        def rep(mo):
            w = mo.group(0)
            r = CONTRACTIONS.get(w.lower())
            if not r:
                return w
            return r[0].upper() + r[1:] if w[0].isupper() else r
        return re.sub(r"\b[\wÀ-ÿ]+\b", rep, s)
    if fix_contr(t) != t:
        add("Apostrophe manquante", {"Title": fix_contr(t)})

    return issues


# Règles affichées dans l'onglet Règles : (nom du problème, exemple avant, exemple après)
RULES = [
    ("Champ vide", "(interprète ou titre vide)", ""),
    ("Encodage", "La Fine Ã‰quipe", "La Fine Équipe"),
    ("Tiret bas", "Contact_sports", "Contact sports"),
    ("Espaces en trop", "Titre  (Live)", "Titre (Live)"),
    ("Apostrophe courbe", "J’ai faim", "J'ai faim"),
    ("Apostrophe manquante", "Jai faim", "J'ai faim"),
    ("feat. dans l'interprète", "Orelsan feat. Stromae / La pluie", "Orelsan / La pluie (feat. Stromae)"),
    ("Écriture de feat.", "La pluie ft Stromae", "La pluie (feat. Stromae)"),
    ('Version avec " - "', "Titre - Radio Edit", "Titre (Radio Edit)"),
    ('" - " dans le titre', "Titre - Suite", "Titre : Suite"),
    ('" - " dans l\'interprète', "A - B", "A, B"),
    ('"/" dans le titre', "Titre / Autre", "Titre, Autre"),
    ('"/" dans l\'interprète', "A/B", "A, B (attention : AC/DC)"),
    ("Interprète en majuscules", "ABDOULAYE CISSE", "Abdoulaye Cisse"),
    ("Titre en majuscules", "PHILOSOPHY RAW", "Philosophy raw"),
    ("Initiales en minuscules", "f.u.y.a", "F.U.Y.A"),
    ("Minuscule au début du titre", "hidden track !", "Hidden track !"),
    ("Doublon : graphie différente", "Iggy Pop / Nobody's city", "Iggy Pop / Nobody's City"),
    ("Doublon : même fiche", "deux fiches identiques", ""),
]
RULE_NAMES = [r[0] for r in RULES]

# Toujours appliqué, sans case à cocher
ALWAYS = [
    "Initiales toujours en majuscules : F.U.Y.A, I.T., D.I.Y.",
    "Sigles de 2 à 4 lettres jamais mis en minuscules : NTM, IAM, TTC, BBC "
    "(dans un champ tout en majuscules : seulement les sigles sans voyelle, comme NTM, DJ, MC)",
    "Plusieurs invités : (feat. X & Y), (feat. X, Y & Z)",
    "L'interprète ne contient que l'artiste principal ; les invités vont dans le titre : Titre (feat. X)",
]


def find_duplicates(rows: list[tuple[int, str, str]], disabled: set[str] | None = None) -> list[Issue]:
    """Doublons probables : même interprète et même titre, écrits différemment.

    rows : (IMedia, Performer, Title). Propose la graphie la plus fréquente, sinon la plus récente.
    """
    groups: dict[str, list[tuple[int, str, str]]] = {}
    for mid, p, t in rows:
        key = norm_key(p) + "|" + norm_key(t)
        if key.strip("|"):
            groups.setdefault(key, []).append((mid, p or "", t or ""))
    issues = []
    for items in groups.values():
        spellings = {(p, t) for _, p, t in items}
        if len(items) < 2:
            continue
        ids = ", ".join(str(i) for i, _, _ in items)
        if len(spellings) > 1:
            counts: dict[tuple[str, str], int] = {}
            for _, p, t in items:
                counts[(p, t)] = counts.get((p, t), 0) + 1
            best = max(counts, key=lambda k: (counts[k], max(i for i, p, t in items if (p, t) == k)))
            for mid, p, t in items:
                if (p, t) != best:
                    issues.append(Issue(mid, "Doublon : graphie différente", {"Performer": p, "Title": t},
                                        {k: v for k, v in (("Performer", best[0]), ("Title", best[1])) if v != {"Performer": p, "Title": t}[k]},
                                        f"Fiches {ids}"))
        else:
            for mid, p, t in items:
                issues.append(Issue(mid, "Doublon : même fiche", {"Performer": p, "Title": t}, {}, f"Fiches {ids}"))
    disabled = disabled or set()
    return [i for i in issues if i.problem not in disabled]
