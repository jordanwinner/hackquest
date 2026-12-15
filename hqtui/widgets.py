"""Petits composants visuels partagés : palette, logo en dégradé, barre d'XP animée."""
from rich.text import Text
from textual.reactive import reactive
from textual.widgets import Static

# ── Palette Tokyonight (assortie au thème textual « tokyo-night » et à fzf) ──
BG, BG_DARK, BG_HL = "#1a1b26", "#16161e", "#292e42"
FG, MUTED, FAINT = "#c0caf5", "#565f89", "#414868"
BLUE, CYAN, PURPLE = "#7aa2f7", "#7dcfff", "#bb9af7"
GREEN, YELLOW, ORANGE, RED, TEAL = "#9ece6a", "#e0af68", "#ff9e64", "#f7768e", "#1abc9c"

LOGO = [
    "██╗  ██╗ █████╗  ██████╗██╗  ██╗ ██████╗ ██╗   ██╗███████╗███████╗████████╗",
    "██║  ██║██╔══██╗██╔════╝██║ ██╔╝██╔═══██╗██║   ██║██╔════╝██╔════╝╚══██╔══╝",
    "███████║███████║██║     █████╔╝ ██║   ██║██║   ██║█████╗  ███████╗   ██║   ",
    "██╔══██║██╔══██║██║     ██╔═██╗ ██║▄▄ ██║██║   ██║██╔══╝  ╚════██║   ██║   ",
    "██║  ██║██║  ██║╚██████╗██║  ██╗╚██████╔╝╚██████╔╝███████╗███████║   ██║   ",
    "╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝ ╚══▀▀╝  ╚═════╝ ╚══════╝╚══════╝   ╚═╝   ",
]


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def blend(a, b, t):
    """Couleur entre a et b (t de 0 à 1), en #rrggbb."""
    ra, ga, ba = _hex(a)
    rb, gb, bb = _hex(b)
    return "#{:02x}{:02x}{:02x}".format(round(ra + (rb - ra) * t), round(ga + (gb - ga) * t),
                                        round(ba + (bb - ba) * t))


def gradient_text(lines, start=CYAN, mid=BLUE, end=PURPLE, shift=0.0):
    """Texte en dégradé horizontal (cyan → bleu → violet). `shift` fait glisser le
    dégradé pour l'animer."""
    width = max(len(l) for l in lines) or 1
    out = Text()
    for li, line in enumerate(lines):
        for i, ch in enumerate(line):
            t = ((i / width) + shift) % 1.0
            t = t * 2 if t < 0.5 else (1 - t) * 2           # aller-retour : pas de saut de couleur
            color = blend(start, mid, t * 2) if t < 0.5 else blend(mid, end, (t - 0.5) * 2)
            out.append(ch, style=f"bold {color}")
        if li < len(lines) - 1:
            out.append("\n")
    return out


def xp_bar_text(value, width, frac_from=0.0):
    """Barre d'XP fine en dégradé (bleu → violet), fond discret."""
    width = max(4, width)
    filled = value * width
    full = int(filled)
    out = Text()
    for i in range(width):
        if i < full:
            out.append("━", style=blend(BLUE, PURPLE, i / max(1, width - 1)))
        elif i == full and filled - full > 0.5:
            out.append("╸", style=blend(BLUE, PURPLE, i / max(1, width - 1)))
        else:
            out.append("━", style=FAINT)
    return out


class XpBar(Static):
    """Barre d'XP qui glisse vers sa nouvelle valeur (easing), au lieu de sauter."""

    progress = reactive(0.0)

    def __init__(self, value=0.0, **kw):
        super().__init__(**kw)
        self._target = value
        self.set_reactive(XpBar.progress, value)

    def render(self):
        return xp_bar_text(self.progress, self.size.width or 20)

    def slide_to(self, value, duration=1.2):
        self._target = max(0.0, min(1.0, value))
        self.animate("progress", self._target, duration=duration, easing="out_cubic")


def progress_cells(done, total, width=10):
    """Mini-jauge pour les listes : ▰▰▰▱▱ verte."""
    if not total:
        return Text("─" * width, style=FAINT)
    n = round(done / total * width)
    t = Text()
    t.append("▰" * n, style=GREEN if done == total else TEAL)
    t.append("▱" * (width - n), style=FAINT)
    return t
