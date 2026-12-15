import os
import sys
import time

# ── Couleurs ANSI (toujours utilisées pour le fallback et l'inline) ─────
RED     = "\033[91m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"
BLUE    = "\033[94m"
MAGENTA = "\033[95m"
CYAN    = "\033[96m"
WHITE   = "\033[97m"
BOLD    = "\033[1m"
DIM     = "\033[2m"
RESET   = "\033[0m"

# ── Rendu enrichi avec « rich » si installé, sinon fallback ANSI ────────
#    Tout est optionnel : si rich n'est pas là, le jeu s'affiche comme avant.
try:
    from rich.console import Console
    from rich.theme import Theme
    from rich.panel import Panel
    from rich.text import Text
    from rich.table import Table
    from rich.rule import Rule
    from rich.markup import escape as _esc
    from rich import box as _rbox
    _THEME = Theme({
        "accent":  "#7aa2f7", "accent2": "#bb9af7", "ok":   "#9ece6a",
        "warn":    "#e0af68", "bad":     "#f7768e", "cyan": "#7dcfff",
        "muted":   "#565f89", "fg":      "#c0caf5",
    })
    console = Console(theme=_THEME, highlight=False)
    RICH = True
except Exception:
    console = None
    RICH = False

_ART = r"""
  ██╗  ██╗ █████╗  ██████╗██╗  ██╗ ██████╗ ██╗   ██╗███████╗███████╗████████╗
  ██║  ██║██╔══██╗██╔════╝██║ ██╔╝██╔═══██╗██║   ██║██╔════╝██╔════╝╚══██╔══╝
  ███████║███████║██║     █████╔╝ ██║   ██║██║   ██║█████╗  ███████╗   ██║
  ██╔══██║██╔══██║██║     ██╔═██╗ ██║▄▄ ██║██║   ██║██╔══╝  ╚════██║   ██║
  ██║  ██║██║  ██║╚██████╗██║  ██╗╚██████╔╝╚██████╔╝███████╗███████║   ██║
  ╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝ ╚══▀▀╝  ╚═════╝ ╚══════╝╚══════╝   ╚═╝"""


def clear():
    sys.stdout.write("\033[H\033[J")
    sys.stdout.flush()


def slow_print(text, delay=0.018):
    """Affiche le texte lettre par lettre pour l'effet narratif."""
    for char in text:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)
    print()


def banner():
    clear()
    if RICH:
        console.print(_ART, style="bold cyan")
        console.print("  Learn Linux & Cybersecurity by doing — Level up. Hack the world.",
                      style="muted")
        print()
        return
    print(f"""{CYAN}{BOLD}{_ART}
{RESET}{DIM}  Learn Linux & Cybersecurity by doing — Level up. Hack the world.{RESET}
""")


def header(subtitle=""):
    clear()
    if RICH:
        t = "⚡ HACKQUEST" + (f"   ·   {_esc(subtitle)}" if subtitle else "")
        console.print(Rule(f"[bold accent]{t}[/]", style="muted"))
        return
    sub = f"  {DIM}·{RESET}  {subtitle}" if subtitle else ""
    print(f"\n  {CYAN}{BOLD}⚡ HACKQUEST{RESET}{sub}")
    separator()


def separator(char="─", width=65, color=DIM):
    if RICH and char == "─":
        console.print(Rule(style="muted"))
        return
    print(f"{color}{char * width}{RESET}")


def box(title, content_lines, color=CYAN):
    if RICH:
        body = "\n".join(strip_ansi(l) for l in content_lines)
        console.print(Panel(body, title=f"[bold]{_esc(title)}[/]",
                            border_style="accent", box=_rbox.ROUNDED, padding=(0, 1)))
        return
    w = 63
    print(f"{color}┌{'─' * w}┐{RESET}")
    print(f"{color}│{RESET} {BOLD}{title}{RESET}{' ' * (w - len(title) - 1)}{color}│{RESET}")
    print(f"{color}├{'─' * w}┤{RESET}")
    for line in content_lines:
        clean = strip_ansi(line)
        pad = w - len(clean) - 1
        print(f"{color}│{RESET} {line}{' ' * max(0, pad)}{color}│{RESET}")
    print(f"{color}└{'─' * w}┘{RESET}")


def strip_ansi(text):
    import re
    return re.sub(r'\033\[[0-9;]*m', '', text)


def xp_bar(current_xp, next_xp, width=30, level_xp=0):
    """Progression dans le palier actuel (de level_xp à next_xp)."""
    if next_xp is None:
        bar = "█" * width
        return f"{GREEN}{bar}{RESET} MAX"
    ratio = (current_xp - level_xp) / (next_xp - level_xp)
    ratio = min(1, max(0, ratio))
    filled = int(ratio * width)
    bar = "█" * filled + "░" * (width - filled)
    return f"{GREEN}{bar}{RESET} {int(ratio * 100)}%"


def success(msg):
    if RICH:
        console.print(f"\n✅ {msg}", style="bold #9ece6a", markup=False)
        return
    print(f"\n{GREEN}{BOLD}✅ {msg}{RESET}")


def error(msg):
    if RICH:
        console.print(f"\n❌ {msg}", style="bold #f7768e", markup=False)
        return
    print(f"\n{RED}{BOLD}❌ {msg}{RESET}")


def info(msg):
    if RICH:
        console.print(f"\nℹ  {msg}", style="#7dcfff", markup=False)
        return
    print(f"\n{CYAN}ℹ  {msg}{RESET}")


def warning(msg):
    if RICH:
        console.print(f"\n⚠  {msg}", style="#e0af68", markup=False)
        return
    print(f"\n{YELLOW}⚠  {msg}{RESET}")


# ── Nouveaux rendus rich (avec repli) ───────────────────────────────────
def mission_panel(title, xp, story, objective, already_done=False,
                  difficulty=None, is_lab=False):
    """Briefing de mission en panneau rich. Renvoie True si rendu, False si
    rich absent (le code appelant affiche alors sa version texte)."""
    if not RICH:
        return False
    body = Text()
    body.append("📖  Histoire\n", style="bold #7dcfff")
    body.append("    " + str(story).replace("\n", "\n    ") + "\n\n", style="#c0caf5")
    body.append("🎯  Objectif\n", style="bold #e0af68")
    body.append("    " + str(objective), style="#c0caf5")
    sub = f"+{xp} XP"
    if difficulty:
        sub += f"   ·   {difficulty}"
    if is_lab:
        sub += "   ·   💻 vrai shell"
    console.print(Panel(body, title=f"[bold accent2]📌 {_esc(str(title))}[/]",
                        subtitle=f"[muted]{_esc(sub)}[/]", border_style="accent",
                        box=_rbox.ROUNDED, padding=(1, 2)))
    if already_done:
        info("Tu as déjà complété cette mission !")
    return True


def make_table(title=None, columns=None):
    """Crée une table rich (ou None si rich absent)."""
    if not RICH:
        return None
    t = Table(title=title, box=_rbox.SIMPLE_HEAD, title_style="bold #7aa2f7",
              header_style="bold #565f89", expand=False, pad_edge=False)
    for col in (columns or []):
        if isinstance(col, dict):
            t.add_column(**col)
        else:
            t.add_column(col)
    return t


def print_renderable(obj):
    if RICH:
        console.print(obj)


def _end_of_input():
    """Ctrl+D ou entrée fermée : plus rien ne pourra être lu, on quitte proprement."""
    msg = "  À bientôt ! Ta progression est sauvegardée."
    if RICH:
        console.print("\n" + msg + "\n", style="cyan")
    else:
        print(f"\n{CYAN}{msg}{RESET}\n")
    sys.exit(0)


def prompt(text=""):
    """Ctrl+C renvoie "quit" (retour au menu précédent), Ctrl+D quitte le jeu."""
    try:
        sep = " " if text and not text.endswith(" ") else ""
        return input(f"\n{MAGENTA}{BOLD}❯ {text}{sep}{RESET}").strip()
    except KeyboardInterrupt:
        print()
        return "quit"
    except EOFError:
        _end_of_input()


def press_enter():
    try:
        input(f"\n{DIM}[Appuie sur Entrée pour continuer...]{RESET}")
    except KeyboardInterrupt:
        pass
    except EOFError:
        _end_of_input()


def level_up_animation(new_title, new_icon):
    if RICH:
        txt = Text(justify="center")
        txt.append(f"{new_icon}  LEVEL UP !  {new_icon}\n", style="bold #e0af68")
        txt.append(f"Nouveau rang : {new_title}", style="bold #c0caf5")
        console.print(Panel(txt, border_style="#e0af68", box=_rbox.DOUBLE,
                            padding=(1, 4), expand=False))
        time.sleep(1.5)
        return
    w = 38
    title = f"Nouveau rang : {new_title}"
    print(f"{YELLOW}{BOLD}")
    print(f"  ╔{'═' * w}╗")
    print(f"  ║     {new_icon}  LEVEL UP !  {new_icon}{' ' * (w - 23)}║")
    print(f"  ║     {title}{' ' * max(1, w - 5 - len(title))}║")
    print(f"  ╚{'═' * w}╝")
    print(f"{RESET}", end="")
    time.sleep(1.5)


def mission_complete_animation(xp_gained):
    if RICH:
        txt = Text(justify="center")
        txt.append("✅  MISSION ACCOMPLIE !\n", style="bold #9ece6a")
        txt.append(f"+{xp_gained} XP", style="bold #e0af68")
        console.print(Panel(txt, border_style="#9ece6a", box=_rbox.ROUNDED,
                            padding=(1, 4), expand=False))
        time.sleep(1.2)
        return
    print(f"\n{GREEN}{BOLD}")
    print("  ┌─────────────────────────────┐")
    print("  │   ✅  MISSION ACCOMPLIE !   │")
    print(f"  │   +{xp_gained} XP gagné{' ' * (16 - len(str(xp_gained)))}│")
    print("  └─────────────────────────────┘")
    print(f"{RESET}")
    time.sleep(1.5)
