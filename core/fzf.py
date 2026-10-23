"""
Sélecteur flou (fzf) pour HackQuest — recherche instantanée parmi les missions,
avec aperçu à droite, tri des non-faites en premier, difficulté, filtre par Tab
(toutes / à faire / réussies / 💻 labos) et teasers des catégories verrouillées.

Dégradé propre : si fzf n'est pas installé, le jeu garde son menu classique.
Ce fichier sert aussi d'outil interne appelé par fzf :
  python3 core/fzf.py preview <id>      → l'aperçu d'une mission (volet droit)
  python3 core/fzf.py next <statefile>  → avance le filtre et réémet la liste (Tab)
"""
import os
import sys
import subprocess
import tempfile
from shutil import which

R = "\033[0m"

# Thème Tokyonight (assorti au reste)
_FZF_COLOR = ("fg:#c0caf5,bg:-1,hl:#7aa2f7,fg+:#ffffff,bg+:#283457,hl+:#bb9af7,"
              "prompt:#7dcfff,pointer:#f7768e,marker:#9ece6a,header:#565f89,"
              "info:#565f89,border:#414868,spinner:#bb9af7")

# Modes de filtre, dans l'ordre où Tab les fait défiler
_MODES = ["all", "todo", "done", "lab"]
_MODE_LABEL = {"all": "toutes", "todo": "à faire",
               "done": "réussies", "lab": "💻 labos (vrai shell)"}


def fzf_available():
    return which("fzf") is not None


def _statefile():
    return os.path.join(tempfile.gettempdir(), f"hackquest-fzf-{os.getuid()}.mode")


def _read_mode(sf):
    try:
        with open(sf) as f:
            m = f.read().strip()
        return m if m in _MODES else "all"
    except OSError:
        return "all"


def _write_mode(mode, sf):
    try:
        with open(sf, "w") as f:
            f.write(mode)
    except OSError:
        pass


def mission_difficulty(m):
    """Difficulté dérivée de l'XP. Renvoie (glyphe, label, couleur_ansi)."""
    xp = m.get("xp", 0)
    if xp <= 10:
        return ("★", "Facile", "\033[32m")
    if xp <= 20:
        return ("★★", "Moyen", "\033[33m")
    if xp <= 40:
        return ("★★★", "Difficile", "\033[35m")
    return ("☠", "Expert", "\033[31m")


def _cat_title(mid):
    from core.registry import ALL_MISSIONS
    for cdata in ALL_MISSIONS.values():
        if any(m["id"] == mid for m in cdata["missions"]):
            return cdata["title"]
    return ""


def _lines_for(player, mode):
    """Lignes fzf pour un mode de filtre donné.
    La 1re ligne est un en-tête non sélectionnable (--header-lines 1)."""
    from core.registry import ALL_MISSIONS
    from core.labs import LABS
    unlocked = getattr(player, "unlocked_categories", [])
    completed = getattr(player, "completed_missions", [])

    rows = []  # (done, id, display)
    for cat_id, cat_data in ALL_MISSIONS.items():
        if cat_id not in unlocked:
            continue
        for m in cat_data["missions"]:
            done = m["id"] in completed
            is_lab = m["id"] in LABS
            if mode == "todo" and done:
                continue
            if mode == "done" and not done:
                continue
            if mode == "lab" and not is_lab:
                continue
            st = "\033[32m✅\033[0m" if done else "\033[33m○\033[0m"
            lab = "\033[36m💻\033[0m" if is_lab else "\033[2m··\033[0m"
            g, _lbl, dcol = mission_difficulty(m)
            diff = f"{dcol}{g:<3}{R}"
            cat = f"\033[2m·{cat_data['title']}·{R}"
            title = f"\033[2m{m['title']}{R}" if done else f"\033[1m{m['title']}{R}"
            display = f"{st} {lab} {diff} {title}   {cat}   \033[33m+{m['xp']}xp{R}"
            rows.append((done, m["id"], display))

    # les non-faites d'abord (tri stable : garde l'ordre des catégories sinon)
    rows.sort(key=lambda r: r[0])
    lines = [f"{mid}\t{disp}" for _done, mid, disp in rows]

    # teasers des catégories verrouillées (seulement en vue d'ensemble)
    if mode == "all":
        from core.registry import unlock_hint
        for cat_id, cat_data in ALL_MISSIONS.items():
            if cat_id in unlocked:
                continue
            disp = f"\033[2m🔒 {cat_data['title']}  —  verrouillée (⏎ pour voir comment débloquer){R}"
            lines.append(f"__locked__{cat_id}\t{disp}")

    header_msg = (f"\033[2mFiltre :{R} \033[1m{_MODE_LABEL[mode]}{R}   "
                  f"\033[2m{len(rows)} mission(s)  ·  Tab pour changer de filtre{R}")
    return [f"__header__\t{header_msg}"] + lines


def fuzzy_pick_mission(player, prompt_label="Mission"):
    """Ouvre fzf sur les missions débloquées. Renvoie la mission choisie ou None."""
    from core.registry import get_mission_by_id
    if not fzf_available():
        return None

    here = os.path.abspath(__file__)
    sf = _statefile()
    mode = "all"
    _write_mode(mode, sf)

    while True:
        lines = _lines_for(player, mode)
        args = [
            "fzf", "--ansi", "--delimiter", "\t", "--with-nth", "2..",
            "--header-lines", "1",
            "--prompt", f"{prompt_label} ❯ ", "--pointer", "▶", "--marker", "✓",
            "--height", "95%", "--layout", "reverse", "--border", "rounded",
            "--info", "inline", "--cycle",
            "--preview", f"python3 {here} preview {{1}}",
            "--preview-window", "right:52%:wrap:border-left",
            "--bind", f"tab:reload(python3 {here} next {sf})",
            "--header", "⏎ jouer   ·   Tab filtrer   ·   ⎋ revenir",
            "--color", _FZF_COLOR,
        ]
        try:
            # stdout seul est capturé (la sélection) ; stderr reste au terminal :
            # en mode --height, fzf y dessine son interface. Le capturer rendait
            # l'écran vide et le programme gelé (fzf attendait les touches).
            r = subprocess.run(args, input="\n".join(lines), text=True,
                               stdout=subprocess.PIPE)
        except Exception:
            return None
        out = r.stdout.strip()
        if r.returncode != 0 or not out:
            return None
        mid = out.split("\t", 1)[0].strip()

        if mid.startswith("__locked__"):
            _show_locked(mid[len("__locked__"):])
            mode = _read_mode(sf)        # on rouvre dans le filtre courant
            continue
        if mid.startswith("__header__"):
            mode = _read_mode(sf)
            continue
        return get_mission_by_id(mid)


def fuzzy_cheatsheet(entries):
    """Recherche floue dans le cheatsheet.
    entries : liste de (commande, description, section). Boucle jusqu'à ⎋.
    Renvoie True si fzf a bien été lancé (sinon le menu classique prend le relais)."""
    if not fzf_available():
        return False
    lines = []
    for cmd, desc, section in entries:
        disp = f"\033[32m{cmd}{R}   \033[2m{desc}  ·{section}·{R}"
        lines.append(f"{cmd}\t{disp}")   # champ 1 = commande brute
    args = [
        "fzf", "--ansi", "--delimiter", "\t", "--with-nth", "2..",
        "--prompt", "Cheatsheet ❯ ", "--pointer", "▶",
        "--height", "95%", "--layout", "reverse", "--border", "rounded",
        "--info", "inline", "--cycle",
        "--header", "tape pour chercher une commande   ·   ⏎ l'afficher en grand   ·   ⎋ revenir",
        "--color", _FZF_COLOR,
    ]
    while True:
        try:
            r = subprocess.run(args, input="\n".join(lines), text=True,
                               stdout=subprocess.PIPE)
        except Exception:
            return True
        out = r.stdout.strip()
        if r.returncode != 0 or not out:
            return True
        cmd = out.split("\t", 1)[0]
        print(f"\n  \033[1m\033[32m{cmd}{R}\n")
        try:
            input("  ⏎ pour revenir au cheatsheet… ")
        except (EOFError, KeyboardInterrupt):
            return True


def _show_locked(cat_id):
    """Petit message quand on choisit une catégorie verrouillée dans le sélecteur."""
    from core.registry import ALL_MISSIONS, unlock_hint
    title = ALL_MISSIONS.get(cat_id, {}).get("title", cat_id)
    try:
        hint = unlock_hint(cat_id) or ""
    except Exception:
        hint = ""
    print(f"\n  \033[1m🔒 {title}{R} est encore verrouillée.")
    if hint:
        print(f"  \033[2m→ {hint}{R}")
    try:
        input("\n  Entrée pour revenir au sélecteur… ")
    except (EOFError, KeyboardInterrupt):
        pass


def _preview(mid):
    from core.registry import get_mission_by_id, ALL_MISSIONS
    from core.labs import LABS
    C, B, D, Y, G, M = ("\033[36m", "\033[1m", "\033[2m",
                        "\033[33m", "\033[32m", "\033[35m")

    if mid.startswith("__header__"):
        print(f"{D}Tape des lettres pour filtrer, ↑↓ pour naviguer.{R}\n")
        print(f"{B}Tab{R} fait défiler : toutes → à faire → réussies → 💻 labos")
        return
    if mid.startswith("__locked__"):
        cat_id = mid[len("__locked__"):]
        title = ALL_MISSIONS.get(cat_id, {}).get("title", cat_id)
        try:
            from core.registry import unlock_hint
            hint = unlock_hint(cat_id) or ""
        except Exception:
            hint = ""
        print(f"{B}🔒 {title}{R}\n")
        print(f"{D}Catégorie verrouillée.{R}")
        if hint:
            print(f"\n{Y}Pour la débloquer :{R}\n  {hint}")
        return

    m = get_mission_by_id(mid)
    if not m:
        print("(mission introuvable)")
        return
    g, dlabel, dcol = mission_difficulty(m)
    print(f"{B}{M}🎯 {m['title']}{R}\n")
    print(f"{D}Catégorie {R} : {C}{_cat_title(mid)}{R}")
    print(f"{D}Difficulté{R} : {dcol}{g} {dlabel}{R}")
    if mid in LABS:
        print(f"{D}XP        {R} : {Y}+{m['xp']}{R}     {G}💻 labo interactif (vrai shell){R}")
    else:
        print(f"{D}XP        {R} : {Y}+{m['xp']}{R}")
    print()
    print(f"{B}📖 Histoire{R}")
    print(f"  {m.get('story', '—')}\n")
    print(f"{B}🎯 Objectif{R}")
    print(f"  {m.get('objective', '—')}\n")
    n = len(m.get("hints", []))
    if n:
        print(f"{D}💡 {n} indice(s) disponible(s) — chaque indice coûte un peu d'XP{R}")


if __name__ == "__main__":
    # appelé par fzf : on ajoute la racine du projet au chemin
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if len(sys.argv) >= 3 and sys.argv[1] == "preview":
        try:
            _preview(sys.argv[2])
        except Exception as e:
            print("aperçu indisponible :", e)
    elif len(sys.argv) >= 3 and sys.argv[1] == "next":
        # Tab : avance le filtre et réémet la liste (rechargée par fzf)
        sf = sys.argv[2]
        cur = _read_mode(sf)
        nxt = _MODES[(_MODES.index(cur) + 1) % len(_MODES)] if cur in _MODES else "all"
        _write_mode(nxt, sf)
        try:
            from core.player import Player
            p = Player()
            try:
                p.load()
            except Exception:
                pass
        except Exception:
            class _P:
                unlocked_categories = []
                completed_missions = []
            p = _P()
        print("\n".join(_lines_for(p, nxt)))
