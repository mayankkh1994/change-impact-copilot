"""The app never starts the WMI query that can crash Python at exit (python/cpython#163380)."""

import platform
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "scripts"

# Records each query instead of making it, before anything else is imported.
RECORD = """
import sys, _wmi
queries = []
def record(query):
    queries.append(query)
    raise OSError
_wmi.exec_query = record
"""
USE_CLIENT = """
import httpx2
from change_impact.anthropic_client import AnthropicClient
from change_impact.model_client import ModelError
AnthropicClient("fake-key-for-tests")._connect([]).close()  # with the real transport, unused
stub = httpx2.MockTransport(lambda request: httpx2.Response(401))
try:
    AnthropicClient("fake-key-for-tests", stub).read("synthetic text")
except ModelError as error:
    assert error.kind == "key_refused"
"""
REPORT = """
import platform
assert platform.uname().system == "Windows"
print(len(queries))
"""


def count_queries(code):
    result = subprocess.run(
        [sys.executable, "-c", RECORD + code + REPORT, SCRIPTS], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    return int(result.stdout)


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has WMI")
@pytest.mark.parametrize(
    "entry",
    ["import change_impact.__main__", "sys.path.insert(0, sys.argv[1]); import live_check"],
)
def test_the_client_never_asks_wmi(entry):
    assert count_queries("") > 0  # so this test would notice a query
    assert count_queries(entry + USE_CLIENT) == 0


def test_the_test_process_never_asks_wmi():
    assert getattr(platform, "_wmi", None) is None
