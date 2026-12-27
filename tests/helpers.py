"""Carregador do script `bin/oc-portal` para os testes."""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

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
