"""CI, deployment, and repository-hygiene contract tests."""

from __future__ import annotations

from pathlib import Path

from scripts.check_repository_hygiene import scan_repository, scan_text


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_render_blueprint_uses_fixed_read_only_demo_and_manual_deploys() -> None:
    blueprint = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "runtime: python" in blueprint
    assert "plan: free" in blueprint
    assert "--count 1000 --seed 42" in blueprint
    assert "TIP_ENVIRONMENT" in blueprint and "production" in blueprint
    assert "TIP_DATA_SOURCE" in blueprint and "csv" in blueprint
    assert "TIP_ALLOWED_HOSTS" in blueprint
    assert "healthCheckPath: /health/ready" in blueprint
    assert "autoDeployTrigger: off" in blueprint
    assert "DATABASE_URL" not in blueprint


def test_ci_runs_offline_postgresql_and_browser_jobs_without_artifacts() -> None:
    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert 'python -m pytest -m "not integration and not e2e"' in workflow
    assert "postgres:16-alpine" in workflow
    assert "transaction_intelligence_test" in workflow
    assert "python -m pytest -m integration" in workflow
    assert "python -m playwright install --with-deps chromium" in workflow
    assert "python -m pytest -m e2e" in workflow
    assert "python -m scripts.check_repository_hygiene" in workflow
    assert "actions/upload-artifact" not in workflow


def test_deployment_python_version_is_explicit() -> None:
    assert (PROJECT_ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.13.2"


def test_dependency_updates_are_reviewed_for_python_and_actions() -> None:
    configuration = (PROJECT_ROOT / ".github" / "dependabot.yml").read_text(
        encoding="utf-8"
    )
    assert "package-ecosystem: pip" in configuration
    assert "package-ecosystem: github-actions" in configuration
    assert configuration.count("interval: monthly") == 2


def test_hygiene_scanner_detects_credentials_and_absolute_home_paths() -> None:
    findings = scan_text(
        "unsafe.txt",
        "DATABASE_URL=postgresql://real_user:real_secret@db.example/demo\n"  # HYGIENE_TEST_FIXTURE
        "C:\\Users\\PrivateUser\\project\n",
    )
    assert {item.rule for item in findings} == {
        "database_credentials",
        "absolute_home_path",
    }


def test_repository_hygiene_has_no_findings() -> None:
    assert scan_repository(PROJECT_ROOT) == ()
