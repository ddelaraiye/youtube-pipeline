"""Shared fixtures: isolated workspace per test (temp dirs), migrated DB,
and a TestClient for the service API. paid_ops_enabled defaults to False;
tests that exercise the paid lane construct their own Settings with the flag
true (the owner-ceremony simulation) - the structural block is asserted in
test_config_safety.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from avp.bootstrap import initialize          # noqa: E402
from avp.config import Settings               # noqa: E402
from avp.db import connect                    # noqa: E402


def make_settings(tmp_path: Path, paid_ops_enabled: bool = False) -> Settings:
    return Settings(
        env_name="test",
        db_path=tmp_path / "data" / "production.sqlite3",
        checkpoint_db_path=tmp_path / "data" / "checkpoints.sqlite3",
        storage_root=tmp_path / "media",
        log_file=None,
        paid_ops_enabled=paid_ops_enabled,
    )


@pytest.fixture
def settings(tmp_path) -> Settings:
    s = make_settings(tmp_path)
    initialize(s)
    return s


@pytest.fixture
def paid_settings(tmp_path) -> Settings:
    """Owner-ceremony simulation: paid_ops_enabled=true (never the default)."""
    s = make_settings(tmp_path, paid_ops_enabled=True)
    initialize(s)
    return s


@pytest.fixture
def conn(settings):
    c = connect(settings.db_path)
    yield c
    c.close()


@pytest.fixture
def client(settings):
    from fastapi.testclient import TestClient

    from avp.service.main import create_app
    app = create_app(settings)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture
def job_id(conn) -> str:
    from avp.repos import JobsRepo
    return JobsRepo(conn).create(title="Test job")["job_id"]


# ---------------------------------------------------------------------------
# M3 helpers: a job carried through the full M2 content pipeline to a
# validated production-ready manifest (prerequisite for generation requests)
# ---------------------------------------------------------------------------
def build_pipeline_job(conn, storage, *, title="Rooftop chase at dawn",
                       description="A courier is chased across city rooftops"
                                   " by a drone.",
                       audience="action short-film fans, 18-34"):
    from avp.content.generation import ScriptGenerationService
    from avp.content.ideas import IdeasRepo
    from avp.content.manifest import ManifestBuilder, ManifestValidator
    from avp.content.scripts import ScriptsRepo
    from avp.repos import JobsRepo

    ideas = IdeasRepo(conn)
    idea = ideas.create(
        title=title, description=description, intended_audience=audience,
        format_profile_id="prof_action_cinematic", language="en",
        target_duration_seconds=60)
    job = ideas.create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    job_id = job["job_id"]
    jobs = JobsRepo(conn)
    jobs.transition(job_id, "RESEARCHING", actor="test", reason="accept")
    service = ScriptGenerationService(conn, storage, None)
    service.generate(job_id)
    scripts = ScriptsRepo(conn, storage)
    scripts.approve(job_id, None)
    breakdown_repo = __import__(
        "avp.content.breakdown", fromlist=["SceneBreakdownRepo"]
    ).SceneBreakdownRepo(conn, storage)
    breakdown_repo.build_from_script(job_id)
    builder = ManifestBuilder(conn, storage)
    built = builder.build(job_id)
    validator = ManifestValidator(conn, storage)
    validation = validator.validate_manifest(
        job_id, built["manifest"]["manifest_id"])
    return {"job_id": job_id, "idea_id": idea["idea_id"],
            "breakdown": breakdown_repo.get_latest(job_id),
            "manifest": built["manifest"], "manifest_content": built["content"],
            "validation": validation}


@pytest.fixture
def pipeline_job(conn, settings):
    """A PLANNING-stage job with a validated production-ready manifest."""
    from avp.storage import StorageBackend
    return build_pipeline_job(conn, StorageBackend(settings.storage_root))
