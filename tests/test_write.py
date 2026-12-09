"""Écriture (version 2) testée avec une fausse base : aucune connexion réelle."""
import pytest

from graffiti_biblio import db


class FakeCursor:
    def __init__(self, base):
        self.base = base
        self.sql = []
        self._row = None

    def execute(self, sql, *params):
        self.sql.append((sql, params))
        if sql.startswith("SELECT Performer"):
            self._row = self.base["media"].get(params[0])
        elif sql.startswith("SELECT COLUMNPROPERTY"):
            self._row = (self.base["identity"],)
        elif sql.startswith("UPDATE Media"):
            p, t, v, mid = params
            self.base["media"][mid] = (p, t, v)
        elif sql.startswith("INSERT INTO Journal"):
            self.base["journal"].append(params[0])
        return self

    def fetchone(self):
        return self._row


class FakeConn:
    def __init__(self, base):
        self.base = base
        self.committed = self.rolled = False

    def cursor(self):
        return FakeCursor(self.base)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled = True

    def close(self):
        pass


def make(monkeypatch, server="tcp:192.168.1.11,1433", database="WinMedia", identity=1, writable=True):
    base = {"media": {91: ("A TRIBE CALLED QUEST", "hidden track !", "")}, "journal": [], "identity": identity}
    monkeypatch.setattr(db, "_connect", lambda *a, **k: FakeConn(base))
    return db.WinMediaDB(server, database, writable), base


def test_ecrit_une_fiche_et_le_journal(monkeypatch):
    w, base = make(monkeypatch)
    before = w.apply_change(91, {"Performer": "A TRIBE CALLED QUEST", "Title": "hidden track !"},
                            {"Performer": "A Tribe Called Quest", "Title": "Hidden Track !"})
    assert before["Performer"] == "A TRIBE CALLED QUEST"
    assert base["media"][91] == ("A Tribe Called Quest", "Hidden Track !", "")
    assert base["journal"] == ["update media set performer=N'A Tribe Called Quest',title=N'Hidden Track !',"
                               "version=N'' where imedia=91"]


def test_refuse_si_la_fiche_a_change(monkeypatch):
    w, base = make(monkeypatch)
    with pytest.raises(db.ChangedMeanwhile):
        w.apply_change(91, {"Performer": "A Tribe Called Quest", "Title": "hidden track !"}, {"Title": "X"})
    assert base["media"][91][1] == "hidden track !" and not base["journal"]


def test_refuse_sur_la_replique(monkeypatch):
    w, base = make(monkeypatch, server=r".\SQLEXPRESS", writable=False)
    assert not w.can_write()
    with pytest.raises(PermissionError):
        w.apply_change(91, {"Performer": "A TRIBE CALLED QUEST", "Title": "hidden track !"}, {"Title": "X"})


def test_refuse_sur_une_copie(monkeypatch):
    w, _ = make(monkeypatch, database="WinMedia261204023000")
    assert not w.can_write()


def test_apostrophe_doublee():
    assert db._sql_text("L'Orchestre") == "N'L''Orchestre'"


def test_serveurs_par_defaut(tmp_path, monkeypatch):
    from graffiti_biblio import store
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert store.servers() == []                      # nouvelle installation : aucun serveur
    assert store.disabled_rules() == set()             # charte complète
    assert store.option("avertir_accents") is False
    store.save_settings({"server": "PC onair (base de diffusion, à jour)"})  # poste Graffiti Radio
    assert [s["nom"] for s in store.servers()] == ["PC onair", "PC coor"]
    assert store.disabled_rules() == {"Interprète en majuscules"}
    assert store.option("avertir_accents") is True


def test_ecrit_la_version(monkeypatch):
    w, base = make(monkeypatch)
    w.apply_change(91, {"Performer": "A TRIBE CALLED QUEST", "Title": "hidden track !", "Version": ""},
                   {"Title": "Hidden Track", "Version": "Radio Edit"})
    assert base["media"][91] == ("A TRIBE CALLED QUEST", "Hidden Track", "Radio Edit")
    assert base["journal"][-1].endswith("version=N'Radio Edit' where imedia=91")


def test_version_changee_entre_temps(monkeypatch):
    w, base = make(monkeypatch)
    with pytest.raises(db.ChangedMeanwhile):
        w.apply_change(91, {"Performer": "A TRIBE CALLED QUEST", "Title": "hidden track !", "Version": "Live"},
                       {"Version": ""})
