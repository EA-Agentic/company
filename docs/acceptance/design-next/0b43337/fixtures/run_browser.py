"""Run an unchanged repository browser runner with required Chromium isolation."""
import runpy
import sys
from sandbox_for_tests import pytest_configure

pytest_configure()
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
