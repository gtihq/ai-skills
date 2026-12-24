"""
Runs the engine's case scripts against the sample project.

Each case in tests/cases imports fleet.py and council.py from the folder given as its first argument and
fails with an assertion. They run in their own process because they patch module globals and environment
variables.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ENGINE = HERE.parent / "scripts" / "fleet"
CASES = sorted((HERE / "cases").glob("case_*.py"))


class EngineCases(unittest.TestCase):
    """
    One test per case script.
    """

    def run_case(self, case):
        """
        Runs one case script with the sample project and a throwaway state folder.

        :param case: Path of the case script.
        """
        env = dict(os.environ)
        env["FLEET_PROJECTS"] = str(HERE / "fixtures" / "projects")
        env["FLEET_STATE"] = tempfile.mkdtemp()
        env["PYTHONIOENCODING"] = "utf-8"
        result = subprocess.run(
            [sys.executable, "-B", str(case), str(ENGINE)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            cwd=str(HERE),
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, f"{case.name}\n{result.stdout}\n{result.stderr}")

    def test_cases_exist(self):
        """
        The case folder is not empty, so a broken glob cannot pass silently.
        """
        self.assertGreaterEqual(len(CASES), 5)


for _case in CASES:
    setattr(EngineCases, f"test_{_case.stem}", lambda self, c=_case: self.run_case(c))


if __name__ == "__main__":
    unittest.main()
