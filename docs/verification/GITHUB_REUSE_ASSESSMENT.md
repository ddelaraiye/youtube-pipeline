# GitHub Reuse Assessment

**AI Video Production Platform — Open-Source Discovery, Verification, and Recommended Integration Architecture**

| | |
|---|---|
| Date | 2026-11-29 |
| Status | Submitted for user approval — no implementation starts before the M0 proposal is approved |
| Method | Read-only source inspection. Nothing was cloned, installed, modified, or executed. |
| Constraints honored | Production-first philosophy; $0 software cost (free-for-commercial software and free services only); provider abstraction; character consistency; observability; cost tracking; graceful recovery; output quality |
| Governing principle | "Reuse before building. Integrate before rewriting. Build only what is missing." |

---

## 0. How to read this document

Every candidate carries exactly one classification, as instructed:

- **ADOPT_SYSTEM** — a complete production system we could adopt (drive it, extend it, replace parts of it).
- **EXTRACT_SUBSYSTEM** — a subsystem or library we can use as a component (as a dependency, vendored module, or via its API).
- **ADAPT_WORKFLOW** — a workflow/pipeline pattern we can adapt — usually the design, not the code.
- **REFERENCE_STUDY** — a reference implementation worth studying; not integrated.
- **REJECT** — excluded, with the concrete reason stated.

Each serious candidate carries the eleven mandated fields under canonical labels (Repository & URL; Capabilities & specific reusable functionality; License & commercial implications; Dependencies, hardware & paid requirements; Maintenance & security; Relevant code / modules / entry points; Proposed integration method; Could replace / remaining we must build; Recommendation). REJECT candidates and multi-candidate reject/summary blocks use a compact format (verified evidence + reason + recommendation). Every claim of license, date, version, quota, or hardware figure in this document comes from evidence actually fetched during this session: license files on `raw.githubusercontent.com`, commit Atom feeds, package manifests (`pyproject.toml`, `requirements.txt`, `package.json`), README hardware tables, Hugging Face model-card license tags, and official `developers.google.com` documentation. Anything that could not be confirmed is explicitly marked **UNVERIFIED**.

## 1. Methodology

**Coverage.** All eleven mandated areas were researched by four parallel read-only research tracks; findings for the repositories that would form the recommended core were then independently spot-verified (license text re-fetched and commit recency re-checked directly).

**Verification dimensions applied to every serious candidate** (per the refinement brief; GitHub stars were never used as a ranking criterion — at most a weak sanity signal):

1. Code maturity — actual implementation, completeness, architecture, tests.
2. Maintenance — last meaningful commit, release history, open-issue activity, maintainer responsiveness.
3. Licensing — exact license text, commercial-use permission, attribution and redistribution obligations; for model repositories, code license and weights license are assessed separately.
4. Dependencies — paid APIs, proprietary weights, external accounts, GPU/VRAM requirements, infrastructure.
5. Integration — operability via Python library, REST API, CLI, MCP, or n8n, citing concrete entry points (files, classes, endpoints).
6. Extensibility — whether the architecture can accommodate our character registry, production manifests, and multiple production profiles.
7. Operational reliability — installation complexity, documented limitations, failure handling, reproducibility.

**Tooling caveat.** The GitHub REST core API (`api.github.com`) was rate-limited throughout discovery, and the GitHub MCP plugin failed on direct calls during final verification. All evidence was therefore gathered through `raw.githubusercontent.com` file fetches, `github.com/<repo>/commits.atom` feeds, the GitHub search API, the Hugging Face API, and Google documentation pages. Integrity rule enforced on every track: no claim without a fetch; anything unchecked is marked UNVERIFIED.

**Reproducibility.** No repository was cloned, installed, modified, or executed at any point; integration feasibility claims are based on reading entry-point source files and API route definitions, not on running software.

---

## 2. Executive summary — the smallest reliable combination

**Central finding: every stage of our pipeline (script → subtitles → visuals → characters → voice → render → review → publish) can be covered by mature, actively maintained, free-for-commercial components. No complete open-source system does what we need end to end — the systems that come closest (MoneyPrinterTurbo, VideoClaw, DramaClaw) each miss character-driven live-action consistency, production observability, or the license profile we need — but every individual capability exists as a clean component. The work that remains ours is the production layer on top: manifests, asset dependency graph, character registry, provider abstraction, job/checkpoint/cost tracking, and review gates.**

### 2.1 Recommended combination (one row per pipeline stage)

| Pipeline stage | Selected component(s) | License (verified) | Integration method | What we add around it |
|---|---|---|---|---|
| Orchestration | `langchain-ai/langgraph` | MIT | Embedded Python `StateGraph`, SQLite checkpoints, human-interrupt nodes | Our stage graph, asset state, cost ledger fields |
| LLM serving (script/storyboard) | `ollama/ollama` + Qwen3-8B | MIT / Apache-2.0 | OpenAI-compatible REST on localhost | Our provider adapter; prompt chains |
| Script → storyboard | **Ours** — pattern taken from `HITsz-TMG/FilmAgent` (VideoClaw, MIT) and `jbilcke-hf/ai-comic-factory` (Apache-2.0) | MIT / Apache-2.0 (patterns) | — | Thin LLM stage: shot-list JSON schema, reference-keyed prompts, JSON repair loop |
| Character identity (visuals) | `TencentARC/PhotoMaker` V2 + `tencent-ailab/IP-Adapter` | Tencent Apache-2.0 (+ exceptions) / Apache-2.0 | ComfyUI-native PhotoMaker nodes, or repo pipelines on SDXL | Our character registry that stores and versions reference images |
| Video generation | `Wan-Video/Wan2.2` (+ `Wan2.1`-1.3B low-VRAM tier) via `huggingface/diffusers`; `Lightricks/LTX-Video` as fast second profile | Apache-2.0 (code **and** weights); LTX weights: Open RAIL-M / LTX-2 community (free under $10M revenue) | diffusers pipelines (canonical); ComfyUI REST only as optional secondary adapter | Provider adapter, shot→prompt mapping, VRAM profiles, seed registry |
| Character voices | `RVC-Boss/GPT-SoVITS` | MIT (code **and** pretrained weights) | REST `api_v2.py` → `POST /tts` | Voice casting in the registry; per-line synthesis jobs |
| Narration | `hexgrad/Kokoro` | Apache-2.0 | Python `KPipeline` | Prosody rules, casting |
| Subtitles / alignment | `m-bain/whisperX` over `SYSTRAN/faster-whisper` | BSD-2-Clause / MIT | Python API (whisperX embeds faster-whisper) | Speaker→character binding, styling |
| Composition / render | `Zulko/moviepy` v2 + FFmpeg (LGPL core / GPL build for x264) + vendored `kkroening/ffmpeg-python` | MIT / LGPL-GPL / Apache-2.0 | Python library + subprocess fast paths | Manifest→clip compiler, encode profiles |
| Pacing utility | `wyattblue/auto-editor` | Unlicense (public domain) | CLI subprocess | Pacing profiles per production |
| Review / QA | `kajisho5/ffmpeg-skill` (measure-verify toolbox) + audit-gate pattern from `wanshuiyin/ARIS-Movie-Director` | MIT / MIT | MCP/CLI tools + adapted pattern | QA policies, verdict gates, retry budgets |
| Publish | `googleapis/google-api-python-client` + `google-auth(-oauthlib)` | Apache-2.0 | Python: installed-app OAuth → resumable `videos().insert` | Thin upload wrapper, quota accounting |
| Post-publish QA | `yt-dlp` | Unlicense | CLI / Python metadata checks | Publish assertions |

**Hardware reality check (the one real cost driver).** Only two stages need a GPU: video generation and character-voice cloning. Verified VRAM floors: Wan2.1-T2V-1.3B ≈ **8.19 GB** (README), Wan2.2-TI2V-5B runs on consumer cards (~4090 class, README), GPT-SoVITS ≈ 4 GB class (README implies; exact figure UNVERIFIED), PhotoMaker/IP-Adapter on SDXL ≈ 8–12 GB. Everything else — Ollama (small models), Kokoro, faster-whisper int8, moviepy, FFmpeg, the whole orchestration core — runs on CPU. If no GPU is available, the pipeline still functions end-to-end with reduced visual fidelity; free hosted generation surfaces exist (Wan HF Space, wan.video) but are manual and not automation targets. This assumption must be confirmed for the first film in the M0 proposal.

### 2.2 What we must build ourselves (the platform core)

1. **Production manifest + asset dependency graph** — the unit of "one production", with per-asset lineage and selective regeneration (so a subtitle revision never re-triggers expensive visual generation). No candidate provides this.
2. **Character registry** — reference images, identity descriptors, visual versions, voice assignment per character; feeds PhotoMaker/IP-Adapter references and GPT-SoVITS reference audio. No candidate provides a registry (MovieAgent's research-grade "character bank" data model is worth copying conceptually; ARIS contributes identity-ref ideas).
3. **Provider abstraction layer** — one interface over video/image/voice/LLM providers; adapters to diffusers-Wan/LTX (canonical), ComfyUI REST (optional secondary), GPT-SoVITS/Kokoro, Ollama. Provider logic stays out of the domain layer.
4. **Job runner** — checkpoint/resume from last valid artifact, retries, per-asset and per-job cost ledger. LangGraph provides checkpoint/interrupt primitives; the ledger and asset semantics are ours.
5. **Review gates** — automated QA (ffmpeg-skill metrics: duration/resolution/LUFS/probes; subtitle continuity checks) + human approval nodes (LangGraph interrupts), with the manifest→generate→audit→deterministic-verdict loop adapted from ARIS.
6. **Publish wrapper** — OAuth + resumable upload + quota accounting on the official client (~150 lines; the workflow of `tokland/youtube-upload` reimplemented without its GPL code).
7. **Script → storyboard stage** — shot schema JSON, LLM prompt chains, repair loop (modeled on VideoClaw's MIT prompt modules and ai-comic-factory's JSON-repair utilities, run against our local Ollama).

Everything else — script drafting LLM, storyboard reasoning, identity-consistent keyframes, shot video generation, character voices, narration, subtitle alignment, composition, QC measurement, upload — is available as verified, license-clean components above.

### 2.3 Notable rejections (one line each; full blocks in the area sections)

| Candidate | Classification | Reason |
|---|---|---|
| `InstantID/InstantID` | REJECT | Author disclaimer: released checkpoints "for research purposes only"; requires insightface antelopev2 (non-commercial) — despite an Apache-2.0 tag on the HF mirror |
| `SWivid/F5-TTS` (stock checkpoints) | REJECT | Code MIT, but checkpoints CC-BY-NC-4.0 (Emilia-derived) — cannot ship commercially on stock weights |
| `coqui-ai/TTS` / XTTS-v2 | REJECT | Upstream dead since 2023-12; XTTS-v2 weights under Coqui Public Model License with no verified commercial grant |
| `fishaudio/fish-speech` (current models) | REJECT for film #1 | s1-mini / 1.5 weights CC-BY-NC-SA; the FACL-licensed Drama-3 is 35B — wrong compute size |
| `THUDM/CogVideoX` | REJECT | GitHub repo returns 404 (dead); 5B weights require registration for commercial use; frozen 2024-11 |
| `Tencent-Hunyuan/HunyuanVideo` (v1) | REJECT for M0 | 45–60 GB VRAM; community license excludes EU/UK/KR territory; bans using outputs to train other models |
| `remotion-dev/remotion` | REJECT | Custom license: Free License only for individuals/≤3-employee orgs; platform use requires a paid Company License |
| `n8n-io/n8n` (embedded) | REJECT | Sustainable Use License v1.0: internal self-host OK, but embedding in our product or external paid use is prohibited |
| `crewAIInc/crewAI` | REJECT | Wrong abstraction (autonomous role-play vs our deterministic stage pipeline); visible drift toward account/login platform |
| `PrefectHQ/prefect`, `dagster-io/dagster`, `temporalio/temporal` | REJECT | Healthy projects (Apache-2.0/MIT) but require service infrastructure disproportionate to a single-machine pipeline |
| `rany2/edge-tts` (production) | REJECT for production | Files LGPL-3.0 (one file MIT); undocumented Microsoft endpoint — ToS/availability risk; acceptable for scratch VO |
| `tokland/youtube-upload` (code) | REJECT | GPL-3.0 (declared in setup.py), dead since 2020-05, depends on deprecated `oauth2client`; reimplement the workflow on the official client instead |
| `Doubiiu/ToonCrafter` | REJECT | Cartoon domain (wrong for live-action action film); README states "open-source research exploration, not commercial products" |
| `jbilcke-hf/clapper` | REJECT | GPL-3.0 + stale (last commit 2025-03) — copyleft makes embedding unattractive |
| `showlab/MovieAgent` | REJECT as code | No LICENSE file (all rights reserved by default); stale research artifact — study its character-bank data model only |
| `OpenCut-app/OpenCut` | REJECT for now | Main repo is an early unshipped rewrite; usable predecessor archived — revisit when headless mode + MCP land |
| `dramaclaw/dramaclaw` (code) | REJECT as code | Elastic License 2.0 (no hosted-service offering; not OSI) — strong engineering; adapt patterns only, never copy code |
| `FujiwaraChoki/MoneyPrinter` | REJECT (adoption) | MIT but strictly dominated by MoneyPrinterTurbo; paid `assemblyai` and unofficial TikTok TTS path |

---

## 3. Area-by-area assessment

### Area 1 — AI video production systems

#### 3.1.1 `harry0703/MoneyPrinterTurbo` — end-to-end faceless short-video factory (script→TTS→visuals→render)
- **Repository & URL:** https://github.com/harry0703/MoneyPrinterTurbo — **Classification: ADOPT_SYSTEM**
- **Capabilities & specific reusable functionality:** a complete stage pipeline — `app/services/llm.py` (script generation), `voice.py` (~4,000-line TTS provider abstraction: Edge, Azure, SiliconFlow, MiniMax, ElevenLabs, local Kokoro/Chatterbox/VoxCPM, Fish Audio, MiMo, Gemini), `subtitle.py` + faster-whisper alignment, `material.py` (Pexels/Pixabay stock sourcing — and, per the 2026-11-24 commit "use Wan 3.0 by default", generated-video material), `video.py` (42-function MoviePy 2.2.1 compositor with codec fallback and subtitle animation), `video_project.py`/`task.py` (stage pipeline with retry and artifacts).
- **License & commercial implications:** MIT, verified by full text fetch ("Copyright (c) 2024 Harry"); commercial use, modification, redistribution all permitted; keep the notice.
- **Dependencies, hardware & paid requirements:** HTTP-only by default — MoviePy/ffmpeg, edge-tts, faster-whisper; CPU sufficient. Optional GPU for local TTS models.
- **Paid API or subscription requirements:** none on the $0 path (`config.example.toml` verified: `ollama_base_url` for local LLM, `subtitle_provider="edge"`, Pexels/Pixabay free keys). Optional paid: Volcengine Seedance and other AI-video providers (we skip).
- **Maintenance & security:** extremely active — commits on 2026-11-29 (verified), release v1.3.11 on 2026-11-23; tests directory; `uv.lock` reproducibility. Desktop app added 2026-11-25.
- **Relevant code / modules / entry points:** `main.py` (FastAPI), `cli.py` (CLI), `webui/MoneyPrinterTurbo.py` (Streamlit), `app/router.py`.
- **Proposed integration method:** adopt as scaffold and module donor: reuse its subtitle/voice/composition service modules and task/retry pattern; replace its stock-visuals stage with our character-consistent generation; replace its WebUI with our production-manifest runner; replace its publish path (`upload_post.py` routes through third-party `useapi` — paid) with our own YouTube wrapper.
- **Could replace / remaining we must build:** replaces our script→subtitle→voice→render backbone. We still build: character registry and identity-consistent visuals, live-action shot generation, review gates, cost ledger, publish.
- **Recommendation:** adopt as the composition/subtitle/voice starting point — MIT-clean, daily-maintained, proven $0 render path. It cannot make our character-driven action film unmodified (its visuals are stock/generic-generated), so we take the service modules and pipeline shape, not the product as-is.

#### 3.1.2 `FujiwaraChoki/MoneyPrinter` — original topic→Short automator
- **Repository & URL:** https://github.com/FujiwaraChoki/MoneyPrinter — **Classification: REFERENCE_STUDY**
- **License & commercial implications:** MIT (head fetched, "Copyright (c) 2024 FujiwaraChoki"). Commercial OK.
- **Maintenance & security:** last meaningful commit 2026-03-02 (job-queue work); docs-only push 2026-03-26 — slowing. **Paid requirements:** `assemblyai` (paid ASR) on its main path; `tiktokvoice.py` uses an unofficial endpoint (ToS risk).
- **Relevant code / modules / entry points:** `Backend/pipeline.py` (queue worker), `Backend/worker.py`.
- **Capabilities & specific reusable functionality:** topic → script → TTS → MoviePy assembly → upload; job-queue/worker design.
- **Proposed integration method:** none for adoption; mine only its queue/worker design if we ever need background rendering.
- **Recommendation:** strictly dominated by MoneyPrinterTurbo; no unique capability. Study only, and only if we want its queue/worker flavor.

#### 3.1.3 `RayVentura/ShortGPT` — Python "AI video automation framework"
- **Repository & URL:** https://github.com/RayVentura/ShortGPT — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** MIT (fetched, "Copyright (c) 2024 Ray Ventura"). Commercial OK.
- **Capabilities & specific reusable functionality:** `shortGPT/audio/voice_module.py` — a clean `VoiceModule` ABC with ElevenLabs and EdgeTTS implementations; asset database (tinydb) concept; timed-editing framework; whisper-timestamped caption timing.
- **Dependencies, hardware & paid requirements:** requires OpenAI **or** Gemini API key (no fully-local LLM option); edge-tts free path exists; torch install weight.
- **Maintenance & security:** stale — last meaningful commit 2025-02-10 (~9.5 months).
- **Proposed integration method:** extract the `VoiceModule` provider pattern and asset-database concepts; do not adopt the app.
- **Recommendation:** do not adopt; its voice-provider abstraction and asset-DB ideas are pattern donors for our provider registry. MoneyPrinterTurbo covers everything else it does.

#### 3.1.4 `itsPremkumar/Automated-Video-Generator` — Remotion-based script→stock-footage renderer with MCP server
- **Repository & URL:** https://github.com/itsPremkumar/Automated-Video-Generator — **Classification: ADAPT_WORKFLOW**
- **License & commercial implications:** MIT (head fetched).
- **Maintenance & security:** young, single-maintainer; meaningful commits 2026-09-05 ("multi-track timeline IR, director intelligence"); pushed 2026-11-03.
- **Capabilities & specific reusable functionality:** deterministic programmatic composition via Remotion; `@remotion/captions`; multi-track timeline intermediate representation; MCP server entry (`bin/mcp.js`); Openverse (CC) sourcing.
- **Caveat:** Remotion itself carries a company-license model — relevant only if we adopt the pattern with Remotion.
- **Proposed integration method:** study the timeline-IR + MCP pattern as a fallback composition backend; do not adopt as backbone.
- **Recommendation:** pattern donor only (timeline IR + MCP), as a fallback composition approach if MoviePy proves limiting. Do not adopt as backbone.

**Area 1 summary.** Strongest: MoneyPrinterTurbo (ADOPT_SYSTEM). Runner-up: ShortGPT for abstraction patterns. Overlap: MoneyPrinter and ShortGPT substantially duplicate MoneyPrinterTurbo's stage pipeline — none of them solves characters, review, or publish.

---

### Area 2 — Agentic video creation/editing

#### 3.2.1 `OpenCut-app/OpenCut` — open-source CapCut alternative
- **Repository & URL:** https://github.com/OpenCut-app/OpenCut — **Classification: REFERENCE_STUDY**
- **License & commercial implications:** MIT (both main and `opencut-classic`, verified).
- **Maintenance & security:** main repo last commit 2026-09-24, mostly scaffolding ("editor route stub", "GPUI primitives"); README confirms a ground-up rewrite; the working editor (`opencut-classic`) is archived (last commit 2026-05-17) and requires Docker Postgres+Redis.
- **Capabilities & specific reusable functionality:** none shippable today. Roadmap items worth watching: **headless mode (automation, batch rendering)** and a **MCP server for AI agents** — exactly our integration surface, when they land.
- **Proposed integration method:** watch the rewrite for headless mode + MCP server; mine the archived editor's timeline state model conceptually only.
- **Recommendation:** revisit periodically; not usable or extractable now. Our render remains MoviePy/FFmpeg.

#### 3.2.2 `wanshuiyin/ARIS-Movie-Director` — audited multi-agent "movie director" workflow (image-based films)
- **Repository & URL:** https://github.com/wanshuiyin/ARIS-Movie-Director — **Classification: ADAPT_WORKFLOW**
- **License & commercial implications:** MIT (head fetched, "Copyright (c) 2026 Ruofeng Yang").
- **Maintenance & security:** active — pushed 2026-11-18.
- **Capabilities & specific reusable functionality (the pattern, not the engine):** author a deterministic source-of-truth manifest (`comic.json`: outline, storyboard, identity refs) → per-panel generation → **cross-model audit gate** (blind re-transcription by a second model → deterministic token diff → KEEP/RETRY with ≤4 attempts) → assembly gate → release; every decision logged. This maps directly onto our `review` stage and onto identity-reference handling for the character registry.
- **Dependencies, hardware & paid requirements:** agent CLIs + image generation (API cost unless pointed at local models); we port the pattern into Python, not run its skills.
- **Proposed integration method:** port the manifest→generate→audit→verdict loop into our Python review stage; run nothing of its skill stack.
- **Recommendation:** the most actionable agentic-production pattern found — MIT and current. Port the manifest→generate→audit→verdict loop as our review-stage design.

#### 3.2.3 `showlab/MovieAgent` — academic multi-agent movie generation (paper artifact)
- **Repository & URL:** https://github.com/showlab/MovieAgent — **Classification: REFERENCE_STUDY**
- **License & commercial implications:** **none found (LICENSE fetch → 404)** — all rights reserved by default; code reuse legally prohibited.
- **Maintenance & security:** last push 2025-03-26 (~20 months stale). GPU/heavy-model dependent; not $0.
- **Capabilities & specific reusable functionality (concept only):** script synopsis + **character bank** (per-character photos + audio) — a data model almost identical to our character registry; scene/shot decomposition vocabulary.
- **Proposed integration method:** none — cite its character-bank data model in our registry design.
- **Recommendation:** copy the data-model ideas into our registry design; never the code.

**Area 2 judgment.** LLM/agent-controlled editing that actually runs at $0 exists — but in **CLI/skill form** (`kajisho5/ffmpeg-skill`, Area 11, driving local FFmpeg with output verification) plus deterministic assembly (MoneyPrinterTurbo), not in GUI editors. GUI agentic editors (OpenCut rewrite and several small clones) are early or unshipped; research multi-agent systems remain demos.

---

### Area 3 — Cinematic storytelling & short-film generation

#### 3.3.1 `HITsz-TMG/FilmAgent` — now rebranded **VideoClaw**: MIT end-to-end AI-director production line
- **Repository & URL:** https://github.com/HITsz-TMG/FilmAgent — **Classification: EXTRACT_SUBSYSTEM**
- **Verified evidence:** repo license payload MIT; LICENSE raw ("Copyright (c) 2026 Video-Claw"); commits 2026-06-25 → 2026-08-26 (rebranded from the ICLR-2025 FilmAgent research repo).
- **Capabilities & specific reusable functionality:** its six gated stages (script planning → character/scene design → storyboard planning → reference-image generation → video generation → post-editing) with seven user-confirmation stop points; per-stage LLM prompt modules (`backend/prompts/{script,character,storyboard,reference,style,video}/`); FastAPI backend (`backend/api_server.py`); model registry; one-shot pipeline definitions.
- **License & commercial implications:** MIT — commercial use OK.
- **Dependencies, hardware & paid requirements:** Python 3.9+/uv backend, Node 18 frontend; the video stage calls external generation APIs (config `api_providers`; Kling/fal are **paid**) — our $0 path replaces this stage with our Wan/diffusers adapter. The old research pipeline (3D/Habitat) remains in-repo.
- **Maintenance & security:** active through 2026-08; **caveat:** project is oriented to the Chinese-market OpenClaw/ClawHub ecosystem — extract the stage/prompt subsystem, do not adopt the app.
- **Could replace / remaining we must build:** replaces our script→storyboard scaffolding and prompt chains. We still build registry DB, voice, subtitles, review, publish.
- **Proposed integration method:** extract stage APIs, prompt templates (`backend/prompts/*`) and the stage-gate schema into our orchestrator; wire our registry into its character/reference prompt slots; replace its paid-API video stage with our Wan/diffusers adapter.
- **Recommendation:** the strongest find of areas 3–5: MIT, current, and its architecture mirrors our pipeline almost stage-for-stage. Extract prompt modules and stage-gate schema; wire our registry into its character/reference prompt slots.

#### 3.3.2 `HVision-NKU/StoryDiffusion` — consistent self-attention for identity-stable image sequences
- **Repository & URL:** https://github.com/HVision-NKU/StoryDiffusion — **Classification: REFERENCE_STUDY**
- **License & commercial implications:** Apache-2.0 (full text fetched).
- **Maintenance & security:** stale — last commit 2024-09-26 (~2.3 years).
- **Capabilities & specific reusable functionality:** "Consistent Self-Attention" (attention sharing across a batch to hold the same character without training); vendored PhotoMaker pipeline usage; comic-grid assembly. Note: `storydiffusionpipeline.py` fetched as 0 bytes (empty placeholder).
- **Dependencies, hardware & paid requirements:** SDXL on GPU; no paid API.
- **Proposed integration method:** none as a library — study the consistent-self-attention math as a fallback technique.
- **Recommendation:** study the attention-sharing technique as a fallback; our registry + PhotoMaker/IP-Adapter path should outperform it in practice.

#### 3.3.3 `dramaclaw/dramaclaw` — self-hostable "script→finished film" production engine
- **Repository & URL:** https://github.com/dramaclaw/dramaclaw — **Classification: ADAPT_WORKFLOW** (patterns only)
- **License & commercial implications:** **Elastic License 2.0** (full text fetched): use/modify/sell-what-you-build OK, but you must **not offer the software itself as a hosted/managed service**, and it is not OSI open source. Do not copy code into our stack.
- **Maintenance & security:** extremely active (commits 2026-11-27; tests, SBOM, license inventory — the most mature engineering hygiene of any candidate seen).
- **Capabilities & specific reusable functionality (as design):** series pipeline (screenplay → story structure → scripts → storyboards → voice lines → cut film); "Xia Director" agent that plans/executes canvas workflows with failure recovery; asset library shared by agent and canvas; **Agent Kit exposing workflows over MCP**; adapters including local ComfyUI ("Local + Official Hybrid" mode).
- **Proposed integration method:** run as workflow-design reference for our stage manifests and MCP surface; no code extraction (ELv2).
- **Recommendation:** mine its stage/workflow-graph/MCP-surface design; stay license-clean by re-implementing patterns in our stack.

**Area 3 summary.** Strongest: VideoClaw (EXTRACT_SUBSYSTEM). Runner-up: DramaClaw (patterns only, ELv2). Overlap: both cover our script→storyboard→video spine; StoryDiffusion and MovieAgent are technique/data-model references only.

---

### Area 4 — Character registries & reference-image workflows

#### 3.4.1 `TencentARC/PhotoMaker` — stacked-ID-embedding personalization (PhotoMaker V2)
- **Repository & URL:** https://github.com/TencentARC/PhotoMaker — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** code = Tencent "Apache License Version 2.0 except for the third-party components listed below" (opening lines fetched; exception list not itemized in fetch — treat as standard Apache for our use); weights = `TencentARC/PhotoMaker-V2` HF tag **apache-2.0**, not gated. Commercial OK.
- **Capabilities & specific reusable functionality:** identity preservation from 1–4 reference images without training (stacked ID embeddings via CLIP image encoder + resampler into cross-attention); V2 fidelity; stylization variant; in-package ControlNet pipelines.
- **Dependencies, hardware & paid requirements:** SDXL base, GPU, diffusers/transformers; no paid services.
- **Maintenance & security:** stale — last commit 2024-10-31 (verified). Integration status verified: **ComfyUI core ships native PhotoMaker nodes** (`comfy_extras/nodes_photomaker.py`); the old diffusers `PhotoMakerPipeline` is absent from current diffusers `main` — pin an older diffusers or use the repo's own `photomaker/pipeline.py`.
- **Relevant code / modules / entry points:** `photomaker/pipeline.py::PhotoMakerStableDiffusionXLPipeline`, `model_v2.py`, ComfyUI `PhotoMakerLoader`/`PhotoMakerEncode`.
- **Could replace / remaining we must build:** our generation-time identity module. We still build: registry DB, prompt keying, versioning.
- **Proposed integration method:** run `photomaker/pipeline.py` on SDXL locally (or the ComfyUI-native PhotoMaker nodes); our character registry supplies the 1–4 reference images per character.
- **Recommendation:** the license-cleanest, workflow-verified identity engine for the registry — pair with IP-Adapter for non-face references.

#### 3.4.2 `tencent-ailab/IP-Adapter` — decoupled image-prompt adapter (reference-keyed conditioning)
- **Repository & URL:** https://github.com/tencent-ailab/IP-Adapter — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** code Apache-2.0 (full text fetched); weights `h94/IP-Adapter` HF tag **apache-2.0**, not gated. Commercial OK for mainline adapters. ⚠ The FaceID variants need insightface face models (non-commercial research only) — use non-face IP-Adapter + PhotoMaker for identity instead.
- **Capabilities & specific reusable functionality:** lightweight (22M) image-prompt adapter — feed registry reference images (wardrobe, props, style) per scene; native diffusers loader verified (`pipe.load_ip_adapter("h94/IP-Adapter", subfolder="sdxl_models", ...)`; `IPAdapterMixin`, mask support).
- **Maintenance & security:** stale (last commit 2024-06-28) but algorithmically frozen-standard; diffusers keeps it loadable.
- **Proposed integration method:** native diffusers loader — `pipe.load_ip_adapter("h94/IP-Adapter", subfolder="sdxl_models", ...)`; registry references become per-scene image prompts.
- **Recommendation:** adopt as the reference-conditioning layer next to PhotoMaker. Avoid the GPL-3.0 ComfyUI wrapper (`cubiq/ComfyUI_IPAdapter_plus`, maintenance mode) in anything we distribute.

#### 3.4.3 `ToTheBeginning/PuLID` — contrastive-alignment ID injection
- **Repository & URL:** https://github.com/ToTheBeginning/PuLID — **Classification: EXTRACT_SUBSYSTEM** (SDXL branch only)
- **License & commercial implications:** code Apache-2.0; SDXL v1.1 weights `guozinan/PuLID` HF tag **apache-2.0** (verified). **FLUX branch excluded:** bound to FLUX.1-dev terms (README: "you should follow the FLUX.1-dev model license" — non-commercial); FLUX weights repo is gated (401 on fetch).
- **Maintenance & security:** most recently maintained of the four (last commit 2025-07-31).
- **Capabilities & specific reusable functionality:** lightweight ID encoder inserted before attention layers; strong face fidelity in realistic styles; SDXL and Flux branches in one repo.
- **Proposed integration method:** use the SDXL v1.1 branch (`src/pulid/`, `app_sdxl.py`) as an alternate identity engine behind the same registry interface.
- **Recommendation:** alternate identity engine using the SDXL v1.1 branch only; treat the Flux branch as prohibited for our commercial deliverable.

#### 3.4.4 `InstantID/InstantID` — zero-shot identity
- **Repository & URL:** https://github.com/InstantID/InstantID — **Classification: REJECT** (weights licensing)
- **Reason (verified):** README disclaimer states code is Apache-2.0 but "**Our released checkpoints are also for research purposes only**", and the pipeline requires insightface antelopev2 (non-commercial). An Apache-2.0 tag exists on the HF mirror (`InstantX/InstantID`) — a conflict we resolve conservatively: do not use commercially. Stale since 2024-07.
- **Recommendation:** rejected for the deliverable regardless of its popularity.

**Area 4 summary.** Primary stack: **PhotoMaker (identity) + IP-Adapter (non-face references)**, both Apache-2.0 code and weights, both runnable locally at $0, both natively reachable from ComfyUI/diffusers. Alternates: PuLID-SDXL. Critical exclusions: InstantID (research-only checkpoints), PuLID-FLUX (FLUX.1-dev terms), Tencent-Hunyuan/InstantCharacter (no LICENSE file — 404 verified). Our character registry remains ours.

---

### Area 5 — Script-to-storyboard & storyboard-to-video

#### 3.5.1 `jbilcke-hf/ai-comic-factory` — LLM→panel JSON→image web app
- **Repository & URL:** https://github.com/jbilcke-hf/ai-comic-factory — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** Apache-2.0 (`LICENCE.md` fetched).
- **Maintenance & security:** low-frequency personal cadence; significant: 2025-10-30 "sunsetting the free SDXL/LLM API" — its default free path is dead; self-hosting requires your own LLM/image endpoints.
- **Capabilities & specific reusable functionality:** the script→panel prompt chain and JSON repair utilities — `createLlamaPrompt.ts` / `createZephyrPrompt.ts` (LLM generates multi-panel JSON), `dirtyLLMResponseCleaner.ts`, `dirtyGeneratedPanelsParser.ts`, `cleanJson.ts` — a working template for our script→storyboard JSON contract, run against our local Ollama instead of HF inference.
- **Proposed integration method:** lift the LLM→panel-JSON prompt chain and repair utilities (`src/lib/*.ts`) into our storyboard stage, executed against Ollama instead of HF inference.
- **Recommendation:** lift the LLM→JSON pipeline pattern; not the app. We add the shot-level schema (camera, motion, duration), reference-keyed prompts, and versioning.

#### 3.5.2 `Doubiiu/ToonCrafter` — generative cartoon in-betweening
- **Repository & URL:** https://github.com/Doubiiu/ToonCrafter — **Classification: REJECT**
- **Reason (verified):** cartoon-domain output contradicts our live-action goal; README states "open-source research exploration, instead of commercial products"; HF model card has no license tag. 512×320 @ 12 GB GPU; stale (last commit 2025-03-19).

#### 3.5.3 Area conclusion — does a mature OSS script→storyboard→video pipeline exist?
**No.** Every dedicated script-to-storyboard / storyboard-to-video hit was tiny, license-less, or stale (verified during discovery: e.g., `seme-org/open-director` LGPL and 137★, `rolfie-han/YoLuster-shorts` custom NOASSERTION license, several licenseless micro-repos). The only serious maintained implementations of this stage live **inside** the Area-3 platforms: VideoClaw (MIT, `backend/prompts/*` + stage gates) and DramaClaw (ELv2). **Therefore: we build our own thin LLM-driven script→storyboard stage** — shot schema JSON + repair loop + reference-keyed prompts — modeled on VideoClaw's MIT prompt modules and ai-comic-factory's JSON-repair utilities, executed against Ollama.

**Area 5 summary.** No standalone adoptable pipeline exists; extraction pattern confirmed. clapper (`jbilcke-hf/clapper`, GPL-3.0, stale) rejected for embedding.

---

### Area 6 — Video generation & provider integrations

#### 3.6.1 `Wan-Video/Wan2.2` — primary open-weights video generator
- **Repository & URL:** https://github.com/Wan-Video/Wan2.2 — **Classification: ADOPT_SYSTEM**
- **License & commercial implications:** **Apache-2.0 for both code and weights** — `LICENSE.txt` verified (standard Apache text), HF cards `Wan-AI/Wan2.2-T2V-A14B` and `Wan-AI/Wan2.2-TI2V-5B` tagged apache-2.0, ungated. Free commercial use including outputs.
- **Capabilities & specific reusable functionality:** T2V/I2V A14B MoE (480P/720P), TI2V-5B (720P@24fps, consumer-GPU class), S2V-14B speech-to-video, Wan2.2-Animate; `generate.py` CLI; multi-GPU FSDP+Ulysses; offload flags (`--offload_model True --convert_model_dtype --t5_cpu`).
- **Dependencies, hardware & paid requirements (README):** A14B ≈ 80 GB VRAM (or heavy offload); TI2V-5B runs on ~4090-class consumer GPUs; prompt extension pulls Qwen (Apache-2.0 8B verified). CUDA torch, flash-attn.
- **Maintenance & security:** last commit 2026-09-21 (verified) — ~2 months quiet, consistent with a stable released model.
- **Proposed integration method:** diffusers first-class pipelines verified (`WanPipeline`, `WanImageToVideoPipeline`, `WanVACEPipeline` in diffusers `__init__.py`); ComfyUI native.
- **Could replace / remaining we must build:** our local video-gen provider. We build: manifest→prompt/shot mapping, seed registry, QC, VRAM profiles.
- **Recommendation:** **primary generator** — TI2V-5B tier for ~24 GB GPUs, A14B only if a large free GPU is available.

#### 3.6.2 `Wan-Video/Wan2.1` — low-VRAM tier (1.3B) + 14B workhorse
- **Repository & URL:** https://github.com/Wan-Video/Wan2.1 — **Classification: ADOPT_SYSTEM** (budget tier)
- **License & commercial implications:** Apache-2.0 code and weights (verified: `LICENSE.txt` + HF `Wan-AI/Wan2.1-T2V-1.3B` apache-2.0).
- **Dependencies, hardware & paid requirements (README):** **T2V-1.3B requires only 8.19 GB VRAM**; 5-second 480P on an RTX 4090 in ~4 minutes; distilled LightX2V variants cited running on 8 GB cards.
- **Capabilities & specific reusable functionality:** T2V-1.3B (English-only, 480P) plus T2V/I2V-14B; same `generate.py` CLI and diffusers `Wan*Pipeline` classes as Wan2.2 — one adapter, two weight families; VACE/Animate for character control.
- **Proposed integration method:** second profile in the same Wan provider adapter (same diffusers pipeline family, different weights).
- **Maintenance & security:** last commit 2026-03-05 — stable released tier; weights ungated.
- **Recommendation:** keep as the second profile in the same Wan provider adapter — the only major-model option that genuinely fits ≤8 GB GPUs.

#### 3.6.3 `Lightricks/LTX-Video` (+ LTX-2) — fastest generator, commercially-friendly weights
- **Repository & URL:** https://github.com/Lightricks/LTX-Video — **Classification: ADOPT_SYSTEM** (runner-up)
- **License & commercial implications (verified):** code Apache-2.0; 2B weights Open RAIL-M (commercial use permitted with RAIL use restrictions); LTX-2 under the community license requiring a paid license only for "Entities with annual revenues of at least $10,000,000" — free for us; keep an eye at scale.
- **Capabilities & specific reusable functionality:** fastest generation profile (README: 13B distilled "HD videos in 10 seconds… on H100"; 2B distilled "15× faster"); default 1216×704@30FPS; LTX-2 adds synced audio+video; documented `Seed` reproducibility; resolution divisible by 32, frames ≡ 1 mod 8 (constraints our schema must encode).
- **Maintenance & security:** last commit 2026-11-02; active lineage (LTX-2.3 on HF).
- **Proposed integration method:** diffusers pipelines verified (`LTXPipeline`, `LTXImageToVideoPipeline`, `LTXConditionPipeline`, `LTX2*` family); ComfyUI-LTXVideo workflows available.
- **Recommendation:** second provider profile — best when VRAM < 24 GB or for fast iteration/synced audio.

#### 3.6.4 `huggingface/diffusers` — the substrate our provider abstraction sits on
- **Repository & URL:** https://github.com/huggingface/diffusers — **Classification: ADOPT_SYSTEM**
- **License & commercial implications:** Apache-2.0.
- **Maintenance & security:** pushes on 2026-11-29 (verified) — daily-maintained.
- **Capabilities & specific reusable functionality:** unified `DiffusionPipeline` API with deterministic `generator` seeds, CPU/model offload, quantization, LoRA loaders — exactly the knobs a provider abstraction needs; Wan, LTX, CogVideoX, and HunyuanVideo all reachable through one code path (classes verified in `src/diffusers/pipelines/__init__.py`).
- **Proposed integration method:** canonical path — `ProductionManifest → (pipeline class, prompts, seed, frames/resolution, offload profile) → mp4`.
- **Recommendation:** canonical integration surface: `ProductionManifest → (pipeline class, prompts, seed, frames, resolution, offload profile) → mp4`. Model/weights never leak into our domain layer.

#### 3.6.5 `comfyanonymous/ComfyUI` — headless orchestration via REST; workflow JSON as manifest carrier
- **Repository & URL:** https://github.com/comfyanonymous/ComfyUI — **Classification: ADAPT_WORKFLOW** (secondary adapter)
- **License & commercial implications:** **GPL-3.0** (LICENSE fetched). Talking to it over HTTP from our code is fine; **bundling/distributing** it inside our product would impose GPL obligations on that server — so it is an optional self-hosted backend, never an embedded one.
- **Capabilities & specific reusable functionality (verified routes from `server.py`):** `POST /prompt` (submit graph JSON), `GET /history/{prompt_id}`, `GET /view` (fetch rendered media), `GET /object_info` (node schemas), `GET /system_stats`, `GET /ws`.
- **Trade-off:** executes exactly what node-graph authors build; huge ecosystem (Kijai WanVideoWrapper, LTX nodes); but UI/execution-oriented, unstable across custom-node versions, hard to validate from Python — it would duplicate pipeline logic we already get from diffusers.
- **Proposed integration method:** optional secondary adapter — compile our manifest to a `POST /prompt` graph payload, poll `/history/{prompt_id}`, fetch media via `/view`; never bundled in anything we distribute.
- **Recommendation:** optional backend adapter for node-only features; our canonical production manifest remains ours, compiled to diffusers calls (primary) or ComfyUI `/prompt` payloads (secondary).
- **Maintenance & security:** very active — commits 2026-11-29 (verified).

#### 3.6.6 `THUDM/CogVideoX` — REJECT
- **Repository & URL:** https://github.com/THUDM/CogVideoX (GitHub page returns "Page not found" at assessment time)
- **Verified:** GitHub repo returns "Page not found"; HF `zai-org` cards frozen 2024-11-23; 2B apache-2.0 but 5B weights "other" — commercial use requires registration at open.bigmodel.cn. 6-second clips, 226-token prompts. Keep `CogVideoXPipeline` (2B, ≈4–5 GB VRAM) only as an emergency small-VRAM fallback.

#### 3.6.7 `Tencent-Hunyuan/HunyuanVideo` — REFERENCE_STUDY (for M0)
- **Repository & URL:** https://github.com/Tencent-Hunyuan/HunyuanVideo
- **Verified:** Tencent Hunyuan Community License — territorial exclusion verbatim: "DOES NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA"; commercial use gated on 100M MAU; §5(b) bans using outputs to improve other AI models. Requirements: 60 GB (720×1280×129f) / 45 GB (544×960×129f). Last commit 2026-10-08; HunyuanVideo-1.5 (2025-11-21) is a separate line.
- **Capabilities & specific reusable functionality:** strongest motion quality among the 2024–25 open video models; diffusers `HunyuanVideoPipeline`/`HunyuanVideoImageToVideoPipeline` verified — study target only.
- **Recommendation:** strongest motion quality among 2024–25 opens, but VRAM + territorial/no-deriv-training clauses make it a study target, not our $0 stack. Re-evaluate HunyuanVideo-1.5 at a later milestone.

**Area 6 summary.** Primary: **Wan2.2 (+ Wan2.1-1.3B tier) through diffusers**. Runner-up: LTX-Video/LTX-2. ComfyUI as optional secondary adapter (GPL — never bundled). Rejected for M0: CogVideoX (dead/registration), HunyuanVideo v1 (VRAM + territorial license). Paid clouds (Runway/Kling/Veo) noted only as future abstraction targets. One adapter code path covers Wan and LTX via diffusers.

---
### Area 7 — TTS / voice generation / subtitle alignment

#### 3.7.1 `RVC-Boss/GPT-SoVITS` — character-voice cloning
- **Repository & URL:** https://github.com/RVC-Boss/GPT-SoVITS — **Classification: ADOPT_SYSTEM**
- **License & commercial implications (verified):** repo LICENSE = MIT ("Copyright (c) 2024 RVC-Boss"); pretrained models HF `lj1995/GPT-SoVITS` = **MIT**. Code **and** weights commercial-clean. (Bundled third-party pretrained components such as the Chinese BERT/HubERT checkpoints: individual tags UNVERIFIED — confirm at M0.)
- **Capabilities & specific reusable functionality:** zero-shot cloning from a 5-second sample; few-shot fine-tune from 1 minute; cross-lingual (EN/JA/KO/yue/ZH); **REST API verified** — `api_v2.py`: `python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml`, endpoint `POST /tts` with `text`, `text_lang`, `ref_audio_path`, `prompt_text`, `text_split_method`, `media_type`, `streaming_mode`; WebUI training pipeline for per-character fine-tunes.
- **Dependencies, hardware & paid requirements:** GPU recommended (v3 "slightly higher VRAM than v2"; exact figure UNVERIFIED, ~4 GB class); Python; no paid services.
- **Maintenance & security:** active — last commit 2026-11-11 (verified).
- **Could replace / remaining we must build:** our character-voice engine. We build: voice casting in the registry (ref audio + prompt text per character), per-line synthesis jobs, clip QA.
- **Proposed integration method:** run `api_v2.py` as a local service; the registry stores `ref_audio_path` + `prompt_text` per character; per-line `POST /tts` synthesis jobs.
- **Recommendation:** **primary character-voice cloner at $0.** English quality must be validated early (M0 spike) against index-tts as the fallback.

#### 3.7.2 `hexgrad/Kokoro` — narration TTS
- **Repository & URL:** https://github.com/hexgrad/Kokoro — **Classification: ADOPT_SYSTEM**
- **License & commercial implications (verified):** repo Apache-2.0; HF `hexgrad/Kokoro-82M` **apache-2.0**.
- **Capabilities & specific reusable functionality:** 82M-parameter open-weight TTS; `pip install kokoro`; entry `KPipeline(lang_code=...)`, voicepacks (`voice='af_heart'`); espeak-ng fallback; **no voice cloning** (fixed voicepacks) — which is exactly the right shape for narrator VO.
- **Dependencies, hardware & paid requirements:** torch + espeak-ng; CPU-usable by size (explicit CPU benchmark UNVERIFIED).
- **Maintenance & security:** stable/frozen (last commit 2025-08-06); the PyPI package is the distribution.
- **Proposed integration method:** Python `KPipeline` per narration line → wav; voicepack choice stored in the registry.
- **Recommendation:** narration engine of record; also the temp-VO tool for animatics.

#### 3.7.3 `SYSTRAN/faster-whisper` — ASR engine
- **Repository & URL:** https://github.com/SYSTRAN/faster-whisper — **Classification: ADOPT_SYSTEM**
- **License & commercial implications:** MIT (verified).
- **Maintenance & security:** commits through 2026-11-12.
- **Capabilities & specific reusable functionality:** CTranslate2 reimplementation of Whisper — "up to 4× faster … using less memory"; int8 quantization on CPU and GPU; `WhisperModel(...).transcribe(..., word_timestamps=True)`; VAD filtering. Benchmark row: faster-whisper int8 batch ≈ 4.5 GB.
- **Proposed integration method:** embedded via whisperX (its backend); `word_timestamps=True` transcription feeding our subtitle renderer — never wired separately.
- **Recommendation:** subtitle-stage engine; note the `ctranslate2` CUDA 12/cuDNN 9 pairing requirement (downgrade paths documented) — pin at M0.

#### 3.7.4 `m-bain/whisperX` — word-level forced alignment
- **Repository & URL:** https://github.com/m-bain/whisperX — **Classification: ADOPT_SYSTEM**
- **License & commercial implications (verified directly this session):** **BSD 2-Clause**, "Copyright (c) 2024, Max Bain" — the old "BSD-4-Clause" concern is outdated; permissive, commercial OK.
- **Maintenance & security:** active — commits 2026-11-21 (verified).
- **Capabilities & specific reusable functionality:** "accurate word-level timestamps using wav2vec2 alignment"; faster-whisper backend (large-v2 < 8 GB GPU); batched "70× realtime"; VAD preprocessing. Speaker diarization via pyannote (HF gated token — not needed for M0, we bind speakers from our registry instead).
- **Could replace / remaining we must build:** the alignment stage. We build: speaker→character binding, subtitle styling/line-breaking rules.
- **Caveat:** the wav2vec2 alignment checkpoints pulled from HF have their own licenses — **UNVERIFIED** this session; confirm the chosen alignment model's license at M0.
- **Proposed integration method:** canonical aligner — `load_model()` → `transcribe()` → `align()` → word-level JSON → per-character SRT/ASS.
- **Recommendation:** our canonical aligner (it embeds faster-whisper — adopt whisperX, do not wire faster-whisper separately for alignment).

#### 3.7.5 `jianfch/stable-ts` — word-timing cleanup
- **Repository & URL:** https://github.com/jianfch/stable-ts — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** MIT (verified).
- **Maintenance & security:** last commit 2026-05-30.
- **Capabilities & specific reusable functionality:** alignment refinement, regrouping words, silence/gap adjustment on top of Whisper/faster-whisper outputs.
- **Proposed integration method:** optional post-processor behind our aligner interface (smoothing/regrouping) before SRT/ASS render.
- **Recommendation:** optional post-processor behind our aligner interface to smooth word timings before SRT/ASS render.

#### 3.7.6 `smacke/ffsubsync` — SRT re-sync utility
- **Repository & URL:** https://github.com/smacke/ffsubsync — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** MIT ("Copyright 2019 Stephen Macke", verified).
- **Maintenance & security:** last commit 2026-07-24.
- **Capabilities & specific reusable functionality:** language-agnostic automatic synchronization of subtitles with video.
- **Proposed integration method:** CLI utility stage — `ffsubsync video.mp4 -i in.srt -o out.srt` when VO timing shifts.
- **Recommendation:** small isolated utility to re-sync subtitle files when VO timing shifts.

#### 3.7.7 `index-tts/index-tts` — fallback character cloner
- **Repository & URL:** https://github.com/index-tts/index-tts — **Classification: ADAPT_WORKFLOW**
- **License & commercial implications (verified):** bilibili Model Use License ("bilibili indextts2"): commercial use allowed unless >100M MAU or annual revenue > RMB 1 billion; no use of model/outputs to improve other AI models. HF `IndexTeam/IndexTTS-2.5` = bilibili-model-license (verified).
- **Capabilities & specific reusable functionality:** IndexTTS-2.5 (2026-08-10): zero-shot cloning, zh/en/ja/es/ar, emotion control, duration-factor speed control, vLLM production recipe.
- **Maintenance & security:** active lineage (IndexTTS-2.5 released 2026-08-10); bilibili license conditions acceptable at our scale.
- **Proposed integration method:** fallback cloner behind the same voice-provider interface; same ref-audio contract as GPT-SoVITS.
- **Recommendation:** strongest fallback if GPT-SoVITS English quality disappoints; license conditions acceptable at our scale.

#### 3.7.8 `fishaudio/fish-speech` — REJECT for film #1 (ADAPT_WORKFLOW later)
- **Repository & URL:** https://github.com/fishaudio/fish-speech
- **Proposed integration method:** revisit later behind the same voice-provider interface (FACL license acceptable under $500k annual revenue; requires 35B-class serving).
- **Capabilities & specific reusable functionality:** multi-character scene voiceover from script, stable timbre across long dialogues, emotion tags (`[whisper]`, `[angry]`), cross-lingual cloning.
- **Verified:** repo LICENSE = Fish Audio Community License v1.0 (2026-10-13): commercial use allowed only while annual revenue < USD 500,000; hosted services never allowed; an explicit exception covers "generating speech for content that You create … (narration, dubbing, game or app characters)" — our exact use; "Built with Fish Audio" attribution required. But current FACL-licensed model is Drama-3 = **35B-A3B** (SGLang/vLLM-Omni serving) — wrong compute size; s1-mini and fish-speech-1.5 weights are CC-BY-NC-SA-4.0.
- **Recommendation:** right product shape (multi-character scene voiceover, emotion tags), revisit when we can afford 35B inference or a smaller FACL checkpoint appears.

#### 3.7.9 Rejected / downgraded (verified evidence)
- **`SWivid/F5-TTS`** — REJECT for the deliverable: repo MIT and very active (2026-11-26), but stock checkpoints `SWivid/F5-TTS` are **cc-by-nc-4.0** (Emilia-derived). Its ref-audio + transcript prompt format is the cloning UX pattern our registry should mirror.
- **`coqui-ai/TTS` / XTTS-v2** — REJECT: upstream dead (last commit 2023-12-12); code MPL-2.0; XTTS-v2 weights under Coqui Public Model License (coqui.ai unreachable during research — commercial terms UNVERIFIED, treat as blocked). Community fork `idiap/coqui-ai-TTS` is active (2026-10-19) as an MPL code source only.
- **`rany2/edge-tts`** — REJECT for production: LICENSE verified as "LGPLv3 for all files except `srt_composer.py` (MIT)"; free Microsoft network voices via an undocumented endpoint — ToS/availability risk. Acceptable for scratch VO only (it is what MoneyPrinterTurbo uses by default; we would swap to Kokoro/GPT-SoVITS).
- **`rhasspy/piper`** — REJECT (deprecated): README states development moved to `OHF-Voice/piper1-gpl`; MIT; fixed-voice CPU fallback only.
- **`readbeyond/aeneas`** — REJECT: **AGPL-3.0** (verified) + dormant since 2020-05.
- **`openai/whisper`** — REFERENCE_STUDY: MIT; original is slower/unbatched — we take the reference behavior, run faster-whisper.

**Area 7 summary.** Voice stack: **GPT-SoVITS (character voices, MIT) + Kokoro (narration, Apache-2.0)**; fallback cloner: index-tts (bilibili license, acceptable at our scale). License-blocked: F5-TTS weights, XTTS-v2, fish-speech current weights. Alignment: **whisperX (BSD-2) on faster-whisper (MIT)** + stable-ts/ffsubsync utilities. Overlap note: whisperX already embeds faster-whisper; edge-tts overlaps Kokoro but is production-rejected.

---

### Area 8 — FFmpeg composition & rendering

#### 3.8.1 `Zulko/moviepy` — Python video composition library
- **Repository & URL:** https://github.com/Zulko/moviepy — **Classification: ADOPT_SYSTEM**
- **License & commercial implications (verified):** MIT (`LICENCE.txt`, "Copyright (c) 2015 Zulko").
- **Maintenance & security:** v2 line shipped (v2.0.0 2024-11-20 → v2.2.1 2025-05-21; commits into 2026-08); 56 open issues; not archived.
- **Capabilities & specific reusable functionality:** `VideoFileClip`/`ImageSequenceClip`/`ImageClip` assembly, `CompositeVideoClip`/`concatenate_videoclips`, PIL-based `TextClip` (no ImageMagick), `vfx`/`afx` effect lists, audio mixing (`CompositeAudioClip`), render via `write_videofile()` (FFmpeg through imageio-ffmpeg).
- **Known issues (verified via issue search):** #2506 "Extremely slow rendering" (open), #2395 "v1 is 10× faster than v2 for this example" (open), #1884 TextClip slowness (closed). README itself concedes it is "slower than using ffmpeg directly".
- **Dependencies, hardware & paid requirements:** Python ≥ 3.9, FFmpeg bundled via imageio-ffmpeg; pure CPU.
- **Could replace / remaining we must build:** our entire assembly/burn-in/mix layer. We build: manifest→clip compiler, per-profile encode params; the single-threaded writer means multi-job renders must be orchestrated by us.
- **Proposed integration method:** render stage deserializes manifests into clip trees → `CompositeVideoClip` → `write_videofile(codec="libx264")`; raw-FFmpeg fast paths for concat and subtitle burn-in.
- **Recommendation:** primary composition library; mitigate performance issues by reserving raw-FFmpeg fast paths (vendored ffmpeg-python) for trivial operations (concat, subtitle burn-in).

#### 3.8.2 `kkroening/ffmpeg-python` — FFmpeg filter-graph builder
- **Repository & URL:** https://github.com/kkroening/ffmpeg-python — **Classification: EXTRACT_SUBSYSTEM (vendor, do not pip-pin)**
- **License & commercial implications:** Apache-2.0 (verified) — vendoring fine with NOTICE preserved.
- **Maintenance & security:** effectively abandoned — last commit 2022-07-11, last release 2019; 478 open issues. The API is stable and the module is tiny.
- **Capabilities & specific reusable functionality:** programmatic construction of arbitrary `-filter_complex` graphs (`nodes.py` DAG → argv), ffprobe wrapper, `compile()`/`run()`.
- **Proposed integration method:** vendor as `tools/ffmpeggraph/`; use only to *emit* filter graphs (subtitle burn-in via the `subtitles` filter, overlays, loudnorm) executed via subprocess; no upstream to fix bugs — keep isolated.
- **Recommendation:** vendor into our repo (`tools/ffmpeggraph/`) and use it only to *emit* filter graphs (subtitle burn-in via the `subtitles` filter, overlays, loudnorm) that our runner executes via subprocess; no upstream to fix bugs, so keep it isolated.

#### 3.8.3 `wyattblue/auto-editor` — silence/pacing-aware auto-cutting
- **Repository & URL:** https://github.com/wyattblue/auto-editor — **Classification: ADOPT_SYSTEM (utility)**
- **License & commercial implications (verified):** **Unlicense** (public domain) — zero license friction.
- **Maintenance & security:** extremely active — release 31.11.0 on 2026-11-28; PyPI wheels; v31.x is now a Nim binary (CLI only, no Python API).
- **Capabilities & specific reusable functionality:** automatic dead-space cutting by loudness with margin/pacing control (`--margin 0.3s,1.5sec`); can emit edited MP4s or timelines; subtitle/text burn options.
- **Proposed integration method:** subprocess stage between rough cut and final assembly: `auto-editor rough.mp4 --margin 0.2sec -o paced.mp4`; parse its emitted timeline JSON for manifest reversibility (format UNVERIFIED).
- **Recommendation:** adopt as a subprocess stage between rough cut and final assembly; treat as a black box; parse emitted timeline JSON for reversibility in our manifests (format details UNVERIFIED this session).

#### 3.8.4 `mifi/editly` — declarative JSON/JS NLE compiling to FFmpeg
- **Repository & URL:** https://github.com/mifi/editly — **Classification: REFERENCE_STUDY**
- **License & commercial implications (verified, correcting an earlier assumption):** **MIT** ("Copyright (c) 2020 Mikael Finstad") — *not* AGPL.
- **Maintenance & security:** modest (release v0.15.0-rc.1 2025-01-19 after a 2-year gap; single maintainer); Node + native `canvas`/`gl` builds — heavy install.
- **Capabilities & specific reusable functionality:** JSON5 timeline → FFmpeg command compiler; GL-shader transition catalog (gl-transitions); audio ducking/crossfade patterns.
- **Proposed integration method:** none as code (Node stack mismatch) — study its segment compiler and gl-transitions catalog as the design reference for our manifest→FFmpeg compiler.
- **Recommendation:** study its segment compiler and transition catalog as the design reference for our manifest→FFmpeg compiler; do not integrate (stack mismatch).

#### 3.8.5 `remotion-dev/remotion` — REJECT
- **Repository & URL:** https://github.com/remotion-dev/remotion
- **Verified:** custom Remotion License — Free License only for individuals / for-profit orgs with up to 3 employees / non-profits; a "Company License" is required outside that group; Remotion 5.0 will tighten terms (PR #3750 fetched). Near-daily releases (v4.0.547 2026-11-24) — excellent project, wrong license economics and a Node/React stack mismatch for our Python-first platform.

**FFmpeg substrate note (verified):** core FFmpeg is LGPL-2.1; builds enabling GPL components (e.g., libx264) are GPL. Internal pipeline use (subprocess calls, no distribution of FFmpeg) imposes no obligations on our code; the `subtitles` filter with libass is confirmed on the filters documentation page — our subtitle burn-in path: whisperX → ASS/SRT → `subtitles=` filter on a GPL build.

**Area 8 summary.** Primary: **moviepy (assembly/mix) + FFmpeg (substrate) + vendored ffmpeg-python (fast paths) + auto-editor (pacing)**. References: editly, Remotion's deterministic timeline model. Overlap: moviepy itself shells out to FFmpeg — the fast paths exist to avoid moviepy's known slowness, not to replace it wholesale.

---

### Area 9 — Animation & explainer video production (deferred milestone)

- **`ManimCommunity/manim`** — ADAPT_WORKFLOW (deferred). MIT (verified); v0.22.1 (2026-10-27), v0.30.0a1 (2026-11-22); near-daily commits; Python ≥ 3.11; Pango/Cairo/moderngl deps. Use later for title cards/lower-thirds/diagram segments rendered to MP4 and referenced from our manifest. We add brand-styled templates (manim defaults are "math video" aesthetics).
- **`motion-canvas/motion-canvas`** — REFERENCE_STUDY. MIT (verified); semi-dormant (last code commit 2025-02-16); TS/Vite stack; good determinism/preview ideas.
- **`3b1b/manim`** — REFERENCE_STUDY. MIT; ManimGL v1.7.2 (2024-12-13); active but personal-tool cadence; prefer ManimCommunity for any future integration.
- **Discovery verdict:** no better-suited free "programmatic explainer" tool surfaced; title cards for the action short are already covered by moviepy `TextClip`/`ImageClip` + FFmpeg filters. **This area is explicitly deferred — not needed for the first film.**

---

### Area 10 — YouTube publishing & content automation

#### 3.10.1 `googleapis/google-api-python-client` — official YouTube Data API v3 client
- **Repository & URL:** https://github.com/googleapis/google-api-python-client — **Classification: ADOPT_SYSTEM**
- **License & commercial implications (verified):** Apache-2.0.
- **Maintenance & security:** weekly automated discovery updates; v2.202.0 released 2026-11-10; not archived.
- **Capabilities & specific reusable functionality (verified in source):** `discovery.build("youtube", "v3", credentials=...)`; `googleapiclient.http.MediaFileUpload` with resumable chunked upload (`resumable` referenced throughout `http.py`); bundled `youtube.v3.json` discovery doc includes `videos.insert`; also `thumbnails().set`, `playlistItems().insert`.
- **Paid API or subscription requirements:** none — free Google account + Cloud project + OAuth.
- **Could replace / remaining we must build:** all publishing code. We build: the thin retry/quota-aware wrapper and manifest→metadata mapping.
- **Proposed integration method:** our `publish` stage — `discovery.build("youtube", "v3", credentials=...)` → resumable `videos().insert(MediaFileUpload(..., resumable=True))` with chunked progress → `thumbnails().set` → `playlistItems().insert`.
- **Recommendation:** the canonical building block for our `publish` stage.

#### 3.10.2 `googleapis/google-auth-library-python` (+ `google-auth-oauthlib`) — OAuth/credentials
- **Classification: ADOPT_SYSTEM**
- **Repository & URL:** https://github.com/googleapis/google-auth-library-python (archived 2026-03; code moved to `googleapis/google-cloud-python` — consume via PyPI)
- **Maintenance & security:** repo archived (verified); development continues in the `google-cloud-python` monorepo — use PyPI packages `google-auth` / `google-auth-oauthlib`.
- **Important note (verified):** the old GitHub repo is archived (2026-03) — development moved into the `google-cloud-python` monorepo (`packages/google-auth`, `packages/google-auth-oauthlib`); consume via PyPI. `google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file(...).run_local_server()` verified in source — the exact installed-app flow for a one-time YouTube refresh token.
- **Capabilities & specific reusable functionality:** `google.oauth2.service_account.Credentials`, `google.oauth2.credentials.Credentials`, and `google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file(...).run_local_server()` (verified in source) — the installed-app flow for a one-time YouTube refresh token.
- **License & commercial implications:** Apache-2.0 (verified at the new location).
- **Proposed integration method:** one-time interactive OAuth → store `token.json`; headless refresh thereafter; feed credentials into `discovery.build`.
- **Recommendation:** adopt both PyPI packages; nobody should treat the archived repo as upstream.

#### 3.10.3 `tokland/youtube-upload` — CLI wrapper
- **Classification: ADAPT_WORKFLOW (adopt the workflow, never the code)**
- **Repository & URL:** https://github.com/tokland/youtube-upload
- **Verified:** no LICENSE/COPYING file exists (404s probed); license declared only in `setup.py` as "GNU Public License v3.0"; dead since 2020-05; depends on deprecated `oauth2client`.
- **Implication:** copying its code would force GPL-3.0 on our product; its *workflow* (client_secrets → refresh token → resumable `videos().insert` with progress → thumbnail/playlist follow-ups) is trivially reimplementable in ~150 lines on the Apache-2.0 official client.
- **Capabilities & specific reusable functionality:** CLI upload via YouTube Data API v3 with OAuth and progress feedback — its only value is the workflow.
- **License & commercial implications:** GPL-3.0, declared only in `setup.py`.
- **Maintenance & security:** dead since 2020-05; depends on deprecated `oauth2client`.
- **Proposed integration method:** none as code — reimplement its workflow in ~150 lines on the Apache-2.0 official client.
- **Recommendation:** use its CLI flags/categories as a spec checklist; reimplement.

#### 3.10.4 `yt-dlp/yt-dlp` — post-publish QA
- **Classification: ADOPT_SYSTEM (QA-only usage)**
- **Repository & URL:** https://github.com/yt-dlp/yt-dlp
- **Maintenance & security:** extremely active (release 2026.11.23; monthly cadence).
- **Capabilities & specific reusable functionality:** `yt-dlp --dump-json <url>` / `YoutubeDL(...).extract_info(url, download=False)` to assert availability, resolution, duration, and stream presence of our published films.
- **Proposed integration method:** post-publish QA — `yt-dlp --dump-json <url>` / `YoutubeDL(...).extract_info(url, download=False)` assertions inside the review/publish loop.
- **License & commercial implications:** Unlicense — public domain, no attribution obligation, safest possible license to embed in CI.
- **Recommendation:** post-publish verification stage; strictly metadata/public-URL checks of our own uploads.

**Quota reality (verified from fetched Google docs, 2026-11-29):** the current getting-started and quota-cost pages state a default allocation of **"100 `search.list` calls, 100 `videos.insert` calls, and 10,000 units per day combined for all other endpoints"**; the historical "videos.insert = 1,600 units" model is absent from the current pages. Free publishing throughput is therefore bounded by the **100 uploads/day** bucket (comfortably covering a short-film schedule). New-project audit/anti-abuse throttling below the default is possible — UNVERIFIED.

**Area 10 summary.** Adopt the official client + auth libraries; reimplement youtube-upload's workflow without its GPL code; verify with yt-dlp. No third-party automation dependencies.

---

### Area 11 — Workflow orchestration / MCP servers / CLIs / agent skills / LLM serving

#### 3.11.1 `langchain-ai/langgraph` — durable state-machine orchestration
- **Repository & URL:** https://github.com/langchain-ai/langgraph — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications (verified):** MIT ("Copyright (c) 2024 LangChain, Inc."); `libs/langgraph/pyproject.toml` v1.2.24, deps: `langchain-core`, `langgraph-checkpoint`, `langgraph-sdk`, `langgraph-prebuilt`, `pydantic`, `xxhash`.
- **Capabilities & specific reusable functionality:** `StateGraph` nodes/edges as our stage pipeline; **checkpoints** (`langgraph-checkpoint-sqlite` 3.1.3 verified on PyPI — single-file, single-machine persistence, resume-after-crash); **interrupts** for human review gates between stages; state observability (our cost ledger rides on the state).
- **Dependencies, hardware & paid requirements:** pure Python, CPU; no services required (the managed LangGraph platform is optional and not needed).
- **Maintenance & security:** very active (commits 2026-11-25; weekly+ release cadence).
- **Could replace / remaining we must build:** replaces hand-rolled pipeline state/resume logic. We still write stage implementations, the cost ledger, and asset semantics.
- **Proposed integration method:** model pipeline stages as graph nodes; checkpoint after each stage (SQLite saver); human-review interrupt nodes before render and publish.
- **Recommendation:** best-fit orchestrator for a single-machine production pipeline at $0: light, embedded, checkpoint-native, with human-gate semantics we need for the review stage.

#### 3.11.2 `modelcontextprotocol/python-sdk` — official MCP SDK
- **Classification: EXTRACT_SUBSYSTEM** — MIT ("Copyright (c) 2024 Anthropic, PBC", verified); active (commits 2026-11-05).
- **Repository & URL:** https://github.com/modelcontextprotocol/python-sdk
- **License & commercial implications:** MIT ("Copyright (c) 2024 Anthropic, PBC", verified).
- **Maintenance & security:** active (commits 2026-11-05; Anthropic-maintained).
- **Capabilities & specific reusable functionality:** FastMCP server decorators (`@mcp.tool`, resources, prompts; stdio + HTTP transports) to expose our pipeline stages (generate-script, synthesize-voice, render, qc-report) as MCP tools.
- **Proposed integration method:** build a thin `studio-mcp` server exposing 5–8 pipeline tools (generate-script, synthesize-voice, render, qc-report) over stdio/HTTP for agent interop.
- **Recommendation:** build a thin `studio-mcp` server with a small tool surface (5–8 tools) for agent interop; adds little complexity and standardizes external control.

#### 3.11.3 `kajisho5/ffmpeg-skill` — agent-driven local video editing with verification
- **Repository & URL:** https://github.com/kajisho5/ffmpeg-skill — **Classification: EXTRACT_SUBSYSTEM**
- **License & commercial implications:** MIT (verified).
- **Maintenance & security:** exceptional — releases 4.32.0/4.33.0 on 2026-11-29 (verified); CI across FFmpeg 6.1–9; OpenSSF Scorecard; "No cloud · No API keys · Python standard library".
- **Capabilities & specific reusable functionality:** 42 machine-readable local FFmpeg tool contracts — trim/concat/overlay/subtitles/**loudness measurement (LUFS)**, resolution/fps/duration probes — i.e., an **edit-measure-verify loop** an agent can run against rendered output: exactly our review-gate primitive.
- **Proposed integration method:** adopt as the QC/repair toolbox our review stage calls (verify duration, resolution, loudness; then auto-fix) via its MCP/CLI tool contracts.
- **Recommendation:** adopt as the QC/repair toolbox our review stage calls (verify duration, resolution, loudness; auto-fix); complements rather than replaces moviepy assembly.

#### 3.11.4 `ollama/ollama` — local LLM serving
- **Classification: EXTRACT_SUBSYSTEM** — MIT ("Copyright (c) Ollama", verified); extremely active (commits 2026-11-29).
- **Repository & URL:** https://github.com/ollama/ollama
- **License & commercial implications:** MIT ("Copyright (c) Ollama", verified).
- **Maintenance & security:** extremely active (commits 2026-11-29).
- **Capabilities & specific reusable functionality:** single-binary local OpenAI-compatible API (`/v1/chat/completions`) + official clients; model pull/quantization; both MoneyPrinterTurbo (`ollama_base_url`) and MoneyPrinter integrate it — zero-cost script/storyboard/dialogue generation.
- **Model licensing (verified for one family):** `Qwen/Qwen3-8B` and `Qwen/Qwen2.5-7B-Instruct` ship **Apache-2.0**. Other sizes/families (e.g., some Qwen2.5 sizes, Gemma terms) UNVERIFIED — check per-model before bundling weights.
- **Proposed integration method:** standard LLM backend for the script→storyboard stage via the OpenAI-compatible endpoint (`/v1/chat/completions`); keep the provider adapter so paid APIs remain optional.
- **Recommendation:** the clean $0 LLM path for our script→storyboard stage — MIT server plus a verified Apache-2.0 model family.

#### 3.11.5 Rejected (verified evidence)
- **`n8n-io/n8n`** — REJECT for integration. Sustainable Use License v1.0 (full text fetched): "You may use or modify the software only for your own internal business purposes or for non-commercial or personal use… distribute… only if you do so free of charge for non-commercial purposes"; `.ee.` files excluded (Enterprise license). Internal self-host would be allowed; embedding in our product is not — and it adds no capability over LangGraph for a Python pipeline.
- **`crewAIInc/crewAI`** — REJECT: MIT, very active, but wrong abstraction (autonomous role-play teams vs our deterministic stage graph) and recent commits show coupling to an account/login platform.
- **`PrefectHQ/prefect`** (Apache-2.0, commits 2026-11-28), **`dagster-io/dagster`** (Apache-2.0, 2026-11-25), **`temporalio/temporal`** (MIT, 2026-11-28) — REJECT as overkill: all three need service infrastructure (server/daemon/cluster) disproportionate to a single-user asset pipeline whose durable-stage needs LangGraph already covers in-process at $0.

**Area 11 summary.** Orchestration: **LangGraph**. Interop/QC pair: **MCP python-sdk + ffmpeg-skill**. LLM: **Ollama + Apache-2.0 Qwen3-8B**. Overlap: Prefect/Dagster/Temporal/crewAI all overlap LangGraph's role with worse fit or more infrastructure; n8n overlaps none of our needs and is license-blocked for embedding.

---
## 4. Overlap analysis — what collides and what we resolved

| Overlap | Candidates | Resolution |
|---|---|---|
| End-to-end systems vs our pipeline | MoneyPrinterTurbo, VideoClaw, DramaClaw | All three overlap our script→render spine. MoneyPrinterTurbo is the only MIT one with a proven $0 render path → **adopt as scaffold/module donor**; VideoClaw → extract prompt/stage modules; DramaClaw → patterns only (ELv2). None solves characters/review/publish — that stays ours. |
| Generation serving layer | diffusers vs ComfyUI | Both can serve Wan/LTX. **diffusers is canonical** (single Python code path, deterministic seeds, first-class Wan/LTX pipelines); ComfyUI REST is a secondary adapter for node-only ecosystem features (Kijai wrappers, community nodes). ComfyUI is GPL-3.0 → optional self-hosted backend, never bundled. |
| Video models | Wan2.2 vs Wan2.1 vs LTX-Video vs CogVideoX vs HunyuanVideo | **Wan2.2 primary, Wan2.1-1.3B low-VRAM tier, LTX-Video fast profile** — all Apache-2.0-friendly and reachable through one diffusers adapter. CogVideoX (dead repo, registration) and HunyuanVideo v1 (VRAM + territorial license) excluded for M0. |
| Character identity | PhotoMaker vs IP-Adapter vs PuLID vs InstantID | Complementary, not competing: **PhotoMaker = face identity; IP-Adapter = non-face references (wardrobe/props/style); PuLID-SDXL = alternate identity engine.** InstantID rejected (research-only checkpoints + NC insightface); IP-Adapter-FaceID rejected for the same insightface reason. |
| ASR vs alignment | faster-whisper vs whisperX vs stable-ts | whisperX **embeds** faster-whisper and adds wav2vec2 word alignment → adopt whisperX as the interface; faster-whisper is its backend; stable-ts is an optional smoothing pass; ffsubsync a re-sync utility. openai/whisper (reference) is never wired directly. |
| TTS roles | GPT-SoVITS vs Kokoro vs edge-tts vs index-tts vs F5-TTS | Distinct roles: **GPT-SoVITS = character cloning (MIT code+weights); Kokoro = narration (Apache-2.0, CPU); edge-tts = scratch VO only (LGPL + ToS risk); index-tts = fallback cloner (bilibili license OK at our scale); F5-TTS = rejected (NC weights)** but its ref-audio UX is the pattern our registry mirrors. |
| Composition | moviepy vs ffmpeg-python vs editly vs Remotion vs auto-editor | **moviepy = primary assembly API; vendored ffmpeg-python = fast-path filter-graph emitter (not a pip dependency); auto-editor = pacing CLI; editly/Remotion = design references.** FFmpeg is the substrate under all of them. |
| Orchestration | LangGraph vs Prefect/Dagster/Temporal vs crewAI vs n8n | **LangGraph** for an embedded, single-machine, checkpoint-native graph with human interrupts. Prefect/Dagster/Temporal need service infrastructure we don't want; crewAI is the wrong abstraction; n8n is license-blocked for embedding (internal-only if ever used). |
| Script→storyboard | VideoClaw vs ai-comic-factory vs DramaClaw | No standalone OSS pipeline exists → we build ours; **VideoClaw's MIT prompt modules + ai-comic-factory's Apache-2.0 JSON-repair utilities are the extraction sources**; DramaClaw contributes workflow-graph/MCP-surface design only. |
| Review/QA | ffmpeg-skill vs ARIS pattern vs yt-dlp | Complementary layers: **ffmpeg-skill = measurement/repair tools; ARIS = the manifest→generate→audit→deterministic-verdict loop; yt-dlp = post-publish verification.** |
| Publishing | google-api-python-client vs youtube-upload | Official client adopted; youtube-upload's workflow reimplemented (~150 lines) without its GPL code. |
| LLM serving | Ollama vs paid APIs | Ollama (+ Apache-2.0 Qwen3-8B) is the $0 default; our provider adapter keeps paid APIs optional behind the same interface. |

## 5. Recommended integration architecture

How the selected repositories work together, which overlap (and are resolved), and which components remain ours.

```mermaid
flowchart TB
    subgraph CORE["PRODUCTION CORE — we build this"]
        PM["Production Manifest<br/>+ Asset Dependency Graph<br/>(selective regeneration)"]
        CR["Character Registry<br/>(refs, versions, voice casting)"]
        PA["Provider Abstraction<br/>(video / image / voice / LLM)"]
        JR["Job Runner<br/>checkpoints · retries · cost ledger"]
        RG["Review Gates<br/>(auto QA + human approval)"]
        PW["Publish Wrapper<br/>(OAuth, quota accounting)"]
        SB["Script → Storyboard stage<br/>(shot schema, prompt chains)"]
    end

    subgraph ORCH["Orchestration — LangGraph (MIT)"]
        SG["StateGraph + SQLite checkpoints<br/>+ human-interrupt nodes"]
    end

    subgraph LLM["LLM — Ollama (MIT)"]
        OL["Qwen3-8B (Apache-2.0)<br/>OpenAI-compatible REST"]
    end

    subgraph GEN["Generation providers"]
        DF["diffusers (Apache-2.0)<br/>WanPipeline / LTXPipeline"]
        WAN["Wan2.2 · Wan2.1-1.3B (Apache-2.0 weights)"]
        LTX["LTX-Video (Open RAIL-M / LTX-2 community)"]
        PH["PhotoMaker V2 + IP-Adapter<br/>(Apache-2.0, on SDXL)"]
        CMP["ComfyUI REST (GPL-3.0)<br/>optional secondary adapter"]
    end

    subgraph VOICE["Voice providers"]
        GSV["GPT-SoVITS REST /tts (MIT)"]
        KOK["Kokoro KPipeline (Apache-2.0)"]
    end

    subgraph MEDIA["Media services"]
        WX["whisperX (BSD-2) over faster-whisper (MIT)"]
        MP["moviepy (MIT) + FFmpeg + vendored ffmpeg-python"]
        AE["auto-editor CLI (Unlicense)"]
        FS["ffmpeg-skill QC tools (MIT)"]
        YD["yt-dlp (Unlicense)"]
    end

    subgraph PUB["Publish — official Google clients (Apache-2.0)"]
        GA["google-api-python-client<br/>resumable videos.insert"]
    end

    PM --> JR
    JR --> SG
    SG --> PA
    SB --> OL
    PA --> OL
    PA --> DF
    DF --> WAN
    DF --> LTX
    PA -.-> CMP
    CR --> PH
    CR --> GSV
    PA --> GSV
    PA --> KOK
    GEN --> WX
    PA --> WX
    GEN --> MP
    MP --> AE
    GEN --> FS
    FS --> RG
    WX --> RG
    RG --> PW
    PW --> GA
    GA --> YD
```

**Reading the architecture:**

- **The core is ours** (manifest/asset DAG, character registry, provider abstraction, job runner, review gates, publish wrapper, storyboard stage). Repositories are engines underneath it; no provider logic leaks into the domain layer — that is the provider-abstraction concern satisfied by construction.
- **Work-together paths:** manifest → LangGraph checkpointed stage graph → provider adapters → diffusers (Wan/LTX) for shots, PhotoMaker/IP-Adapter (registry references) for identity, GPT-SoVITS (registry voice casting) for character lines and Kokoro for narration → whisperX word alignment → moviepy/FFmpeg assembly with auto-editor pacing → ffmpeg-skill measurement feeding our review gates → official-client upload → yt-dlp verification.
- **Deliberate overlaps (resolved in §4):** one diffusers adapter covers two model families; ComfyUI is optional and secondary; whisperX subsumes faster-whisper; moviepy + fast paths coexist; only one TTS engine per role is active.
- **Later, not M0:** ManimCommunity/manim for motion-graphics milestones; MCP python-sdk server when we want agent interop; LTX-2 for synced audio experiments; HunyuanVideo-1.5 re-evaluation.

## 6. Build-vs-reuse boundary

The seven components we develop (the platform, not the engines), with the concern each one satisfies:

| # | Component | Key requirement it satisfies | What exists that we reuse |
|---|---|---|---|
| 1 | Production manifest + asset dependency graph | Asset dependency management; selective regeneration (a subtitle revision must not re-trigger visual generation) | Nothing directly; MoneyPrinterTurbo's `task.py`/`video_project.py` artifact pattern is a starting point; DramaClaw's stage manifests are design reference |
| 2 | Character registry | Character consistency across scenes and productions (reference images, visual versions, voice assignment) | MovieAgent's character-bank data model (concept); ARIS identity-ref idea; PhotoMaker/IP-Adapter/GPT-SoVITS consume the registry's references |
| 3 | Provider abstraction | Vendor swap (Google Flow/Fish Audio/official APIs replaceable); $0 defaults | ShortGPT's `VoiceModule` ABC pattern; diffusers as the video side; OpenAI-compatible REST for LLM |
| 4 | Job runner (checkpoint/resume/cost ledger) | Graceful recovery from last valid checkpoint; cost observability per asset and per job | LangGraph checkpoints + interrupts (primitives); ledger semantics ours |
| 5 | Review gates (auto QA + human approval) | Output quality: technical QA automated, creative QA human | ffmpeg-skill measurement tools; ARIS audit-gate loop; LangGraph interrupt nodes |
| 6 | Publish wrapper | Reproducible upload + quota accounting | google-api-python-client/google-auth; youtube-upload's workflow as spec |
| 7 | Script → storyboard stage | First pipeline stage; reference-keyed shot prompts | VideoClaw prompt modules (MIT); ai-comic-factory JSON repair (Apache-2.0); executed on Ollama |

MVP/deferred split lands in the M0 proposal: for the first action film, components 1–7 exist in minimal form; animation/explainer (manim), MCP server, multi-production profiles, and A14B-class generation are explicitly deferred.

## 7. $0 compliance statement

**All selected components are free software or free services with commercial use permitted:**

| Component | Code license | Weights/model license | Commercial-safe? |
|---|---|---|---|
| LangGraph | MIT | — | Yes |
| Ollama / Qwen3-8B | MIT | Apache-2.0 (Qwen3-8B verified) | Yes (per-model check required for other families) |
| Wan2.2 / Wan2.1 | Apache-2.0 | Apache-2.0 (verified HF tags) | Yes |
| LTX-Video / LTX-2 | Apache-2.0 | Open RAIL-M / community (free under $10M annual revenue — verified text) | Yes |
| PhotoMaker | Tencent Apache-2.0 (+ listed third-party exceptions) | apache-2.0 (PhotoMaker-V2 HF tag verified) | Yes |
| IP-Adapter | Apache-2.0 | apache-2.0 (`h94/IP-Adapter` verified) | Yes (non-FaceID variants) |
| GPT-SoVITS | MIT | MIT (pretrained HF repo verified) | Yes |
| Kokoro | Apache-2.0 | apache-2.0 (verified) | Yes |
| faster-whisper / whisperX | MIT / BSD-2-Clause | — | Yes (alignment checkpoints: UNVERIFIED — see §8) |
| moviepy / ffmpeg-python / auto-editor / yt-dlp | MIT / Apache-2.0 / Unlicense / Unlicense | — | Yes |
| FFmpeg | LGPL-2.1 core (GPL build for x264) | — | Yes for internal subprocess use |
| google-api-python-client / google-auth | Apache-2.0 | — | Yes (free quota: 100 uploads/day bucket verified) |
| LangGraph ecosystem MCP sdk, ffmpeg-skill, ARIS (pattern) | MIT | — | Yes |

**Explicitly non-commercial / restricted weights we will NOT use:** F5-TTS stock checkpoints (CC-BY-NC-4.0), InstantID checkpoints ("research purposes only") + insightface antelopev2, XTTS-v2 (CPML), fish-speech s1-mini/1.5 (CC-BY-NC-SA), PuLID-FLUX (FLUX.1-dev terms), ToonCrafter (research positioning). This is the flip side of the reuse principle: we verified licenses before forming any attachment to a capability.

**Base-model caveats (must be re-verified at M0):** PhotoMaker/IP-Adapter run on the **SDXL base** model, whose CreativeML Open RAIL++-M-style terms permit commercial use with use restrictions — the exact terms for the specific base checkpoint chosen need a dedicated check (UNVERIFIED this session). WhisperX alignment checkpoints (wav2vec2 family) likewise UNVERIFIED.

**Cost structure:** all software and services on the recommended stack are free. The real cost is hardware: video generation needs a GPU (8.2 GB floor with Wan2.1-1.3B; comfortable at ~24 GB with Wan2.2-5B and GPT-SoVITS + SDXL together). If no local GPU exists, free hosted surfaces (HF Spaces, wan.video) are manual only — acceptable for exploration, not for the automated pipeline. This is the single hardware assumption the M0 proposal must nail down.

## 8. UNVERIFIED register and risks

| Item | Status | Mitigation |
|---|---|---|
| SDXL base checkpoint license specifics | UNVERIFIED | Dedicated license check in M0 before any visual generation is wired |
| WhisperX wav2vec2 alignment checkpoints' licenses | UNVERIFIED | Check chosen alignment model's HF license at M0 |
| GPT-SoVITS bundled third-party pretrained components (BERT/HubERT) tags | UNVERIFIED detail | Verify per-component at M0 (repo and main pretrained repo are MIT-verified) |
| Kokoro CPU throughput | UNVERIFIED | Benchmark during M0 spike; edge-tts remains scratch-only |
| YouTube anti-abuse throttling below the 100 uploads/day default for new projects | UNVERIFIED | Assume ≥1 upload/day is safe; design quota accounting in the publish wrapper |
| moviepy v2 performance (#2506, #2395 open) | Known issue | Raw-FFmpeg fast paths for concat/burn-in; measure render time in M0 |
| ComfyUI custom-node drift vs our manifests | Known risk | diffusers is canonical; ComfyUI adapter is optional and isolated |
| VideoClaw's video stage calls paid APIs (Kling/fal) | Verified | We replace that stage with our Wan/diffusers adapter; only prompt modules are extracted |
| DramaClaw ELv2 / n8n Sustainable Use / Remotion license | Verified restricted | Patterns/reference only; never embed or copy code |
| VideoClaw orientation to the OpenClaw/ClawHub ecosystem | Verified | Extraction of MIT prompt modules only |
| PuLID-FLUX gated weights | Verified (401) | SDXL branch only |
| MoneyPrinterTurbo local TTS model variants (Kokoro/Chatterbox/VoxCPM upstream licenses) | UNVERIFIED | We bring our own Kokoro/GPT-SoVITS integration instead of relying on MPT's TTS option matrix |

## 9. Conclusion and next step

**Recommended strongest combination (the smallest reliable one):** LangGraph (orchestration) + Ollama/Qwen3-8B (LLM) + our script→storyboard stage (VideoClaw/ai-comic-factory patterns) + PhotoMaker/IP-Adapter on SDXL (character identity) + Wan2.2/Wan2.1 via diffusers, with LTX-Video as the fast profile (shot video) + GPT-SoVITS (character voices) + Kokoro (narration) + whisperX over faster-whisper (subtitles) + moviepy/FFmpeg with vendored ffmpeg-python and auto-editor (render) + ffmpeg-skill with the ARIS audit pattern (review) + official Google clients with yt-dlp verification (publish). MoneyPrinterTurbo is the adopt-as-scaffold donor for the subtitle/voice/render service modules; ComfyUI remains an optional secondary backend.

This combination covers every pipeline stage with license-clean, maintained, $0-capable components, keeps every vendor behind our provider abstraction, and confines our development effort to the seven-component production core in §6 — the part that actually encodes the production-first philosophy and the seven key concerns.

**Next step:** upon approval of this assessment, the M0 proposal will be drafted — the minimal infrastructure for the first action short film on exactly this stack (stage cut-downs, MVP vs deferred split, the provider-abstraction interface, checkpoint/cost model) — and submitted for your approval before any implementation begins.
