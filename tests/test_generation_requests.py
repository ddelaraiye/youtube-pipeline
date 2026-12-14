"""M3 acceptance §12.9/§12.10/§12.11/§12.13/§12.14: generation-request
lifecycle, mock execution, retries without duplicate registrations, recovery
of lost successes, import lane, complete history."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.characters import CharacterRegistry
from avp.creative.generation import GenerationService
from avp.creative.references import ReferenceManager
from avp.creative.rights import RightsRepo
from avp.creative.voice import VoiceProfileRegistry
from avp.storage import StorageBackend


@pytest.fixture
def storage(settings):
    return StorageBackend(settings.storage_root)


@pytest.fixture
def service(conn, storage, settings):
    return GenerationService(conn, storage, settings)


@pytest.fixture
def refs(conn, settings):
    return ReferenceManager(conn, StorageBackend(settings.storage_root))


@pytest.fixture
def characters(conn):
    return CharacterRegistry(conn)


def _image_request(service, repos, pipeline_job, refs, characters, *,
                   with_character=True):
    """A fully provisioned image request against the pipeline job."""
    job_id = pipeline_job["job_id"]
    bd = pipeline_job["breakdown"]
    scene_id = bd["scenes"][0]["scene_id"]
    shot_id = bd["scenes"][0]["shots"][0]["shot_id"]
    char_ids, ref_ids = [], []
    if with_character:
        c = characters.create(name="Kira Vale", description="courier")
        v1 = characters.create_version(
            c["character_id"],
            visual_identity={"appearance": "late-20s courier, black undercut",
                             "clothing_and_accessories": "charcoal hoodie"},
            change_note="initial design")
        characters.set_version_status(v1["character_version_id"], "APPROVED")
        characters.associate(v1["character_version_id"], job_id=job_id,
                             scene_id=scene_id, shot_id=shot_id)
        char_ids = [v1["character_version_id"]]
        ref = refs.register(data=b"face-sheet", file_name="face.png",
                            reference_category="CHARACTER_REFERENCE",
                            character_id=c["character_id"],
                            source_type="system_generated")
        refs.set_approval(ref["reference_id"], "VALIDATED")
        ref_ids = [ref["reference_id"]]
    return repos.create(
        job_id, provider_id="mock_visual", operation="generate_image",
        prompt="Kira vaults the rooftop gap at dawn, 9:16",
        parameters={"resolution": "720p"}, scene_id=scene_id,
        shot_id=shot_id, character_version_ids=char_ids,
        reference_asset_ids=ref_ids,
        manifest_id=pipeline_job["manifest"]["manifest_id"],
        manifest_version=pipeline_job["manifest"]["version"])


def test_request_lifecycle_happy_path(service, conn, settings, pipeline_job,
                                      refs, characters):
    repos = service.repos
    req = _image_request(service, repos, pipeline_job, refs, characters)
    assert req["status"] == "REQUESTED"
    assert req["request_id"].startswith("genreq_")
    assert req["character_version_ids"] and req["reference_asset_ids"]
    assert req["manifest_version"] == pipeline_job["manifest"]["version"]
    # invalid transition is rejected (REQUESTED -> SUBMITTED)
    with pytest.raises(errors.GenerationStateError):
        repos.transition(req["request_id"], "SUBMITTED")
    result = service.validate(req["request_id"])
    assert result["status"] == "READY"
    executed = service.execute(req["request_id"])
    assert executed["status"] == "COMPLETED"
    assert len(executed["output_asset_ids"]) == 1
    asset = conn.execute("SELECT * FROM assets WHERE asset_id=?",
                         (executed["output_asset_ids"][0],)).fetchone()
    assert asset["asset_type"] == "IMAGE"
    assert asset["source_type"] == "api_automated"
    assert asset["provider_id"] == "mock_visual"
    assert asset["input_fingerprint"]
    # complete state history recorded
    final = repos.get(req["request_id"])
    states = [h["to"] for h in final["state_history"]]
    assert states == ["REQUESTED", "VALIDATING", "READY", "SUBMITTED",
                      "PROCESSING", "COMPLETED"]
    # generation history: one generation_jobs row per attempt (DATA_MODEL §3.11)
    rows = conn.execute(
        "SELECT * FROM generation_jobs WHERE operation_key LIKE ?",
        (f"%:{req['request_id']}:%",)).fetchall()
    assert len(rows) == 1 and rows[0]["status"] == "SUCCEEDED"
    assert rows[0]["asset_id"] == asset["asset_id"]


def test_requests_require_manifest_ready_job_state(service, conn, settings):
    from avp.content.ideas import IdeasRepo
    from avp.repos import JobsRepo
    from avp.storage import StorageBackend
    from tests.conftest import build_pipeline_job
    from avp.content.breakdown import SceneBreakdownRepo
    ideas = IdeasRepo(conn)
    idea = ideas.create(title="Early job", description="d",
                        intended_audience="a",
                        format_profile_id="prof_action_cinematic",
                        language="en")
    job = ideas.create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
    # job still in IDEA -> refused
    with pytest.raises(errors.ContentStateError):
        service.repos.create(job["job_id"], provider_id="mock_visual",
                             operation="generate_image")


def test_validation_rejects_unconnected_provider(service, pipeline_job):
    repos = service.repos
    req = repos.create(pipeline_job["job_id"], provider_id="kokoro_local",
                       operation="synthesize_speech",
                       prompt="narration line")
    # a voice profile is also required for speech
    result = service.validate(req["request_id"])
    assert result["status"] == "REJECTED"
    codes = {r["code"] for r in result["reasons"]}
    assert "PROVIDER_NOT_CONNECTED" in codes
    assert "VOICE_PROFILE_REQUIRED" in codes
    final = repos.get(req["request_id"])
    assert final["status"] == "REJECTED"
    assert final["failure"]["stage"] == "VALIDATING"


def test_validation_rejects_capability_mismatch(service, pipeline_job,
                                                characters):
    """A provider that does not advertise character-reference support cannot
    take a request that carries character versions (directive §5)."""
    repos = service.repos
    c = characters.create(name="Solo", description="d")
    v1 = characters.create_version(
        c["character_id"],
        visual_identity={"appearance": "drone operator"}, change_note="v1")
    req = repos.create(
        pipeline_job["job_id"], provider_id="mock_free",
        operation="generate_image", prompt="drone POV",
        character_version_ids=[v1["character_version_id"]])
    result = service.validate(req["request_id"])
    assert result["status"] == "REJECTED"
    codes = {r["code"] for r in result["reasons"]}
    assert "CHARACTER_SUPPORT_MISSING" in codes


def test_duration_and_resolution_constraints_enforced(service, pipeline_job):
    repos = service.repos
    req = repos.create(
        pipeline_job["job_id"], provider_id="mock_visual",
        operation="generate_video", prompt="chase",
        parameters={"duration_seconds": 60.0, "resolution": "720p"})
    result = service.validate(req["request_id"])
    assert result["status"] == "REJECTED"
    codes = {r["code"] for r in result["reasons"]}
    assert "DURATION_CONSTRAINT_EXCEEDED" in codes


def test_rights_prohibited_blocks_request(service, pipeline_job, refs):
    repos = service.repos
    ref = refs.register(data=b"blocked", file_name="blocked.png",
                        reference_category="ENVIRONMENT_REFERENCE",
                        environment_label="stolen footage location",
                        source_type="external_import")
    rights = RightsRepo(service.conn)
    rights.assert_status(subject_type="REFERENCE",
                         subject_id=ref["reference_id"],
                         rights_status="PROHIBITED",
                         notes="unlicensed third-party footage")
    req = repos.create(pipeline_job["job_id"], provider_id="mock_visual",
                       operation="generate_image", prompt="alley",
                       reference_asset_ids=[ref["reference_id"]])
    result = service.validate(req["request_id"])
    assert result["status"] == "REJECTED"
    assert "RIGHTS_PROHIBITED" in {r["code"] for r in result["reasons"]}


def test_voice_synthesis_lifecycle_audio_asset(service, pipeline_job):
    voices = VoiceProfileRegistry(service.conn)
    vp = voices.create(name="Storyteller", intended_role="NARRATION",
                       language="en", speaking_pace="150 wpm")
    repos = service.repos
    req = repos.create(pipeline_job["job_id"], provider_id="mock_voice",
                       operation="synthesize_speech",
                       prompt="The city never sleeps.",
                       voice_profile_id=vp["voice_profile_id"])
    assert service.validate(req["request_id"])["status"] == "READY"
    executed = service.execute(req["request_id"])
    assert executed["status"] == "COMPLETED"
    asset = service.assets.get(executed["output_asset_ids"][0])
    assert asset["asset_type"] == "AUDIO"
    assert asset["audio_sample_rate"] == 8000
    assert asset["duration_seconds"] > 0


def test_import_lane_flow_assisted(service, pipeline_job, refs):
    """Human-assisted lanes yield IMPORT_REQUIRED; the produced media enters
    through complete_import into the SAME registry with license metadata."""
    repos = service.repos
    req = repos.create(pipeline_job["job_id"], provider_id="flow",
                       operation="generate_video", prompt="drone chase",
                       parameters={"duration_seconds": 6.0})
    result = service.validate(req["request_id"])
    assert result["status"] == "IMPORT_REQUIRED"
    with pytest.raises(errors.InvalidStateValueError):
        service.execute(req["request_id"])
    done = service.complete_import(
        req["request_id"], data=b"imported-clip-bytes",
        file_name="drone_chase.mp4",
        license_metadata={"license_ref": "owner-produced via Flow UI",
                          "source_attribution": "human-assisted Flow lane"})
    assert done["status"] == "COMPLETED"
    asset = service.assets.get(done["output_asset_ids"][0])
    assert asset["asset_type"] == "VIDEO"
    assert asset["source_type"] == "external_import"
    assert asset["license_metadata"]["license_ref"].startswith("owner-produced")
    # import with no license metadata refused (DATA_MODEL §9)
    req2 = repos.create(pipeline_job["job_id"], provider_id="asset_import",
                        operation="import_reference")
    service.validate(req2["request_id"])
    assert service.repos.get(req2["request_id"])["status"] == "IMPORT_REQUIRED"
    with pytest.raises(errors.InvalidStateValueError):
        service.complete_import(req2["request_id"], data=b"x",
                                file_name="x.bin", license_metadata={})


def test_retry_after_failure_registers_no_duplicates(service, conn, settings,
                                                     pipeline_job, refs,
                                                     characters):
    repos = service.repos
    req = _image_request(service, repos, pipeline_job, refs, characters)
    service.validate(req["request_id"])
    # force attempt 1 to fail: create the mock_visual window, then drain it
    from avp.ledger import AllowanceLedger
    AllowanceLedger(conn).ensure_window("mock_visual", "RECURRING_ALLOWANCE",
                                        "DAY", 50, "flow_credits")
    conn.execute("UPDATE allowance_ledger SET units_used=units_granted"
                 " WHERE provider_id='mock_visual'")
    with pytest.raises(errors.AllowanceExhaustedError):
        service.execute(req["request_id"])
    failed = repos.get(req["request_id"])
    assert failed["status"] == "FAILED"
    assert failed["failure"]["error_class"] == "ALLOWANCE_EXHAUSTED"
    assert failed["attempt"] == 1
    assert conn.execute("SELECT COUNT(*) AS c FROM assets WHERE"
                        " job_id=?", (failed["job_id"],)).fetchone()["c"] == 0
    # restore allowance, then retry (FAILED -> READY -> SUBMITTED -> ...)
    conn.execute("UPDATE allowance_ledger SET units_used=0"
                 " WHERE provider_id='mock_visual'")
    done = service.retry(req["request_id"])
    assert done["status"] == "COMPLETED"
    assert done["reused"] is False
    assets = conn.execute("SELECT * FROM assets WHERE job_id=?",
                          (failed["job_id"],)).fetchall()
    assert len(assets) == 1  # exactly one registration across both attempts
    history = [h["to"] for h in repos.get(req["request_id"])["state_history"]]
    assert history == ["REQUESTED", "VALIDATING", "READY", "SUBMITTED",
                       "PROCESSING", "FAILED", "READY", "SUBMITTED",
                       "PROCESSING", "COMPLETED"]
    rows = conn.execute(
        "SELECT * FROM generation_jobs WHERE operation_key LIKE ?"
        " ORDER BY attempt", (f"%:{req['request_id']}:%",)).fetchall()
    assert [r["status"] for r in rows] == ["FAILED", "SUCCEEDED"]


def test_lost_success_reconciles_without_duplicates(service, conn, settings,
                                                    pipeline_job, refs,
                                                    characters):
    """A crash between asset registration and COMPLETED must reconcile, not
    re-execute (DATA_MODEL §6: reconcile, never blind retry)."""
    repos = service.repos
    req = _image_request(service, repos, pipeline_job, refs, characters)
    service.validate(req["request_id"])
    executed = service.execute(req["request_id"])
    asset_id = executed["output_asset_ids"][0]
    # simulate the lost completion: roll the request back to PROCESSING
    conn.execute("UPDATE generation_requests SET status='PROCESSING'"
                 " WHERE request_id=?", (req["request_id"],))
    recovered = service.execute(req["request_id"])
    assert recovered["status"] == "COMPLETED"
    assert recovered["reused"] is True
    assert recovered["output_asset_ids"] == [asset_id]
    assets = conn.execute("SELECT * FROM assets WHERE job_id=?",
                          (req["job_id"],)).fetchall()
    assert len(assets) == 1  # no duplicate registration


def test_same_inputs_reuse_the_same_asset(service, conn, settings,
                                          pipeline_job, refs, characters):
    """DATA_MODEL §4: two regeneration requests with the same fingerprint
    are the same asset - the existing one is reused, no new generation."""
    repos = service.repos
    r1 = _image_request(service, repos, pipeline_job, refs, characters)
    service.validate(r1["request_id"])
    e1 = service.execute(r1["request_id"])
    bd = pipeline_job["breakdown"]
    c = characters.list()[0]
    r2 = repos.create(
        pipeline_job["job_id"], provider_id="mock_visual",
        operation="generate_image",
        prompt="Kira vaults the rooftop gap at dawn, 9:16",
        parameters={"resolution": "720p"},
        scene_id=bd["scenes"][0]["scene_id"],
        shot_id=bd["scenes"][0]["shots"][0]["shot_id"],
        character_version_ids=r1["character_version_ids"],
        reference_asset_ids=r1["reference_asset_ids"],
        manifest_id=pipeline_job["manifest"]["manifest_id"],
        manifest_version=pipeline_job["manifest"]["version"])
    service.validate(r2["request_id"])
    e2 = service.execute(r2["request_id"])
    assert e2["output_asset_ids"] == e1["output_asset_ids"]
    assert e2["reused"] is False
    assets = conn.execute("SELECT * FROM assets WHERE job_id=? AND"
                          " asset_type='IMAGE'",
                          (r1["job_id"],)).fetchall()
    assert len(assets) == 1


def test_cancel_and_expire(service, pipeline_job, characters):
    repos = service.repos
    c = characters.create(name="Scrap", description="d")
    v1 = characters.create_version(c["character_id"],
                                   visual_identity={"appearance": "x"},
                                   change_note="v1")
    req = repos.create(pipeline_job["job_id"], provider_id="mock_visual",
                       operation="generate_image", prompt="x",
                       character_version_ids=[v1["character_version_id"]])
    # character versions carried in a REQUEST are not yet frozen (only
    # association/manifest/asset usage freezes them)
    assert characters.get_version(v1["character_version_id"])[
        "status"] == "DRAFT"
    cancelled = service.cancel(req["request_id"], reason="superseded")
    assert cancelled["status"] == "CANCELLED"
    with pytest.raises(errors.GenerationStateError):
        service.cancel(req["request_id"])
    req2 = repos.create(pipeline_job["job_id"], provider_id="mock_visual",
                        operation="generate_image", prompt="y")
    service.validate(req2["request_id"])
    expired = service.expire(req2["request_id"])
    assert expired["status"] == "EXPIRED"


def test_execution_requires_validated_request(service, pipeline_job):
    repos = service.repos
    req = repos.create(pipeline_job["job_id"], provider_id="mock_visual",
                       operation="generate_image", prompt="never validated")
    with pytest.raises(errors.GenerationStateError):
        service.execute(req["request_id"])
