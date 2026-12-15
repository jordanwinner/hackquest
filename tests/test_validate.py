#!/usr/bin/env python3
"""Tests de core/validate.py, sans Docker : python3 -m unittest tests.test_validate"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.labs import LABS
from core.registry import get_mission_by_id
from core.validate import is_valid_answer


def ok(mid, command):
    return is_valid_answer(command, get_mission_by_id(mid))


class OptionPlacement(unittest.TestCase):
    def test_other_options_before_the_expected_one(self):
        self.assertTrue(ok("nmap_15", "nmap -A -oN scan.txt 10.10.10.5"))
        self.assertTrue(ok("nmap_16", "nmap -sV -iL targets.txt"))
        self.assertTrue(ok("pass_06", "hashcat -m 0 -a 3 hash.txt ?l?l?l?l?d?d?d?d"))
        self.assertTrue(ok("txt_02", "grep -i -r password /etc/"))

    def test_option_of_another_command_does_not_count(self):
        self.assertFalse(ok("nmap_15", "nmap 10.10.10.5 | grep -oN x"))
        self.assertFalse(ok("nmap_15", "nmap 10.10.10.5; echo -oN"))

    def test_options_are_case_sensitive(self):
        self.assertFalse(ok("nmap_10", "nmap -sN 10.10.10.0/24"))
        self.assertFalse(ok("nmap_05", "nmap -oN scan.txt 10.10.10.5"))
        self.assertFalse(ok("nmap_15", "nmap -O 10.10.10.5"))
        self.assertFalse(ok("txt_06", "grep -e root /etc/passwd"))

    def test_words_other_than_options_ignore_case(self):
        self.assertTrue(ok("expl_03", "set rhosts 10.10.10.5"))
        self.assertTrue(ok("nmap_10", "NMAP -sn 10.10.10.0/24"))


class Solutions(unittest.TestCase):
    def test_every_lab_solution_is_accepted(self):
        for mid, spec in LABS.items():
            with self.subTest(mid=mid):
                self.assertTrue(ok(mid, spec["solution"]))

    def test_unrelated_command_is_refused(self):
        for mid in LABS:
            with self.subTest(mid=mid):
                self.assertFalse(ok(mid, "echo rien"))


if __name__ == "__main__":
    unittest.main()
