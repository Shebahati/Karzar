"""Deploy safety selftests for admin-only script (mocked docker; no production)."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELFTEST = ROOT / "deploy/staging/scripts/test-deploy-admin-only.sh"


def test_admin_only_deploy_selftests_pass() -> None:
    proc = subprocess.run(
        ["bash", str(SELFTEST)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
