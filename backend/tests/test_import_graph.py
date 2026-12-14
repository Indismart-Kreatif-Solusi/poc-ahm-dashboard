"""Boundary enforcement: impor lintas komponen yang dilarang."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_identity_model_does_not_depend_on_monitoring():
    imports = _imports(APP / "models" / "auth.py")
    assert not any(name.startswith("app.models.monitoring") for name in imports)


def test_topology_service_does_not_read_detections():
    source = (APP / "services" / "master.py").read_text(encoding="utf-8")
    assert "Detection" not in source
    assert "detections" not in source


def test_deps_is_auth_only():
    imports = _imports(APP / "deps.py")
    assert "app.models" in imports
    assert not any(name == "app.models.Zone" for name in imports)
    # deps boleh memuat User, bukan Zone.
    source = (APP / "deps.py").read_text(encoding="utf-8")
    assert "Zone" not in source


def test_adapters_do_not_import_routes():
    for path in (APP / "adapters").glob("*.py"):
        imports = _imports(path)
        assert not any(name.startswith("app.routes") for name in imports), path


def test_services_do_not_import_routes_or_adapters():
    for path in (APP / "services").glob("*.py"):
        imports = _imports(path)
        assert not any(
            name.startswith(("app.routes", "app.adapters")) for name in imports
        ), path


def test_core_does_not_know_component_constraints():
    source = (APP / "core" / "errors.py").read_text(encoding="utf-8")
    assert "uq_zones" not in source
    assert "uq_cameras" not in source
    assert "uq_floors" not in source
