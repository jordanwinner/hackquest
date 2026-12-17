"""Écran de mission : briefing en haut, vrai terminal du labo au centre, saisie en bas.

Le shell Docker est bloquant (select sur un tube) : il tourne dans des workers
« thread », et chaque ligne de sortie revient à l'interface par call_from_thread.
Mêmes règles que le mode classique (core.engine, core.validate, core.sandbox).
"""
import threading

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Input, RichLog, Static

from core import engine, sandbox
from core.labs import LABS, WHERE
from core.registry import ALL_MISSIONS
from core.simulate import simulated_output
from core.validate import is_valid_answer, same_tool
from hqtui.widgets import BLUE, CYAN, FAINT, FG, GREEN, MUTED, ORANGE, PURPLE, RED, YELLOW

# Programmes plein écran ou qui attendent le clavier : le labo n'a pas de vrai
# terminal, on explique plutôt que de laisser une erreur obscure.
_EDIT = "pas d'éditeur ici : écris avec `echo 'texte' > fichier` ou `cat > fichier << EOF`."
_TOP = "pas d'affichage plein écran ici : essaie `top -b -n 1` ou `ps aux`."
_PY = "pas de console interactive ici : lance `python3 -c '...'` ou `python3 script.py`."
INTERACTIVE = {"top": _TOP, "htop": _TOP, "vim": _EDIT, "vi": _EDIT, "nano": _EDIT,
               "python3": _PY, "python": _PY, "less": None, "more": None,
               "bash": "tu es déjà dans bash : pas besoin d'en ouvrir un autre.",
               "sh": "tu es déjà dans un shell : pas besoin d'en ouvrir un autre."}


def interactive_tip(cmd):
    parts = cmd.split()
    if not parts or parts[0] not in INTERACTIVE or INTERACTIVE[parts[0]] is None:
        return None
    if parts[0] == "top" and "-b" in parts:
        return None
    if parts[0] in ("python3", "python", "bash", "sh") and len(parts) > 1:
        return None
    return INTERACTIVE[parts[0]]


class HistoryInput(Input):
    """Champ de commande avec historique (↑/↓), comme un vrai shell."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.history, self._pos = [], 0

    def remember(self, line):
        if line and (not self.history or self.history[-1] != line):
            self.history.append(line)
        self._pos = len(self.history)

    def key_up(self):
        if self.history and self._pos > 0:
            self._pos -= 1
            self.value = self.history[self._pos]
            self.cursor_position = len(self.value)

    def key_down(self):
        if self._pos < len(self.history) - 1:
            self._pos += 1
            self.value = self.history[self._pos]
        else:
            self._pos = len(self.history)
            self.value = ""
        self.cursor_position = len(self.value)


class MissionScreen(Screen):
    # Ctrl d'abord : sur beaucoup de portables, F1-F5 sont les touches son/lumière
    BINDINGS = [
        Binding("ctrl+t,f1", "hint", "Indice −5"),
        Binding("ctrl+o,f2", "objective", "Objectif"),
        Binding("ctrl+s,f3", "solution", "Solution −15"),
        Binding("ctrl+r,f5", "reset_lab", "Labo neuf"),
        Binding("ctrl+c", "interrupt", "Stop", priority=True),
        Binding("ctrl+l", "clear_log", "Effacer", show=False),
        Binding("escape", "leave", "Quitter"),
    ]

    def __init__(self, mission, use_lab, queue=None, review=False):
        super().__init__()
        self.mission = mission
        self.spec = LABS.get(mission["id"]) if use_lab else None
        self.queue = list(queue or [])        # révision : missions suivantes à enchaîner
        self.review = review
        self.cat_id = engine.category_of(mission["id"])
        self.flag = engine.mission_flag(self.spec) if self.spec else None
        self.require_flag = engine.requires_flag(mission, self.spec) if self.spec else False
        self.lab = None
        self.busy = False
        self.pending = ""                     # commande sur plusieurs lignes (incomplete)
        self.hint_index = 0
        self.closed = False

    # ── construction ─────────────────────────────────────────────────────
    def compose(self) -> ComposeResult:
        m = self.mission
        glyph, dlabel = engine.difficulty(m)
        cat_title = ALL_MISSIONS.get(self.cat_id, {}).get("title", "")
        crumbs = Text()
        crumbs.append("  ← Échap  ", style=MUTED)
        crumbs.append(cat_title, style=MUTED)
        crumbs.append("  ›  ", style=FAINT)
        crumbs.append(m["title"], style=f"bold {FG}")
        tags = Text()
        tags.append(f" {glyph} {dlabel} ", style=f"bold {YELLOW} on #2a2a37")
        tags.append("  ")
        tags.append(f" +{m['xp']} XP ", style=f"bold {GREEN} on #233024")
        tags.append("  ")
        if self.spec:
            tags.append(" 💻 vrai shell ", style=f"bold {CYAN} on #1f2a3a")
        else:
            tags.append(" ✎ mode texte ", style=f"bold {PURPLE} on #2a2440")
        if m["id"] in self.app.player.completed_missions:
            tags.append("  ")
            tags.append(" ✓ déjà réussie ", style=f"{MUTED} on #24283b")
        tags.append("  ")
        with Horizontal(id="m-top"):
            yield Static(crumbs, id="m-crumbs")
            yield Static(tags, id="m-tags")
        with Vertical(id="m-brief"):
            yield Static(self._brief_text(), id="m-brief-text")
        log = RichLog(id="term", wrap=True, markup=False, highlight=False, max_lines=3000)
        log.border_title = "hacker@srv-target" if self.spec else "validation"
        yield log
        with Horizontal(id="m-input-row"):
            yield Static(self._prompt_text(), id="m-prompt")
            yield HistoryInput(id="m-input", placeholder="tape une commande…")
        yield Footer()

    def _brief_text(self):
        m = self.mission
        t = Text()
        t.append("📖  ", style=CYAN)
        t.append(m["story"].strip() + "\n", style=FG)
        t.append("🎯  ", style=YELLOW)
        t.append(m["objective"], style=f"bold {YELLOW}")
        if self.spec and m["id"] in WHERE:
            t.append("\n📂  ", style=BLUE)
            t.append(WHERE[m["id"]], style=CYAN)
        if self.flag:
            t.append("\n🚩  ", style=RED)
            t.append("Trouve le flag puis tape-le directement pour valider (FLAG{…}).", style=MUTED)
        return t

    def _prompt_text(self):
        if self.pending:
            return Text("> ", style=f"bold {MUTED}")
        if not self.spec:
            return Text("❯ ", style=f"bold {PURPLE}")
        host = self.spec.get("prompt_host", "srv-target")
        path = self.lab.prompt_path() if self.lab else "~"
        t = Text()
        t.append(f"hacker@{host}", style=f"bold {GREEN}")
        t.append(":", style=FG)
        t.append(path, style=f"bold {BLUE}")
        t.append("$ ", style=FG)
        return t

    def _refresh_prompt(self):
        self.query_one("#m-prompt", Static).update(self._prompt_text())

    @property
    def term(self) -> RichLog:
        return self.query_one("#term", RichLog)

    def say(self, text, style=MUTED):
        """Message du jeu dans le terminal (distinct de la sortie du shell)."""
        self.term.write(Text(text, style=style))

    def on_mount(self):
        inp = self.query_one("#m-input", HistoryInput)
        if self.spec:
            inp.disabled = True
            self.say("⚙  Démarrage du labo…  conteneur isolé, sans réseau, détruit à la fin.", MUTED)
            self.start_lab()
        else:
            self.say("✎  Mode texte : ta commande est vérifiée, pas exécutée.", MUTED)
            self.say("   Ctrl+T indice (−5 XP) · Ctrl+S solution (−15 XP) · Échap pour revenir.", FAINT)
            inp.focus()

    # ── cycle de vie du labo (threads) ──────────────────────────────────
    @work(thread=True, exclusive=True, group="lab", exit_on_error=False)
    def start_lab(self):
        cols = max(40, self.term.size.width - 4)
        lab = sandbox.Lab(self.spec, on_line=self._line_from_thread, columns=cols)
        try:
            sandbox.cleanup_stale()
            lab.start()
        except Exception as e:                       # Docker capricieux : on bascule en mode texte
            self.app.call_from_thread(self._lab_failed, str(e))
            return
        if self.closed:                              # l'écran a été quitté pendant le démarrage
            lab.close()
            return
        self.lab = lab
        self.app.call_from_thread(self._lab_ready)

    @property
    def gone(self):
        """L'écran a été quitté : les retours tardifs des threads sont ignorés."""
        return self.closed or not self.is_mounted

    def _lab_ready(self):
        if self.gone:
            return
        self.say("💻 Connecté à srv-target — casse tout si tu veux, Ctrl+R remet le labo à neuf.", GREEN)
        self.say("   Ctrl+T indice · Ctrl+O objectif · Ctrl+S solution · Ctrl+R labo neuf · Échap retour", FAINT)
        self.term.write(Text(""))
        inp = self.query_one("#m-input", HistoryInput)
        inp.disabled = False
        inp.focus()
        self._refresh_prompt()

    def _lab_failed(self, why):
        if self.gone:
            return
        self.spec = None
        self.term.border_title = "validation"
        self.say(f"⚠  Le labo n'a pas pu démarrer ({why[:120]}). On passe en mode texte.", ORANGE)
        inp = self.query_one("#m-input", HistoryInput)
        inp.disabled = False
        inp.focus()
        self._refresh_prompt()

    def _line_from_thread(self, line):
        if not self.gone:
            self.app.call_from_thread(self._write_line, line)

    def _write_line(self, line):
        if not self.gone:
            self.term.write(Text.from_ansi(line))

    def _close_lab(self):
        self.closed = True
        lab, self.lab = self.lab, None
        if not lab:
            return
        busy = self.busy

        def shutdown():
            # une commande tourne encore : on l'arrête d'abord, puis on laisse au
            # thread de la commande un instant pour rendre la main avant docker rm -f
            if busy:
                try:
                    lab.interrupt()
                except Exception:
                    pass
                import time
                time.sleep(0.5)
            lab.close()
        threading.Thread(target=shutdown, daemon=False).start()   # docker rm -f : ~1 s, hors UI

    def on_unmount(self):
        self._close_lab()

    # ── saisie ───────────────────────────────────────────────────────────
    @on(Input.Submitted, "#m-input")
    def submitted(self, event):
        inp = self.query_one("#m-input", HistoryInput)
        raw = event.value
        inp.value = ""
        if self.busy:
            self.app.notify("Une commande tourne encore — Ctrl+C pour l'arrêter.", severity="warning")
            inp.value = raw
            return
        continued = bool(self.pending)
        self._echo(raw, continued)
        if continued:                               # suite d'une commande sur plusieurs lignes
            raw = self.pending + "\n" + raw
            self.pending = ""
        if self.spec and raw.strip() and sandbox.incomplete(raw):
            self.pending = raw
            self._refresh_prompt()
            return
        self._refresh_prompt()
        line = raw.strip()
        if not line:
            return
        inp.remember(line)
        self.handle(line)

    def _echo(self, typed, continued):
        t = Text("> ", style=MUTED) if continued else self._prompt_text()
        t.append(typed, style=f"bold {FG}")
        self.term.write(t)

    def handle(self, line):
        word = line.lower()
        if word in ("back", "retour", "quit", "q", "exit") and (not self.spec or word != "exit"):
            self.action_leave()
            return
        if word in ("skip", "passer"):
            self.app.notify("Mission passée.", severity="warning")
            self._finish("skip")
            return
        if word == "hint":
            self.action_hint()
            return
        if word in ("objectif", "obj"):
            self.action_objective()
            return
        if word in ("solution", "sol"):
            self.action_solution()
            return
        if word in ("aide", "help"):
            self.say("hint (−5 XP) · objectif · solution (−15 XP) · reset · clear · skip · back", FAINT)
            return
        if word == "clear":
            self.action_clear_log()
            return

        if self.flag:
            verdict = engine.flag_submission(line, self.flag)
            if verdict == "ok":
                self.say("🚩 Flag correct !", f"bold {GREEN}")
                self._success()
                return
            if verdict == "ko":
                self.say("🚩 Mauvais flag. Relis la sortie de ta commande.", RED)
                engine.record_fail(self.app.player, self.mission)
                return

        if self.spec:
            if word == "reset":
                self.action_reset_lab()
                return
            tip = interactive_tip(line)
            if tip:
                self.say(f"↳ {tip}", YELLOW)
                return
            self.busy = True
            self.query_one("#m-input", HistoryInput).placeholder = "commande en cours… (Ctrl+C pour l'arrêter)"
            self.run_command(line)
        else:
            self._check_text(line)

    # ── mode texte ───────────────────────────────────────────────────────
    def _check_text(self, line):
        if is_valid_answer(line, self.mission):
            sample = simulated_output(line)
            if sample:
                self.term.write(Text.from_ansi(sample))
            self._success()
        else:
            engine.record_fail(self.app.player, self.mission)
            if same_tool(line, self.mission):
                self.say("↳ Bonne piste, mais il manque une option ou un argument. Ctrl+O objectif · Ctrl+T indice.", YELLOW)
            else:
                self.say("✗ Ce n'est pas tout à fait ça… Ctrl+T pour un indice.", RED)

    # ── vrai shell ───────────────────────────────────────────────────────
    @work(thread=True, group="cmd", exit_on_error=False)
    def run_command(self, line):
        lab = self.lab
        if lab is None:
            self.app.call_from_thread(self._command_done, None)
            return
        try:
            code, output, interrupted = lab.run(line)
            right = is_valid_answer(line, self.mission)
            achieved = right and lab.check(output, code)   # check() peut relancer le shell : ici, dans le thread
            verdict = {"interrupted": interrupted, "right": right, "achieved": achieved,
                       "same_tool": (not right) and same_tool(line, self.mission)}
        except Exception as e:                       # labo fermé pendant la commande, shell mort…
            verdict = {"error": str(e) or type(e).__name__}
        if not self.gone:
            self.app.call_from_thread(self._command_done, verdict)

    def _command_done(self, v):
        self.busy = False
        if self.gone:
            return
        inp = self.query_one("#m-input", HistoryInput)
        inp.placeholder = "tape une commande…"
        self._refresh_prompt()
        if not v or self.closed:
            return
        if "error" in v:
            self.say(f"⚠  {v['error']} — Ctrl+R pour remettre le labo à neuf.", ORANGE)
            return
        if v["interrupted"] == "ctrl-c":
            self.say("⏹  Commande arrêtée (Ctrl+C).", MUTED)
        elif v["interrupted"]:
            self.say(f"⏱  Commande arrêtée après {self.lab.timeout if self.lab else 10} s "
                     "(dans un vrai terminal, Ctrl+C l'arrête).", MUTED)
        if v["achieved"]:
            if self.require_flag:
                self.say("✅ Commande réussie — le flag est dans la sortie. Tape-le pour valider.", GREEN)
            else:
                self._success()
        elif v["right"]:
            self.say("↳ Bonne commande, mais l'objectif n'est pas encore atteint "
                     "(mauvais fichier ? mauvais dossier ?). Ctrl+O objectif · Ctrl+T indice.", YELLOW)
        elif v["same_tool"]:
            self.say("↳ Bonne piste, mais il manque une option ou un argument. Ctrl+O objectif · Ctrl+T indice.", YELLOW)

    # ── actions ──────────────────────────────────────────────────────────
    def action_hint(self):
        text, self.hint_index, total = engine.use_hint(self.app.player, self.mission, self.hint_index)
        if text is None:
            self.say("💡 Plus d'indice pour cette mission." if total else "💡 Pas d'indice pour cette mission.", MUTED)
            return
        t = Text()
        t.append(f"💡 Indice {self.hint_index}/{total}  ", style=f"bold {YELLOW}")
        t.append(text, style=FG)
        t.append("   −5 XP", style=FAINT)
        self.term.write(t)

    def action_objective(self):
        self.term.write(Text(""))
        self.term.write(self._brief_text())
        self.term.write(Text(""))

    def action_solution(self):
        text = engine.reveal_solution(self.app.player, self.mission)
        if not text:
            self.say("Pas de commande unique à révéler pour cette mission.", MUTED)
            return
        from rich.syntax import Syntax
        from rich.panel import Panel
        self.term.write(Panel(Syntax(text, "bash", theme="monokai", background_color="#1f2335"),
                              title="[bold]solution[/]  [dim]−15 XP[/]", title_align="left",
                              border_style=ORANGE, expand=False))

    def action_reset_lab(self):
        if not self.spec or not self.lab or self.busy:
            return
        self.say("⚙  Labo remis à neuf…", MUTED)
        self.query_one("#m-input", HistoryInput).disabled = True
        self.reset_lab()

    @work(thread=True, exclusive=True, group="lab", exit_on_error=False)
    def reset_lab(self):
        try:
            self.lab.reset()
        except Exception as e:
            self.app.call_from_thread(self._lab_failed, str(e))
            return
        self.app.call_from_thread(self._lab_ready)

    def action_interrupt(self):
        if self.pending:
            self.pending = ""
            self.say("^C", MUTED)
            self._refresh_prompt()
            return
        if self.busy and self.lab:
            self._interrupt()
        else:
            self.query_one("#m-input", HistoryInput).value = ""

    @work(thread=True, group="interrupt", exit_on_error=False)
    def _interrupt(self):
        if self.lab:
            self.lab.interrupt()

    def action_clear_log(self):
        self.term.clear()

    def action_leave(self):
        self._finish("abort")

    # ── fin de mission ───────────────────────────────────────────────────
    def _success(self):
        res = engine.complete(self.app.player, self.mission)
        if self.review:
            self.app.player.attempts.pop(self.mission["id"], None)   # maîtrisée : sort de la révision
            self.app.player.save()
        from hqtui.modals import CompleteModal
        nxt = None
        if self.queue:
            nxt = self.queue[0]
        elif not self.review:
            _, nxt = engine.next_mission(self.app.player, self.mission)
        self.app.push_screen(CompleteModal(self.mission, res, nxt, review=self.review),
                             self._after_complete)

    def _after_complete(self, choice):
        self._finish("next" if choice == "next" else "done")

    def _finish(self, outcome):
        """Quitte l'écran ; l'app décide de la suite (mission suivante, retour à la carte)."""
        self._close_lab()
        self.app.mission_finished(self, outcome)
