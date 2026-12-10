"""Host-side checks that CI lints the runtime package with ruff and bandit (odd/tasks/addons-220-review.md S12)."""

import pathlib
import re
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
REQUIREMENTS = ROOT / "ci" / "requirements-format.txt"


def format_job():
    content = WORKFLOW.read_text(encoding="utf-8")
    return content.split("\n  format:\n", 1)[1].split("\n  targets:\n", 1)[0]


def step_run(job, name):
    """The run block of the step ``name`` of ``job``."""
    step = job.split(f"- name: {name}\n", 1)[1].split("- name:", 1)[0]
    return step.split("run: |", 1)[1]


class LintPolicyTests(unittest.TestCase):
    def test_ruff_and_bandit_are_pinned_with_the_formatters(self):
        requirements = REQUIREMENTS.read_text(encoding="utf-8").split()
        for tool in ("ruff", "bandit"):
            with self.subTest(tool):
                self.assertEqual(len([line for line in requirements if re.fullmatch(rf"{tool}==[\d.]+", line)]), 1)

    def test_format_job_installs_the_pinned_tools_then_runs_ruff_and_bandit(self):
        job = format_job()
        install = job.index("python -m pip install -r ci/requirements-format.txt")
        ruff = step_run(job, "Lint the runtime package with ruff")
        bandit = step_run(job, "Scan the runtime package with bandit")
        self.assertIn("ruff check freecad", ruff)
        self.assertIn("bandit -ll -r freecad", bandit)
        self.assertLess(install, job.index("ruff check freecad"))
        self.assertLess(install, job.index("bandit -ll -r freecad"))
        self.assertNotIn("continue-on-error", job, "Lint findings must fail the build")

    def test_ruff_config_matches_black_and_selects_the_review_rules(self):
        with open(ROOT / "pyproject.toml", "rb") as handle:
            config = tomllib.load(handle)["tool"]
        self.assertEqual(config["ruff"]["line-length"], config["black"]["line-length"])
        self.assertEqual(config["ruff"]["target-version"], "py311")
        self.assertEqual(config["ruff"]["lint"]["select"], ["F821", "E722", "B", "S307"])


if __name__ == "__main__":
    unittest.main()
