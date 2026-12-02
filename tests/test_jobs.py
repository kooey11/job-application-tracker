"""Tests for jobs.py. Run with: python3 -m unittest discover tests"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import jobs  # noqa: E402


class NormalizeUrlTests(unittest.TestCase):
    def test_strips_tracking_parameters(self):
        self.assertEqual(
            jobs.normalize_url("https://example.com/careers/analyst?utm_source=linkedin"),
            jobs.normalize_url("https://example.com/careers/analyst"),
        )

    def test_keeps_meaningful_parameters(self):
        self.assertNotEqual(
            jobs.normalize_url("https://example.com/jobs?id=123"),
            jobs.normalize_url("https://example.com/jobs?id=456"),
        )

    def test_ignores_www_and_trailing_slash(self):
        self.assertEqual(
            jobs.normalize_url("https://www.example.com/careers/analyst/"),
            jobs.normalize_url("https://example.com/careers/analyst"),
        )

    def test_parameter_order_does_not_matter(self):
        self.assertEqual(
            jobs.normalize_url("https://example.com/j?b=2&a=1"),
            jobs.normalize_url("https://example.com/j?a=1&b=2"),
        )


class PlaceholderTitleTests(unittest.TestCase):
    def test_rejects_template_variables(self):
        for title in ("page_title", "{{ title }}", "job-title", "%s"):
            self.assertTrue(jobs.is_placeholder_title(title), title)

    def test_accepts_real_titles(self):
        for title in ("Jobs at Anthropic", "Data Analyst, New Grad 2027",
                      "Example Domain", "Careers"):
            self.assertFalse(jobs.is_placeholder_title(title), title)


class DuplicateTests(unittest.TestCase):
    def test_matches_on_company_and_title(self):
        entries = [{
            "id": 1, "normalized": "https://a.com/1", "company": "Acme",
            "title": "Data Analyst", "status": "applied", "added": "2026-12-01",
        }]
        found = jobs.find_duplicate(entries, "https://b.com/2", "acme", "data analyst")
        self.assertIsNotNone(found)
        self.assertEqual(found["id"], 1)

    def test_different_role_is_not_a_duplicate(self):
        entries = [{
            "id": 1, "normalized": "https://a.com/1", "company": "Acme",
            "title": "Data Analyst", "status": "applied", "added": "2026-12-01",
        }]
        self.assertIsNone(
            jobs.find_duplicate(entries, "https://a.com/2", "Acme", "Software Engineer")
        )


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "jobs.json"
        os.environ["JOBS_FILE"] = str(self.path)

    def tearDown(self):
        os.environ.pop("JOBS_FILE", None)
        self.temp.cleanup()

    def test_missing_file_reads_as_empty(self):
        self.assertEqual(jobs.load_entries(), [])

    def test_round_trip(self):
        jobs.save_entries([{"id": 1, "company": "Acme"}])
        self.assertEqual(jobs.load_entries()[0]["company"], "Acme")

    def test_add_then_duplicate(self):
        jobs.main(["add", "https://example.com/careers/analyst",
                   "--company", "Example", "--title", "Analyst"])
        self.assertEqual(len(jobs.load_entries()), 1)

        # Same posting with a tracking parameter: should not create a second entry.
        jobs.main(["add", "https://example.com/careers/analyst?utm_source=x",
                   "--company", "Example", "--title", "Analyst"])
        self.assertEqual(len(jobs.load_entries()), 1)

    def test_status_change(self):
        jobs.main(["add", "https://example.com/j", "--company", "Ex", "--title", "Role"])
        jobs.main(["status", "1", "applied"])
        self.assertEqual(jobs.load_entries()[0]["status"], "applied")

    def test_rejects_unknown_status(self):
        jobs.main(["add", "https://example.com/j", "--company", "Ex", "--title", "Role"])
        with self.assertRaises(SystemExit):
            jobs.main(["status", "1", "ghosted"])

    def test_rejects_unknown_id(self):
        with self.assertRaises(SystemExit):
            jobs.main(["status", "99", "applied"])

    def test_rejects_bad_url(self):
        with self.assertRaises(SystemExit):
            jobs.main(["add", "not a url", "--company", "Ex", "--title", "Role"])

    def test_empty_file_reads_as_empty(self):
        # `touch ~/.jobs.json` is how the README tells people to start.
        self.path.write_text("", encoding="utf-8")
        self.assertEqual(jobs.load_entries(), [])

    def test_whitespace_only_file_reads_as_empty(self):
        self.path.write_text("\n  \n", encoding="utf-8")
        self.assertEqual(jobs.load_entries(), [])

    def test_corrupt_file_gives_readable_error(self):
        self.path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(SystemExit):
            jobs.load_entries()


if __name__ == "__main__":
    unittest.main()


class HostValidationTests(unittest.TestCase):
    def test_accepts_real_hosts(self):
        for host in ("example.com", "boards.greenhouse.io", "example.com:8080"):
            self.assertTrue(jobs.looks_like_host(host), host)

    def test_rejects_junk(self):
        for host in ("", "not a url", "localhost", "example..com"):
            self.assertFalse(jobs.looks_like_host(host), host)
