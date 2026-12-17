"""Une commande inachevée est reconnue même si bash parle français."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sandbox import incomplete  # noqa: E402


class Incomplete(unittest.TestCase):
    def test_whatever_the_language(self):
        for lang in ({"LANGUAGE": "fr"}, {"LANGUAGE": "fr", "LC_ALL": "fr_FR.UTF-8"}, {"LC_ALL": "C"}):
            with mock.patch.dict(os.environ, lang):
                for cmd in ("for i in 1 2; do", "echo 'abc", "ls |", "if true; then", "cat <<EOF\nabc"):
                    with self.subTest(lang=lang, cmd=cmd):
                        self.assertTrue(incomplete(cmd))
                for cmd in ("ls -la", "for i in 1; do echo $i; done", "echo 'abc'", "ls )"):
                    with self.subTest(lang=lang, cmd=cmd):
                        self.assertFalse(incomplete(cmd))


if __name__ == "__main__":
    unittest.main()
