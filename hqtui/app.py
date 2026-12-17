"""HackQuest v5 — l'application textual.

Écrans : ouverture animée → (pseudo au 1er lancement) → carte des missions →
mission (vrai shell) → fenêtre de réussite. Statistiques, aide, révision.
Campagne, pivot, guide et paramètres réutilisent le mode classique tel quel,
le temps de leur exécution (App.suspend), avec le même objet joueur.
"""
import os
from datetime import date, timedelta

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Middle, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Input, OptionList, Static
from textual.widgets.option_list import Option

from core import engine, sandbox
from core.labs import LABS
from core.player import ACHIEVEMENTS, Player
from core.registry import ALL_MISSIONS, PROGRESSION_ORDER, count_total_missions, get_mission_by_id
from core.registry import unlock_hint
from hqtui.widgets import (BLUE, CYAN, FAINT, FG, GREEN, LOGO, MUTED, ORANGE, PURPLE, RED,
                           TEAL, YELLOW, XpBar, gradient_text, progress_cells)

HERE = os.path.dirname(os.path.abspath(__file__))
TAGLINE = "Learn Linux & Cybersecurity by doing — Level up. Hack the world."


def ordered_categories():
    """Catégories dans l'ordre de progression, puis les autres."""
    ids = [c for c in PROGRESSION_ORDER if c in ALL_MISSIONS]
    return ids + [c for c in ALL_MISSIONS if c not in ids]


def split_icon(title):
    """« 🐧 Navigation » → (« 🐧 », « Navigation »)."""
    head, _, rest = title.partition(" ")
    return (head, rest) if rest and not head.isalnum() else ("•", title)


# ── Ouverture ────────────────────────────────────────────────────────────
class SplashScreen(Screen):
    BINDINGS = [Binding("enter,space,escape", "go", "Entrer", show=False)]

    def compose(self) -> ComposeResult:
        with Middle():
            with Center():
                yield Static(id="logo")
            with Center():
                yield Static(id="tagline")
            with Center():
                yield Static(id="welcome")
            with Center():
                yield Static(Text("Entrée pour commencer", style=FAINT), id="press")

    def on_mount(self):
        self._rows = 0
        self._shift = 0.0
        self.query_one("#press").styles.opacity = 0
        self.set_interval(0.07, self._sp_reveal, repeat=len(LOGO))
        self._wave = self.set_interval(1 / 20, self._sp_wave)
        self.set_timer(0.6, self._sp_text)

    def _sp_reveal(self):
        self._rows += 1

    def _sp_wave(self):
        self._shift = (self._shift + 0.012) % 1.0
        rows = LOGO[:self._rows] + [" " * len(LOGO[0])] * (len(LOGO) - self._rows)
        self.query_one("#logo", Static).update(gradient_text(rows, shift=self._shift))

    def _sp_text(self):
        p = self.app.player
        self.query_one("#tagline", Static).update(Text(TAGLINE, style=MUTED))
        w = Text()
        if self.app.is_new:
            w.append("Bienvenue, nouvelle recrue.", style=f"bold {CYAN}")
        else:
            (_, title, icon), _ = p.get_level_info()
            w.append("Bon retour, ", style=FG)
            w.append(p.name, style=f"bold {CYAN}")
            w.append(f"  ·  {icon} {title}  ·  {p.xp} XP", style=MUTED)
        self.query_one("#welcome", Static).update(w)
        press = self.query_one("#press")
        press.styles.animate("opacity", 1.0, duration=0.8, easing="in_out_sine")

    def action_go(self):
        self._wave.stop()
        self.app.after_splash()


class NameScreen(Screen):
    """Premier lancement : le principe en 4 lignes, puis le pseudo."""

    def compose(self) -> ComposeResult:
        rules = Text()
        rules.append("Le principe\n\n", style=f"bold {YELLOW}")
        for line in ("Chaque mission raconte une histoire et te donne un objectif.",
                     "Tu tapes de vraies commandes, dans un shell isolé pour les missions 💻.",
                     "Tu gagnes de l'XP, montes en rang, débloques de nouvelles catégories.",
                     "Bloqué ? Ctrl+T donne un indice (−5 XP). Tout est sauvegardé."):
            rules.append("  →  ", style=CYAN)
            rules.append(line + "\n", style=FG)
        with Middle():
            with Center():
                with Vertical(id="name-box"):
                    yield Static(gradient_text(LOGO), id="name-logo")
                    yield Static(rules, id="name-rules")
                    yield Static(Text("Ton pseudo de hacker", style=f"bold {BLUE}"))
                    yield Input(placeholder="ex. Shadow", id="name-input", max_length=24)

    def on_mount(self):
        self.query_one("#name-input").focus()

    @on(Input.Submitted, "#name-input")
    def done(self, event):
        name = event.value.strip()
        if name:
            self.app.player.name = name
        self.app.player.save()
        self.app.switch_screen(HomeScreen())


# ── Carte des missions ───────────────────────────────────────────────────
class HomeScreen(Screen):
    BINDINGS = [
        Binding("enter", "play", "Jouer", show=True),
        Binding("r", "review", "Révision"),
        Binding("s", "stats", "Stats"),
        Binding("c", "campaign", "Campagne"),
        Binding("p", "pivot", "Pivot"),
        Binding("g", "guide", "Guide"),
        Binding("o", "settings", "Paramètres"),
        Binding("question_mark", "help", "Aide"),
        Binding("q", "app.quit", "Quitter"),
        Binding("left", "focus_cats", show=False),
        Binding("right", "focus_missions", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Horizontal(id="topbar"):
            yield Static(gradient_text(["◆ HACKQUEST"]), id="brand")
            yield Static(id="who")
        with Horizontal(id="home"):
            with Vertical(id="side"):
                yield Static(id="profile")
                yield XpBar(id="side-xp")
                yield Static(id="side-xp-cap")
                yield Static(Text("CATÉGORIES", style=f"bold {MUTED}"), id="cats-label")
                yield OptionList(id="cats")
            with Vertical(id="main"):
                yield Static(id="cat-head")
                yield OptionList(id="missions")
                yield Static(id="preview")
        yield Footer()

    def on_mount(self):
        self.cat_ids = ordered_categories()
        self.current_cat = None
        self.refresh_all(first=True)

    def on_screen_resume(self):
        self.refresh_all()

    # ── données ──
    def refresh_all(self, first=False):
        p = self.app.player
        (_, title, icon), nxt = p.get_level_info()
        who = Text()
        who.append(f"{icon} {p.name}", style=f"bold {FG}")
        who.append(f"   {title}", style=BLUE)
        who.append(f"   {p.xp} XP", style=YELLOW)
        fire = "🔥" if p.streak else "·"
        who.append(f"   {fire} {p.streak} j", style=ORANGE if p.streak else MUTED)
        self.query_one("#who", Static).update(who)

        done, total = len(p.completed_missions), count_total_missions()
        prof = Text()
        prof.append(f"{icon}  {p.name}\n", style=f"bold {FG}")
        prof.append(f"{title}", style=f"bold {BLUE}")
        prof.append(f"  ·  {p.xp} XP\n", style=YELLOW)
        prof.append(f"{done}", style=f"bold {GREEN}")
        prof.append(f"/{total} missions", style=MUTED)
        labs = sum(1 for m in p.completed_missions if m in LABS)
        prof.append(f"  ·  {labs} en vrai shell", style=MUTED)
        self.query_one("#profile", Static).update(prof)
        from hqtui.modals import level_frac, level_window
        bar = self.query_one("#side-xp", XpBar)
        bar.slide_to(level_frac(p.xp), duration=0.01 if first else 0.8)
        _, _, _, hi, ntitle = level_window(p.xp)
        cap = Text(f"encore {hi - p.xp} XP → {ntitle}" if hi else "★ rang maximum", style=FAINT)
        self.query_one("#side-xp-cap", Static).update(cap)

        cats = self.query_one("#cats", OptionList)
        keep = cats.highlighted
        cats.clear_options()
        for cid in self.cat_ids:
            cats.add_option(Option(self._cat_prompt(cid), id=cid))
        if keep is None:
            keep = next((i for i, c in enumerate(self.cat_ids)
                         if c in p.unlocked_categories and self._progress(c)[0] < self._progress(c)[1]), 0)
        cats.highlighted = keep
        self.show_category(self.cat_ids[keep], keep_mission=not first)
        if first:                                    # Entrée lance tout de suite la prochaine mission
            cats.focus()
            self.action_focus_missions()

    def _progress(self, cid):
        ms = ALL_MISSIONS[cid]["missions"]
        return sum(1 for m in ms if m["id"] in self.app.player.completed_missions), len(ms)

    def _cat_prompt(self, cid):
        icon, name = split_icon(ALL_MISSIONS[cid]["title"])
        done, total = self._progress(cid)
        unlocked = cid in self.app.player.unlocked_categories
        t = Text(no_wrap=True, overflow="ellipsis")
        if not unlocked:
            t.append(f" 🔒  {name}", style=FAINT)
            return t
        t.append(f" {icon}  ", style=FG)
        t.append(f"{name:<24}"[:24], style=f"bold {GREEN}" if done == total else FG)
        t.append(" ")
        t.append_text(progress_cells(done, total, 6))
        return t

    def show_category(self, cid, keep_mission=False):
        p = self.app.player
        self.current_cat = cid
        cat = ALL_MISSIONS[cid]
        done, total = self._progress(cid)
        unlocked = cid in p.unlocked_categories
        head = Text()
        head.append(cat["title"], style=f"bold {FG if unlocked else MUTED}")
        head.append(f"   {done}/{total}", style=GREEN if done else MUTED)
        head.append(f"\n{cat.get('description', '')}", style=MUTED)
        self.query_one("#cat-head", Static).update(head)

        ml = self.query_one("#missions", OptionList)
        keep = ml.highlighted if keep_mission else None
        ml.clear_options()
        if not unlocked:
            hint = unlock_hint(cid)
            msg = Text()
            msg.append("🔒  Catégorie verrouillée\n", style=f"bold {MUTED}")
            msg.append(f"Pour la débloquer : {hint}." if hint else "Continue ta progression pour la débloquer.",
                       style=FAINT)
            ml.add_option(Option(msg, disabled=True))
            self.query_one("#preview", Static).update("")
            return
        first_todo = None
        for i, m in enumerate(cat["missions"]):
            ml.add_option(Option(self._mission_prompt(m), id=m["id"]))
            if first_todo is None and m["id"] not in p.completed_missions:
                first_todo = i
        ml.highlighted = keep if keep is not None else (first_todo or 0)
        self.show_preview(cat["missions"][ml.highlighted])

    def _mission_prompt(self, m):
        done = m["id"] in self.app.player.completed_missions
        glyph, _ = engine.difficulty(m)
        t = Text(no_wrap=True, overflow="ellipsis")
        t.append(" ✓ " if done else " ○ ", style=f"bold {GREEN}" if done else FAINT)
        t.append(f"{m['title']:<38}"[:38], style=MUTED if done else FG)
        t.append(f" {glyph:<4}", style=YELLOW)
        t.append(f"{'+' + str(m['xp']) + ' XP':>8}", style=GREEN if not done else FAINT)
        t.append("  💻" if m["id"] in LABS else "    ", style=CYAN)
        return t

    def show_preview(self, m):
        glyph, dlabel = engine.difficulty(m)
        t = Text()
        t.append(m["title"], style=f"bold {FG}")
        t.append(f"   {glyph} {dlabel}  ·  +{m['xp']} XP", style=YELLOW)
        if m["id"] in LABS:
            t.append("  ·  💻 vrai shell", style=CYAN)
        if m["id"] in self.app.player.completed_missions:
            t.append("  ·  ✓ réussie", style=GREEN)
        t.append("\n\n")
        t.append(m["story"].strip() + "\n\n", style=FG)
        t.append("🎯 ", style=YELLOW)
        t.append(m["objective"], style=f"bold {YELLOW}")
        t.append("\n\n⏎ ", style=f"bold {BLUE}")
        t.append("Entrée pour jouer", style=MUTED)
        self.query_one("#preview", Static).update(t)

    # ── événements ──
    @on(OptionList.OptionHighlighted, "#cats")
    def cat_moved(self, event):
        if event.option_id and event.option_id != self.current_cat:
            self.show_category(event.option_id)

    @on(OptionList.OptionHighlighted, "#missions")
    def mission_moved(self, event):
        if event.option_id:
            self.show_preview(get_mission_by_id(event.option_id))

    @on(OptionList.OptionSelected, "#cats")
    def cat_chosen(self, event):
        self.action_focus_missions()

    @on(OptionList.OptionSelected, "#missions")
    def mission_chosen(self, event):
        if event.option_id:
            self.app.open_mission(get_mission_by_id(event.option_id))

    def action_play(self):
        ml = self.query_one("#missions", OptionList)
        if ml.highlighted is not None and self.current_cat in self.app.player.unlocked_categories:
            opt = ml.get_option_at_index(ml.highlighted)
            if opt.id:
                self.app.open_mission(get_mission_by_id(opt.id))

    def action_focus_cats(self):
        self.query_one("#cats").focus()

    def action_focus_missions(self):
        if self.current_cat in self.app.player.unlocked_categories:
            self.query_one("#missions").focus()

    def action_review(self):
        self.app.start_review()

    def action_stats(self):
        self.app.push_screen(StatsScreen())

    def action_help(self):
        from hqtui.modals import HelpModal
        self.app.push_screen(HelpModal())

    def action_campaign(self):
        self.app.run_classic("campaign")

    def action_pivot(self):
        self.app.run_classic("pivot")

    def action_guide(self):
        self.app.run_classic("guide")

    def action_settings(self):
        self.app.run_classic("settings")


# ── Statistiques ─────────────────────────────────────────────────────────
class StatsScreen(Screen):
    BINDINGS = [Binding("escape,s,q", "app.pop_screen", "Retour")]

    def compose(self) -> ComposeResult:
        with Horizontal(id="topbar"):
            yield Static(gradient_text(["◆ HACKQUEST"]), id="brand")
            yield Static(Text("Statistiques & succès", style=MUTED), id="who")
        with VerticalScroll(id="stats"):
            with Horizontal(id="stats-row"):
                yield Static(self._profile(), id="st-profile", classes="card")
                yield Static(self._activity(), id="st-activity", classes="card")
            with Horizontal(id="stats-row2"):
                yield Static(self._achievements(), id="st-ach", classes="card")
                yield Static(self._tiers(), id="st-tiers", classes="card")
            yield Static(self._categories(), id="st-cats", classes="card")
        yield Footer()

    def on_mount(self):
        titles = {"#st-profile": "Profil", "#st-activity": "Activité — 12 semaines",
                  "#st-ach": "Succès", "#st-tiers": "Par difficulté", "#st-cats": "Progression"}
        for sel, title in titles.items():
            self.query_one(sel).border_title = title

    def _profile(self):
        p = self.app.player
        (_, title, icon), nxt = p.get_level_info()
        t = Text()
        t.append(f"{icon}  {p.name}\n\n", style=f"bold {FG}")
        rows = [("Rang", title, BLUE), ("XP", str(p.xp), YELLOW)]
        if nxt:
            rows.append(("Prochain", f"{nxt[1]} dans {nxt[0] - p.xp} XP", FG))
        rows += [("Missions", f"{len(p.completed_missions)}/{count_total_missions()}", GREEN),
                 ("Vrai shell", str(sum(1 for m in p.completed_missions if m in LABS)), CYAN),
                 ("Indices", str(p.hints_used), RED),
                 ("Série", f"{p.streak} j (record {p.best_streak})", ORANGE)]
        for k, v, c in rows:
            t.append(f"{k:<11}", style=MUTED)
            t.append(f"{v}\n", style=c)
        t.rstrip()
        return t

    def _activity(self):
        """Calendrier façon GitHub : 12 semaines, un carré par jour joué."""
        played = set(self.app.player.play_dates or [])
        today = date.today()
        start = today - timedelta(days=today.weekday() + 7 * 11)
        t = Text()
        for wd, label in enumerate(["L", "M", "M", "J", "V", "S", "D"]):
            t.append(f"{label} ", style=FAINT)
            for w in range(12):
                d = start + timedelta(days=w * 7 + wd)
                if d > today:
                    t.append("  ")
                elif d.isoformat() in played:
                    t.append("■ ", style=GREEN)
                else:
                    t.append("■ ", style="#24283b")
            t.append("\n")
        t.append(f"\n{len(played)} jour(s) de jeu", style=MUTED)
        return t

    def _achievements(self):
        p = self.app.player
        t = Text()
        got = sum(1 for a in ACHIEVEMENTS if a[0] in p.achievements)
        t.append(f"{got}/{len(ACHIEVEMENTS)} débloqués\n\n", style=f"bold {PURPLE}")
        for aid, label, desc, _c in ACHIEVEMENTS:
            if aid in p.achievements:
                t.append(f"{label}", style=f"bold {YELLOW}")
                t.append(f"  {desc}\n", style=MUTED)
            else:
                t.append(f"🔒 {desc}\n", style=FAINT)
        t.rstrip()
        return t

    def _tiers(self):
        p = self.app.player
        tiers = {}
        for cid in ALL_MISSIONS:
            for m in ALL_MISSIONS[cid]["missions"]:
                g, label = engine.difficulty(m)
                d = tiers.setdefault(label, [g, 0, 0])
                d[2] += 1
                d[1] += m["id"] in p.completed_missions
        t = Text()
        colors = {"Facile": GREEN, "Moyen": YELLOW, "Difficile": PURPLE, "Expert": RED}
        for label in ("Facile", "Moyen", "Difficile", "Expert"):
            g, done, total = tiers.get(label, ["", 0, 0])
            t.append(f"{g:<4}{label:<10}", style=colors[label])
            t.append_text(progress_cells(done, total, 14))
            t.append(f"  {done}/{total}\n", style=MUTED)
        t.rstrip()
        return t

    def _categories(self):
        p = self.app.player
        t = Text()
        for cid in ordered_categories():
            cat = ALL_MISSIONS[cid]
            ms = cat["missions"]
            done = sum(1 for m in ms if m["id"] in p.completed_missions)
            icon, name = split_icon(cat["title"])
            if cid not in p.unlocked_categories:
                t.append(f" 🔒  {name:<28}", style=FAINT)
                t.append("verrouillée\n", style=FAINT)
                continue
            t.append(f" {icon}  ", style=FG)
            t.append(f"{name:<28}", style=FG)
            t.append_text(progress_cells(done, len(ms), 24))
            t.append(f"  {done}/{len(ms)}\n", style=GREEN if done == len(ms) else MUTED)
        t.rstrip()
        return t


# ── Application ──────────────────────────────────────────────────────────
class HackQuestApp(App):
    TITLE = "HackQuest"
    CSS_PATH = os.path.join(HERE, "theme.tcss")
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, player, is_new, restored=False):
        super().__init__()
        self.player, self.is_new, self.restored = player, is_new, restored
        self.lab_state = None            # None = pas encore vérifié, True/False ensuite

    def on_mount(self):
        self.theme = "tokyo-night"
        self.push_screen(SplashScreen())
        self.check_docker()
        if self.restored:
            self.notify("Sauvegarde abîmée : progression restaurée depuis la copie de secours.",
                        severity="warning", timeout=8)

    @work(thread=True, exclusive=True, group="docker", exit_on_error=False)
    def check_docker(self):
        """Docker et l'image sont vérifiés une fois, en arrière-plan (appels lents)."""
        ok = sandbox.docker_available()
        self._docker_ok = ok
        self._image_ok = ok and sandbox.image_ready()

    def after_splash(self):
        self.switch_screen(NameScreen() if self.is_new else HomeScreen())

    # ── missions ──
    def open_mission(self, mission, queue=None, review=False):
        if mission is None:
            return
        if mission["id"] in LABS and getattr(self, "_docker_ok", None) is None:
            # la vérification de Docker (en arrière-plan) n'a pas fini : on attend un peu
            tries = getattr(self, "_wait_docker", 0)
            if tries < 50:
                self._wait_docker = tries + 1
                self.set_timer(0.1, lambda: self.open_mission(mission, queue, review))
                return
        self._wait_docker = 0
        if mission["id"] not in LABS or not getattr(self.player, "sandbox", True) or self.lab_state is False:
            self._push_mission(mission, False, queue, review)
            return
        if not getattr(self, "_docker_ok", None):
            if not getattr(self, "_warned", False):
                self.notify("Docker est indisponible : les missions 💻 se jouent en mode texte.",
                            title="Mode texte", severity="warning", timeout=6)
                self._warned = True
            self._push_mission(mission, False, queue, review)
            return
        if self._image_ok:
            self._push_mission(mission, True, queue, review)
            return
        from hqtui.modals import BuildModal

        def built(ok):
            self._image_ok = bool(ok)
            if not ok:
                self.lab_state = False
                self.notify("Mode texte pour cette session (réglable dans les paramètres).",
                            severity="warning")
            self._push_mission(mission, bool(ok), queue, review)
        self.push_screen(BuildModal(), built)

    def _push_mission(self, mission, use_lab, queue, review):
        from hqtui.mission import MissionScreen
        self.push_screen(MissionScreen(mission, use_lab, queue=queue, review=review))

    def mission_finished(self, screen, outcome):
        """Appelé par l'écran de mission. outcome : next, done, skip, abort."""
        queue, review, mission = screen.queue, screen.review, screen.mission
        self.pop_screen()
        if review:
            if outcome in ("next", "skip") and queue:
                self.open_mission(queue[0], queue=queue[1:], review=True)
            elif outcome != "abort" and not queue:
                self.notify("Révision terminée. 💪", title="Révision")
            return
        if outcome == "next":
            _, nxt = engine.next_mission(self.player, mission)
            if nxt:
                self.open_mission(nxt)

    def start_review(self):
        ids = self.player.tricky_missions()
        missions = [m for m in (get_mission_by_id(i) for i in ids) if m]
        if not missions:
            self.notify("Rien à réviser : les missions où tu te trompes ou prends des indices "
                        "apparaîtront ici.", title="Révision", timeout=6)
            return
        self.notify(f"{len(missions)} mission(s) à revoir, les plus coriaces d'abord.", title="Révision")
        self.open_mission(missions[0], queue=missions[1:], review=True)

    # ── fonctions du mode classique, le temps de leur exécution ──
    def run_classic(self, what):
        import hackquest as classic
        from core.game import run_pivot
        from core.campaign import play_campaign
        actions = {"campaign": lambda: play_campaign(self.player),
                   "pivot": lambda: run_pivot(self.player),
                   "guide": classic.show_cheatsheet,
                   "settings": lambda: classic.show_settings(self.player)}
        try:
            with self.suspend():
                os.system("clear")
                try:
                    actions[what]()
                except (KeyboardInterrupt, EOFError):
                    pass
                os.system("clear")       # rien de l'écran classique ne reste derrière l'interface
        except Exception as e:           # terminal qui ne sait pas suspendre (ex. tests)
            self.notify(f"Indisponible ici : {e}", severity="error")
        self.player.save()
        self.refresh_css()
