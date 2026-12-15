"""
Rendus visuels avancés pour HackQuest (tous optionnels, tous gracieux) :
  • chafa  → affiche de vraies images dans le terminal (badges de succès)
  • Pillow → génère les images de badge à la volée
  • bat    → affiche du code/commandes avec coloration syntaxique
  • delta  → jolis diffs

Si un outil manque, la fonction concernée ne fait rien de cassant : le reste
du jeu (rich/ANSI) continue normalement.
"""
import os
import shutil
import subprocess
import tempfile

CACHE = os.path.join(tempfile.gettempdir(), f"hackquest-badges-{os.getuid()}")

# Palette Tokyonight pour les badges (RGB)
_COLORS = {
    "or":     (224, 175, 104),
    "vert":   (158, 206, 106),
    "violet": (187, 154, 247),
    "bleu":   (122, 162, 247),
    "rouge":  (247, 118, 142),
    "cyan":   (125, 207, 255),
}


def _which(name):
    return shutil.which(name)


def chafa_available():
    return _which("chafa") is not None


def _bat_bin():
    return _which("bat") or _which("batcat")


def bat_available():
    return _bat_bin() is not None


def delta_available():
    return _which("delta") is not None


def _pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont  # noqa
        return True
    except Exception:
        return False


# ── Images de badge (Pillow + chafa) ────────────────────────────────────
def _font(size):
    from PIL import ImageFont
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_badge(text, color="or"):
    """Génère (et met en cache) un PNG de badge rond. Renvoie le chemin ou None."""
    if not _pillow():
        return None
    from PIL import Image, ImageDraw
    os.makedirs(CACHE, exist_ok=True)
    safe = "".join(c for c in text if c.isalnum())[:24] or "badge"
    path = os.path.join(CACHE, f"{safe}_{color}.png")
    if os.path.exists(path):
        return path
    rgb = _COLORS.get(color, _COLORS["or"])
    W = H = 240
    img = Image.new("RGBA", (W, H), (26, 27, 38, 0))  # fond Tokyonight transparent
    d = ImageDraw.Draw(img)
    # médaille : deux disques concentriques
    d.ellipse([10, 10, W - 10, H - 10], fill=(22, 22, 30, 255), outline=rgb, width=8)
    d.ellipse([34, 34, W - 34, H - 34], outline=rgb, width=4)
    # étoile centrale
    d.text((W // 2, 74), "★", font=_font(64), fill=rgb, anchor="mm")
    # libellé sur deux lignes max
    words = text.upper().split()
    lines, cur = [], ""
    for w in words:
        if len(cur + " " + w) <= 12:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:2]
    f = _font(26)
    y = 150
    for ln in lines:
        d.text((W // 2, y), ln, font=f, fill=(192, 202, 245, 255), anchor="mm")
        y += 30
    img.save(path)
    return path


def render_image(path, size="34x17"):
    """Affiche une image dans le terminal via chafa. Renvoie True si affichée."""
    if not path or not os.path.exists(path) or not chafa_available():
        return False
    try:
        subprocess.run(["chafa", "--size", size, "--symbols", "block+border+space",
                        path], check=False)
        return True
    except Exception:
        return False


def show_badge(label, color="or", indent="   "):
    """Affiche le badge d'un succès en vraie image (chafa). Silencieux si indispo."""
    path = make_badge(label, color)
    return render_image(path, size="30x15")


# ── Code coloré (bat) ───────────────────────────────────────────────────
def show_code(code, lang="bash", title=None):
    """Affiche du code/commande avec coloration via bat. Fallback : print brut.
    Renvoie True si bat a été utilisé."""
    bat = _bat_bin()
    if not bat:
        if title:
            print(f"  {title}")
        print("    " + code.replace("\n", "\n    "))
        return False
    args = [bat, "--language", lang, "--style", "numbers,grid",
            "--paging", "never", "--color", "always"]
    if title:
        args += ["--file-name", title]
    try:
        subprocess.run(args, input=code, text=True, check=False)
        return True
    except Exception:
        print("    " + code)
        return False


# ── Diff coloré (delta) ─────────────────────────────────────────────────
def show_diff(expected, got, label_a="attendu", label_b="le tien"):
    """Affiche un diff coloré entre deux textes via delta. Fallback : simple."""
    import difflib
    diff = "".join(difflib.unified_diff(
        (expected + "\n").splitlines(keepends=True),
        (got + "\n").splitlines(keepends=True),
        fromfile=label_a, tofile=label_b))
    if not diff:
        return
    if delta_available():
        try:
            subprocess.run(["delta", "--paging", "never"], input=diff, text=True, check=False)
            return
        except Exception:
            pass
    print(diff)
