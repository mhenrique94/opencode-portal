"""Carregador do script `bin/oc-portal` para os testes."""

import importlib.util
import sys
from contextlib import redirect_stderr, redirect_stdout
from importlib.machinery import SourceFileLoader
from io import StringIO
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
PORTAL_PATH = REPO_ROOT / "bin" / "oc-portal"


def load_portal():
    """Importa `bin/oc-portal` como módulo, sem executar a CLI."""
    loader = SourceFileLoader("oc_portal", str(PORTAL_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise AssertionError(f"não foi possível carregar {PORTAL_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    loader.exec_module(module)
    return module


def run_cli(portal, argv, stdin_text=""):
    """Executa `main()` com stdin/stdout/stderr isolados."""
    stdout = StringIO()
    stderr = StringIO()
    with mock.patch("sys.stdin", StringIO(stdin_text)):
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = portal.main(list(argv))
    return code, stdout.getvalue(), stderr.getvalue()
