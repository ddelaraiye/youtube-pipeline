# PROVIDER CONTRACTS

**Status:** M0 deliverable, submitted for owner review.
**Principle:** blueprint §9 — business logic depends on these contracts, never on Google Flow, Fish Audio or any vendor SDK. Provider names and models are configuration data (ADR-003).

---

## 1. Contract rules

1. Four ports only: `VisualGenerationProvider`, `VoiceGenerationProvider`, `TextGenerationProvider`, `StorageBackend`. YouTube and Notion are integrations, not creative providers, and get their own thin services.
2. Every adapter declares capabilities; unsupported operations report `CAPABILITY` errors — no fake generic methods (blueprint §9.2).
3. Every external call returns a normalized result **plus a mandatory `UsageReport`** (P7). No usage report = adapter defect.
4. Every side-effecting call is wrapped with the operation-key idempotency protocol (DATA_MODEL §6).
5. Adapters translate provider errors into the common error taxonomy; raw provider payloads are stored on `generation_jobs`, never parsed by domain logic.
6. Test/development configuration resolves to `Mock*` adapters by construction — paid calls are impossible in CI (P7).

## 2. Error taxonomy

| Class | Meaning | Retry policy (STATE_MACHINE §6) |
|---|---|---|
| `TRANSIENT` | Timeout, 5xx, network | Auto-retry ≤ 3 |
| `QUOTA` | Provider/channel quota exhausted | Pause + notify |
| `BUDGET` | Pre-flight estimate exceeds job budget | Hard stop |
| `CAPABILITY` | Request unsupported by declared capabilities | No retry; fix request/config |
| `PERMANENT` | Invalid request, auth, content policy | No auto-retry |

## 3. Usage and cost contract (P7)

```python
@dataclass(frozen=True)
class UsageReport:
    provider_id: str
    model_id: str | None
    operation: str                 # generate_video / generate_image / synthesize_speech / generate_text
    units: float                   # video seconds, image count, tts bytes, tokens...
    unit_type: str                 # video_seconds | image_count | tts_bytes | tokens | other
    estimated_cost_minor: int      # before-call estimate; adapters keep a current price table
    currency: str                  # ISO 4217
    provider_request_ref: str | None
    is_paid: bool                  # False for free-tier/mock paths
```

Pre-flight: `estimate_cost(request) -> UsageReport` is available for **every** operation and is invoked by the application layer **before** submission. The application enforces the job budget gate (ADR-008). Post-call: the adapter persists the executed `UsageReport` into `usage_records`.

## 4. VisualGenerationProvider

```python
class VisualGenerationProvider(Protocol):
    def capabilities(self) -> VisualCapabilities: ...
    def estimate_cost(self, request: VisualRequest) -> UsageReport: ...
    def generate_image(self, request: VisualRequest) -> GenerationTicket: ...
    def generate_video(self, request: VisualRequest) -> GenerationTicket: ...
    def get_job_status(self, ticket: GenerationTicket) -> ProviderJobStatus: ...
    def retrieve_asset(self, ticket: GenerationTicket) -> RetrievedAsset: ...
    def cancel_job(self, ticket: GenerationTicket) -> None: ...
```

```python
@dataclass(frozen=True)
class VisualCapabilities:
    operations: set[str]              # {"generate_image"} | {"generate_video", ...}
    reference_images: bool            # can accept approved reference images (P4)
    max_clip_seconds: int | None
    supported_aspect_ratios: list[str]   # e.g. ["16:9", "9:16"]
    supported_resolutions: list[str]
    native_audio: bool
    video_extension: bool             # can extend an existing clip
    deterministic: bool               # mocks: True; live providers: False
```

`VisualRequest` carries: scene context, prompt text, reference asset IDs (registry checksums resolved to bytes by the storage layer), character version bundle (reference images + style guidelines + continuity rules), duration, aspect ratio, resolution, and the operation key. The adapter never sees Notion, the database schema, or job state.

**Route A — Google Flow (manual, ADR-004).** Not a generation provider. An **import route** in the application layer: an asset request is surfaced to the operator; the operator works in Flow; the exported file is registered through the standard asset pipeline with `source_type="flow_manual"`, plus operator, Flow project/asset references where available, and license metadata. It must never be described or modelled as automated (blueprint §9.1).

**Route B — Official Google APIs (automated).** Verified state as of 2026-11-29 (evidence in M0_VERIFICATION_RECORD §4): Veo 3.1 *preview* models in the Gemini API were retired 2026-10-22; `gemini-omni-1.1-flash` is the GA Gemini API video model (paid tier, ~3–10 s clips, extension to ~40 s, 720p/1080p, 16:9/9:16, native audio, image-to-video, video editing/extension); Veo 3.1 remains available on Google's enterprise platform. **Model IDs, prices and limits must be re-verified against official documentation at M3 implementation time before the first paid call** — the adapter exists precisely so this volatility stays inside one module.

**Route C — External import.** Local files, licensed stock, user-supplied assets → same registration pipeline with license metadata mandatory before `VALIDATED`.

## 5. VoiceGenerationProvider

```python
class VoiceGenerationProvider(Protocol):
    def capabilities(self) -> VoiceCapabilities: ...
    def estimate_cost(self, request: SpeechRequest) -> UsageReport: ...
    def synthesize_speech(self, request: SpeechRequest) -> GenerationTicket: ...
    def get_job_status(self, ticket: GenerationTicket) -> ProviderJobStatus: ...
    def retrieve_audio(self, ticket: GenerationTicket) -> RetrievedAudio: ...
```

`SpeechRequest`: voice profile reference (provider voice ref resolved by the voice registry), text, language, delivery parameters (emotion/style per line — performance varies, identity persists), format (mp3/wav/pcm/opus), and operation key. Segments are per script line — never one giant file (blueprint §9.3).

**Timestamps (ADR-005):** verified that Fish Audio's Python SDK returns word-level timestamps (`convert_with_timestamps()`; character-level for languages without spaces). The contract therefore defines:

```python
class TimingProvider(Protocol):
    def timed_transcript(self, audio_asset_id: str, expected_text: str) -> TimedSegments: ...
```

Two implementations: `FishAudioNativeTiming` (primary) and `WhisperAlignerTiming` (fallback, local whisper.cpp). Subtitles consume `TimedSegments` and never raw provider output. Timing validity is checked (monotonic, non-negative, within video duration — blueprint §12.4).

**Authorization:** cloned voices require the `voice_profiles.authorization_record` before any synthesis call; the adapter refuses otherwise.

## 6. TextGenerationProvider

Used for research synthesis, script drafting, scene planning, metadata suggestions. Same shape as the others (`generate_text`, `estimate_cost`, capabilities). Provider-flexible by design; the concrete choice is an owner decision at M2 implementation time. Output is always persisted as versioned `scripts`/research records with provenance — research and scripting are separate steps with retained sources (ChatGPT session decision, 2026-11-29).

## 7. StorageBackend

```python
class StorageBackend(Protocol):
    def put(self, key: str, source_path: Path) -> StoredObject: ...      # returns uri + sha256 + size
    def get(self, key: str) -> Path: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...
    def uri_for(self, key: str) -> str: ...
```

MVP implementation: `LocalStorageBackend` under the blueprint §10.4 job-scoped tree. No local paths in application logic — only keys and backend URIs. Object-storage implementation can be added later without touching call sites.

## 8. Mock providers (test contract)

`MockVisualProvider`, `MockVoiceProvider`, `MockTextProvider`: deterministic, zero-cost, fixture-backed (tiny generated media), `deterministic=True`, `is_paid=False`. Test configuration binds these by default; end-to-end tests run the full lifecycle with them (blueprint §24). Live adapters are exercised by explicitly-tagged, owner-authorized integration runs only.

## 9. Adapter implementation checklist (mandatory before any adapter goes live)

1. Official documentation verified (model IDs, limits, prices, auth, regions) — recorded with URLs and date.
2. Capability declaration written conservatively (declare only what was verified).
3. Sandbox test call made and its `UsageReport` validated against the provider's own pricing.
4. Contract tests pass (normalized result shape, error mapping, usage persistence).
5. ToS/region/licensing constraints recorded on the provider config.
6. Owner authorization for paid usage confirmed for the environment in question.
