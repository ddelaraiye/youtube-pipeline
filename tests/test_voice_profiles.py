"""M3 acceptance §12.5: voice profile creation, cloning-consent rule and
provider independence."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.voice import VoiceProfileRegistry


@pytest.fixture
def voices(conn):
    return VoiceProfileRegistry(conn)


def test_voice_profile_creation_and_roles(voices):
    narration = voices.create(
        name="Storyteller A", intended_role="NARRATION", language="en",
        accent_description="neutral American",
        voice_characteristics="warm mid-register, slightly gravelly",
        delivery_instructions="measured pace, land the action verbs",
        speaking_pace="150 wpm", emotional_range="tense-calm spectrum",
        provider_preference="kokoro_local",
        provider_config={"fallback_note": "runtime not yet authorized"})
    assert narration["voice_profile_id"].startswith("voice_")
    assert narration["intended_role"] == "NARRATION"
    assert narration["provider_preference"] == "kokoro_local"
    char_voice = voices.create(name="Kira VA", intended_role="CHARACTER",
                               language="en")
    assert voices.list(intended_role="CHARACTER") == [char_voice]
    # both roles supported (directive §4)
    assert {v["intended_role"] for v in voices.list()} == \
        {"NARRATION", "CHARACTER"}


def test_required_field_validation(voices):
    with pytest.raises(errors.InvalidStateValueError) as e:
        voices.create(name="", intended_role="NARRATION", language="en")
    assert "name" in e.value.extra["missing"]
    with pytest.raises(errors.InvalidStateValueError):
        voices.create(name="X", intended_role="AMBIENCE", language="en")


def test_cloned_voice_requires_documented_consent(voices):
    # directive §4: no cloning a real person's voice without documented
    # authorization - a cloned profile without a consent_record is refused
    with pytest.raises(errors.InvalidStateValueError):
        voices.create(name="Clone", intended_role="CHARACTER", language="en",
                      rights_consent={"cloned": True})
    ok = voices.create(
        name="Licensed Clone", intended_role="CHARACTER", language="en",
        rights_consent={"cloned": True,
                        "consent_record": "signed release 2026-11-30",
                        "subject": "owner's own voice"})
    assert ok["rights_consent"]["consent_record"].startswith("signed")


def test_provider_identity_stays_separate_from_provider_implementation(
        voices):
    """provider_preference is DATA on the profile; it never creates a
    connection (the kokoro lane remains declared-not-connected)."""
    vp = voices.create(name="Narrator", intended_role="NARRATION",
                       language="en", provider_preference="kokoro_local")
    assert vp["provider_preference"] == "kokoro_local"
    from avp.providers.registry import ProviderRegistry
    with pytest.raises(errors.ProviderNotConnected):
        ProviderRegistry().create_adapter("kokoro_local", None, None)


def test_archive(voices):
    vp = voices.create(name="Temp", intended_role="NARRATION", language="en")
    archived = voices.archive(vp["voice_profile_id"])
    assert archived["status"] == "ARCHIVED"
    assert voices.list() == []  # active-only default listing
