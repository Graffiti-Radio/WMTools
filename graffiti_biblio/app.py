"""Graffiti Bibliothèque : analyse de la bibliothèque WinMedia (version 1, lecture seule)."""
from __future__ import annotations

import csv
import threading
import unicodedata
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import musicbrainz, rules, stats, store
from .db import SERVERS, ChangedMeanwhile, WinMediaDB

APP_TITLE = "Graffiti Bibliothèque"
VERSION = "2.1.0"
ON, OFF = "☑", "☐"
TODO_LABEL = "À appliquer"
FIELD_FR = {"Performer": "Interprète", "Title": "Titre"}


def fold(s: str) -> str:
    """Texte pour la recherche : sans casse ni accents."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def fmt_date(d) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def fmt_pair(d: dict) -> str:
    return f"{d.get('Performer', '')}  /  {d.get('Title', '')}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {VERSION}")
        self.geometry("1180x720")
        self.minsize(900, 560)
        self.db: WinMediaDB | None = None
        self.categories = []
        self.counts = {}
        self.checked: set[int] = set()
        self.issues: list[rules.Issue] = []
        self.hidden: set[int] = set()
        self.todo: set[int] = set()  # lignes cochées "À appliquer"
        self.stat_rows = []
        self.stat_total = None
        self._build()
        self.after(200, self.load_databases)

    # ------------------------------------------------------------ interface

    def _build(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Serveur").pack(side="left")
        # liste des serveurs connus ; on peut aussi taper une autre adresse
        self.server = tk.StringVar(value=store.settings().get("server", next(iter(SERVERS))))
        box = ttk.Combobox(top, textvariable=self.server, values=list(SERVERS), width=34)
        box.pack(side="left", padx=(4, 12))
        box.bind("<<ComboboxSelected>>", lambda _e: (self.base.set(""), self.load_databases()))
        ttk.Label(top, text="Base").pack(side="left")
        self.base = ttk.Combobox(top, width=26, state="readonly")
        self.base.pack(side="left", padx=(4, 8))
        ttk.Button(top, text="Actualiser la liste", command=self.load_databases).pack(side="left")
        ttk.Button(top, text="Se connecter", command=self.connect).pack(side="left", padx=8)
        self.status = ttk.Label(top, text="Non connecté", foreground="#666")
        self.status.pack(side="left", padx=12)
        self.mode = ttk.Label(top, text="Lecture seule : rien n'est modifié dans WinMedia", foreground="#1b6e3c")
        self.mode.pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._build_categories()
        self._build_stats()
        self._build_corrections()
        self._build_library()

    def _build_categories(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Catégories")
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(bottom, text="Analyser", command=self.analyze).pack(side="right")
        ttk.Button(bottom, text="Toute la bibliothèque (catégories musicales)",
                   command=self.analyze_all_music).pack(side="right", padx=(0, 8))
        self.sel_info = ttk.Label(bottom, text="Aucune catégorie cochée")
        self.sel_info.pack(side="right", padx=10)
        left = ttk.LabelFrame(f, text="Sélections enregistrées", padding=8)
        left.pack(side="left", fill="y")
        self.sel_list = tk.Listbox(left, width=34, height=14, exportselection=False)
        self.sel_list.pack(fill="y", expand=True)
        self.sel_list.bind("<Double-1>", lambda e: self.apply_selection())
        ttk.Button(left, text="Appliquer", command=self.apply_selection).pack(fill="x", pady=(8, 2))
        ttk.Button(left, text="Enregistrer la sélection actuelle", command=self.save_selection).pack(fill="x", pady=2)
        ttk.Button(left, text="Supprimer", command=self.delete_selection).pack(fill="x", pady=2)

        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        bar = ttk.Frame(right)
        bar.pack(fill="x")
        self.only_music = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Seulement les catégories musicales", variable=self.only_music,
                        command=self.fill_categories).pack(side="left")
        ttk.Button(bar, text="Tout décocher", command=self.clear_checks).pack(side="left", padx=8)
        self.cat_search = self._search_box(bar, self.fill_categories)
        self.cat_tree = ttk.Treeview(right, columns=("fiches", "type"), selectmode="none")
        self.cat_tree.heading("#0", text="Catégorie (cliquer pour cocher)")
        self.cat_tree.heading("fiches", text="Fiches")
        self.cat_tree.heading("type", text="Type")
        self.cat_tree.column("#0", width=380)
        self.cat_tree.column("fiches", width=80, anchor="e")
        self.cat_tree.column("type", width=90)
        sb = ttk.Scrollbar(right, orient="vertical", command=self.cat_tree.yview)
        self.cat_tree.configure(yscrollcommand=sb.set)
        self.cat_tree.pack(side="left", fill="both", expand=True, pady=6)
        sb.pack(side="left", fill="y", pady=6)
        self.cat_tree.bind("<Button-1>", self.toggle_category)

    def _build_stats(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Statistiques")
        cards = ttk.Frame(f)
        cards.pack(fill="x")
        self.cards = {}
        for key, label in (("titles", "Titres différents"), ("recent", "Ajoutés depuis moins de 6 mois"),
                           ("old", "Ajoutés il y a plus de 3 ans"), ("never", "Jamais diffusés"),
                           ("to_check", "Fiches à vérifier")):
            box = ttk.LabelFrame(cards, text=label, padding=8)
            box.pack(side="left", fill="x", expand=True, padx=4)
            v = ttk.Label(box, text="-", font=("Segoe UI", 16))
            v.pack()
            self.cards[key] = v
        cols = ("titles", "recent", "old", "never", "to_check")
        heads = ("Titres", "Moins de 6 mois", "Plus de 3 ans", "Jamais diffusés", "À vérifier")
        self.stat_tree = ttk.Treeview(f, columns=cols, show="tree headings")
        self.stat_tree.heading("#0", text="Catégorie")
        self.stat_tree.column("#0", width=300)
        for c, h in zip(cols, heads):
            self.stat_tree.heading(c, text=h)
            self.stat_tree.column(c, width=120, anchor="e")
        self.stat_tree.pack(fill="both", expand=True, pady=8)
        note = ("Par catégorie : date d'entrée dans la catégorie. Total : plus ancienne entrée connue "
                "(date d'ajout estimée). Un titre classé dans plusieurs catégories est compté dans chacune.")
        ttk.Label(f, text=note, foreground="#666", wraplength=1000).pack(anchor="w")
        ttk.Button(f, text="Exporter en tableur", command=self.export_stats).pack(anchor="e", pady=(6, 0))

    def _build_corrections(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Corrections")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Label(bar, text="Problème").pack(side="left")
        self.problem = ttk.Combobox(bar, width=36, state="readonly")
        self.problem.pack(side="left", padx=6)
        self.problem.bind("<<ComboboxSelected>>", lambda e: self.fill_issues())
        self.issue_search = self._search_box(bar, self.fill_issues)
        self.issue_count = ttk.Label(bar, text="")
        self.issue_count.pack(side="left", padx=8)
        self.caps_ok = tk.BooleanVar(value=store.settings().get("caps_convention", True))
        ttk.Checkbutton(bar, text="Interprètes en majuscules : convention de la radio (ne pas signaler)",
                        variable=self.caps_ok, command=self.toggle_caps).pack(side="right")
        cols = ("chk", "fiche", "cat", "prob", "actuel", "prop", "note")
        self.issue_tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended")
        self.issue_tree.tag_configure("todo", background="#dff3e3")
        for c, h, w in (("chk", "✓", 34), ("fiche", "Fiche", 70), ("cat", "Catégories", 140), ("prob", "Problème", 190),
                        ("actuel", "Actuel (interprète / titre)", 300), ("prop", "Proposition", 300),
                        ("note", "Remarque", 170)):
            self.issue_tree.heading(c, text=h)
            self.issue_tree.column(c, width=w, minwidth=30 if c == "chk" else 50, anchor="center" if c == "chk" else "w",
                                   stretch=c != "chk")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.issue_tree.yview)
        self.issue_tree.configure(yscrollcommand=sb.set)
        # les boutons sont placés en premier : c'est le tableau qui rétrécit, pas eux
        side = ttk.Frame(f, padding=(8, 6))
        side.pack(side="right", fill="y")
        sb.pack(side="right", fill="y", pady=6)
        self.issue_tree.pack(side="left", fill="both", expand=True, pady=6)
        self.issue_tree.bind("<Double-1>", self._double_click)
        self.issue_tree.bind("<Button-1>", self._click_check)
        for text, cmd in (("Modifier la proposition", self.edit_proposal),
                          ("Chercher sur MusicBrainz", self.musicbrainz),
                          ("Graphie volontaire", self.mark_intended),
                          ("Ignorer", self.ignore),
                          ("Exporter en tableur", self.export_issues)):
            ttk.Button(side, text=text, command=cmd).pack(fill="x", pady=3)
        ttk.Separator(side).pack(fill="x", pady=10)
        self.apply_btn = ttk.Button(side, text="Appliquer les lignes cochées", command=self.apply_changes, state="disabled")
        self.apply_btn.pack(fill="x", pady=3)
        ttk.Button(side, text="Historique / Annuler", command=self.show_history).pack(fill="x", pady=3)
        self.write_note = ttk.Label(side, text="Écriture possible seulement\nsur PC onair, base WinMedia.",
                                    foreground="#666", justify="left")
        self.write_note.pack(pady=(12, 0), anchor="w")

    def _search_box(self, parent, refresh):
        """Champ "Rechercher" qui filtre au fil de la frappe."""
        ttk.Label(parent, text="Rechercher").pack(side="left", padx=(12, 4))
        var = tk.StringVar()
        ttk.Entry(parent, textvariable=var, width=24).pack(side="left")
        ttk.Button(parent, text="x", width=2, command=lambda: var.set("")).pack(side="left", padx=(2, 0))
        pending = {"id": None}

        def later(*_):
            if pending["id"]:
                self.after_cancel(pending["id"])
            pending["id"] = self.after(250, refresh)
        var.trace_add("write", later)
        return var

    def _build_library(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Bibliothèque")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.lib_scope = ttk.Label(bar, text="Analysez une ou plusieurs catégories pour afficher leurs fiches.")
        self.lib_scope.pack(side="left")
        self.lib_search = self._search_box(bar, self.fill_library)
        self.lib_count = ttk.Label(bar, text="")
        self.lib_count.pack(side="left", padx=8)
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x")
        ttk.Label(bottom, text="Cliquer sur un titre de colonne pour trier. Consultation seulement : rien n'est modifié.",
                  foreground="#666").pack(side="left")
        ttk.Button(bottom, text="Exporter en tableur", command=self.export_library).pack(side="right", pady=(6, 0))
        cols = ("fiche", "perf", "title", "cat", "added", "last", "plays")
        heads = ("Fiche", "Interprète", "Titre", "Catégories", "Ajouté le", "Dernière diffusion", "Diffusions")
        widths = (70, 240, 280, 160, 95, 130, 85)
        self.lib_tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended")
        for c, h, w in zip(cols, heads, widths):
            self.lib_tree.heading(c, text=h, command=lambda c=c: self.sort_library(c))
            self.lib_tree.column(c, width=w, minwidth=50,
                                 anchor="e" if c in ("fiche", "plays") else "w")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.lib_tree.yview)
        self.lib_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=6)
        self.lib_tree.pack(side="left", fill="both", expand=True, pady=6)
        self.library: list[dict] = []
        self.lib_sort = ("perf", False)

    # ------------------------------------------------------------ connexion

    def server_address(self) -> str:
        value = self.server.get().strip()
        return SERVERS.get(value, value)

    def load_databases(self):
        try:
            names = WinMediaDB.list_databases(self.server_address())
        except Exception as e:  # noqa: BLE001
            self.status.config(text=f"Serveur introuvable : {e}", foreground="#b00020")
            return
        self.base["values"] = names
        if names and not self.base.get():
            self.base.set(names[0])
        self.status.config(text=f"{len(names)} bases WinMedia trouvées", foreground="#666")

    def connect(self):
        try:
            if self.db:
                self.db.close()
            self.db = WinMediaDB(self.server_address(), self.base.get())
            self.categories = self.db.categories()
            self.counts = self.db.category_counts()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Connexion impossible :\n{e}")
            return
        st = store.settings()
        st["server"] = self.server.get().strip()
        store.save_settings(st)
        if self.base.get() != "WinMedia":
            copy = " (copie datée)"
        elif self.server_address() == r".\SQLEXPRESS":
            copy = " (réplique de la nuit)"
        else:
            copy = " (base de diffusion)"
        self.status.config(text=f"Connecté à {self.base.get()}{copy}", foreground="#1b6e3c")
        if self.db.can_write():
            self.mode.config(text="Écriture possible : base de diffusion (PC onair)", foreground="#c05a00")
            self.apply_btn.config(state="normal")
        else:
            self.mode.config(text="Lecture seule : rien n'est modifié dans WinMedia", foreground="#1b6e3c")
            self.apply_btn.config(state="disabled")
        self.fill_categories()
        self.fill_selections()

    # ------------------------------------------------------------ catégories

    def fill_categories(self):
        t = self.cat_tree
        t.delete(*t.get_children())
        cats = [c for c in self.categories if not self.only_music.get() or c.is_music]
        q = fold(self.cat_search.get().strip())
        if q:  # recherche : liste à plat des catégories trouvées
            cats = [c for c in cats if q in fold(c.name)]
        shown = {c.id for c in cats}
        children: dict[int | None, list] = {}
        for c in cats:
            parent = c.parent if c.parent in shown and not q else None
            children.setdefault(parent, []).append(c)

        def add(parent_iid, parent_id):
            for c in sorted(children.get(parent_id, []), key=lambda c: c.name.lower()):
                iid = str(c.id)
                t.insert(parent_iid, "end", iid=iid, text=f"{ON if c.id in self.checked else OFF} {c.name}",
                         values=(self.counts.get(c.id, 0), "Musique" if c.is_music else ""), open=True)
                add(iid, c.id)
        add("", None)
        self.update_sel_info()

    def toggle_category(self, event):
        iid = self.cat_tree.identify_row(event.y)
        if not iid or self.cat_tree.identify_region(event.x, event.y) == "heading":
            return
        cid = int(iid)
        self.checked.symmetric_difference_update({cid})
        name = next(c.name for c in self.categories if c.id == cid)
        self.cat_tree.item(iid, text=f"{ON if cid in self.checked else OFF} {name}")
        self.update_sel_info()

    def clear_checks(self):
        self.checked.clear()
        self.fill_categories()

    def update_sel_info(self):
        n = len(self.checked)
        fiches = sum(self.counts.get(c, 0) for c in self.checked)
        self.sel_info.config(text="Aucune catégorie cochée" if not n else f"{n} catégorie(s) cochée(s), {fiches} classements")

    def fill_selections(self):
        self.sel_list.delete(0, "end")
        for name in sorted(store.selections()):
            self.sel_list.insert("end", name)

    def apply_selection(self):
        cur = self.sel_list.curselection()
        if not cur:
            return
        names = set(store.selections().get(self.sel_list.get(cur[0]), []))
        self.checked = {c.id for c in self.categories if c.name in names}
        self.fill_categories()

    def save_selection(self):
        if not self.checked:
            messagebox.showinfo(APP_TITLE, "Cochez d'abord une ou plusieurs catégories.")
            return
        name = simpledialog.askstring(APP_TITLE, "Nom de la sélection (ex. Au comptoir) :", parent=self)
        if name:
            store.save_selection(name.strip(), sorted(c.name for c in self.categories if c.id in self.checked))
            self.fill_selections()

    def delete_selection(self):
        cur = self.sel_list.curselection()
        if cur and messagebox.askyesno(APP_TITLE, f"Supprimer la sélection \"{self.sel_list.get(cur[0])}\" ?"):
            store.delete_selection(self.sel_list.get(cur[0]))
            self.fill_selections()

    # ------------------------------------------------------------ analyse

    def analyze(self):
        if not self.db:
            messagebox.showinfo(APP_TITLE, "Connectez-vous d'abord à une base.")
            return
        if not self.checked:
            messagebox.showinfo(APP_TITLE, "Cochez une ou plusieurs catégories.")
            return
        ids = sorted(self.checked)
        self.status.config(text="Analyse en cours...", foreground="#666")
        self.config(cursor="watch")

        def work():
            try:
                entries = self.db.entries(ids)
                first = self.db.first_entry(ids)
                last = self.db.broadcast(ids)
                plays = self.db.plays(ids)
                result = self.run_rules(entries)
                self.after(0, lambda: (self.fill_library_data(entries, first, last, plays, ids),
                                       self.show_results(entries, first, last, result)))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: (self.config(cursor=""), messagebox.showerror(APP_TITLE, f"Analyse impossible :\n{e}")))
        threading.Thread(target=work, daemon=True).start()

    def analyze_all_music(self):
        if not self.db:
            messagebox.showinfo(APP_TITLE, "Connectez-vous d'abord à une base.")
            return
        self.checked = {c.id for c in self.categories if c.is_music}
        self.fill_categories()
        self.analyze()

    def run_rules(self, entries):
        exc = store.exceptions()
        cat_names = {c.id: c.name for c in self.categories}
        media: dict[int, tuple[str, str]] = {}
        cats_of: dict[int, list[str]] = {}
        for e in entries:
            media[e.media_id] = (e.performer, e.title)
            cats_of.setdefault(e.media_id, []).append(cat_names.get(e.category_id, ""))
        issues = []
        for mid, (p, t) in media.items():
            issues += rules.analyze(mid, p, t, exc)
        issues += rules.find_duplicates([(mid, p, t) for mid, (p, t) in media.items()])
        for i in issues:
            i.categories = sorted(set(cats_of.get(i.media_id, [])))
        return issues

    def toggle_caps(self):
        st = store.settings()
        st["caps_convention"] = self.caps_ok.get()
        store.save_settings(st)
        if getattr(self, "_last", None):
            self.show_results(*self._last)

    def show_results(self, entries, first, last, issues):
        self.config(cursor="")
        self._last = (entries, first, last, issues)
        if self.caps_ok.get():
            issues = [i for i in issues if i.problem != "Interprète en majuscules"]
        self.issues = issues
        self.hidden = set()
        self.restore_todo()
        with_issues = {i.media_id for i in issues}
        cat_names = {c.id: c.name for c in self.categories}
        self.stat_rows, self.stat_total = stats.compute(entries, cat_names, first, last, with_issues)
        t = self.stat_tree
        t.delete(*t.get_children())
        for r in self.stat_rows:
            t.insert("", "end", text=r.name, values=(r.titles, r.recent, r.old, r.never, r.to_check))
        tot = self.stat_total
        t.insert("", "end", text=tot.name, values=(tot.titles, tot.recent, tot.old, tot.never, tot.to_check))
        for k, lbl in self.cards.items():
            lbl.config(text=f"{getattr(tot, k):,}".replace(",", " "))
        self.problem.set("")
        self.update_problem_menu()
        self.problem.current(0)
        self.fill_issues()
        self.status.config(text=f"Analyse terminée : {tot.titles} titres, {len(with_issues)} fiches à vérifier",
                           foreground="#1b6e3c")
        self.nb.select(1)

    # ------------------------------------------------------------ corrections

    def current_problem(self):
        v = self.problem.get()
        return None if not v or v.startswith("Tous") else v.rsplit(" (", 1)[0]

    def update_problem_menu(self):
        """Menu Problème : Tous, À appliquer, puis chaque type de problème (avec les nombres)."""
        cur = self.current_problem()
        shown = [i for n, i in enumerate(self.issues) if n not in self.hidden]
        probs = sorted({i.problem for i in shown})
        todo = len(self.todo - self.hidden)
        values = [f"Tous ({len(shown)})", f"{TODO_LABEL} ({todo})"] + \
                 [f"{p} ({sum(1 for i in shown if i.problem == p)})" for p in probs]
        self.problem["values"] = values
        match = [v for v in values if cur and v.rsplit(" (", 1)[0] == cur]
        self.problem.set(match[0] if match else values[0])
        self.apply_btn.config(text="Appliquer les lignes cochées" if not todo else
                              "Appliquer la ligne cochée" if todo == 1 else f"Appliquer les {todo} lignes cochées")

    # ---- lignes cochées "À appliquer" (gardées dans %APPDATA% entre deux sessions)

    @staticmethod
    def _todo_key(i) -> str:
        return f"{i.media_id}|{i.problem}"

    def restore_todo(self):
        """Après une analyse : recoche les lignes gardées, si la fiche n'a pas changé dans WinMedia."""
        self.todo = set()
        saved = store.todo()
        for n, i in enumerate(self.issues):
            e = saved.get(self._todo_key(i))
            if not e:
                continue
            if e["actuel"] == {"Performer": i.current["Performer"], "Title": i.current["Title"]}:
                i.proposal = {k: v for k, v in e["proposition"].items() if v != i.current[k]}
                if e.get("modifiee"):
                    i.note = "Modifiée par toi"
                    i.edited = True
                self.todo.add(n)
            else:
                i.note = "Fiche changée dans WinMedia : coche retirée"
        # les lignes gardées dont la fiche a changé sont retirées
        current = {self._todo_key(i): i for i in self.issues}
        for k in list(saved):
            i = current.get(k)
            if i is not None and saved[k]["actuel"] != {"Performer": i.current["Performer"], "Title": i.current["Title"]}:
                del saved[k]
        store.save_todo(saved)

    def save_todo(self):
        saved = store.todo()
        for n, i in enumerate(self.issues):
            k = self._todo_key(i)
            if n in self.todo and n not in self.hidden and i.proposal:
                saved[k] = {"fiche": i.media_id, "probleme": i.problem,
                            "actuel": {"Performer": i.current["Performer"], "Title": i.current["Title"]},
                            "proposition": {**i.current, **i.proposal}, "modifiee": getattr(i, "edited", False)}
            else:
                saved.pop(k, None)
        store.save_todo(saved)

    def set_todo(self, rows, checked: bool):
        for n in rows:
            if checked and self.issues[n].proposal:
                self.todo.add(n)
            else:
                self.todo.discard(n)
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()

    def _click_check(self, event):
        t = self.issue_tree
        if t.identify_region(event.x, event.y) != "cell" or t.identify_column(event.x) != "#1":
            return None
        row = t.identify_row(event.y)
        if not row:
            return None
        n = int(row)
        if not self.issues[n].proposal:
            messagebox.showinfo(APP_TITLE, "Cette ligne n'a pas de proposition : utilisez d'abord \"Modifier la proposition\".")
            return "break"
        self.set_todo([n], n not in self.todo)
        return "break"

    def _double_click(self, event):
        if self.issue_tree.identify_column(event.x) == "#1":
            return "break"
        self.edit_proposal()
        return None

    def visible_issues(self):
        p = self.current_problem()
        q = fold(self.issue_search.get().strip())

        def match(i):
            return not q or q in fold(f"{i.media_id} {i.current['Performer']} {i.current['Title']} {' '.join(i.categories)}")
        return [(n, i) for n, i in enumerate(self.issues)
                if n not in self.hidden and match(i)
                and (p is None or (n in self.todo if p == TODO_LABEL else i.problem == p))]

    def fill_issues(self):
        t = self.issue_tree
        t.delete(*t.get_children())
        rows = self.visible_issues()
        for n, i in rows:
            prop = {**i.current, **i.proposal}
            on = n in self.todo
            t.insert("", "end", iid=str(n), tags=("todo",) if on else (),
                     values=(ON if on else OFF, i.media_id, ", ".join(i.categories), i.problem,
                             fmt_pair(i.current), fmt_pair(prop) if i.proposal else "", i.note))
        total = len(self.issues) - len(self.hidden)
        self.issue_count.config(text=f"{len(rows)} remarques" if len(rows) == total else f"{len(rows)} remarques sur {total}")

    def selected(self):
        return [int(x) for x in self.issue_tree.selection()]

    def edit_proposal(self):
        sel = self.selected()
        if len(sel) != 1:
            messagebox.showinfo(APP_TITLE, "Sélectionnez une seule ligne.")
            return
        i = self.issues[sel[0]]
        prop = {**i.current, **i.proposal}
        win = tk.Toplevel(self)
        win.title("Modifier la proposition")
        win.transient(self)
        entries = {}
        for r, key in enumerate(("Performer", "Title")):
            ttk.Label(win, text=FIELD_FR[key]).grid(row=r * 2, column=0, sticky="w", padx=10, pady=(10, 0))
            ttk.Label(win, text=f"Actuel : {i.current[key]}", foreground="#666").grid(row=r * 2, column=1, sticky="w", padx=10, pady=(10, 0))
            v = tk.StringVar(value=prop[key])
            ttk.Entry(win, textvariable=v, width=70).grid(row=r * 2 + 1, column=0, columnspan=2, padx=10, sticky="we")
            entries[key] = v

        def ok():
            i.proposal = {k: v.get().strip() for k, v in entries.items() if v.get().strip() != i.current[k]}
            win.destroy()
            n = sel[0]
            if i.proposal:  # une proposition enregistrée est cochée "À appliquer"
                i.note = "Modifiée par toi"
                i.edited = True
                self.set_todo([n], True)
            else:
                self.set_todo([n], False)
        ttk.Button(win, text="Enregistrer la proposition", command=ok).grid(row=5, column=1, sticky="e", padx=10, pady=10)

    def ignore(self):
        self.hidden.update(self.selected())
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()

    def mark_intended(self):
        sel = self.selected()
        if not sel:
            return
        values = set()
        for n in sel:
            i = self.issues[n]
            if "Title" in i.proposal or "titre" in i.problem.lower():
                values.add(i.current["Title"])
            if "Performer" in i.proposal or "interprète" in i.problem.lower():
                values.add(i.current["Performer"])
        if not values or not messagebox.askyesno(APP_TITLE, "Ces graphies sont volontaires et ne seront plus signalées :\n\n"
                                                 + "\n".join(sorted(values))):
            return
        for v in values:
            store.add_exception(v)
        self.hidden.update(n for n, i in enumerate(self.issues)
                           if i.current["Performer"] in values or i.current["Title"] in values)
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()

    def musicbrainz(self):
        sel = self.selected()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionnez les lignes à vérifier (une seconde par recherche).")
            return
        self.status.config(text=f"MusicBrainz : 0 / {len(sel)}", foreground="#666")

        def work():
            found = 0
            for k, n in enumerate(sel, 1):
                i = self.issues[n]
                try:
                    artist = musicbrainz.official_artist(i.current["Performer"].split(" feat.")[0])
                    title = musicbrainz.official_title(i.current["Title"], artist or i.current["Performer"])
                except Exception:  # noqa: BLE001
                    artist = title = None
                prop = dict(i.proposal)
                if artist:
                    base = i.current["Performer"]
                    guest = base[len(base.split(" feat.")[0]):]
                    prop["Performer"] = artist + guest
                if title:
                    prop["Title"] = title
                prop = {key: v for key, v in prop.items() if v != i.current[key]}
                if artist or title:
                    found += 1
                    i.proposal = prop
                    i.note = "Graphie MusicBrainz"
                self.after(0, lambda k=k: self.status.config(text=f"MusicBrainz : {k} / {len(sel)}"))
            self.after(0, lambda: (self.fill_issues(), self.status.config(
                text=f"MusicBrainz : {found} graphie(s) officielle(s) trouvée(s) sur {len(sel)}", foreground="#1b6e3c")))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ écriture (version 2)

    def apply_changes(self):
        if not self.db or not self.db.can_write():
            messagebox.showinfo(APP_TITLE, "Connectez-vous à PC onair, base WinMedia, pour écrire.")
            return
        # une fiche peut avoir plusieurs remarques : on fusionne les propositions sélectionnées
        changes: dict[int, dict] = {}
        for n in sorted(self.todo - self.hidden):
            i = self.issues[n]
            if not i.proposal:
                continue
            c = changes.setdefault(i.media_id, {"current": dict(i.current), "new": {}, "rows": []})
            c["new"].update(i.proposal)
            c["rows"].append(n)
        for mid in list(changes):
            c = changes[mid]
            c["new"] = {k: v for k, v in c["new"].items() if v != c["current"][k]}
            if not c["new"]:
                del changes[mid]
        if not changes:
            messagebox.showinfo(APP_TITLE, "Aucune ligne cochée. Cochez la colonne ✓ des lignes à appliquer "
                                           "(une proposition modifiée est cochée automatiquement).")
            return
        if not self.confirm_changes(changes):
            return
        done, refused = 0, []
        for mid, c in changes.items():
            try:
                before = self.db.apply_change(mid, c["current"], c["new"])
            except ChangedMeanwhile as e:
                refused.append(str(e))
                continue
            except Exception as e:  # noqa: BLE001
                refused.append(f"Fiche {mid} : {e}")
                continue
            after = {**{k: before[k] for k in ("Performer", "Title")}, **c["new"]}
            store.add_history({"date": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "serveur": self.db.server,
                               "fiche": mid, "avant": {k: before[k] for k in ("Performer", "Title")}, "apres": after})
            for n, i in enumerate(self.issues):  # les remarques de cette fiche ne sont plus à jour
                if i.media_id == mid:
                    self.hidden.add(n)
                    self.todo.discard(n)
            done += 1
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()
        msg = f"{done} fiche(s) modifiée(s) dans WinMedia."
        if refused:
            msg += "\n\nNon modifiées :\n" + "\n".join(refused)
        msg += "\n\nRelancez l'analyse pour voir la liste à jour."
        (messagebox.showwarning if refused else messagebox.showinfo)(APP_TITLE, msg)

    def confirm_changes(self, changes) -> bool:
        win = tk.Toplevel(self)
        win.title("Appliquer dans WinMedia")
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text=f"Appliquer {len(changes)} correction(s) dans WinMedia (PC onair)",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        box = tk.Text(win, width=100, height=min(24, 4 + 3 * len(changes)), wrap="none")
        accents = False
        for mid, c in changes.items():
            box.insert("end", f"Fiche {mid}\n")
            for k, v in c["new"].items():
                box.insert("end", f"   {FIELD_FR[k]} : {c['current'][k]}  →  {v}\n")
                if any(ord(ch) > 127 and ch not in c["current"][k] for ch in v):
                    accents = True
        box.config(state="disabled")
        box.pack(fill="both", expand=True, padx=12)
        ttk.Label(win, text="Seules ces fiches sont modifiées (pas les doublons). L'historique permet d'annuler.",
                  foreground="#666").pack(anchor="w", padx=12, pady=(6, 0))
        if accents:
            ttk.Label(win, text="Attention : des accents ou caractères spéciaux sont ajoutés. Ils peuvent mal "
                                "s'afficher sur le RDS tant que l'encodage n'est pas réglé.",
                      foreground="#c05a00", wraplength=700).pack(anchor="w", padx=12, pady=(4, 0))
        answer = {"ok": False}
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=12)
        ttk.Button(bar, text=f"Appliquer les {len(changes)}",
                   command=lambda: (answer.update(ok=True), win.destroy())).pack(side="right")
        ttk.Button(bar, text="Annuler", command=win.destroy).pack(side="right", padx=8)
        self.wait_window(win)
        return answer["ok"]

    def show_history(self):
        win = tk.Toplevel(self)
        win.title("Historique des modifications")
        win.transient(self)
        cols = ("date", "fiche", "avant", "apres", "etat")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=18)
        for c, h, w in (("date", "Date", 140), ("fiche", "Fiche", 70), ("avant", "Avant", 320),
                        ("apres", "Après", 320), ("etat", "État", 150)):
            tree.heading(c, text=h)
            tree.column(c, width=w)
        tree.pack(fill="both", expand=True, padx=10, pady=10)

        def fill():
            tree.delete(*tree.get_children())
            for n, e in reversed(list(enumerate(store.history()))):
                etat = f"annulée le {e['annule_le']}" if e.get("annule_le") else "appliquée"
                tree.insert("", "end", iid=str(n), values=(e["date"], e["fiche"], fmt_pair(e["avant"]),
                                                            fmt_pair(e["apres"]), etat))

        def undo():
            sel = tree.selection()
            if len(sel) != 1:
                messagebox.showinfo(APP_TITLE, "Sélectionnez une modification.", parent=win)
                return
            n = int(sel[0])
            e = store.history()[n]
            if e.get("annule_le"):
                messagebox.showinfo(APP_TITLE, "Cette modification est déjà annulée.", parent=win)
                return
            if not self.db or not self.db.can_write() or self.db.server != e["serveur"]:
                messagebox.showinfo(APP_TITLE, "Connectez-vous à PC onair, base WinMedia, pour annuler.", parent=win)
                return
            if not messagebox.askyesno(APP_TITLE, f"Remettre la fiche {e['fiche']} comme avant ?\n\n"
                                       f"{fmt_pair(e['apres'])}\n→ {fmt_pair(e['avant'])}", parent=win):
                return
            try:
                self.db.apply_change(e["fiche"], e["apres"], e["avant"])
            except Exception as ex:  # noqa: BLE001
                messagebox.showerror(APP_TITLE, f"Annulation impossible :\n{ex}", parent=win)
                return
            store.mark_undone(n, datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
            fill()

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Annuler la modification sélectionnée", command=undo).pack(side="right")
        ttk.Label(bar, text="Annuler remet l'ancienne graphie, si la fiche n'a pas changé depuis.",
                  foreground="#666").pack(side="left")
        fill()

    # ------------------------------------------------------------ bibliothèque

    def fill_library_data(self, entries, first, last, plays, ids):
        cat_names = {c.id: c.name for c in self.categories}
        rows: dict[int, dict] = {}
        for e in entries:
            r = rows.setdefault(e.media_id, {"fiche": e.media_id, "perf": e.performer, "title": e.title, "cats": set(),
                                             "added": first.get(e.media_id), "last": last.get(e.media_id),
                                             "plays": plays.get(e.media_id, 0)})
            r["cats"].add(cat_names.get(e.category_id, ""))
        for r in rows.values():
            r["cat"] = ", ".join(sorted(r.pop("cats")))
            r["key"] = fold(f"{r['fiche']} {r['perf']} {r['title']}")
        self.library = list(rows.values())
        names = sorted(cat_names.get(i, "") for i in ids)
        what = ", ".join(names) if len(names) <= 6 else f"{len(names)} catégories"
        self.lib_scope.config(text=f"Fiches de {what} ({len(self.library):,} titres)".replace(",", " "))
        self.fill_library()

    def library_rows(self):
        q = fold(self.lib_search.get().strip())
        rows = [r for r in self.library if not q or q in r["key"]]
        col, rev = self.lib_sort
        text = col in ("perf", "title", "cat")
        rows.sort(key=lambda r: (r[col] is None, fold(r[col]) if text else r[col] if r[col] is not None else 0),
                  reverse=rev)
        if rev:  # les valeurs vides restent à la fin
            rows.sort(key=lambda r: r[col] is None)
        return rows

    def fill_library(self):
        t = self.lib_tree
        t.delete(*t.get_children())
        rows = self.library_rows()
        for r in rows:
            t.insert("", "end", values=(r["fiche"], r["perf"], r["title"], r["cat"], fmt_date(r["added"]),
                                        fmt_date(r["last"]) or "jamais", r["plays"]))
        n = len(self.library)
        self.lib_count.config(text="" if not n else f"{len(rows)} titres sur {n}" if len(rows) != n else "")

    def sort_library(self, col):
        cur, rev = self.lib_sort
        self.lib_sort = (col, not rev if cur == col else col in ("added", "last", "plays"))
        self.fill_library()

    def export_library(self):
        if not self.library:
            return
        path = self._ask_csv(f"bibliotheque-{datetime.now():%Y%m%d}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Fiche", "Interprète", "Titre", "Catégories", "Ajouté le", "Dernière diffusion", "Diffusions"])
            for r in self.library_rows():
                w.writerow([r["fiche"], r["perf"], r["title"], r["cat"], fmt_date(r["added"]),
                            fmt_date(r["last"]) or "jamais", r["plays"]])
        messagebox.showinfo(APP_TITLE, "Export terminé.")

    # ------------------------------------------------------------ export

    def _ask_csv(self, name):
        return filedialog.asksaveasfilename(defaultextension=".csv", initialfile=name,
                                            filetypes=[("Tableur (CSV)", "*.csv")])

    def export_issues(self):
        path = self._ask_csv(f"corrections-{datetime.now():%Y%m%d}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Fiche", "Catégories", "Problème", "Interprète actuel", "Titre actuel",
                        "Interprète proposé", "Titre proposé", "Remarque"])
            for _, i in self.visible_issues():
                prop = {**i.current, **i.proposal}
                w.writerow([i.media_id, ", ".join(i.categories), i.problem, i.current["Performer"], i.current["Title"],
                            prop["Performer"] if i.proposal else "", prop["Title"] if i.proposal else "", i.note])
        messagebox.showinfo(APP_TITLE, "Export terminé.")

    def export_stats(self):
        if not self.stat_total:
            return
        path = self._ask_csv(f"statistiques-{datetime.now():%Y%m%d}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Catégorie", "Titres", "Moins de 6 mois", "Plus de 3 ans", "Jamais diffusés", "À vérifier"])
            for r in self.stat_rows + [self.stat_total]:
                w.writerow([r.name, r.titles, r.recent, r.old, r.never, r.to_check])
        messagebox.showinfo(APP_TITLE, "Export terminé.")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
