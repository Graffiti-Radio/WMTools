from graffiti_biblio.rules import analyze, find_duplicates, join_guests, name_case, sentence_case

def probs(p, t, exc=None):
    return {i.problem: i.proposal for i in analyze(1, p, t, exc)}

def test_caps():
    r = probs("DOM PETER & WARRIOR QUEEN", "PHILOSOPHY RAW")
    assert r["Interprète en majuscules"] == {"Performer": "Dom Peter & Warrior Queen"}
    assert r["Titre en majuscules"] == {"Title": "Philosophy raw"}

def test_short_acronym_ignored():
    r = probs("ZS", "LE MOT OUI")
    assert "Interprète en majuscules" not in r
    assert r["Titre en majuscules"] == {"Title": "Le mot oui"}

def test_exception():
    assert "Interprète en majuscules" not in probs("NAPOLITAINE", "L'escalier", {"NAPOLITAINE"})

def test_apostrophe_and_lower():
    assert probs("Tentative", "Jai plein de trucs à faire")["Apostrophe manquante"] == {"Title": "J'ai plein de trucs à faire"}
    assert probs("L'école des ondes", "l'émission")["Minuscule au début du titre"] == {"Title": "L'émission"}

def test_version_and_feat():
    assert probs("Iggy Pop", "Nobody's City - Radio Edit")['Version avec " - "'] == {"Title": "Nobody's City (Radio Edit)"}
    assert probs("AKHENATON FEAT LA FONKY FAMILY", "Bad boys de marseille")["feat. dans l'interprète"] == {
        "Performer": "AKHENATON", "Title": "Bad boys de marseille (feat. La Fonky Family)"}
    assert probs("ACID ARAB", "Ejma feat. Cem Yildiz")["Écriture de feat."] == {"Title": "Ejma (feat. Cem Yildiz)"}
    assert probs("ABRAXXAS", "Gadget life feat Djamal")["Écriture de feat."] == {"Title": "Gadget life (feat. Djamal)"}
    assert "Écriture de feat." not in probs("Gremlins", "Le marché (feat. ASM)")

def test_underscore_mojibake():
    assert probs("Marketplace", "Contact_sports")["Tiret bas"] == {"Title": "Contact sports"}
    assert probs("La Fine Ã‰quipe", "Gremlins")["Encodage"] == {"Performer": "La Fine Équipe"}

def test_clean_ok():
    assert probs("Cherokee Death Cats", "Shout it Out") == {}
    assert probs("Iggy Pop & Nick Cave", "Nobody's City (feat. Thurston Moore)") == {}

def test_duplicates():
    d = find_duplicates([(1, "Iggy Pop", "Nobody's City"), (2, "IGGY POP", "Nobody's city"), (3, "Iggy Pop", "Nobody's City")])
    assert len(d) == 1 and d[0].media_id == 2 and d[0].proposal == {"Performer": "Iggy Pop", "Title": "Nobody's City"}

def test_name_case():
    assert name_case("MC SALO") == "MC Salo"  # sigle sans voyelle gardé
    assert name_case("AKHENATON & LA FONKY FAMILY") == "Akhenaton & La Fonky Family"


def test_initiales():
    assert probs("F.U.Y.A", "Hello") == {}
    assert probs("I.T.", "Song") == {}
    assert probs("Artiste", "D.I.Y. love") == {}
    assert probs("f.u.y.a", "Song")["Initiales en minuscules"] == {"Performer": "F.U.Y.A"}
    assert probs("Artiste", "i.t. crowd") == {"Initiales en minuscules": {"Title": "I.T. crowd"}}
    assert name_case("D.I.Y. LOVE") == "D.I.Y. Love"


def test_sigles():
    assert probs("NTM", "Paris sous les bombes") == {}
    assert probs("Artiste", "Live at the BBC") == {}
    assert probs("SUPREME NTM", "LIVE AT THE BBC") == {
        "Interprète en majuscules": {"Performer": "Supreme NTM"}, "Titre en majuscules": {"Title": "Live at the BBC"}}
    assert name_case("DJ SHADOW") == "DJ Shadow"
    assert sentence_case("LOVE song") == "LOVE song"


def test_plusieurs_invites():
    assert join_guests(["X", "Y", "Z"]) == "X, Y & Z"
    assert probs("A feat. B", "Titre feat. C")["feat. dans l'interprète"] == {"Performer": "A", "Title": "Titre (feat. B & C)"}


def test_regles_desactivees():
    assert analyze(1, "Artiste", "hello", disabled={"Minuscule au début du titre"}) == []
    d = find_duplicates([(1, "Iggy Pop", "City"), (2, "IGGY POP", "city"), (3, "Iggy Pop", "City")],
                        disabled={"Doublon : graphie différente"})
    assert d == []


def full(p, t, version="", limit=None, music=True):
    return {i.problem: (i.proposal, i.note) for i in analyze(1, p, t, version=version, rds_limit=limit, music=music)}


def test_remix_et_feat_ordre():
    assert full("Bloc Party", "Helicopter (Weird Science Remix) (feat. Peaches)")["Ordre feat. / version"][0] == {
        "Title": "Helicopter (feat. Peaches) (Weird Science Remix)"}
    r = full("Bloc Party", "Helicopter ft Peaches - Weird Science Remix")
    assert r["Écriture de feat."][0] == {"Title": "Helicopter (feat. Peaches) (Weird Science Remix)"}
    assert r['Version avec " - "'][0] == {"Title": "Helicopter (feat. Peaches) (Weird Science Remix)"}
    assert "Ordre feat. / version" not in full("Bloc Party", "Helicopter (feat. Peaches) (Weird Science Remix)")


def test_parentheses_non_fermees():
    r = full("Bloc Party", "Helicopter (Weird Science Remix (feat. Peaches)")
    assert r["Parenthèses non fermées"][0] == {"Title": "Helicopter (feat. Peaches) (Weird Science Remix)"}
    assert "Ordre feat. / version" not in r
    assert "Parenthèses non fermées" not in full("Bloc Party", "Helicopter (Remix)")


def test_feat_dans_la_version():
    r = full("Dj X", "Song", version="feat Tha Trickaz")
    assert r["feat. dans la version"][0] == {"Title": "Song (feat. Tha Trickaz)", "Version": ""}
    assert "feat. dans la version" not in full("Dj X", "Song", version="2026-11-30-11-00")


def test_rds_version_avant_feat():
    # trop long : la version part d'abord, dans le champ Version vide
    r = full("Bloc Party", "Helicopter (feat. Peaches) (Weird Science Remix)", limit=45)
    assert r["Trop long pour le RDS"][0] == {"Title": "Helicopter (feat. Peaches)", "Version": "Weird Science Remix"}
    # encore trop long : le feat. part ensuite
    r = full("Bloc Party", "Helicopter (feat. Peaches) (Weird Science Remix)", limit=30)
    assert r["Trop long pour le RDS"][0] == {"Title": "Helicopter", "Version": "feat. Peaches (Weird Science Remix)"}
    # feat. seul : rangé dans le champ Version
    r = full("CHARLES BRADLEY", "Strictly Reserved for You (feat. Menahan Street Band)", limit=62)
    assert r["Trop long pour le RDS"][0] == {"Title": "Strictly Reserved for You", "Version": "feat. Menahan Street Band"}
    # champ Version déjà rempli (date d'émission, "...") : jamais touché, la version est retirée du titre
    r = full("Bloc Party", "Helicopter (Weird Science Remix)", version="...", limit=30)
    assert r["Trop long pour le RDS"][0] == {"Title": "Helicopter"}
    assert "déjà rempli" in r["Trop long pour le RDS"][1]
    # rien à retirer : à raccourcir à la main
    r = full("The Streets", "None Of Us Are Getting Out Of This Life Alive", limit=40)
    assert r["Trop long pour le RDS"][0] == {} and "à la main" in r["Trop long pour le RDS"][1]
    assert "Trop long pour le RDS" not in full("Bloc Party", "Helicopter (Weird Science Remix)", limit=62)
    assert "Trop long pour le RDS" not in full("Bloc Party", "Helicopter (Weird Science Remix)" * 3)


def test_feat_range_par_le_rds_reste_dans_la_version():
    # pas d'aller-retour : le feat. ne revient dans le titre que si ça tient dans le RDS
    r = full("CHARLES BRADLEY", "Strictly Reserved for You", version="feat. Menahan Street Band", limit=62)
    assert "feat. dans la version" not in r and "Trop long pour le RDS" not in r
    r = full("Bloc Party", "Helicopter", version="feat. Peaches (Weird Science Remix)", limit=62)
    assert r["feat. dans la version"][0] == {"Title": "Helicopter (feat. Peaches)", "Version": "Weird Science Remix"}


def test_hors_musique():
    r = full("EMISSION", "Le magazine (feat. Invité) (Live)", version="2026-11-30", limit=20, music=False)
    assert r["Trop long pour le RDS"][0] == {} and "à la main" in r["Trop long pour le RDS"][1]
    assert "Écriture de feat." not in full("Emission", "Le magazine ft Invité", music=False)
    assert "feat. dans la version" not in full("Emission", "Le magazine", version="feat X", music=False)
    assert "feat. dans l'interprète" not in full("Emission feat. X", "Le magazine", music=False)


def test_version_limitee_par_la_base():
    t = "Noise-Daniel Maloso Remix (feat. Scott Fraser and Douglas Mc Carthy)"
    r = full("HEADMAN", t, limit=62)
    assert r["Trop long pour le RDS"][0]["Version"] == "feat. Scott Fraser and Douglas Mc Carthy"
    r = {i.problem: (i.proposal, i.note) for i in analyze(1, "HEADMAN", t, rds_limit=62, version_max=30)}
    assert r["Trop long pour le RDS"][0] == {"Title": "Noise-Daniel Maloso Remix"}
    assert "trop long pour le champ Version" in r["Trop long pour le RDS"][1]
    # le feat. seul tient : on le garde, la version est retirée
    r = {i.problem: (i.proposal, i.note) for i in analyze(1, "Bloc Party", "Helicopter (feat. Peaches) (Weird Science Remix)",
                                                          rds_limit=30, version_max=20)}
    assert r["Trop long pour le RDS"][0] == {"Title": "Helicopter", "Version": "feat. Peaches"}
    assert 'version "Weird Science Remix" retirée' in r["Trop long pour le RDS"][1]


def test_sous_titre_dans_la_version():
    r = {i.problem: (i.proposal, i.note) for i in analyze(
        1, "Hardwell Vs Chemical Brothers", "Hey Boy Display Girl (Mind Electric Mashup)", rds_limit=62, version_max=25)}
    assert r["Trop long pour le RDS"][0] == {"Title": "Hey Boy Display Girl", "Version": "Mind Electric Mashup"}
    r = {i.problem: (i.proposal, i.note) for i in analyze(
        1, "MATTHEW DEAR", "In The Middle (I Met You There) (feat. Jonny Pierce)", rds_limit=40, version_max=25)}
    # le feat. prend le champ Version : le sous-titre reste
    assert r["Trop long pour le RDS"][0] == {"Title": "In The Middle (I Met You There)", "Version": "feat. Jonny Pierce"}
    r = {i.problem: (i.proposal, i.note) for i in analyze(
        1, "BJORK", "Who Is It (Carry My Joy On The Left, Carry My Pain On The Right)", rds_limit=62, version_max=25)}
    assert r["Trop long pour le RDS"][0] == {} and "à la main" in r["Trop long pour le RDS"][1]
    r = {i.problem: (i.proposal, i.note) for i in analyze(
        1, "Artarpop 73 & Le Collectif Le Temps Des Cerises", "Attention (Lecture)", rds_limit=50, version_max=25)}
    assert r["Trop long pour le RDS"][0] == {"Title": "Attention", "Version": "Lecture"}


def test_fiche_mal_remplie():
    r = full("SWV Right Here instrumental.mp3", "SWV Right Here instrumental.mp3")
    assert r["Fiche mal remplie"][0] == {"Performer": "SWV Right Here instrumental", "Title": "SWV Right Here instrumental"}
    assert "nom de fichier" in r["Fiche mal remplie"][1] and "identique" in r["Fiche mal remplie"][1]
    r = full("Unknown Artist", "Track 05")
    assert r["Fiche mal remplie"][0] == {} and "nom générique" in r["Fiche mal remplie"][1]
    assert "Fiche mal remplie" not in full("Iggy Pop", "The Passenger")
