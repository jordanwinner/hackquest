"""Interface textual de HackQuest (v5). Lancement : run()."""
import sys


def available():
    try:
        import textual  # noqa: F401
        return True
    except ImportError:
        return False


def run():
    from core.player import Player, SaveCorrupted, SAVE_FILE
    player = Player()
    try:
        is_new = not player.load()
    except SaveCorrupted:
        print(f"\n  ✗ Ta sauvegarde {SAVE_FILE} est illisible (et sa copie .bak aussi).")
        print("    Elle n'a pas été touchée. Répare-la ou renomme-la pour repartir de zéro.\n")
        sys.exit(1)
    restored = player.restored_from_backup
    if restored:
        player.save()
    from hqtui.app import HackQuestApp
    app = HackQuestApp(player, is_new, restored=restored)
    app.run()
    print(f"\n  À bientôt, {player.name} ! Ta progression est sauvegardée. 🔥\n")
