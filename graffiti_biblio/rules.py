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
    current: dict  # {"Performer": ..., "Title": ..., "Version": ...}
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
    r"instrumental|dub|club|intro|outro|reprise|cover|session|demo|single|album|clean|explicit|"
    r"mashup|bootleg|rework|vip|flip|refix|klash|medley)\b",
    re.IGNORECASE,
)

# "feat. X", "ft X", "featuring X", "(feat X)" jusqu'à la fin du champ
FEAT_RE = re.compile(r"\s*[\(\[]?\s*\b(feat\.?|ft\.?|featuring)\s+([^\)\]]+?)\s*[\)\]]?\s*$", re.IGNORECASE)

# Fiche mal remplie : nom de fichier ou nom générique à la place de l'interprète ou du titre
FILE_EXT_RE = re.compile(r"\.(mp3|wav|flac|ogg|m4a|aac|wma|aiff?|mp2|sam)\s*$", re.IGNORECASE)
GENERIC_RE = re.compile(r"^\s*((track|piste|plage)\s*\d+|unknown( artist)?|artiste inconnu|inconnu|sans titre|untitled|"
                        r"no title)\s*$", re.IGNORECASE)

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


# ---------------------------------------------------------------- invités, versions, parenthèses

GROUP_RE = re.compile(r"\s*[\(\[]([^\(\)\[\]]*)[\)\]]\s*$")
FEAT_WORD = re.compile(r"^\s*(feat\.?|ft\.?|featuring)\s+(.+?)\s*$", re.IGNORECASE)
BARE_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+(.+)$", re.IGNORECASE)
RDS_DEFAULT = 64  # norme RDS RadioText ; certaines chaînes coupent avant (62 chez Graffiti Radio)


def merge_guests(*lists) -> list[str]:
    out, seen = [], set()
    for lst in lists:
        for g in lst:
            k = norm_key(g)
            if g and k not in seen:
                seen.add(k)
                out.append(g)
    return out


def _peel(s: str) -> tuple[str, list[str], list[str]]:
    """Retire de la fin les parenthèses d'invités et de versions : 'T (Remix) (feat. X)' -> ('T', ['X'], ['Remix'])."""
    groups = []
    while True:
        m = GROUP_RE.search(s)
        if not m:
            break
        inner = m.group(1).strip()
        fm = FEAT_WORD.match(inner)
        if fm:
            groups.insert(0, ("g", fm.group(2).strip()))
        elif VERSION_WORDS.search(inner):
            groups.insert(0, ("v", inner))
        else:
            break
        s = s[: m.start()].rstrip()
    guests = [x for k, x in groups if k == "g"]
    versions = [x for k, x in groups if k == "v"]
    m = BARE_FEAT.search(s)
    if m and m.start() > 0:
        guests = [m.group(2).strip()] + guests
        s = s[: m.start()].strip(" -")
    return s, guests, versions


def parse_title(t: str) -> tuple[str, list[str], list[str]]:
    """Découpe un titre en (titre seul, invités, versions).
    'Helicopter ft Peaches - Weird Science Remix' -> ('Helicopter', ['Peaches'], ['Weird Science Remix'])."""
    s = (t or "").strip()
    dash = []
    head, sep, tail = s.partition(" - ")
    if sep and VERSION_WORDS.search(tail) and not FEAT_WORD.match(tail):
        tb, tg, tv = _peel(tail)
        s, dash, dash_guests = head, [tb] + tv, tg
    else:
        dash_guests = []
    base, guests, versions = _peel(s)
    return base, merge_guests(guests, dash_guests), versions + dash


def compose(base: str, guests: list[str], versions: list[str]) -> str:
    """Ordre de la charte : 'Titre (feat. X) (Version)'."""
    out = base
    if guests:
        out += f" (feat. {join_guests(guests)})"
    for v in versions:
        out += f" ({v})"
    return out


def unbalanced(s: str) -> bool:
    return s.count("(") != s.count(")")


def fix_parens(s: str) -> str:
    """Ferme les parenthèses restées ouvertes et retire les fermantes en trop.
    'Helicopter (Weird Science Remix (feat. Peaches)' -> 'Helicopter (Weird Science Remix) (feat. Peaches)'."""
    out, depth = [], 0
    for ch in s:
        if ch == "(":
            if depth:
                while out and out[-1] == " ":
                    out.pop()
                out += [")", " "]
                depth -= 1
            out.append(ch)
            depth += 1
        elif ch == ")":
            if depth:
                out.append(ch)
                depth -= 1
        else:
            out.append(ch)
    res = "".join(out).rstrip() + ")" * depth
    return re.sub(r"\s{2,}", " ", res).strip()


def parse_version(v: str) -> tuple[str, list[str]] | None:
    """Champ Version qui contient un feat. : 'feat. X (Remix)' -> ('X', ['Remix']) ; sinon None."""
    s = (v or "").strip()
    if s.startswith(("(", "[")) and s.endswith((")", "]")) and not unbalanced(s[1:-1]):
        s = s[1:-1].strip()
    m = FEAT_WORD.match(s)
    if not m:
        return None
    guest, _, versions = _peel(m.group(2).strip())
    return guest, versions


def rds_len(performer: str, title: str) -> int:
    """Longueur du RadioText "Interprète - Titre" (le champ Version n'y figure pas)."""
    return len(f"{performer} - {title}")


# ---------------------------------------------------------------- analyse

def analyze(media_id: int, performer: str, title: str, exceptions: set[str] | None = None,
            disabled: set[str] | None = None, version: str = "", rds_limit: int | None = None,
            music: bool = True, version_max: int | None = None) -> list[Issue]:
    """Toutes les remarques pour une fiche. `exceptions` : graphies déclarées volontaires ;
    `disabled` : règles décochées dans l'onglet Règles (noms de RULES) ; `version` : champ Version de la fiche
    (jamais modifié s'il est déjà rempli, sauf s'il contient un feat.) ; `rds_limit` : longueur maximale du
    RadioText "Interprète - Titre" (None : pas de contrôle) ; `music` : fiche d'une catégorie musicale. Hors musique
    (émissions, habillage...), pas de règle feat. ni version, le champ Version n'est jamais touché et un titre trop
    long pour le RDS est seulement signalé ; `version_max` : longueur maximale du champ Version dans la base."""
    exceptions = exceptions or set()
    disabled = disabled or set()
    p0 = performer or ""
    t0 = title or ""
    v0 = version or ""
    cur = {"Performer": p0, "Title": t0, "Version": v0}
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

    # Fiche mal remplie : nom de fichier, nom générique, interprète identique au titre
    why = []
    if FILE_EXT_RE.search(p0) or FILE_EXT_RE.search(t0):
        why.append("nom de fichier")
    if GENERIC_RE.match(p0) or GENERIC_RE.match(t0):
        why.append("nom générique")
    if norm_key(p0) == norm_key(t0) and p0 not in exceptions:
        why.append("interprète identique au titre")
    if why:
        add("Fiche mal remplie", {"Performer": FILE_EXT_RE.sub("", p0).strip() or None,
                                  "Title": FILE_EXT_RE.sub("", t0).strip() or None},
            "Vérifier l'interprète et le titre : " + ", ".join(why))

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

    # Parenthèses non fermées (souvent un remix et un feat. mélangés)
    if unbalanced(p) and p not in exceptions:
        add("Parenthèses non fermées", {"Performer": fix_parens(p)}, "Vérifier la proposition")
    if unbalanced(t) and t not in exceptions:
        fixed = fix_parens(t)
        add("Parenthèses non fermées", {"Title": compose(*parse_title(fixed)) if music else fixed},
            "Vérifier la proposition")

    # Invité·e·s : l'interprète ne contient que l'artiste principal (règle de séparation des artistes
    # de WinMedia), les invité·e·s vont dans le titre : "Titre (feat. X) (Version)".
    base, guests, versions = parse_title(fix_parens(t) if unbalanced(t) else t)
    mp = FEAT_RE.search(p) if music else None
    if not music:
        guests = []
    if mp:
        guest = mp.group(2).strip()
        main = p[: mp.start()].strip(" -,")
        if is_all_caps(guest) and not is_all_caps(t):
            guest = name_case(guest)
        add("feat. dans l'interprète", {"Performer": main, "Title": compose(base, merge_guests([guest], guests), versions)})
    elif guests and not unbalanced(t):  # parenthèses non fermées : règle dédiée
        want = compose(base, guests, versions)
        if want != t:
            in_order = f"(feat. {join_guests(guests)})" in t and " - " not in t
            add("Ordre feat. / version" if in_order else "Écriture de feat.", {"Title": want})

    # feat. rangé dans le champ Version : il va dans le titre, seulement si le titre tient dans le RDS
    # (sinon c'est la règle RDS qui l'y a mis)
    fv = parse_version(v0) if music else None
    if fv:
        want = compose(base, merge_guests(guests, [fv[0]]), versions)
        if not rds_limit or rds_len(p, want) <= rds_limit:
            add("feat. dans la version", {"Title": want, "Version": " ".join(fv[1])})

    # " - " ou "/" (coupent l'affichage dans l'appli et sur les lecteurs)
    if " - " in t:
        head, _, tail = t.partition(" - ")
        if music and VERSION_WORDS.search(tail) and not FEAT_WORD.match(tail):
            add("Version avec \" - \"", {"Title": compose(*parse_title(t))})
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

    # Trop long pour le RDS (musique) : la version part d'abord, puis le feat. ; les deux sont rangés dans le champ
    # Version s'il est vide ("feat. X (Remix)"), sinon retirés. Hors musique : seulement signalé.
    if rds_limit and rds_len(p, t) > rds_limit:
        main = p
        g = guests
        if mp:
            main = p[: mp.start()].strip(" -,")
            g = merge_guests([mp.group(2).strip()], guests)
        new_t = compose(base, g, versions) if music else t
        prop, steps, moved_v, moved_g = {}, [], [], []
        free = not v0.strip()
        if music and versions and rds_len(main, new_t) > rds_limit:
            new_t = compose(base, g, [])
            moved_v = versions
            ver = " ".join(versions)
            steps.append(f"version \"{ver}\" " + ("rangée dans le champ Version" if free
                                                  else f"retirée (champ Version déjà rempli : \"{v0}\")"))
        if music and g and rds_len(main, new_t) > rds_limit:
            new_t = compose(base, [], [])
            moved_g = g
            steps.append(f"feat. {join_guests(g)} " + ("rangé dans le champ Version" if free
                                                     else f"retiré (champ Version déjà rempli : \"{v0}\")"))
        if free and (moved_v or moved_g):
            # ce qui tient dans le champ Version, par ordre de préférence : "feat. X (Remix)", "feat. X", "Remix"
            feat = f"feat. {join_guests(moved_g)}" if moved_g else ""
            ver = " ".join(moved_v)
            options = [x for x in (compose(feat, [], moved_v) if feat else "", feat, ver) if x]
            fit = next((x for x in options if not version_max or len(x) <= version_max), "")
            if fit:
                prop["Version"] = fit
            lost = [(x, e) for x, txt, e in ((f"version \"{ver}\"", ver, "e"), (feat, feat, "")) if txt and txt not in fit]
            for x, e in lost:
                steps = [st for st in steps if not st.startswith(x)]
                steps.append(f"{x} retiré{e} (trop long pour le champ Version, {version_max} caractères au plus)")
        # 3) encore trop long : la parenthèse de fin (sous-titre, mashup...) va dans le champ Version,
        # seulement s'il est libre et si elle y tient ; sinon elle reste dans le titre
        if music and free and "Version" not in prop and rds_len(main, new_t) > rds_limit:
            m = GROUP_RE.search(new_t)
            if m and m.start() > 0 and m.group(1).strip():
                inner = m.group(1).strip()
                if not version_max or len(inner) <= version_max:
                    new_t = new_t[: m.start()].rstrip()
                    prop["Version"] = inner
                    steps.append(f"sous-titre \"{inner}\" rangé dans le champ Version (vérifier)")
        if main != p:
            prop["Performer"] = main
        if new_t != t:
            prop["Title"] = new_t
        note = f"{rds_len(p, t)} caractères pour {rds_limit}"
        if steps:
            note += " : " + " ; ".join(steps)
        left = rds_len(main, new_t)
        if left > rds_limit:
            note += f" ; encore {left} caractères : à raccourcir à la main"
        add("Trop long pour le RDS", prop, note)

    return issues


# Règles affichées dans l'onglet Règles : (nom du problème, exemple avant, exemple après)
RULES = [
    ("Fiche mal remplie", "SWV / Right Here instrumental.mp3", "SWV / Right Here instrumental (vérifier)"),
    ("Champ vide", "(interprète ou titre vide)", ""),
    ("Encodage", "La Fine Ã‰quipe", "La Fine Équipe"),
    ("Tiret bas", "Contact_sports", "Contact sports"),
    ("Espaces en trop", "Titre  (Live)", "Titre (Live)"),
    ("Apostrophe courbe", "J’ai faim", "J'ai faim"),
    ("Apostrophe manquante", "Jai faim", "J'ai faim"),
    ("feat. dans l'interprète", "Orelsan feat. Stromae / La pluie", "Orelsan / La pluie (feat. Stromae)"),
    ("Écriture de feat.", "La pluie ft Stromae", "La pluie (feat. Stromae)"),
    ("Ordre feat. / version", "Titre (X Remix) (feat. Y)", "Titre (feat. Y) (X Remix)"),
    ("feat. dans la version", "Titre, Version : feat X", "Titre (feat. X), Version vide (si ça tient dans le RDS)"),
    ("Parenthèses non fermées", "Titre (X Remix (feat. Y)", "Titre (feat. Y) (X Remix)"),
    ("Trop long pour le RDS", "Titre (feat. Y) (X Remix)", "Titre, Version : feat. Y (X Remix)"),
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
    "Remix et feat. ensemble : Titre (feat. X) (Version)",
    "Règles feat. et version : seulement pour les fiches des catégories musicales (commentaire MUSIC) ; "
    "ailleurs (émissions...), le champ Version n'est jamais modifié",
    "Champ Version déjà rempli : jamais modifié, sauf s'il contient un feat.",
    "Trop long pour le RDS : la version part avant le feat. ; les deux sont rangés dans le champ Version "
    "(qui n'apparaît pas dans le RadioText) s'il est vide : feat. X (Remix) ; si c'est encore trop long, "
    "la parenthèse de fin (sous-titre) y va aussi quand le champ est libre et qu'elle y tient",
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
