#!/usr/bin/env python3
"""
Dashboard TUI de HackQuest (textual) — lecture seule.
Affiche le profil, les succès et la progression par catégorie dans une vraie
interface terminal (navigable, redimensionnable).

Lancement :  python3 tui.py       (ou depuis le menu du jeu : touche T)
Optionnel : si textual n'est pas installé, le jeu continue sans ce dashboard.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from textual.app import App, ComposeResult
    from textual.widgets import Header, Footer, Static, DataTable
    from textual.containers import Horizontal
    from rich.panel import Panel
    from rich.text import Text
    TEXTUAL = True
except Exception:
    TEXTUAL = False

from core.player import Player, ACHIEVEMENTS
from core.registry import ALL_MISSIONS, count_total_missions


def _load_player():
    p = Player()
    try:
        p.load()
    except Exception:
        pass
    return p


def _stats_panel(p):
    cur, nxt = p.get_level_info()
    _, title, icon = cur
    t = Text()
    t.append(f"{icon}  {p.name}\n\n", style="bold #7aa2f7")
    t.append("Rang     : ", style="#565f89"); t.append(f"{title}\n")
    t.append("XP       : ", style="#565f89"); t.append(f"{p.xp}\n", style="#e0af68")
    if nxt:
        t.append("Prochain : ", style="#565f89")
        t.append(f"{nxt[1]} (dans {nxt[0] - p.xp} XP)\n", style="#c0caf5")
    t.append("Missions : ", style="#565f89")
    t.append(f"{len(p.completed_missions)}/{count_total_missions()}\n", style="#9ece6a")
    t.append("Série    : ", style="#565f89")
    fire = " 🔥" if p.streak >= 3 else ""
    t.append(f"{p.streak} jour(s){fire}  (record {p.best_streak})\n", style="#f7768e")
    return Panel(t, title="[bold]Profil[/]", border_style="#7aa2f7", padding=(1, 2))


def _ach_panel(p):
    t = Text()
    unlocked = sum(1 for a in ACHIEVEMENTS if a[0] in p.achievements)
    t.append(f"{unlocked}/{len(ACHIEVEMENTS)} débloqués\n\n", style="bold #bb9af7")
    for aid, label, desc, _c in ACHIEVEMENTS:
        if aid in p.achievements:
            t.append(f"{label}  ", style="#9ece6a")
            t.append(f"{desc}\n", style="#565f89")
        else:
            t.append(f"🔒 {desc}\n", style="#414868")
    return Panel(t, title="[bold]Succès[/]", border_style="#bb9af7", padding=(1, 2))


if TEXTUAL:
    class Dashboard(App):
        TITLE = "HackQuest — Dashboard"
        CSS = """
        Screen { background: #1a1b26; color: #c0caf5; }
        #top { height: auto; }
        #top Static { width: 1fr; }
        DataTable { height: 1fr; background: #16161e; }
        """
        BINDINGS = [("q", "quit", "Quitter"), ("escape", "quit", "Quitter")]

        def compose(self) -> ComposeResult:
            self.p = _load_player()
            yield Header(show_clock=True)
            with Horizontal(id="top"):
                yield Static(_stats_panel(self.p))
                yield Static(_ach_panel(self.p))
            yield DataTable(id="cats", zebra_stripes=True, cursor_type="row")
            yield Footer()

        def on_mount(self):
            dt = self.query_one("#cats", DataTable)
            dt.add_columns("Catégorie", "Progression", "Score")
            for cid, cd in ALL_MISSIONS.items():
                total = len(cd["missions"])
                done = sum(1 for m in cd["missions"] if m["id"] in self.p.completed_missions)
                if cid in self.p.unlocked_categories:
                    filled = int((done / total) * 20) if total else 0
                    bar = Text("█" * filled, style="#9ece6a") + Text("░" * (20 - filled), style="#414868")
                    dt.add_row(Text(cd["title"], style="#c0caf5"), bar,
                               Text(f"{done}/{total}", style="#e0af68"))
                else:
                    dt.add_row(Text(f"🔒 {cd['title']}", style="#565f89"),
                               Text("verrouillé", style="#565f89"), Text(""))


def main():
    if not TEXTUAL:
        print("\n  Le dashboard TUI a besoin de « textual » (optionnel).")
        print("  Installe-le :  pip install --user --break-system-packages textual")
        print("           ou :  sudo apt install python3-textual")
        print("  Le jeu fonctionne très bien sans — c'est juste un bonus.\n")
        return
    Dashboard().run()


if __name__ == "__main__":
    main()
