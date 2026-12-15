"""
Règles du jeu, sans aucun affichage.

Le mode classique (print/input) et l'interface textual appellent les mêmes
fonctions : une seule source de vérité pour l'XP, les déblocages, les succès,
les indices et les flags. Chaque fonction renvoie des données ; c'est à
l'interface de décider comment les montrer.
"""
import re

from core.registry import ALL_MISSIONS, PROGRESSION_ORDER
from core.labs import LABS
from core.player import LEVELS

FLAG_RE = re.compile(r"FLAG\{[^}]+\}")
HINT_COST = 5
SOLUTION_COST = 15


# ── Où se trouve une mission ─────────────────────────────────────────────
def category_of(mission_id):
    for cid, cat in ALL_MISSIONS.items():
        if any(m["id"] == mission_id for m in cat["missions"]):
            return cid
    return None


def next_mission(player, mission):
    """Mission qui suit : la suivante dans la catégorie, sinon la 1re de la
    prochaine catégorie débloquée. Renvoie (cat_id, mission) ou (None, None)."""
    cid = category_of(mission["id"])
    if cid is None:
        return None, None
    missions = ALL_MISSIONS[cid]["missions"]
    idx = next(i for i, m in enumerate(missions) if m["id"] == mission["id"])
    if idx + 1 < len(missions):
        return cid, missions[idx + 1]
    order = PROGRESSION_ORDER
    for nid in order[order.index(cid) + 1:] if cid in order else []:
        if nid in player.unlocked_categories and ALL_MISSIONS[nid]["missions"]:
            return nid, ALL_MISSIONS[nid]["missions"][0]
    return None, None


def difficulty(mission):
    """(glyphe, libellé) dérivés de l'XP — mêmes paliers que le sélecteur fzf."""
    xp = mission.get("xp", 0)
    if xp <= 10:
        return "★", "Facile"
    if xp <= 20:
        return "★★", "Moyen"
    if xp <= 40:
        return "★★★", "Difficile"
    return "☠", "Expert"


def is_lab(mission):
    return mission["id"] in LABS


# ── Flags (missions CTF) ─────────────────────────────────────────────────
def mission_flag(spec):
    """Flag attendu : champ `flag` explicite, sinon un FLAG{...} présent dans les
    `checks` (valeurs `out`). None sinon (ls, cd...)."""
    if not spec:
        return None
    if spec.get("flag"):
        return spec["flag"]
    for alt in spec.get("checks", []):
        out = alt.get("out", [])
        for s in (out if isinstance(out, list) else [out]):
            m = FLAG_RE.search(s)
            if m:
                return m.group(0)
    return None


def requires_flag(mission, spec):
    """Les vraies missions CTF (hors Linux de base) exigent de soumettre le flag :
    lancer la bonne commande ne suffit pas, il faut avoir lu le résultat."""
    category = category_of(mission["id"]) or ""
    return bool(mission_flag(spec)) and not category.startswith("linux_")


def flag_submission(cmd, flag):
    """'ok', 'ko' ou None (= ce n'est pas une soumission de flag)."""
    parts = cmd.split(maxsplit=1)
    if not parts:
        return None
    head = parts[0].lower()
    if head in ("flag", "submit", "soumets", "soumettre") and len(parts) == 2:
        candidate = parts[1].strip().strip("'\"")
    elif cmd.strip().startswith("FLAG{"):
        candidate = cmd.strip()
    else:
        return None
    return "ok" if candidate == flag else "ko"


# ── Aides payantes ───────────────────────────────────────────────────────
def use_hint(player, mission, index):
    """Indice numéro `index` (0, 1…). Renvoie (texte, nouvel_index, total) ;
    texte vaut None s'il n'y a pas (plus) d'indice — et rien n'est facturé."""
    hints = mission.get("hints", [])
    if index >= len(hints):
        return None, index, len(hints)
    player.hints_used += 1
    player.record_hint(mission["id"])       # pour la révision espacée
    player.xp = max(0, player.xp - HINT_COST)
    player.save()
    return hints[index], index + 1, len(hints)


def solution_text(mission):
    """Commande à révéler : la solution complète du labo, sinon les commandes
    acceptées (une par ligne). Chaîne vide s'il n'y a rien à montrer."""
    lab_sol = LABS.get(mission["id"], {}).get("solution")
    return lab_sol or "\n".join(mission.get("expected_cmd") or [])


def reveal_solution(player, mission):
    """Facture et renvoie la solution, ou None s'il n'y en a pas."""
    text = solution_text(mission)
    if not text:
        return None
    player.xp = max(0, player.xp - SOLUTION_COST)
    player.record_hint(mission["id"])
    player.save()
    return text


def record_fail(player, mission):
    player.record_fail(mission["id"])
    player.save()


# ── Réussite d'une mission ───────────────────────────────────────────────
def complete(player, mission):
    """Applique une réussite et renvoie ce qui s'est passé :
    {already_done, xp, leveled_up, level_title, level_icon,
     unlocks: [titre…], achievements: [(libellé, description)…]}"""
    already = mission["id"] in player.completed_missions
    result = {"already_done": already, "xp": 0, "leveled_up": False,
              "level_title": None, "level_icon": None, "unlocks": [], "achievements": []}
    if already:
        return result

    leveled_up = player.add_xp(mission["xp"], mission["title"])
    player.complete_mission(mission["id"])
    result["xp"] = mission["xp"]

    for cat in player.check_and_apply_unlocks():
        result["unlocks"].append(ALL_MISSIONS.get(cat, {}).get("title", cat.replace("_", " ").title()))
    for cat in mission.get("unlocks", []):          # déblocages explicites (compatibilité)
        if cat not in player.unlocked_categories:
            player.unlock_category(cat)
            result["unlocks"].append(ALL_MISSIONS.get(cat, {}).get("title", cat))

    if leveled_up:
        _, title, icon = LEVELS[player.level]
        result.update(leveled_up=True, level_title=title, level_icon=icon)

    player.touch_today()                            # série de jours
    result["achievements"] = [(label, desc) for _aid, label, desc in player.new_achievements()]
    player.save()
    return result
