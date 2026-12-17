"""Fenêtres par-dessus l'écran : réussite de mission, construction du labo, aide."""
from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, RichLog, Static

from core.player import LEVELS
from hqtui.widgets import (BLUE, CYAN, FAINT, FG, GREEN, MUTED, ORANGE, PURPLE, RED,
                           YELLOW, XpBar, gradient_text)


def level_window(xp):
    """(titre, icône, xp_début, xp_fin|None) du rang correspondant à `xp`."""
    cur = LEVELS[0]
    nxt = None
    for i, lvl in enumerate(LEVELS):
        if xp >= lvl[0]:
            cur = lvl
            nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) else None
    return cur[1], cur[2], cur[0], (nxt[0] if nxt else None), (nxt[1] if nxt else None)


def level_frac(xp):
    _, _, lo, hi, _ = level_window(xp)
    return 1.0 if hi is None else (xp - lo) / (hi - lo)


class CompleteModal(ModalScreen):
    """« Mission accomplie » : l'XP défile, la barre glisse, les nouveautés apparaissent."""

    BINDINGS = [Binding("l", "list", "Carte"), Binding("escape", "list", "Carte")]
    # Entrée : le bouton qui a le focus (« Suivante » par défaut) — Tab puis Entrée choisit « Carte »

    def __init__(self, mission, result, next_mission, review=False):
        super().__init__()
        self.mission, self.res, self.next_m, self.review = mission, result, next_mission, review

    def compose(self) -> ComposeResult:
        res, player = self.res, self.app.player
        with Vertical(id="done-box"):
            yield Static(gradient_text(["✦  MISSION ACCOMPLIE  ✦"], start=GREEN, mid=CYAN, end=BLUE),
                         id="done-title")
            yield Static(Text(self.mission["title"], style=f"bold {FG}"), id="done-sub")
            yield Static(id="done-xp")
            title, icon, _lo, hi, ntitle = level_window(player.xp)
            bar_start = 0.0 if res["leveled_up"] else level_frac(player.xp - res["xp"])
            yield XpBar(bar_start, id="done-bar")
            cap = Text()
            cap.append(f"{icon} {title}", style=f"bold {BLUE}")
            cap.append(f"   {player.xp} XP", style=YELLOW)
            if hi:
                cap.append(f"  ·  encore {hi - player.xp} XP → {ntitle}", style=MUTED)
            cap.justify = "center"
            yield Static(cap, id="done-caption")
            news = Text()
            if res["already_done"]:
                news.append("Déjà réussie : pas d'XP en plus, mais bel entraînement.\n", style=MUTED)
            if res["leveled_up"]:
                news.append(f"🆙  NIVEAU SUPÉRIEUR — {res['level_icon']} {res['level_title']}\n",
                            style=f"bold {PURPLE}")
            for cat in res["unlocks"]:
                news.append(f"🔓  Nouvelle catégorie : {cat}\n", style=f"bold {CYAN}")
            for label, desc in res["achievements"]:
                news.append(f"🏆  {label}", style=f"bold {YELLOW}")
                news.append(f"  — {desc}\n", style=MUTED)
            news.rstrip()
            yield Static(news, id="done-news")
            with Horizontal(id="done-actions"):
                if self.next_m:
                    label = "Révision suivante" if self.review else "Suivante"
                    title = self.next_m["title"]
                    title = title if len(title) <= 30 else title[:29] + "…"
                    yield Button(f"⏎  {label} : {title}", id="b-next", variant="primary")
                yield Button("L  Carte", id="b-list")

    def on_mount(self):
        self.query_one("#b-next" if self.next_m else "#b-list", Button).focus()
        self._shown = 0
        self._target = self.res["xp"]
        self._paint_xp()
        if self._target:
            self.set_interval(0.9 / max(1, self._target), self._tick, repeat=self._target)
        self.set_timer(0.25, lambda: self.query_one(XpBar).slide_to(level_frac(self.app.player.xp)))

    def _tick(self):
        self._shown = min(self._target, self._shown + 1)
        self._paint_xp()

    def _paint_xp(self):
        t = Text(justify="center")
        if self._target:
            t.append(f"+{self._shown} XP", style=f"bold {GREEN}")
        self.query_one("#done-xp", Static).update(t)

    @on(Button.Pressed, "#b-next")
    def action_next(self, event=None):
        self.dismiss("next" if self.next_m else "list")

    @on(Button.Pressed, "#b-list")
    def action_list(self, event=None):
        self.dismiss("list")


class BuildModal(ModalScreen):
    """Première construction du labo Docker, avec le journal en direct."""

    BINDINGS = [Binding("escape", "text_mode", "Mode texte")]

    def compose(self) -> ComposeResult:
        with Vertical(id="build-box"):
            yield Static(Text("💻  Le labo n'est pas encore construit", style=f"bold {CYAN}"))
            yield Static(Text.from_markup(
                "Les missions [bold]💻[/] se jouent dans un [bold]vrai shell[/], sur un faux serveur isolé "
                "(conteneur Docker sans réseau, détruit après chaque mission).\n"
                f"[{MUTED}]Construction unique : ~830 Mo, quelques minutes, connexion requise.[/]"),
                id="build-text")
            log = RichLog(id="build-log", wrap=False, markup=False, max_lines=400)
            log.display = False
            yield log
            with Horizontal(id="build-actions"):
                yield Button("Construire maintenant", id="b-build", variant="primary")
                yield Button("Jouer en mode texte", id="b-text")

    def on_mount(self):
        self.query_one("#b-build", Button).focus()       # Entrée = construire, Tab = mode texte

    @on(Button.Pressed, "#b-build")
    def start(self):
        self.query_one("#build-actions").display = False
        self.query_one("#build-log").display = True
        self.build()

    @work(thread=True, exclusive=True, exit_on_error=False)
    def build(self):
        from core import sandbox
        log = self.query_one("#build-log", RichLog)
        ok = sandbox.build_image(on_line=lambda l: self.app.call_from_thread(
            log.write, Text(l[:200], style=MUTED)))
        self.app.call_from_thread(self.dismiss, bool(ok))

    @on(Button.Pressed, "#b-text")
    def action_text_mode(self):
        self.dismiss(False)


class HelpModal(ModalScreen):
    BINDINGS = [Binding("escape,question_mark,q", "app.pop_screen", "Fermer")]

    def compose(self) -> ComposeResult:
        rows = [
            ("Carte", [("↑ ↓ / souris", "parcourir"), ("← →  Tab", "passer des catégories aux missions"),
                       ("Entrée", "jouer la mission"), ("R", "réviser tes points faibles"),
                       ("S", "statistiques et succès"), ("C · P", "campagne · scénario de pivot"),
                       ("G", "guide des commandes"), ("O", "paramètres"), ("Q", "quitter")]),
            ("Mission", [("Ctrl+T / F1 / hint", "indice (−5 XP)"), ("Ctrl+O / F2 / objectif", "rappel du but"),
                         ("Ctrl+S / F3 / solution", "révéler la commande (−15 XP)"), ("Ctrl+R / F5 / reset", "labo neuf"),
                         ("Ctrl+C", "arrêter la commande en cours"), ("↑ ↓", "historique"),
                         ("FLAG{…}", "soumettre un flag"), ("Échap", "revenir à la carte")]),
        ]
        t = Text()
        for title, items in rows:
            t.append(f"{title}\n", style=f"bold {PURPLE}")
            for k, v in items:
                t.append(f"  {k:<25}", style=f"bold {CYAN}")
                t.append(f"{v}\n", style=FG)
            t.append("\n")
        t.rstrip()
        with Vertical(id="help-box"):
            yield Static(Text("⌨  Raccourcis", style=f"bold {BLUE}"), classes="modal-title")
            yield Static(t)
            yield Static(Text("Échap pour fermer", style=FAINT), classes="modal-foot")
