"""WMTools (WinMedia Tools, anciennement Graffiti Bibliothèque) : analyse et corrections de la bibliothèque WinMedia.

Copyright (C) 2026 Lyonel Bernard et les contributeurs de WMTools.
Logiciel libre sous licence GNU GPL version 3 (voir LICENSE), fourni sans aucune garantie.
"""
from __future__ import annotations

import csv
import threading
import unicodedata
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import musicbrainz, rules, stats, store
from .db import DATED_COPY, ChangedMeanwhile, WinMediaDB, is_duplicate_error

APP_TITLE = "WMTools"
VERSION = "2.7.0"
ON, OFF = "☑", "☐"
TODO_LABEL = "À appliquer"
FIELD_FR = {"Performer": "Interprète", "Title": "Titre", "Version": "Version"}
FIELDS = ("Performer", "Title", "Version")
STAT_KEYS = ("titles", "recent", "old", "never", "to_check")
STAT_FR = {"titles": "Titres", "recent": "Ajoutés depuis moins de 6 mois", "old": "Ajoutés il y a plus de 3 ans",
           "never": "Jamais diffusés", "to_check": "Fiches à vérifier"}
HAND = "hand2"
CANCELLED = "\0"  # écriture annulée par l'utilisateur : pas de message


def fold(s: str) -> str:
    """Texte pour la recherche : sans casse ni accents."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def fmt_int(n: int) -> str:
    """1899 -> "1 899" (espace des milliers)."""
    return f"{n:,}".replace(",", " ")


def fmt_date(d) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def fmt_pair(d: dict, version: bool = False) -> str:
    """Interprète / titre ; avec version=True, la version est ajoutée en clair (historique, messages)."""
    v = d.get("Version") or ""
    return f"{d.get('Performer', '')}  /  {d.get('Title', '')}" + (f"  ·  Version : {v}" if version and v else "")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {VERSION} (WinMedia Tools)")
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
        self.analysis = None           # (entrées, 1re entrée, dernière diffusion, fiches à vérifier)
        self.scope_text = ""           # "n0, n+1" : ce qui a été analysé
        self.issue_sort = None         # (colonne, décroissant)
        self.stat_sort = None
        self.issue_filter = None       # (libellé, fiches) venu d'un clic dans les statistiques
        self.lib_filter = None
        self.mb_found: set[int] = set()  # lignes dont la graphie vient de MusicBrainz
        self.written: set[int] = set()   # fiches corrigées depuis la dernière analyse
        self.scope_labels = []
        self._build()
        self.after(200, self.load_databases)

    # ------------------------------------------------------------ interface

    def _build(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Serveur").pack(side="left")
        # serveurs déclarés dans la fenêtre Serveurs ; on peut aussi taper une adresse (lecture seule)
        self.server = tk.StringVar(value=store.option("dernier_serveur", ""))
        self.server_box = ttk.Combobox(top, textvariable=self.server, width=30)
        self.server_box.pack(side="left", padx=(4, 2))
        self.server_box.bind("<<ComboboxSelected>>", lambda _e: self.server_chosen())
        ttk.Button(top, text="⚙ Serveurs…", command=self.servers_dialog).pack(side="left", padx=(2, 12))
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
        self._build_rules()
        self.refresh_server_list()
        if not store.servers():  # premier lancement : déclarer au moins un serveur
            self.after(300, self.servers_dialog)

    def _build_categories(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Catégories")
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x", pady=(6, 0))
        self.analyze_btn = ttk.Button(bottom, text="Analyser", command=self.analyze)
        self.analyze_btn.pack(side="right")
        ttk.Button(bottom, text="Toute la bibliothèque (catégories musicales)",
                   command=self.analyze_all_music).pack(side="right", padx=(0, 8))
        self.sel_info = ttk.Label(bottom, text="Aucune catégorie cochée", foreground="#1b6e3c")
        self.sel_info.pack(side="left", padx=4)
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
        ttk.Label(right, text="Clique sur une catégorie pour la cocher. Les catégories cochées restent toujours "
                              "affichées, même avec un filtre ou une recherche.", foreground="#666").pack(anchor="w", pady=(4, 0))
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

    def _scope_bar(self, parent):
        """Rappel en haut d'un onglet : ce qui a été analysé."""
        lbl = ttk.Label(parent, text="Aucune analyse pour l'instant : coche des catégories puis clique sur Analyser.",
                        font=("Segoe UI", 10, "bold"))
        lbl.pack(anchor="w", pady=(0, 4))
        self.scope_labels.append(lbl)
        return lbl

    def _filter_bar(self, parent, on_clear):
        """Bandeau "Filtre : ... [× Retirer le filtre]", caché tant qu'aucun filtre n'est actif."""
        frame = tk.Frame(parent, background="#fff4d6")
        lbl = tk.Label(frame, text="", background="#fff4d6", font=("Segoe UI", 10, "bold"))
        lbl.pack(side="left", padx=8, pady=4)
        ttk.Button(frame, text="× Retirer le filtre", command=on_clear).pack(side="left", padx=4, pady=2)
        return frame, lbl

    def _build_stats(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Statistiques")
        self._scope_bar(f)
        ttk.Label(f, text="Clique sur un chiffre pour voir les titres concernés. Clique sur un titre de colonne pour trier.",
                  foreground="#666").pack(anchor="w")
        cards = ttk.Frame(f)
        cards.pack(fill="x")
        self.cards = {}
        for key, label in (("titles", "Titres différents"), ("recent", "Ajoutés depuis moins de 6 mois"),
                           ("old", "Ajoutés il y a plus de 3 ans"), ("never", "Jamais diffusés"),
                           ("to_check", "Fiches à vérifier")):
            box = ttk.LabelFrame(cards, text=label, padding=8, cursor=HAND)
            box.pack(side="left", fill="x", expand=True, padx=4)
            v = ttk.Label(box, text="-", font=("Segoe UI", 16, "underline"), foreground="#1a5fb4", cursor=HAND)
            v.pack()
            for w in (box, v):
                w.bind("<Button-1>", lambda e, k=key: self.open_stat(k, None))
            self.cards[key] = v
        cols = ("titles", "recent", "old", "never", "to_check")
        heads = ("Titres", "Moins de 6 mois", "Plus de 3 ans", "Jamais diffusés", "À vérifier")
        self.stat_tree = ttk.Treeview(f, columns=cols, show="tree headings", selectmode="none", cursor=HAND)
        self.stat_heads = {"#0": "Catégorie", **dict(zip(cols, heads))}
        self.stat_tree.heading("#0", text="Catégorie", command=lambda: self.sort_stats("#0"))
        self.stat_tree.column("#0", width=300)
        for c, h in zip(cols, heads):
            self.stat_tree.heading(c, text=h, command=lambda c=c: self.sort_stats(c))
            self.stat_tree.column(c, width=120, anchor="e")
        self.stat_tree.tag_configure("total", font=("Segoe UI", 9, "bold"))
        self.stat_tree.bind("<Button-1>", self._click_stat)
        self.stat_tree.pack(fill="both", expand=True, pady=8)
        note = ("Par catégorie : date d'entrée dans la catégorie. Total : plus ancienne entrée connue "
                "(date d'ajout estimée). Un titre classé dans plusieurs catégories est compté dans chacune.")
        ttk.Label(f, text=note, foreground="#666", wraplength=1000).pack(anchor="w")
        ttk.Button(f, text="Exporter en tableur", command=self.export_stats).pack(anchor="e", pady=(6, 0))

    def _build_corrections(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Corrections")
        self._scope_bar(f)
        ttk.Label(f, text="Double-clique sur une ligne pour la corriger. Ou coche ✓ plusieurs lignes, puis "
                          "\"Appliquer les lignes cochées\". Clique sur un titre de colonne pour trier.",
                  foreground="#666").pack(anchor="w")
        self.issue_filter_bar = self._filter_bar(f, self.clear_issue_filter)
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.issue_filter_bar[0].anchor = bar  # le bandeau de filtre s'affiche au-dessus de cette barre
        ttk.Label(bar, text="Problème").pack(side="left")
        self.problem = ttk.Combobox(bar, width=36, state="readonly")
        self.problem.pack(side="left", padx=6)
        self.problem.bind("<<ComboboxSelected>>", lambda e: self.fill_issues())
        self.issue_search = self._search_box(bar, self.fill_issues)
        self.issue_count = ttk.Label(bar, text="")
        self.issue_count.pack(side="left", padx=8)
        ttk.Button(bar, text="Tout décocher", command=self.uncheck_all).pack(side="right")
        self.check_all_btn = ttk.Button(bar, text="Cocher toute la liste", command=self.check_all)
        self.check_all_btn.pack(side="right", padx=6)
        cols = ("chk", "fiche", "cat", "prob", "actuel", "vact", "prop", "vprop", "note")
        self.issue_tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended")
        self.issue_tree.tag_configure("todo", background="#dff3e3")
        self.issue_tree.tag_configure("mb", background="#ddeeff")
        self.issue_heads = {}
        for c, h, w in (("chk", "✓", 34), ("fiche", "Fiche", 70), ("cat", "Catégories", 140), ("prob", "Problème", 170),
                        ("actuel", "Actuel (interprète / titre)", 280), ("vact", "Version", 100),
                        ("prop", "Proposition", 280), ("vprop", "Version proposée", 120),
                        ("note", "Remarque", 170)):
            self.issue_heads[c] = h
            self.issue_tree.heading(c, text=h, command=lambda c=c: self.sort_issues(c))
            self.issue_tree.column(c, width=w, minwidth=30 if c == "chk" else 50, anchor="center" if c == "chk" else "w",
                                   stretch=c != "chk")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.issue_tree.yview)
        self.issue_tree.configure(yscrollcommand=sb.set)
        # les boutons sont placés en premier : c'est le tableau qui rétrécit, pas eux
        side = ttk.Frame(f, padding=(8, 6))
        side.pack(side="right", fill="y")
        sb.pack(side="right", fill="y", pady=6)
        # barre horizontale : avec les colonnes Version, le tableau peut dépasser sur un petit écran
        hsb = ttk.Scrollbar(f, orient="horizontal", command=self.issue_tree.xview)
        self.issue_tree.configure(xscrollcommand=hsb.set)
        hsb.pack(side="bottom", fill="x")
        self.issue_tree.pack(side="left", fill="both", expand=True, pady=(6, 0))
        self.issue_tree.bind("<Double-1>", self._double_click)
        self.issue_tree.bind("<Button-1>", self._click_check)
        for text, cmd in (("Corriger la fiche…", self.edit_proposal),
                          ("Chercher sur MusicBrainz", self.musicbrainz),
                          ("Graphie volontaire", self.mark_intended),
                          ("Ignorer", self.ignore),
                          ("Exporter en tableur", self.export_issues)):
            ttk.Button(side, text=text, command=cmd).pack(fill="x", pady=3)
        ttk.Separator(side).pack(fill="x", pady=10)
        self.apply_btn = ttk.Button(side, text="Appliquer les lignes cochées", command=self.apply_changes)
        self.apply_btn.pack(fill="x", pady=3)
        ttk.Button(side, text="Historique / Annuler", command=self.show_history).pack(fill="x", pady=3)
        self.write_note = ttk.Label(side, text="Corrections écrites seulement\nsur un serveur \"Base de travail\"\n(bouton ⚙ Serveurs…).",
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
        self.lib_filter_bar = self._filter_bar(f, self.clear_lib_filter)
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.lib_filter_bar[0].anchor = bar
        self.lib_scope = ttk.Label(bar, text="Analysez une ou plusieurs catégories pour afficher leurs fiches.",
                                   font=("Segoe UI", 10, "bold"))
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
        self.lib_heads = dict(zip(cols, heads))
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

    def _build_rules(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Règles")
        box = ttk.LabelFrame(f, text="Règles de la charte (une règle décochée n'est plus signalée dans Corrections)",
                             padding=8)
        box.pack(side="left", fill="y")
        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        disabled = store.disabled_rules()
        self.rule_vars = {}
        for r, (name, before, after) in enumerate(rules.RULES):
            v = tk.BooleanVar(value=name not in disabled)
            self.rule_vars[name] = v
            ttk.Checkbutton(box, text=name, variable=v, command=self.save_rules).grid(row=r, column=0, sticky="w")
            ex = f"{before}  →  {after}" if after else before
            ttk.Label(box, text=ex, foreground="#666").grid(row=r, column=1, sticky="w", padx=(20, 0))
        self.warn_accents = tk.BooleanVar(value=bool(store.option("avertir_accents")))
        ttk.Checkbutton(box, text="Prévenir quand une correction ajoute des accents (si le RDS les affiche mal)",
                        variable=self.warn_accents,
                        command=lambda: store.set_option("avertir_accents", self.warn_accents.get())
                        ).grid(row=len(rules.RULES), column=0, columnspan=2, sticky="w", pady=(8, 0))
        rds = ttk.Frame(box)
        rds.grid(row=len(rules.RULES) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(rds, text="Longueur maximale du RDS (\"Interprète - Titre\") :").pack(side="left")
        self.rds_limit = tk.IntVar(value=int(store.option("limite_rds")))
        spin = ttk.Spinbox(rds, from_=20, to=64, width=4, textvariable=self.rds_limit, command=self.save_rds_limit)
        spin.pack(side="left", padx=6)
        spin.bind("<FocusOut>", lambda e: self.save_rds_limit())
        spin.bind("<Return>", lambda e: self.save_rds_limit())
        ttk.Label(rds, text="caractères (norme : 64)", foreground="#666").pack(side="left")
        always = ttk.LabelFrame(right, text="Toujours respecté (pas de case)", padding=8)
        always.pack(fill="x")
        for line in rules.ALWAYS:
            ttk.Label(always, text="· " + line, wraplength=420, justify="left").pack(anchor="w", pady=1)
        exc = ttk.LabelFrame(right, text="Graphies volontaires (jamais signalées)", padding=8)
        exc.pack(fill="both", expand=True, pady=(8, 0))
        side = ttk.Frame(exc)
        side.pack(side="right", fill="y", padx=(8, 0))
        self.exc_list = tk.Listbox(exc, height=8, selectmode="extended")
        sb = ttk.Scrollbar(exc, orient="vertical", command=self.exc_list.yview)
        self.exc_list.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.exc_list.pack(side="left", fill="both", expand=True)
        ttk.Button(side, text="Ajouter…", command=self.add_exception).pack(fill="x", pady=2)
        ttk.Button(side, text="Retirer", command=self.remove_exception).pack(fill="x", pady=2)
        ttk.Label(side, text="Prise en compte\nà la prochaine\nanalyse.", foreground="#666", justify="left"
                  ).pack(anchor="w", pady=(8, 0))
        self.fill_exceptions()

    def save_rules(self):
        store.save_disabled_rules({name for name, v in self.rule_vars.items() if not v.get()})
        self.refresh_after_rules()

    def fill_exceptions(self):
        self.exc_list.delete(0, "end")
        for v in sorted(store.exceptions(), key=str.lower):
            self.exc_list.insert("end", v)

    def add_exception(self):
        v = simpledialog.askstring(APP_TITLE, "Graphie à ne jamais signaler (interprète ou titre, écrit exactement) :",
                                   parent=self)
        if v and v.strip():
            store.add_exception(v.strip())
            self.fill_exceptions()

    def remove_exception(self):
        values = [self.exc_list.get(i) for i in self.exc_list.curselection()]
        if not values:
            messagebox.showinfo(APP_TITLE, "Sélectionne une ou plusieurs graphies à retirer.")
            return
        for v in values:
            store.remove_exception(v)
        self.fill_exceptions()

    # ------------------------------------------------------------ connexion

    def server_conf(self) -> dict | None:
        """Le serveur déclaré choisi dans la liste (None si une adresse est tapée à la main)."""
        name = self.server.get().strip()
        return next((s for s in store.servers() if s["nom"] == name), None)

    def server_address(self) -> str:
        conf = self.server_conf()
        return conf["adresse"] if conf else self.server.get().strip()

    def refresh_server_list(self):
        lst = store.servers()
        self.server_box["values"] = [s["nom"] for s in lst]
        if lst and not self.server_conf():
            self.server.set(lst[0]["nom"])
        conf = self.server_conf()
        if conf and not self.base.get():
            self.base.set(conf.get("base", ""))

    def server_chosen(self):
        conf = self.server_conf()
        self.base.set(conf.get("base", "") if conf else "")
        self.load_databases()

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
            conf = self.server_conf()
            writable = bool(conf and conf.get("ecriture") and self.base.get() == conf.get("base"))
            self.db = WinMediaDB(self.server_address(), self.base.get(), writable)
            try:
                self.sizes = self.db.field_sizes()
            except Exception:  # noqa: BLE001
                self.sizes = {}
            self.categories = self.db.categories()
            self.counts = self.db.category_counts()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Connexion impossible :\n{e}")
            return
        store.set_option("dernier_serveur", self.server.get().strip())
        if DATED_COPY.search(self.base.get()):
            copy = " (copie datée)"
        elif self.db.can_write():
            copy = " (base de travail)"
        else:
            copy = " (lecture seule)"
        self.status.config(text=f"Connecté à {self.base.get()}{copy}", foreground="#1b6e3c")
        if self.db.can_write():
            self.mode.config(text=f"Écriture possible : {self.server.get().strip()}", foreground="#c05a00")
        else:
            self.mode.config(text="Lecture seule : rien n'est modifié dans WinMedia", foreground="#1b6e3c")
        self.fill_categories()
        self.fill_selections()

    # ------------------------------------------------------------ catégories

    def fill_categories(self):
        t = self.cat_tree
        t.delete(*t.get_children())
        # liste à plat (Category.Container est un dossier WinMedia, pas une catégorie parente) ;
        # une catégorie cochée reste toujours affichée, même cachée par le filtre ou la recherche
        q = fold(self.cat_search.get().strip())
        cats = [c for c in self.categories
                if c.id in self.checked or ((not self.only_music.get() or c.is_music) and (not q or q in fold(c.name)))]
        for c in sorted(cats, key=lambda c: (c.id not in self.checked, c.name.lower())):
            t.insert("", "end", iid=str(c.id), text=f"{ON if c.id in self.checked else OFF} {c.name}",
                     values=(self.counts.get(c.id, 0), "Musique" if c.is_music else ""))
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
        self.after(150, self.fill_categories)  # les catégories cochées remontent en haut

    def clear_checks(self):
        self.checked.clear()
        self.fill_categories()

    def checked_names(self) -> list[str]:
        return sorted((c.name for c in self.categories if c.id in self.checked), key=str.lower)

    def update_sel_info(self):
        names = self.checked_names()
        fiches = sum(self.counts.get(c, 0) for c in self.checked)
        if not names:
            self.sel_info.config(text="Aucune catégorie cochée")
            self.analyze_btn.config(text="Analyser")
            return
        self.sel_info.config(text="Cochées : " + ", ".join(names))
        what = ", ".join(names) if len(names) <= 3 else f"{len(names)} catégories"
        self.analyze_btn.config(text=f"Analyser {what} ({fmt_int(fiches)} fiches)")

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
        self.written = set()
        names = self.checked_names()
        self.scope_text = ", ".join(names) if len(names) <= 8 else f"{len(names)} catégories ({', '.join(names[:5])}...)"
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
        music_ids = {c.id for c in self.categories if c.is_music}
        media: dict[int, tuple[str, str, str]] = {}
        cats_of: dict[int, list[str]] = {}
        music: set[int] = set()  # fiches classées dans au moins une catégorie musicale
        for e in entries:
            media[e.media_id] = (e.performer, e.title, getattr(e, "version", "") or "")
            cats_of.setdefault(e.media_id, []).append(cat_names.get(e.category_id, ""))
            if e.category_id in music_ids:
                music.add(e.media_id)
        issues = []
        limit = self.rds_limit_value()
        for mid, (p, t, v) in media.items():
            issues += rules.analyze(mid, p, t, exc, version=v, rds_limit=limit, music=mid in music,
                                    version_max=self.field_max("Version"))
        issues += rules.find_duplicates([(mid, p, t) for mid, (p, t, v) in media.items()])
        for i in issues:
            i.categories = sorted(set(cats_of.get(i.media_id, [])))
        return issues

    def field_max(self, key: str) -> int | None:
        return (getattr(self, "sizes", None) or {}).get(key)

    def too_long(self, values: dict) -> str | None:
        """Message si un champ dépasse la longueur permise par la base, sinon None."""
        for k, v in values.items():
            n = self.field_max(k)
            if n and len(v or "") > n:
                return f"{FIELD_FR[k]} trop long : {len(v)} caractères pour {n} au plus dans WinMedia (\"{v}\")."
        return None

    def rds_limit_value(self) -> int:
        try:
            n = int(self.rds_limit.get())
        except (tk.TclError, ValueError, AttributeError):
            n = int(store.option("limite_rds"))
        return max(20, min(64, n))

    def save_rds_limit(self):
        n = self.rds_limit_value()
        if n == store.option("limite_rds"):
            return
        store.set_option("limite_rds", n)
        if getattr(self, "_last", None):  # la règle RDS est recalculée sur la dernière analyse
            entries, first, last, _ = self._last
            self.show_results(entries, first, last, self.run_rules(entries))

    def refresh_after_rules(self):
        """Une règle a été cochée ou décochée : la liste des corrections est recalculée."""
        if getattr(self, "_last", None):
            self.show_results(*self._last)

    def show_results(self, entries, first, last, issues):
        self.config(cursor="")
        self._last = (entries, first, last, issues)
        disabled = store.disabled_rules()
        issues = [i for i in issues if i.problem not in disabled]
        self.issues = issues
        # les fiches déjà corrigées depuis l'analyse restent retirées (leurs remarques ne sont plus à jour)
        self.hidden = {n for n, i in enumerate(issues) if i.media_id in self.written}
        self.mb_found = set()
        self.issue_filter = None
        self.lib_filter = None
        self.restore_todo()
        with_issues = {i.media_id for i in issues}
        cat_names = {c.id: c.name for c in self.categories}
        self.analysis = (entries, first, last, with_issues)
        self.stat_rows, self.stat_total = stats.compute(entries, cat_names, first, last, with_issues)
        self.fill_stats()
        tot = self.stat_total
        for lbl in self.scope_labels:
            lbl.config(text=f"Analyse de : {self.scope_text}  ({fmt_int(tot.titles)} titres)")
        for k, lbl in self.cards.items():
            lbl.config(text=fmt_int(getattr(tot, k)))
        self.problem.set("")
        self.update_problem_menu()
        self.problem.current(0)
        self.show_filter_bar(self.issue_filter_bar, None)
        self.show_filter_bar(self.lib_filter_bar, None)
        self.fill_issues()
        self.fill_library()
        self.status.config(text=f"Analyse terminée : {tot.titles} titres, {len(with_issues)} fiches à vérifier",
                           foreground="#1b6e3c")
        self.nb.select(1)

    # ------------------------------------------------------------ statistiques

    def _arrows(self, tree, heads: dict, sort):
        col, rev = sort if sort else (None, False)
        for c, h in heads.items():
            tree.heading(c, text=h + ((" ▼" if rev else " ▲") if c == col else ""))

    def fill_stats(self):
        t = self.stat_tree
        t.delete(*t.get_children())
        rows = list(self.stat_rows)
        if self.stat_sort:
            col, rev = self.stat_sort
            key = (lambda r: r.name.lower()) if col == "#0" else (lambda r: getattr(r, col))
            rows.sort(key=key, reverse=rev)
        for r in rows:
            t.insert("", "end", iid=f"c{r.cid}", text=r.name, values=tuple(getattr(r, k) for k in STAT_KEYS))
        tot = self.stat_total
        if tot:  # le total reste toujours en bas
            t.insert("", "end", iid="total", text=tot.name, values=tuple(getattr(tot, k) for k in STAT_KEYS),
                     tags=("total",))
        self._arrows(t, self.stat_heads, self.stat_sort)

    def sort_stats(self, col):
        cur = self.stat_sort
        self.stat_sort = (col, not cur[1] if cur and cur[0] == col else col != "#0")
        self.fill_stats()

    def _click_stat(self, event):
        t = self.stat_tree
        if t.identify_region(event.x, event.y) != "cell":
            return
        row, col = t.identify_row(event.y), t.identify_column(event.x)
        if not row or col == "#0":
            return
        key = STAT_KEYS[int(col[1:]) - 1]
        self.open_stat(key, None if row == "total" else int(row[1:]))

    def open_stat(self, key, cid):
        """Clic sur un chiffre : affiche les titres concernés (Bibliothèque, ou Corrections pour les fiches à vérifier)."""
        if not self.analysis:
            messagebox.showinfo(APP_TITLE, "Lance d'abord une analyse (onglet Catégories).")
            return
        entries, first, last, with_issues = self.analysis
        ids = stats.members(entries, first, last, with_issues, key, cid)
        where = next((c.name for c in self.categories if c.id == cid), "") if cid is not None else self.scope_text
        label = f"{STAT_FR[key]}, {where} ({len(ids)} titre{'s' if len(ids) > 1 else ''})"
        if key == "to_check":
            self.issue_filter = (label, ids)
            self.problem.set(self.problem["values"][0])
            self.show_filter_bar(self.issue_filter_bar, label)
            self.fill_issues()
            self.nb.select(2)
        else:
            self.lib_filter = (label, ids)
            self.show_filter_bar(self.lib_filter_bar, label)
            self.fill_library()
            self.nb.select(3)

    def show_filter_bar(self, bar, label):
        frame, lbl = bar
        if label:
            lbl.config(text=f"Filtre : {label}")
            if not frame.winfo_ismapped():
                frame.pack(fill="x", pady=(0, 4), before=frame.anchor)
        else:
            frame.pack_forget()

    def clear_issue_filter(self):
        self.issue_filter = None
        self.show_filter_bar(self.issue_filter_bar, None)
        self.fill_issues()

    def clear_lib_filter(self):
        self.lib_filter = None
        self.show_filter_bar(self.lib_filter_bar, None)
        self.fill_library()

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
            if self.too_long(e["proposition"]):  # proposition gardée avant la 2.6.1 : trop longue pour la base
                i.note = "Ancienne proposition trop longue pour WinMedia : coche retirée. " + i.note
                continue
            if e["actuel"] == {"Performer": i.current["Performer"], "Title": i.current["Title"]}:
                i.proposal = {k: v for k, v in e["proposition"].items() if v != i.current.get(k, "")}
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
            messagebox.showinfo(APP_TITLE, "Cette ligne n'a pas de proposition : double-clique dessus pour la corriger.")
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
        only = self.issue_filter[1] if self.issue_filter else None
        rows = [(n, i) for n, i in enumerate(self.issues)
                if n not in self.hidden and match(i) and (only is None or i.media_id in only)
                and (p is None or (n in self.todo if p == TODO_LABEL else i.problem == p))]
        if self.issue_sort:
            col, rev = self.issue_sort
            getters = {"chk": lambda n, i: n not in self.todo, "fiche": lambda n, i: i.media_id,
                       "cat": lambda n, i: fold(", ".join(i.categories)), "prob": lambda n, i: fold(i.problem),
                       "actuel": lambda n, i: fold(fmt_pair(i.current)),
                       "prop": lambda n, i: fold(fmt_pair({**i.current, **i.proposal}) if i.proposal else ""),
                       "vact": lambda n, i: fold(i.current.get("Version", "")),
                       "vprop": lambda n, i: fold(i.proposal.get("Version", i.current.get("Version", "")) if i.proposal else ""),
                       "note": lambda n, i: fold(i.note)}
            rows.sort(key=lambda x: getters[col](*x), reverse=rev)
        return rows

    def check_all(self):
        """Coche toutes les lignes affichées (filtre, recherche) qui ont une proposition."""
        rows = [n for n, i in self.visible_issues() if i.proposal and n not in self.todo]
        if not rows:
            messagebox.showinfo(APP_TITLE, "Aucune ligne à cocher dans la liste affichée.")
            return
        if len(rows) > 20 and not messagebox.askyesno(
                APP_TITLE, f"Cocher les {len(rows)} lignes affichées ?\n\nRelis les propositions avant d'appliquer : "
                           "la fenêtre de confirmation te montrera la liste complète."):
            return
        self.set_todo(rows, True)
        self.status.config(text=f"{len(rows)} ligne(s) cochée(s).", foreground="#1b6e3c")

    def uncheck_all(self):
        if self.todo:
            self.set_todo(sorted(self.todo), False)

    def sort_issues(self, col):
        cur = self.issue_sort
        self.issue_sort = (col, not cur[1] if cur and cur[0] == col else False)
        self.fill_issues()

    def fill_issues(self):
        t = self.issue_tree
        t.delete(*t.get_children())
        rows = self.visible_issues()
        for n, i in rows:
            prop = {**i.current, **i.proposal}
            on = n in self.todo
            tags = ("todo",) if on else ("mb",) if n in self.mb_found else ()
            t.insert("", "end", iid=str(n), tags=tags,
                     values=(ON if on else OFF, i.media_id, ", ".join(i.categories), i.problem,
                             fmt_pair(i.current), i.current.get("Version", ""),
                             fmt_pair(prop) if i.proposal else "",
                             (prop.get("Version", "") or ("(vide)" if "Version" in i.proposal else "")) if i.proposal else "",
                             i.note))
        total = len(self.issues) - len(self.hidden)
        word = "remarque" if len(rows) <= 1 else "remarques"
        self.issue_count.config(text=f"{len(rows)} {word}" if len(rows) == total else f"{len(rows)} {word} sur {total}")
        self._arrows(t, self.issue_heads, self.issue_sort)
        can = sum(1 for n, i in rows if i.proposal and n not in self.todo)
        self.check_all_btn.config(text=f"Cocher toute la liste ({can})")

    def selected(self):
        return [int(x) for x in self.issue_tree.selection()]

    def edit_proposal(self):
        sel = self.selected()
        if len(sel) != 1:
            messagebox.showinfo(APP_TITLE, "Sélectionne une seule ligne (ou double-clique dessus).")
            return
        self.correct_dialog(sel[0])

    def correct_dialog(self, n: int):
        """Corriger une fiche : [Corriger dans WinMedia] tout de suite, ou [Garder pour plus tard]."""
        i = self.issues[n]
        prop = {**i.current, **i.proposal}
        win = tk.Toplevel(self)
        win.title(f"Corriger la fiche {i.media_id}")
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text=f"Fiche {i.media_id}  ·  {', '.join(i.categories)}  ·  {i.problem}",
                  font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(10, 4))
        entries, sources = {}, {}
        keys = FIELDS if "Version" in i.current else ("Performer", "Title")
        for r, key in enumerate(keys):
            base = 1 + r * 2
            label = FIELD_FR[key] + (" (n'apparaît pas dans le RDS)" if key == "Version" else "")
            ttk.Label(win, text=label).grid(row=base, column=0, sticky="w", padx=10, pady=(8, 0))
            ttk.Label(win, text=f"Actuel : {i.current[key] or '(vide)'}", foreground="#666").grid(
                row=base, column=1, sticky="w", padx=10, pady=(8, 0))
            sources[key] = ttk.Label(win, text="", foreground="#1a5fb4")
            sources[key].grid(row=base, column=2, sticky="e", padx=10, pady=(8, 0))
            v = tk.StringVar(value=prop[key])
            ttk.Entry(win, textvariable=v, width=80).grid(row=base + 1, column=0, columnspan=3, padx=10, sticky="we")
            entries[key] = v
        counter = ttk.Label(win, text="")
        counter.grid(row=7, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 0))
        limit = self.rds_limit_value()

        vmax = self.field_max("Version")

        def count(*_):
            n = rules.rds_len(entries["Performer"].get().strip(), entries["Title"].get().strip())
            over = n > limit
            text = f"RDS : {n} / {limit} caractères" + ("  (trop long : sera coupé)" if over else "")
            if "Version" in entries and vmax:
                nv = len(entries["Version"].get().strip())
                text += f"     Version : {nv} / {vmax} caractères" + ("  (trop long : refusé par WinMedia)"
                                                                        if nv > vmax else "")
                over = over or nv > vmax
            counter.config(text=text, foreground="#c01c28" if over else "#1b6e3c")
        for v in entries.values():
            v.trace_add("write", count)
        count()
        info = ttk.Label(win, text="", foreground="#666", wraplength=640, justify="left")
        info.grid(row=8, column=0, columnspan=3, sticky="w", padx=10, pady=(4, 0))
        if i.note:
            info.config(text=i.note)

        def mb_search():
            info.config(text="Recherche sur MusicBrainz...")
            win.update_idletasks()
            found = self._musicbrainz_lookup(i)
            if win.winfo_exists():
                if not found:
                    info.config(text="MusicBrainz n'a rien trouvé pour cette fiche (graphie inchangée).")
                    return
                for key, value in found.items():
                    entries[key].set(value)
                    sources[key].config(text="graphie MusicBrainz")
                info.config(text="Graphie MusicBrainz trouvée pour : " + ", ".join(FIELD_FR[k].lower() for k in found)
                                 + ". Vérifie avant de corriger.")

        def new_values():
            return {k: v.get().strip() for k, v in entries.items() if v.get().strip() != i.current.get(k, "")}

        def keep():
            i.proposal = new_values()
            win.destroy()
            if i.proposal:
                i.note = "Modifiée par toi"
                i.edited = True
            self.set_todo([n], bool(i.proposal))
            self.status.config(text=f"Fiche {i.media_id} gardée pour plus tard (ligne cochée en vert).",
                               foreground="#1b6e3c")

        def write_now():
            new = new_values()
            if not new:
                messagebox.showinfo(APP_TITLE, "Rien à corriger : la graphie est identique à l'actuelle.", parent=win)
                return
            why = self._cannot_write()
            if why:
                if why != CANCELLED:
                    messagebox.showinfo(APP_TITLE, why, parent=win)
                return
            ok, msg, dup = self._write_fiche(i.media_id, dict(i.current), new)
            if dup:
                self.show_duplicates([dup], parent=win)
                return
            if not ok:
                messagebox.showwarning(APP_TITLE, msg, parent=win)
                return
            win.destroy()
            self.save_todo()
            self.update_problem_menu()
            self.fill_issues()
            self.status.config(text=f"Fiche {i.media_id} corrigée dans WinMedia : {fmt_pair({**i.current, **new}, True)}",
                               foreground="#1b6e3c")

        bar = ttk.Frame(win)
        bar.grid(row=9, column=0, columnspan=3, sticky="we", padx=10, pady=12)
        ttk.Button(bar, text="Chercher sur MusicBrainz", command=mb_search).pack(side="left")
        ttk.Button(bar, text="Corriger dans WinMedia", command=write_now).pack(side="right")
        ttk.Button(bar, text="Garder pour plus tard", command=keep).pack(side="right", padx=6)
        ttk.Button(bar, text="Annuler", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())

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
            if "Performer" in i.proposal or "interprète" in i.problem.lower() or i.problem == "Fiche mal remplie":
                values.add(i.current["Performer"])
        if not values or not messagebox.askyesno(APP_TITLE, "Ces graphies sont volontaires et ne seront plus signalées :\n\n"
                                                 + "\n".join(sorted(values))):
            return
        for v in values:
            store.add_exception(v)
        self.fill_exceptions()
        self.hidden.update(n for n, i in enumerate(self.issues)
                           if i.current["Performer"] in values or i.current["Title"] in values)
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()

    def _musicbrainz_lookup(self, i) -> dict:
        """Graphies MusicBrainz trouvées pour une fiche : {champ: graphie}, seulement si elle diffère."""
        try:
            artist = musicbrainz.official_artist(i.current["Performer"].split(" feat.")[0])
            title = musicbrainz.official_title(i.current["Title"], artist or i.current["Performer"])
        except Exception:  # noqa: BLE001
            return {}
        found = {}
        if artist:
            base = i.current["Performer"]
            found["Performer"] = artist + base[len(base.split(" feat.")[0]):]
        if title:
            found["Title"] = title
        return found

    def musicbrainz(self):
        sel = self.selected()
        if not sel:
            messagebox.showinfo(APP_TITLE, "Sélectionne les lignes à vérifier (une seconde par recherche). "
                                           "Pour une seule fiche, tu peux aussi double-cliquer dessus.")
            return
        self.status.config(text=f"MusicBrainz : 0 / {len(sel)}", foreground="#666")

        def work():
            found_rows = []
            for k, n in enumerate(sel, 1):
                i = self.issues[n]
                found = self._musicbrainz_lookup(i)
                if found:
                    prop = {**i.proposal, **found}
                    i.proposal = {key: v for key, v in prop.items() if v != i.current[key]}
                    parts = [f"{FIELD_FR[key].lower()} : {'MusicBrainz' if key in found else 'règles'}"
                             for key in ("Performer", "Title") if key in prop]
                    i.note = "Graphie " + ", ".join(parts)
                    found_rows.append(n)
                self.after(0, lambda k=k: self.status.config(text=f"MusicBrainz : {k} / {len(sel)}"))

            def done():
                self.mb_found.update(found_rows)
                self.fill_issues()
                shown = [str(n) for n in found_rows if self.issue_tree.exists(str(n))]
                if shown:  # les lignes trouvées restent sélectionnées et visibles (en bleu)
                    self.issue_tree.selection_set(shown)
                    self.issue_tree.see(shown[0])
                self.status.config(text=f"MusicBrainz : {len(found_rows)} graphie(s) trouvée(s) sur {len(sel)} "
                                        "(lignes en bleu, colonne Proposition). Coche ✓ celles à appliquer.",
                                   foreground="#1b6e3c")
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ écriture (version 2)

    def _cannot_write(self) -> str | None:
        """Pourquoi on ne peut pas écrire (message à afficher), ou None si c'est possible."""
        if not self.db:
            return "Connecte-toi d'abord : choisis un serveur \"Base de travail\", puis \"Se connecter\"."
        if not self.db.can_write():
            return ("Ce serveur est en lecture seule (copie, réplique ou adresse tapée à la main) : "
                    "les corrections ne peuvent pas y être écrites.\n\n"
                    "Choisis un serveur déclaré \"Base de travail\" (bouton ⚙ Serveurs…), puis \"Se connecter\". "
                    "Tes lignes cochées seront gardées.")
        if not store.option("avertissement_ecriture_vu", False) and not self._first_write_warning():
            return CANCELLED
        return None

    def _first_write_warning(self) -> bool:
        """Avertissement avant la première écriture sur ce poste."""
        win = tk.Toplevel(self)
        win.title("Avant d'écrire dans WinMedia")
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text="Avant d'écrire dans la base WinMedia", font=("Segoe UI", 11, "bold")
                  ).pack(anchor="w", padx=14, pady=(14, 6))
        ttk.Label(win, wraplength=560, justify="left", text=(
            "WMTools est un outil libre et non officiel, fourni sans aucune garantie (licence GPL-3.0). "
            "Ses auteurs ne peuvent en aucun cas être tenus pour responsables d'un dommage lié à son utilisation.\n\n"
            "As-tu une sauvegarde récente de la base WinMedia ? Commence par quelques fiches sans enjeu "
            "et vérifie le résultat dans WinMedia.")).pack(anchor="w", padx=14)
        again = tk.BooleanVar(value=False)
        ttk.Checkbutton(win, text="Ne plus afficher ce message sur ce poste", variable=again
                        ).pack(anchor="w", padx=14, pady=(10, 0))
        answer = {"ok": False}
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=14, pady=14)

        def ok():
            answer["ok"] = True
            if again.get():
                store.set_option("avertissement_ecriture_vu", True)
            win.destroy()
        ttk.Button(bar, text="J'ai compris, écrire", command=ok).pack(side="right")
        ttk.Button(bar, text="Annuler", command=win.destroy).pack(side="right", padx=6)
        self.wait_window(win)
        return answer["ok"]

    # ------------------------------------------------------------ serveurs

    def servers_dialog(self):
        win = tk.Toplevel(self)
        win.title("Serveurs WinMedia")
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text="Serveurs SQL Server de WinMedia. Les corrections ne peuvent être écrites que sur un serveur "
                            "déclaré \"Base de travail\" ; les copies et répliques restent en lecture seule.",
                  wraplength=700, justify="left").pack(anchor="w", padx=12, pady=(12, 6))
        cols = ("nom", "adresse", "base", "usage")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=6, selectmode="browse")
        for c, h, w in (("nom", "Nom", 150), ("adresse", "Adresse", 220), ("base", "Base", 120),
                        ("usage", "Usage", 220)):
            tree.heading(c, text=h)
            tree.column(c, width=w)
        tree.pack(fill="both", expand=True, padx=12)

        def fill():
            tree.delete(*tree.get_children())
            for k, sv in enumerate(store.servers()):
                tree.insert("", "end", iid=str(k), values=(sv["nom"], sv["adresse"], sv["base"],
                            "Base de travail (écriture)" if sv.get("ecriture") else "Copie (lecture seule)"))

        def edit(index=None):
            lst = store.servers()
            res = self.server_form(win, lst[index] if index is not None else None,
                                   [s["nom"] for k, s in enumerate(lst) if k != index])
            if res is None:
                return
            if index is None:
                lst.append(res)
            else:
                lst[index] = res
            store.save_servers(lst)
            fill()
            self.refresh_server_list()

        def modify():
            sel = tree.selection()
            if sel:
                edit(int(sel[0]))
            else:
                messagebox.showinfo(APP_TITLE, "Sélectionne un serveur.", parent=win)

        def delete():
            sel = tree.selection()
            if not sel:
                messagebox.showinfo(APP_TITLE, "Sélectionne un serveur.", parent=win)
                return
            lst = store.servers()
            sv = lst[int(sel[0])]
            if messagebox.askyesno(APP_TITLE, f"Supprimer le serveur \"{sv['nom']}\" de la liste ?\n"
                                              "(Rien n'est supprimé dans WinMedia.)", parent=win):
                del lst[int(sel[0])]
                store.save_servers(lst)
                fill()
                self.refresh_server_list()

        tree.bind("<Double-1>", lambda e: modify())
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=12)
        ttk.Button(bar, text="Ajouter", command=edit).pack(side="left")
        ttk.Button(bar, text="Modifier", command=modify).pack(side="left", padx=6)
        ttk.Button(bar, text="Supprimer", command=delete).pack(side="left")
        ttk.Button(bar, text="Fermer", command=win.destroy).pack(side="right")
        fill()
        if not store.servers():
            win.after(200, edit)

    def server_form(self, parent, sv: dict | None, other_names: list[str]) -> dict | None:
        win = tk.Toplevel(parent)
        win.title("Modifier un serveur" if sv else "Ajouter un serveur")
        win.transient(parent)
        win.grab_set()
        sv = sv or {"nom": "", "adresse": r".\SQLEXPRESS", "base": "WinMedia", "ecriture": False}
        name = tk.StringVar(value=sv["nom"])
        addr = tk.StringVar(value=sv["adresse"])
        usage = tk.StringVar(value="travail" if sv.get("ecriture") else "copie")
        ttk.Label(win, text="Nom").grid(row=0, column=0, sticky="w", padx=12, pady=(12, 4))
        ttk.Entry(win, textvariable=name, width=40).grid(row=0, column=1, columnspan=2, sticky="w", pady=(12, 4))
        ttk.Label(win, text="Adresse").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        ttk.Entry(win, textvariable=addr, width=40).grid(row=1, column=1, columnspan=2, sticky="w", pady=4)
        ttk.Label(win, text="ex. .\\SQLEXPRESS, NOM-DU-PC\\SQLEXPRESS, tcp:192.168.1.11,1433", foreground="#666"
                  ).grid(row=2, column=1, columnspan=2, sticky="w")
        test_info = ttk.Label(win, text="", foreground="#666")
        base = ttk.Combobox(win, width=30, values=[sv["base"]] if sv["base"] else [])
        base.set(sv["base"])

        def test():
            test_info.config(text="Connexion...", foreground="#666")
            win.update_idletasks()
            try:
                names = WinMediaDB.list_databases(addr.get().strip())
            except Exception as e:  # noqa: BLE001
                test_info.config(text=f"Échec : {str(e)[:120]}", foreground="#b00020")
                return
            base["values"] = names
            if names and base.get() not in names:
                base.set(names[0])
            test_info.config(text=f"Connexion réussie, {len(names)} base(s) trouvée(s).", foreground="#1b6e3c")

        ttk.Button(win, text="Tester la connexion", command=test).grid(row=3, column=1, sticky="w", pady=6)
        test_info.grid(row=3, column=2, sticky="w", padx=6)
        ttk.Label(win, text="Base").grid(row=4, column=0, sticky="w", padx=12, pady=4)
        base.grid(row=4, column=1, columnspan=2, sticky="w", pady=4)
        ttk.Label(win, text="Usage").grid(row=5, column=0, sticky="nw", padx=12, pady=4)
        ttk.Radiobutton(win, text="Copie ou réplique : lecture seule", value="copie", variable=usage
                        ).grid(row=5, column=1, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Radiobutton(win, text="Base de travail : les corrections peuvent y être écrites", value="travail",
                        variable=usage).grid(row=6, column=1, columnspan=2, sticky="w")
        result = {}

        def save():
            n, a, b = name.get().strip(), addr.get().strip(), base.get().strip()
            if not n or not a or not b:
                messagebox.showinfo(APP_TITLE, "Renseigne le nom, l'adresse et la base.", parent=win)
                return
            if n in other_names:
                messagebox.showinfo(APP_TITLE, "Un autre serveur porte déjà ce nom.", parent=win)
                return
            if usage.get() == "travail" and DATED_COPY.search(b):
                messagebox.showinfo(APP_TITLE, "Cette base est une copie datée : elle reste en lecture seule.",
                                    parent=win)
                usage.set("copie")
                return
            result.update(nom=n, adresse=a, base=b, ecriture=usage.get() == "travail")
            win.destroy()

        bar = ttk.Frame(win)
        bar.grid(row=7, column=0, columnspan=3, sticky="we", padx=12, pady=12)
        ttk.Button(bar, text="Enregistrer", command=save).pack(side="right")
        ttk.Button(bar, text="Annuler", command=win.destroy).pack(side="right", padx=6)
        self.wait_window(win)
        return result or None

    def _write_fiche(self, mid: int, current: dict, new: dict) -> tuple[bool, str, list | None]:
        """Écrit une fiche dans WinMedia, la note dans l'historique et retire ses remarques de la liste.
        Retourne (écrit ?, message, doublon) ; doublon = les deux fiches si le nom est déjà pris."""
        why = self.too_long(new)
        if why:
            return False, f"Fiche {mid} : {why}", None
        try:
            before = self.db.apply_change(mid, current, new)
        except ChangedMeanwhile as e:
            return False, str(e), None
        except Exception as e:  # noqa: BLE001
            if is_duplicate_error(e):
                want = {**current, **new}
                try:
                    rows = self.db.same_name(mid, want["Performer"], want["Title"], new.get("Version"))
                except Exception:  # noqa: BLE001
                    rows = []
                return False, f"Fiche {mid} : une autre fiche porte déjà ce nom.", {"fiche": mid, "nom": want, "rows": rows}
            return False, f"Fiche {mid} : {e}", None
        after = {**{k: before[k] for k in FIELDS}, **new}
        store.add_history({"date": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "serveur": self.db.server,
                           "fiche": mid, "avant": {k: before[k] for k in FIELDS}, "apres": after})
        self.written.add(mid)
        for n, i in enumerate(self.issues):  # les remarques de cette fiche ne sont plus à jour
            if i.media_id == mid:
                self.hidden.add(n)
                self.todo.discard(n)
        return True, "", None

    def apply_changes(self):
        why = self._cannot_write()
        if why:
            if why != CANCELLED:
                messagebox.showinfo(APP_TITLE, why)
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
            c["new"] = {k: v for k, v in c["new"].items() if v != c["current"].get(k, "")}
            if not c["new"]:
                del changes[mid]
        if not changes:
            messagebox.showinfo(APP_TITLE, "Aucune ligne cochée. Cochez la colonne ✓ des lignes à appliquer "
                                           "(une proposition modifiée est cochée automatiquement).")
            return
        if not self.confirm_changes(changes):
            return
        done, refused, dups = 0, [], []
        for mid, c in changes.items():
            ok, msg, dup = self._write_fiche(mid, c["current"], c["new"])
            if ok:
                done += 1
            elif dup:
                dups.append(dup)
            else:
                refused.append(msg)
        self.save_todo()
        self.update_problem_menu()
        self.fill_issues()
        msg = f"{done} fiche(s) modifiée(s) dans WinMedia."
        if dups:
            msg += f"\n\n{len(dups)} doublon(s) : le détail s'affiche dans la fenêtre suivante."
        if refused:
            msg += "\n\nNon modifiées :\n" + "\n".join(refused)
        msg += "\n\nRelance l'analyse pour voir la liste à jour."
        (messagebox.showwarning if refused or dups else messagebox.showinfo)(APP_TITLE, msg)
        if dups:
            self.show_duplicates(dups)

    def show_duplicates(self, dups: list[dict], parent=None):
        """Doublon : la fiche ne peut pas prendre ce nom, une autre fiche le porte déjà."""
        win = tk.Toplevel(parent or self)
        win.title("Doublon" if len(dups) == 1 else f"{len(dups)} doublons")
        win.transient(parent or self)
        lines = []
        for d in dups:
            nom = fmt_pair(d["nom"], True)
            ttk.Label(win, text=f"Doublon : la fiche {d['fiche']} ne peut pas prendre ce nom", font=("Segoe UI", 11, "bold")
                      ).pack(anchor="w", padx=12, pady=(12, 0))
            ttk.Label(win, text=f"Une autre fiche porte déjà \"{nom}\".").pack(anchor="w", padx=12)
            cols = ("fiche", "perf", "title", "version", "cats", "last")
            tree = ttk.Treeview(win, columns=cols, show="headings", height=max(2, len(d["rows"])))
            for c, h, w in (("fiche", "Fiche", 70), ("perf", "Interprète", 220), ("title", "Titre", 240),
                            ("version", "Version", 90), ("cats", "Catégories", 180), ("last", "Dernière diffusion", 130)):
                tree.heading(c, text=h)
                tree.column(c, width=w)
            lines.append(f"Doublon : fiche {d['fiche']} -> {nom}")
            for r in d["rows"]:
                last = fmt_date(r["derniere"]) or "jamais"
                tree.insert("", "end", values=(r["fiche"], r["Performer"], r["Title"], r["Version"] or "-",
                                               r["categories"] or "-", last))
                lines.append(f"  {r['fiche']} | {r['Performer']} | {r['Title']} | {r['Version'] or '-'} | "
                             f"{r['categories'] or '-'} | {last}")
            tree.pack(fill="x", padx=12, pady=4)
        ttk.Label(win, text="Garde l'une des deux fiches dans WinMedia (supprime l'autre), ou remplis le champ Version "
                            "(ex. \"Live\") si ce sont deux enregistrements différents. La ligne reste cochée : "
                            "tu pourras réessayer ensuite.", wraplength=760, justify="left", foreground="#444"
                  ).pack(anchor="w", padx=12, pady=(6, 0))
        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=12)

        def copy():
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
        ttk.Button(bar, text="Fermer", command=win.destroy).pack(side="right")
        ttk.Button(bar, text="Copier", command=copy).pack(side="right", padx=6)

    def confirm_changes(self, changes) -> bool:
        win = tk.Toplevel(self)
        win.title("Appliquer dans WinMedia")
        win.transient(self)
        win.grab_set()
        ttk.Label(win, text=f"Appliquer {len(changes)} correction(s) dans WinMedia ({self.server.get().strip()})",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        box = tk.Text(win, width=100, height=min(24, 4 + 3 * len(changes)), wrap="none")
        accents = False
        for mid, c in changes.items():
            box.insert("end", f"Fiche {mid}\n")
            for k, v in c["new"].items():
                old = c["current"].get(k, "")
                box.insert("end", f"   {FIELD_FR[k]} : {old or '(vide)'}  →  {v or '(vide)'}\n")
                if any(ord(ch) > 127 and ch not in old for ch in v):
                    accents = True
        box.config(state="disabled")
        box.pack(fill="both", expand=True, padx=12)
        ttk.Label(win, text="Seules ces fiches sont modifiées (pas les doublons). L'historique permet d'annuler.",
                  foreground="#666").pack(anchor="w", padx=12, pady=(6, 0))
        if accents and store.option("avertir_accents"):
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
                tree.insert("", "end", iid=str(n), values=(e["date"], e["fiche"], fmt_pair(e["avant"], True),
                                                            fmt_pair(e["apres"], True), etat))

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
                messagebox.showinfo(APP_TITLE, "Connecte-toi au serveur \"Base de travail\" où la correction a été "
                                               "écrite pour l'annuler.", parent=win)
                return
            if not messagebox.askyesno(APP_TITLE, f"Remettre la fiche {e['fiche']} comme avant ?\n\n"
                                       f"{fmt_pair(e['apres'], True)}\n→ {fmt_pair(e['avant'], True)}", parent=win):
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
        self.lib_scope.config(text=f"Fiches de {what} ({fmt_int(len(self.library))} titres)")
        self.fill_library()

    def library_rows(self):
        q = fold(self.lib_search.get().strip())
        only = self.lib_filter[1] if self.lib_filter else None
        rows = [r for r in self.library if (not q or q in r["key"]) and (only is None or r["fiche"] in only)]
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
        self._arrows(t, self.lib_heads, self.lib_sort)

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
            w.writerow(["Fiche", "Catégories", "Problème", "Interprète actuel", "Titre actuel", "Version actuelle",
                        "Interprète proposé", "Titre proposé", "Version proposée", "Remarque"])
            for _, i in self.visible_issues():
                prop = {**i.current, **i.proposal}
                w.writerow([i.media_id, ", ".join(i.categories), i.problem, i.current["Performer"], i.current["Title"],
                            i.current.get("Version", ""), prop["Performer"] if i.proposal else "",
                            prop["Title"] if i.proposal else "", prop.get("Version", "") if i.proposal else "", i.note])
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
