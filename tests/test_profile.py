"""The profile generator's pure half, tested without a network or a token.

    python3 tests/test_profile.py

What is covered: the four functions that decide what the profile page says —
`build_projects`, `render_badges`, `render_projects`, `replace_region` — plus
`resolve_markers`. What is not: the two `_get_json` calls, which need GitHub.

Each case is a way the generated profile is wrong without failing: a fork listed as
a project, a curated description silently ignored, a category with no label, a
marker region that swallows the rest of the file.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("update_profile", ROOT / "profile-generator" / "update_profile.py")
up = importlib.util.module_from_spec(spec)
spec.loader.exec_module(up)


def repo(name, **kw):
    base = {"name": name, "html_url": "https://github.com/x/" + name, "fork": False,
            "has_pages": False, "description": None}
    base.update(kw)
    return base


class BuildProjects(unittest.TestCase):
    DATA = {"repos": {"Alpha": {"description": "curated", "category": "kit", "featured": True}},
            "metaRepos": [".github"]}

    def test_a_curated_repo_uses_its_curated_text(self):
        out = up.build_projects([repo("Alpha", description="from the api")], self.DATA, "x")
        self.assertEqual(out[0]["desc"], "curated")
        self.assertEqual(out[0]["cat"], "kit")
        self.assertTrue(out[0]["featured"])

    def test_a_fork_is_not_a_project(self):
        out = up.build_projects([repo("Beta", fork=True)], self.DATA, "x")
        self.assertEqual(out, [])

    def test_a_meta_repo_is_not_a_project(self):
        out = up.build_projects([repo(".github")], self.DATA, "x")
        self.assertEqual(out, [])

    def test_an_uncurated_repo_still_appears_and_says_so(self):
        out = up.build_projects([repo("Gamma")], self.DATA, "x")
        self.assertEqual(out[0]["cat"], "other")
        self.assertEqual(out[0]["desc"], "No description yet.")

    def test_pages_is_preferred_as_the_landing_link(self):
        out = up.build_projects([repo("Delta", has_pages=True)], self.DATA, "x")
        self.assertEqual(out[0]["landing"], "https://x.github.io/Delta/")
        self.assertEqual(out[0]["source"], "https://github.com/x/Delta")

    def test_without_pages_the_landing_link_is_the_repo(self):
        out = up.build_projects([repo("Epsilon")], self.DATA, "x")
        self.assertEqual(out[0]["landing"], "https://github.com/x/Epsilon")


class RenderBadges(unittest.TestCase):
    def test_the_counts_appear(self):
        html = up.render_badges("x", 42, 7)
        self.assertIn("Public%20repos-42", html)
        self.assertIn("Projects-7", html)

    def test_every_badge_carries_alt_text(self):
        html = up.render_badges("x", 1, 1)
        self.assertEqual(html.count("alt="), 3)

    def test_a_badge_that_cannot_load_hides_itself(self):
        self.assertEqual(up.render_badges("x", 1, 1).count("onerror"), 3)


class RenderProjects(unittest.TestCase):
    PROJECTS = [
        {"name": "Zeta", "desc": "z", "cat": "kit", "featured": True, "landing": "l", "source": "s"},
        {"name": "Alpha", "desc": "a", "cat": "kit", "featured": False, "landing": "l", "source": "s"},
        {"name": "Beta", "desc": "b", "cat": "app", "featured": False, "landing": "l", "source": "s"},
        {"name": "Omega", "desc": "o", "cat": "other", "featured": False, "landing": "l", "source": "s"},
    ]

    def test_featured_comes_first_and_is_sorted(self):
        out = up.render_projects(self.PROJECTS, {"kit": "Kits", "app": "Apps"})
        self.assertLess(out.index("## Featured"), out.index("## Projects by category"))
        self.assertLess(out.index("Zeta"), out.index("## Projects by category"))

    def test_a_label_is_used_when_given(self):
        out = up.render_projects(self.PROJECTS, {"kit": "Kits", "app": "Apps"})
        self.assertIn("### Kits", out)
        self.assertIn("### Apps", out)

    def test_a_missing_label_falls_back_to_the_default(self):
        # DEFAULT_LABELS has no "kit" entry, so the fallback is the title-cased category.
        out = up.render_projects(self.PROJECTS, {})
        self.assertIn("### Kit", out)

    def test_other_is_last(self):
        out = up.render_projects(self.PROJECTS, {"kit": "Kits", "app": "Apps"})
        self.assertGreater(out.index("### Other"), out.index("### Apps"))

    def test_an_empty_category_is_skipped(self):
        out = up.render_projects([self.PROJECTS[1]], {"kit": "Kits", "app": "Apps"})
        self.assertNotIn("### Apps", out)

    def test_every_project_appears_once(self):
        out = up.render_projects(self.PROJECTS, {"kit": "Kits"})
        for name in ("Alpha", "Beta", "Omega"):
            self.assertEqual(out.count("[" + name + "]"), 1, name)


class ReplaceRegion(unittest.TestCase):
    def test_content_between_markers_is_replaced(self):
        text = "before\n<!--S-->\nold\n<!--E-->\nafter\n"
        out = up.replace_region(text, "<!--S-->", "<!--E-->", "new")
        self.assertIn("new", out)
        self.assertNotIn("old", out)
        self.assertIn("before", out)
        self.assertIn("after", out)

    def test_the_markers_survive(self):
        out = up.replace_region("<!--S-->\nx\n<!--E-->", "<!--S-->", "<!--E-->", "y")
        self.assertEqual(out.count("<!--S-->"), 1)
        self.assertEqual(out.count("<!--E-->"), 1)

    def test_it_is_idempotent(self):
        text = "<!--S-->\nold\n<!--E-->\n"
        once = up.replace_region(text, "<!--S-->", "<!--E-->", "new")
        twice = up.replace_region(once, "<!--S-->", "<!--E-->", "new")
        self.assertEqual(once, twice)

    def test_missing_markers_stop_the_run(self):
        with self.assertRaises(SystemExit):
            up.replace_region("no markers here", "<!--S-->", "<!--E-->", "x")

    def test_multiline_content_is_kept(self):
        out = up.replace_region("<!--S-->\n<!--E-->", "<!--S-->", "<!--E-->", "a\nb\nc")
        self.assertIn("a\nb\nc", out)


class ResolveMarkers(unittest.TestCase):
    def test_defaults_are_used(self):
        m = up.resolve_markers({})
        self.assertEqual(m["badgesStart"], up.DEFAULT_MARKERS["badgesStart"])

    def test_data_overrides_a_default(self):
        m = up.resolve_markers({"markers": {"badgesStart": "<!--B-->"}})
        self.assertEqual(m["badgesStart"], "<!--B-->")

    def test_an_environment_variable_wins(self):
        os.environ["PROFILE_BADGES_START"] = "<!--ENV-->"
        try:
            self.assertEqual(up.resolve_markers({"markers": {"badgesStart": "<!--B-->"}})["badgesStart"], "<!--ENV-->")
        finally:
            del os.environ["PROFILE_BADGES_START"]

    def test_an_empty_override_is_ignored(self):
        m = up.resolve_markers({"markers": {"badgesStart": ""}})
        self.assertEqual(m["badgesStart"], up.DEFAULT_MARKERS["badgesStart"])


if __name__ == "__main__":
    # Print the count in the fleet's own convention, so `gate-kit claims` can read it: unittest's
    # "OK" says nothing a checker can compare against a README.
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    ran = result.testsRun
    failed = len(result.failures) + len(result.errors)
    print("%d passed, %d failed" % (ran - failed, failed))
    sys.exit(0 if failed == 0 else 1)
