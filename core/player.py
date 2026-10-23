import json
import os
from datetime import datetime

SAVE_FILE = os.path.expanduser("~/.hackquest_save.json")
BACKUP_FILE = SAVE_FILE + ".bak"


class SaveCorrupted(Exception):
    """La sauvegarde existe mais est illisible : on ne doit surtout pas l'écraser."""


def _write_json(path, data):
    """Écriture atomique : un crash pendant l'écriture ne laisse jamais un fichier à moitié écrit."""
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _read_json(path):
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("format inattendu")
    return data

LEVELS = [
    (0,    "Newbie",         "⚪"),
    (100,  "Script Kiddie",  "🟢"),
    (300,  "Hacker",         "🔵"),
    (600,  "Elite Hacker",   "🟣"),
    (1000, "Cyber Ninja",    "🔴"),
    (1500, "Shadow Agent",   "🟠"),
    (2500, "Ghost Operator", "⭐"),
    (4000, "Legend",         "💀"),
]


def _labs_done(p):
    """Nombre de missions 💻 (vrai shell) déjà réussies."""
    try:
        from core.labs import LABS
        return sum(1 for mid in p.completed_missions if mid in LABS)
    except Exception:
        return 0


# Succès débloquables : (id, libellé, description, condition(player) -> bool)
ACHIEVEMENTS = [
    ("first_blood", "🩸 Premier sang",   "Réussir ta 1re mission",      lambda p: len(p.completed_missions) >= 1),
    ("ten",         "🔟 Déca",           "10 missions réussies",         lambda p: len(p.completed_missions) >= 10),
    ("fifty",       "🌟 Cinquantaine",   "50 missions réussies",         lambda p: len(p.completed_missions) >= 50),
    ("hundred",     "💯 Centurion",      "100 missions réussies",        lambda p: len(p.completed_missions) >= 100),
    ("explorer",    "🗺️  Explorateur",   "5 catégories débloquées",      lambda p: len(p.unlocked_categories) >= 5),
    ("cartograph",  "🧭 Cartographe",    "10 catégories débloquées",     lambda p: len(p.unlocked_categories) >= 10),
    ("lab_rat",     "💻 Rat de labo",    "20 missions en vrai shell",    lambda p: _labs_done(p) >= 20),
    ("streak3",     "🔥 Régulier",       "Série de 3 jours",             lambda p: p.best_streak >= 3),
    ("streak7",     "🔥 Assidu",         "Série de 7 jours",             lambda p: p.best_streak >= 7),
    ("elite",       "🟣 Elite",          "Atteindre le rang Elite Hacker", lambda p: p.level >= 3),
]

# Anciennes catégories supprimées (missions.py retiré)
_LEGACY_CATEGORIES = {
    "linux_basics", "recon", "web", "exploitation",
    "post_exploit", "crypto", "forensics",
}

# Correspondance anciens IDs → nouveaux IDs équivalents
# (missions de missions.py vers missions_linux/cyber)
_LEGACY_MISSION_MAP = {
    # linux_basics → linux_navigation + linux_files + linux_text + linux_processes
    "lb_01": "nav_01",  # pwd
    "lb_02": "nav_02",  # ls
    "lb_03": "nav_05",  # cd
    "lb_04": "fil_01",  # cat
    "lb_05": "txt_01",  # grep
    "lb_06": "nav_09",  # find
    "lb_07": "nav_01",  # whoami → on mappe sur nav_01 (pas d'équivalent exact)
    "lb_08": "fil_16",  # stat / ls -l
    "lb_09": "txt_01",  # pipe → txt_01
    "lb_10": "proc_01",  # ps aux  (linux_processes)
    # recon → nmap_mastery + osint_tools + web_recon
    "rc_01": "nmap_01",
    "rc_02": "nmap_04",
    "rc_03": "osint_01",
    "rc_04": "osint_04",
    "rc_05": "osint_02",
    # web → web_attacks + web_recon
    "web_01": "wr_01",
    "web_02": "wa_01",
    "web_03": "wa_05",
    "web_04": "wa_08",
    "web_05": "wr_05",
    # exploitation → exploitation_tools
    "ex_01": "et_01",
    "ex_02": "et_02",
    "ex_03": "et_03",
    "ex_04": "et_04",
    # post_exploit → post_exploitation
    "pe_01": "post_01",
    "pe_02": "post_02",
    "pe_03": "post_03",
    # crypto → crypto_tools
    "cr_01": "ct_01",
    "cr_02": "ct_02",
    "cr_03": "ct_03",
    "cr_04": "ct_04",
    # forensics → forensics_tools
    "fo_01": "ft_01",
    "fo_02": "ft_06",
    "fo_03": "ft_08",
}


def _migrate_save(data: dict) -> dict:
    """Migre une sauvegarde ancienne vers le nouveau format."""
    completed = data.get("completed_missions", [])
    unlocked  = data.get("unlocked_categories", [])

    # Remplacer les anciens IDs par les nouveaux
    new_completed = []
    for mid in completed:
        mapped = _LEGACY_MISSION_MAP.get(mid, mid)
        if mapped not in new_completed:
            new_completed.append(mapped)

    # Retirer les anciennes catégories supprimées
    new_unlocked = [c for c in unlocked if c not in _LEGACY_CATEGORIES]
    # Toujours avoir les catégories de départ
    for starter in ("linux_navigation", "linux_files"):
        if starter not in new_unlocked:
            new_unlocked.insert(0, starter)

    data["completed_missions"]  = new_completed
    data["unlocked_categories"] = new_unlocked
    data["_migrated"]           = True
    return data


class Player:
    def __init__(self):
        self.name = "Hacker"
        self.xp = 0
        self.level = 0
        self.completed_missions = []
        self.unlocked_categories = ["linux_navigation", "linux_files"]
        self.hints_used = 0
        self.created_at = datetime.now().isoformat()
        self.restored_from_backup = False
        self.sandbox = True  # missions 💻 dans le vrai shell (Docker)
        self.fuzzy = True    # choix des missions via le sélecteur flou fzf (si installé)
        # suivi d'activité & apprentissage
        self.streak = 0          # jours consécutifs avec au moins une réussite
        self.best_streak = 0     # meilleure série atteinte
        self.last_played = None  # "YYYY-MM-DD" du dernier jour de réussite
        self.play_dates = []     # jours (YYYY-MM-DD) avec au moins une réussite
        self.attempts = {}       # id -> {"fails": int, "hints": int} (révision)
        self.achievements = []   # ids des succès débloqués

    def get_level_info(self):
        current = LEVELS[0]
        next_level = None
        for i, (xp_req, title, icon) in enumerate(LEVELS):
            if self.xp >= xp_req:
                current = (xp_req, title, icon)
                self.level = i
            else:
                next_level = (xp_req, title, icon)
                break
        return current, next_level

    def add_xp(self, amount, reason=""):
        old_level = self.level
        self.xp += amount
        self.get_level_info()
        leveled_up = self.level > old_level
        return leveled_up

    def complete_mission(self, mission_id):
        if mission_id not in self.completed_missions:
            self.completed_missions.append(mission_id)

    def unlock_category(self, category):
        if category not in self.unlocked_categories:
            self.unlocked_categories.append(category)

    def check_and_apply_unlocks(self):
        """Vérifie et applique les déblocages de catégories selon la progression."""
        from core.registry import compute_unlocks
        new_unlocks = compute_unlocks(self.completed_missions, self.unlocked_categories)
        for cat in new_unlocks:
            self.unlock_category(cat)
        return new_unlocks

    # ── Suivi d'activité & apprentissage ──────────────────────────────
    def _today(self):
        return datetime.now().strftime("%Y-%m-%d")

    def touch_today(self):
        """À appeler à chaque mission réussie : met à jour la série de jours."""
        from datetime import date
        today = self._today()
        if self.last_played == today:
            return  # déjà compté aujourd'hui
        gap = 99
        if self.last_played:
            try:
                y, m, d = map(int, self.last_played.split("-"))
                gap = (date.today() - date(y, m, d)).days
            except ValueError:
                gap = 99
        self.streak = self.streak + 1 if gap == 1 else 1
        self.last_played = today
        self.best_streak = max(self.best_streak, self.streak)
        if today not in self.play_dates:
            self.play_dates.append(today)
            self.play_dates = self.play_dates[-60:]  # on garde 60 jours

    def record_hint(self, mission_id):
        a = self.attempts.setdefault(mission_id, {"fails": 0, "hints": 0})
        a["hints"] = a.get("hints", 0) + 1

    def record_fail(self, mission_id):
        a = self.attempts.setdefault(mission_id, {"fails": 0, "hints": 0})
        a["fails"] = a.get("fails", 0) + 1

    def tricky_missions(self, limit=None):
        """Missions où tu as galéré (échecs + indices), les plus dures d'abord.
        Renvoie une liste d'ids (réussies ou non : réviser reste utile)."""
        scored = []
        for mid, a in self.attempts.items():
            score = a.get("fails", 0) + a.get("hints", 0)
            if score > 0:
                scored.append((score, mid))
        scored.sort(key=lambda t: t[0], reverse=True)
        ids = [mid for _s, mid in scored]
        return ids[:limit] if limit else ids

    def new_achievements(self):
        """Débloque les succès nouvellement atteints. Renvoie [(id, label, desc), …]."""
        newly = []
        for aid, label, desc, cond in ACHIEVEMENTS:
            if aid not in self.achievements:
                try:
                    ok = cond(self)
                except Exception:
                    ok = False
                if ok:
                    self.achievements.append(aid)
                    newly.append((aid, label, desc))
        return newly

    def save(self):
        data = {
            "name": self.name,
            "xp": self.xp,
            "level": self.level,
            "completed_missions": self.completed_missions,
            "unlocked_categories": self.unlocked_categories,
            "hints_used": self.hints_used,
            "created_at": self.created_at,
            "sandbox": self.sandbox,
            "fuzzy": self.fuzzy,
            "streak": self.streak,
            "best_streak": self.best_streak,
            "last_played": self.last_played,
            "play_dates": self.play_dates,
            "attempts": self.attempts,
            "achievements": self.achievements,
        }
        data["_migrated"] = True
        # garde la version précédente : une seule mauvaise écriture ne fait pas tout perdre
        # (seulement si elle est lisible, sinon on écraserait la bonne copie par une mauvaise)
        try:
            _read_json(SAVE_FILE)
            os.replace(SAVE_FILE, BACKUP_FILE)
        except (OSError, ValueError):
            pass
        _write_json(SAVE_FILE, data)

    def load(self):
        """True si une partie a été chargée, False s'il n'y en a pas.
        Lève SaveCorrupted si la sauvegarde et sa copie sont illisibles."""
        if not os.path.exists(SAVE_FILE) and not os.path.exists(BACKUP_FILE):
            return False
        try:
            data = _read_json(SAVE_FILE)
        except (OSError, ValueError):
            try:
                data = _read_json(BACKUP_FILE)
            except (OSError, ValueError):
                raise SaveCorrupted(SAVE_FILE)
            self.restored_from_backup = True

        # Migration automatique des anciennes sauvegardes
        if not data.get("_migrated"):
            data = _migrate_save(data)
            _write_json(SAVE_FILE, data)

        try:
            self.name = data.get("name", "Hacker")
            self.xp = data.get("xp", 0)
            self.level = data.get("level", 0)
            self.completed_missions = data.get("completed_missions", [])
            self.unlocked_categories = data.get("unlocked_categories", ["linux_navigation", "linux_files"])
            self.hints_used = data.get("hints_used", 0)
            self.created_at = data.get("created_at", datetime.now().isoformat())
            self.sandbox = data.get("sandbox", True)
            self.fuzzy = data.get("fuzzy", True)
            self.streak = data.get("streak", 0)
            self.best_streak = data.get("best_streak", 0)
            self.last_played = data.get("last_played", None)
            self.play_dates = data.get("play_dates", [])
            self.attempts = data.get("attempts", {})
            self.achievements = data.get("achievements", [])
            # Applique les déblocages au chargement
            self.check_and_apply_unlocks()
            # Rattrape les succès déjà mérités (anciennes sauvegardes)
            self.new_achievements()
        except (TypeError, AttributeError):
            raise SaveCorrupted(SAVE_FILE)
        return True

    def stats(self):
        current, next_lvl = self.get_level_info()
        xp_req, title, icon = current
        lines = [
            f"\n  {icon} {self.name}  —  {title}",
            f"  XP       : {self.xp}",
        ]
        if next_lvl:
            nxp, ntitle, nicon = next_lvl
            lines.append(f"  Prochain : {ntitle} ({nxp - self.xp} XP restants)")
        lines.append(f"  Missions : {len(self.completed_missions)} complétées")
        lines.append(f"  Indices  : {self.hints_used} utilisés")
        return "\n".join(lines)
