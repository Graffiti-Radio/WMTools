from graffiti_biblio.rules import analyze, find_duplicates, name_case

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
    assert name_case("MC SALO") == "Mc Salo"
    assert name_case("AKHENATON & LA FONKY FAMILY") == "Akhenaton & La Fonky Family"
