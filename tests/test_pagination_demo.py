"""Page completeness belongs to the application; projection remains atomic."""
from copy import deepcopy
import subprocess
import sys
import unittest

from examples.pagination_demo import fixtures, project_pages
from toolslice import BudgetExceeded, ContractError, compile_policy


class PaginationDemoTests(unittest.TestCase):
    def setUp(self):
        self.raw, self.policy, self.pages = fixtures()

    def run_pages(self, pages, **kwargs):
        return project_pages(pages, self.policy, expected_snapshot="fixture-v1",
                             expected_count=20, **kwargs)

    def test_exact_complete_payload(self):
        payload = self.run_pages(self.pages, max_bytes=1091)
        self.assertEqual(payload, compile_policy(self.policy).payload(self.raw))
        self.assertEqual(len(payload), 1091)
        with self.assertRaises(BudgetExceeded):
            self.run_pages(self.pages, max_bytes=1090)

    def test_refuse_incomplete_or_inconsistent_pages(self):
        variants = [self.pages[:-1], [self.pages[0], *self.pages[2:]],
                    [self.pages[1], self.pages[0], *self.pages[2:]]]
        duplicate, wrong_snapshot, repeated_cursor, wrong_count, invalid_more, wrong_id = [
            deepcopy(self.pages) for _ in range(6)]
        duplicate[1]["response"]["issues"][0] = deepcopy(duplicate[0]["response"]["issues"][0])
        wrong_snapshot[1]["response"]["snapshot"] = "other-v2"
        repeated_cursor[1]["response"]["next_cursor"] = "page-1"
        wrong_count[-1]["response"]["issues"].pop()
        invalid_more[1]["response"]["has_more"] = False
        wrong_id[2]["response"]["issues"][0]["id"] = True
        variants.extend([duplicate, wrong_snapshot, repeated_cursor, wrong_count, invalid_more, wrong_id])
        for i, pages in enumerate(variants):
            with self.subTest(variant=i), self.assertRaises(ContractError):
                self.run_pages(pages)
        with self.assertRaises(ContractError):
            self.run_pages(self.pages, max_pages=3)
        with self.assertRaises(ContractError):
            self.run_pages(self.pages, max_rows=19)
        with self.assertRaises(ContractError):
            self.run_pages(self.pages, max_bytes=None)

    def test_empty_snapshot_requires_terminal_capture(self):
        pages = [{"request_cursor": None, "response": {"snapshot": "fixture-v1",
                  "issues": [], "has_more": False, "next_cursor": None}}]
        result = project_pages(pages, self.policy, expected_snapshot="fixture-v1",
                               expected_count=0)
        self.assertEqual(result, b'{"issues":[],"has_more":false}')
        with self.assertRaises(ContractError):
            project_pages([], self.policy, expected_snapshot="fixture-v1",
                          expected_count=0)

    def test_cli_refusals_emit_no_partial_output(self):
        for extra, exit_code in ((["--mode", "missing"], 2),
                                 (["--mode", "unfinished"], 2),
                                 (["--max-bytes", "1090"], 1)):
            run = subprocess.run([sys.executable, "-m", "examples.pagination_demo", *extra],
                                 capture_output=True)
            self.assertEqual(run.returncode, exit_code)
            self.assertEqual(run.stdout, b"")
