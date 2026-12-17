/* AVP Studio — connected production workspace (P2).
   A thin browser client over the canonical FastAPI application: every value
   shown comes from the API, every action calls a documented endpoint. The
   browser never touches SQLite, provider credentials or FFmpeg internals. */

const state = {
  jobs: [],
  profiles: [],
  providers: null,
  providersList: [],
  allowance: null,
  health: null,
  mediaTools: null,
  jobsError: null,
  selectedJob: null,
  workspace: null, // {jobId, tab, job, transitions, events, data:{}, loaded:{}}
  creative: null,  // {characters, voiceProfiles, references, rights}
  filter: "all",
  query: "",
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

const STATE_LABELS = {
  IDEA: "Idea",
  RESEARCHING: "Researching",
  SCRIPT_READY: "Script ready",
  PLANNING: "Planning",
  ASSET_PRODUCTION: "Creating assets",
  RENDERING: "Rendering",
  QA: "Quality check",
  REVIEW_REQUIRED: "Review required",
  REVISION_REQUIRED: "Revision required",
  APPROVED: "Approved",
  APPROVAL_VERIFIED: "Approval verified",
  UPLOAD_PENDING: "Upload pending",
  UPLOADING: "Uploading",
  UPLOADED_PRIVATE: "Uploaded privately",
  SCHEDULED: "Scheduled",
  PUBLISHED: "Published",
  CANCELLED: "Cancelled",
  REJECTED: "Rejected",
  FAILED: "Failed",
  ARCHIVED: "Archived",
  PAUSED_ALLOWANCE_EXHAUSTED: "Paused · allowance",
};

const ATTENTION_STATES = new Set(["FAILED", "PAUSED_ALLOWANCE_EXHAUSTED", "REVISION_REQUIRED", "REJECTED"]);
const TERMINAL_STATES = new Set(["PUBLISHED", "CANCELLED", "REJECTED", "FAILED", "ARCHIVED"]);
const STOPPED_STATES = new Set(["FAILED", "CANCELLED", "ARCHIVED", "PAUSED_ALLOWANCE_EXHAUSTED"]);

const LIFECYCLE = [
  { key: "configure", label: "Configure", states: ["IDEA"] },
  { key: "plan", label: "Plan", states: ["RESEARCHING", "SCRIPT_READY", "PLANNING"] },
  { key: "create", label: "Create", states: ["ASSET_PRODUCTION"] },
  { key: "assemble", label: "Assemble", states: ["RENDERING", "QA"] },
  { key: "review", label: "Review", states: ["REVIEW_REQUIRED", "REVISION_REQUIRED"] },
  { key: "approve", label: "Approve", states: ["APPROVED", "APPROVAL_VERIFIED"] },
  { key: "release", label: "Release", states: ["UPLOAD_PENDING", "UPLOADING", "UPLOADED_PRIVATE", "SCHEDULED", "PUBLISHED"] },
];

const GENREQ_LABELS = {
  REQUESTED: "Requested", VALIDATING: "Validating", READY: "Ready",
  SUBMITTED: "Submitted", PROCESSING: "Processing", COMPLETED: "Completed",
  FAILED: "Failed", CANCELLED: "Cancelled", REJECTED: "Rejected",
  IMPORT_REQUIRED: "Import required", EXPIRED: "Expired",
};

const ASSET_TYPES = ["IMAGE", "VIDEO", "AUDIO", "MUSIC", "SOUND_EFFECT", "SUBTITLE", "GRAPHIC", "THUMBNAIL", "REFERENCE_IMAGE", "OTHER"];
const SOURCE_TYPES = ["system_generated", "flow_manual", "api_automated", "external_import"];
const REFERENCE_CATEGORIES = ["CHARACTER_REFERENCE", "CHARACTER_TURNAROUND", "EXPRESSION_REFERENCE", "CLOTHING_REFERENCE", "ENVIRONMENT_REFERENCE", "LOCATION_REFERENCE", "VISUAL_STYLE_REFERENCE", "VOICE_SAMPLE", "OTHER"];
const RIGHTS_STATUSES = ["CLEARED", "CONDITIONALLY_CLEARED", "UNVERIFIED", "PROHIBITED"];
const RIGHTS_SUBJECTS = ["ASSET", "REFERENCE", "CHARACTER", "CHARACTER_VERSION", "VOICE_PROFILE", "JOB"];
const AUDIO_KINDS = ["NARRATION", "DIALOGUE", "MUSIC", "AMBIENCE", "SFX", "NATIVE"];
const WORKSPACE_TABS = [
  ["overview", "Overview"],
  ["content", "Content"],
  ["assets", "Creative assets"],
  ["assembly", "Assembly"],
  ["review", "Review"],
];

const STAGE_FOR_STATE = {
  IDEA: "INTAKE", RESEARCHING: "RESEARCH", SCRIPT_READY: "SCRIPT",
  PLANNING: "PLANNING", ASSET_PRODUCTION: "ASSET_PRODUCTION",
  RENDERING: "RENDERING", QA: "QA", REVIEW_REQUIRED: "REVIEW",
  REVISION_REQUIRED: "REVIEW", APPROVED: "APPROVAL",
  APPROVAL_VERIFIED: "PUBLISH", UPLOAD_PENDING: "PUBLISH",
  UPLOADING: "PUBLISH", UPLOADED_PRIVATE: "PUBLISH",
  SCHEDULED: "PUBLISH", PUBLISHED: "PUBLISH", REJECTED: "REVIEW",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.error?.message || payload?.detail || `Request failed (${response.status})`;
    throw new Error(message);
  }
  return payload;
}

async function apiForm(path, formData) {
  const response = await fetch(path, { method: "POST", body: formData });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.error?.message || payload?.detail || `Request failed (${response.status})`;
    throw new Error(message);
  }
  return payload;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function jsonBlock(value) {
  return escapeHtml(JSON.stringify(value, null, 2));
}

function profileFor(id, version) {
  return state.profiles.find((profile) => profile.profile_id === id &&
    (version == null || profile.version === version))
    || state.profiles.find((profile) => profile.profile_id === id);
}

function profileLabel(job) {
  const profile = profileFor(job.profile_id, job.profile_version);
  return profile?.name || job.profile_id || "Format not recorded";
}

function stateTone(value) {
  if (value === "PUBLISHED" || value === "APPROVED" || value === "APPROVAL_VERIFIED") return "good";
  if (ATTENTION_STATES.has(value)) return ["FAILED", "REJECTED"].includes(value) ? "danger" : "warning";
  return "";
}

function stateLabel(value) {
  return STATE_LABELS[value] || String(value || "Unknown").replaceAll("_", " ").toLowerCase();
}

function genReqTone(status) {
  if (status === "COMPLETED") return "good";
  if (["FAILED", "REJECTED", "EXPIRED", "CANCELLED"].includes(status)) return "bad";
  if (status === "IMPORT_REQUIRED") return "warn";
  return "info";
}

function lifecycleFor(value) {
  const stage = LIFECYCLE.find((item) => item.states.includes(value));
  return stage ? stage.label : value === "PUBLISHED" ? "Release" : "Stopped";
}

function dateLabel(value) {
  if (!value) return "Date not recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function shortId(value) {
  return value ? value.slice(0, 19) : "—";
}

function bytesLabel(value) {
  if (value == null) return "—";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(2)} MB`;
}

function secondsLabel(value) {
  if (value == null) return "—";
  return `${Number(value).toFixed(1)} s`;
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 4200);
}

function showView(view) {
  $$(".view").forEach((section) => section.classList.toggle("active", section.id === `${view}-view`));
  $$(".nav-item[data-view]").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
  $("#breadcrumb-current").textContent = view === "detail" ? "Production" : view === "overview" ? "Overview" : view === "creative" ? "Creative library" : "Productions";
}

function jobMatchesFilter(job) {
  if (state.filter === "active" && (TERMINAL_STATES.has(job.current_state) || ATTENTION_STATES.has(job.current_state))) return false;
  if (state.filter === "attention" && !ATTENTION_STATES.has(job.current_state)) return false;
  if (state.filter === "published" && job.current_state !== "PUBLISHED") return false;
  if (state.query) {
    const haystack = `${job.title || ""} ${job.job_id || ""} ${job.idea_text || ""}`.toLowerCase();
    if (!haystack.includes(state.query.toLowerCase())) return false;
  }
  return true;
}

function productionRow(job) {
  return `
    <button class="production-row" type="button" data-job-id="${escapeHtml(job.job_id)}">
      <span class="production-main">
        <span class="production-title">${escapeHtml(job.title || "Untitled production")}</span>
        <span class="production-meta">
          <span>${escapeHtml(profileLabel(job))}</span>
          <span>${escapeHtml(job.current_stage || "Stage not recorded")}</span>
          <span>Updated ${escapeHtml(dateLabel(job.updated_at || job.created_at))}</span>
        </span>
      </span>
      <span class="production-side">
        <span class="state-pill ${stateTone(job.current_state)}">${escapeHtml(stateLabel(job.current_state))}</span>
        <span class="row-arrow" aria-hidden="true">›</span>
      </span>
    </button>`;
}

function emptyState(title, message, action = false) {
  return `<div class="empty-state"><strong>${escapeHtml(title)}</strong>${escapeHtml(message)}${action ? '<br><button class="button button-primary" data-open-new type="button">Create your first production</button>' : ""}</div>`;
}

function loadingState(message = "Loading…") {
  return `<div class="loading-state">${escapeHtml(message)}</div>`;
}

function renderJobs() {
  const jobs = state.jobs;
  if (state.jobsError) {
    $("#metric-total").textContent = "—";
    $("#metric-active").textContent = "—";
    $("#metric-attention").textContent = "—";
    $("#recent-productions").innerHTML = emptyState("Productions unavailable.", state.jobsError);
    $("#all-productions").innerHTML = emptyState("Productions unavailable.", state.jobsError);
    return;
  }
  const active = jobs.filter((job) => !TERMINAL_STATES.has(job.current_state) && !ATTENTION_STATES.has(job.current_state));
  const attention = jobs.filter((job) => ATTENTION_STATES.has(job.current_state));
  $("#metric-total").textContent = jobs.length;
  $("#metric-active").textContent = active.length;
  $("#metric-attention").textContent = attention.length;

  const recent = [...jobs].slice(0, 5);
  $("#recent-productions").innerHTML = recent.length
    ? recent.map(productionRow).join("")
    : emptyState("Your studio is ready.", "Start with a brief and choose the format you want to make.", true);

  const filtered = jobs.filter(jobMatchesFilter);
  $("#all-productions").innerHTML = filtered.length
    ? filtered.map(productionRow).join("")
    : emptyState(jobs.length ? "No matching productions." : "Nothing in production yet.", jobs.length ? "Try another filter or search term." : "Your first production will appear here once you create it.", !jobs.length);

  const productionButtons = document.querySelectorAll("[data-job-id]");
  productionButtons.forEach((button) => {
    button.addEventListener("click", () => openProduction(button.dataset.jobId));
  });
}

function renderSystem() {
  const online = state.health?.status === "ok";
  const status = $("#service-status");
  status.classList.toggle("online", Boolean(online));
  status.classList.toggle("offline", !online);
  status.innerHTML = `<i></i>${online ? "Studio connected" : "Service unavailable"}`;

  $("#system-health-label").classList.toggle("offline", !online);
  $("#system-health-label").innerHTML = `<i></i>${online ? "Operational" : "Offline"}`;
  $("#db-status").textContent = online
    ? `SQLite · ${state.health.wal_mode ? "WAL active" : "WAL not confirmed"}`
    : "Unavailable";
  $("#db-status").className = online && state.health.wal_mode ? "good-text" : "warning-text";

  const media = state.mediaTools || {};
  const mediaCount = [media.ffmpeg_version, media.ffprobe_version].filter(Boolean).length;
  $("#media-status").textContent = mediaCount === 2
    ? "FFmpeg + ffprobe" : mediaCount === 1 ? "Partial" : "Unavailable";
  $("#media-status").className = mediaCount === 2 ? "good-text" : "warning-text";

  const providerNote = state.providers?.note || "";
  $("#provider-status").textContent = providerNote.toLowerCase().includes("mock")
    ? "Mock / manual"
    : state.providers ? "Declared lanes" : "Unavailable";
  $("#provider-status").className = state.providers ? "warning-text" : "";
  state.providersList = state.providers?.declarations || [];

  const flowWindow = state.allowance?.windows?.[0];
  $("#allowance-status").textContent = flowWindow
    ? `${flowWindow.remaining} / ${flowWindow.units_granted} ${flowWindow.units_type || "units"}`
    : state.allowance ? "No active window" : "Unavailable";
  $("#allowance-status").className = flowWindow && flowWindow.remaining > 0
    ? "good-text" : "warning-text";

  const paid = state.health?.paid_ops_enabled === true;
  $("#paid-status").textContent = paid ? "Enabled" : "Disabled";
  $("#paid-status").className = paid ? "warning-text" : "good-text";

  $("#system-note").textContent = online
    ? `Application v${state.health.app_version || "—"} · schema ${(state.health.schema_migrations || []).length} migrations. Production state remains in the local SQLite store.`
    : "The Studio cannot reach its application service. Start the AVP service and refresh this page.";
}

function renderProfileOptions() {
  const select = $("#production-profile");
  if (!state.profiles.length) {
    select.innerHTML = '<option value="">No production formats available</option>';
    $("#create-production").disabled = true;
    return;
  }
  $("#create-production").disabled = false;
  select.innerHTML = state.profiles.map((profile) =>
    `<option value="${escapeHtml(profile.profile_id)}" data-version="${escapeHtml(profile.version)}">${escapeHtml(profile.name || profile.profile_id)}</option>`
  ).join("");
  const preferred = state.profiles.find((profile) => profile.profile_id === "prof_action_cinematic") || state.profiles[0];
  select.value = preferred.profile_id;
  updateProfileHint();
}

function updateProfileHint() {
  const profile = state.profiles.find((item) => item.profile_id === $("#production-profile").value);
  if (!profile) {
    $("#profile-hint").textContent = "Choose a production format to continue.";
    return;
  }
  const definition = profile.definition || {};
  const duration = definition.duration_constraints || {};
  const target = duration.target_seconds ? `${duration.target_seconds}s target` : "Duration set by format";
  const resolution = definition.resolution || "Resolution set by format";
  const ratio = definition.aspect_ratio || "Aspect ratio set by format";
  $("#profile-hint").textContent = `${target} · ${resolution} · ${ratio}. This production will pin format version ${profile.version}.`;
}

async function loadStudio() {
  const results = await Promise.allSettled([
    api("/health"),
    api("/jobs?limit=100"),
    api("/profiles"),
    api("/providers"),
    api("/allowance/status?provider_id=flow"),
    api("/system/media-tools"),
  ]);
  state.health = results[0].status === "fulfilled" ? results[0].value : null;
  state.jobs = results[1].status === "fulfilled" && Array.isArray(results[1].value) ? results[1].value : [];
  state.jobsError = results[1].status === "rejected" ? results[1].reason.message : null;
  state.profiles = results[2].status === "fulfilled" && Array.isArray(results[2].value) ? results[2].value : [];
  state.providers = results[3].status === "fulfilled" ? results[3].value : null;
  state.providersList = state.providers?.declarations || [];
  state.allowance = results[4].status === "fulfilled" ? results[4].value : null;
  state.mediaTools = results[5].status === "fulfilled" ? results[5].value : null;

  renderSystem();
  renderJobs();
  renderProfileOptions();

  if (!state.health) showToast("The Studio could not connect to the AVP service.", true);
  if (results[1].status === "rejected") showToast("Productions could not be loaded: " + results[1].reason.message, true);
}

/* ------------------------------------------------------------------ */
/* Generic workspace dialog                                            */
/* ------------------------------------------------------------------ */

function openDialog(spec) {
  const dialog = $("#workspace-dialog");
  const body = $("#workspace-dialog-body");
  const fields = spec.fields || [];
  body.innerHTML = `
    <form id="workspace-dialog-form" method="dialog">
      <div class="modal-heading">
        <div><div class="eyebrow">${escapeHtml(spec.eyebrow || "PRODUCTION ACTION")}</div>
        <h2>${escapeHtml(spec.title)}</h2>
        ${spec.intro ? `<p class="dialog-intro">${escapeHtml(spec.intro)}</p>` : ""}</div>
        <button class="icon-button" type="button" id="workspace-dialog-close" aria-label="Close">×</button>
      </div>
      ${spec.customHtml || fields.map((field) => dialogField(field)).join("")}
      <div class="form-error" id="workspace-dialog-error" role="alert"></div>
      <div class="modal-actions">
        ${spec.cancelLabel !== null ? '<button class="button button-quiet" type="button" id="workspace-dialog-cancel">Cancel</button>' : ""}
        <button class="button button-primary" type="submit" id="workspace-dialog-submit">${escapeHtml(spec.submitLabel || "Confirm")}</button>
      </div>
    </form>`;
  dialog.showModal();
  $("#workspace-dialog-close").addEventListener("click", () => dialog.close());
  const cancel = $("#workspace-dialog-cancel");
  if (cancel) cancel.addEventListener("click", () => dialog.close());
  const form = $("#workspace-dialog-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = $("#workspace-dialog-submit");
    const error = $("#workspace-dialog-error");
    const values = {};
    for (const field of fields) {
      const input = form.elements[field.name];
      if (!input) continue;
      if (field.type === "file") { values[field.name] = input.files[0] || null; continue; }
      if (field.type === "checkbox") { values[field.name] = input.checked; continue; }
      if (field.type === "number") { values[field.name] = input.value === "" ? null : Number(input.value); continue; }
      values[field.name] = input.value;
    }
    if (spec.readValues) spec.readValues(form, values);
    submit.disabled = true;
    error.textContent = "";
    try {
      await spec.onSubmit(values);
      dialog.close();
    } catch (err) {
      error.textContent = err.message;
      submit.disabled = false;
    }
  });
  if (spec.after) spec.after(form);
  const first = form.querySelector("input, select, textarea");
  if (first) first.focus();
  return dialog;
}

function dialogField(field) {
  const id = `wf-${field.name}`;
  if (field.type === "select") {
    return `
      <label class="field-label" for="${id}">${escapeHtml(field.label)}</label>
      <select class="text-input" id="${id}" name="${escapeHtml(field.name)}" ${field.required ? "required" : ""}>
        ${field.options.map((opt) => `<option value="${escapeHtml(opt.value)}">${escapeHtml(opt.label)}</option>`).join("")}
      </select>
      ${field.hint ? `<div class="profile-hint">${escapeHtml(field.hint)}</div>` : ""}`;
  }
  if (field.type === "textarea") {
    return `
      <label class="field-label" for="${id}">${escapeHtml(field.label)}</label>
      <textarea class="text-input text-area" id="${id}" name="${escapeHtml(field.name)}" rows="${field.rows || 4}"
        placeholder="${escapeHtml(field.placeholder || "")}" ${field.required ? "required" : ""}>${escapeHtml(field.value ?? "")}</textarea>
      ${field.hint ? `<div class="profile-hint">${escapeHtml(field.hint)}</div>` : ""}`;
  }
  if (field.type === "file") {
    return `
      <label class="field-label" for="${id}">${escapeHtml(field.label)}</label>
      <input class="text-input" id="${id}" name="${escapeHtml(field.name)}" type="file" ${field.accept ? `accept="${escapeHtml(field.accept)}"` : ""} ${field.required ? "required" : ""}>
      ${field.hint ? `<div class="profile-hint">${escapeHtml(field.hint)}</div>` : ""}`;
  }
  if (field.type === "checkbox") {
    return `
      <label class="check-row"><input type="checkbox" id="${id}" name="${escapeHtml(field.name)}" ${field.checked ? "checked" : ""}>
      ${escapeHtml(field.label)}</label>`;
  }
  return `
    <label class="field-label" for="${id}">${escapeHtml(field.label)}</label>
    <input class="text-input" id="${id}" name="${escapeHtml(field.name)}" type="${field.type || "text"}"
      value="${escapeHtml(field.value ?? "")}" placeholder="${escapeHtml(field.placeholder || "")}"
      ${field.required ? "required" : ""} ${field.min != null ? `min="${field.min}"` : ""} ${field.max != null ? `max="${field.max}"` : ""} ${field.step ? `step="${field.step}"` : ""}>
    ${field.hint ? `<div class="profile-hint">${escapeHtml(field.hint)}</div>` : ""}`;
}

function viewerDialog(title, eyebrow, sections) {
  openDialog({
    title, eyebrow, submitLabel: "Close", cancelLabel: null,
    fields: [],
    customHtml: sections.map((section) => `
      <div class="stack-row"><div class="row-top"><span class="row-title">${escapeHtml(section.title)}</span>
      ${section.pill ? `<span class="pill ${escapeHtml(section.pill)}">${escapeHtml(section.pillText || "")}</span>` : ""}</div>
      ${section.meta ? `<div class="row-meta">${section.meta}</div>` : ""}
      ${section.kv || ""}
      ${section.code ? `<div class="code-block">${section.code}</div>` : ""}</div>`).join(""),
    onSubmit: async () => {},
  });
  $("#workspace-dialog-form").addEventListener("submit", (event) => event.preventDefault());
}

/* ------------------------------------------------------------------ */
/* New production (idea intake)                                        */
/* ------------------------------------------------------------------ */

function openNewProduction() {
  $("#form-error").textContent = "";
  $("#new-production-form").reset();
  renderProfileOptions();
  $("#new-production-dialog").showModal();
  $("#production-title").focus();
}

async function createProduction(event) {
  event.preventDefault();
  const title = $("#production-title").value.trim();
  const description = $("#production-brief").value.trim();
  const audience = $("#production-audience").value.trim();
  const language = $("#production-language").value.trim() || "en";
  const duration = $("#production-duration").value;
  const direction = $("#production-direction").value.trim();
  const profile = state.profiles.find((item) => item.profile_id === $("#production-profile").value);
  if (!title) { $("#form-error").textContent = "Give this production a title."; return; }
  if (!description) { $("#form-error").textContent = "Describe what this video is about."; return; }
  if (!audience) { $("#form-error").textContent = "Say who this video is for."; return; }
  if (!profile) { $("#form-error").textContent = "No production format is available."; return; }

  const button = $("#create-production");
  button.disabled = true;
  button.textContent = "Creating…";
  $("#form-error").textContent = "";
  try {
    const idea = await api("/ideas", {
      method: "POST",
      body: JSON.stringify({
        title, description, intended_audience: audience, format: profile.profile_id,
        language, target_duration_seconds: duration ? Number(duration) : null,
        creative_direction: direction || null,
      }),
    });
    const created = await api(`/ideas/${encodeURIComponent(idea.idea_id)}/jobs`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    $("#new-production-dialog").close();
    await loadStudio();
    await openProduction(created.job_id);
    showToast("Production created and saved to your studio.");
  } catch (error) {
    $("#form-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.innerHTML = 'Create production <span>→</span>';
  }
}

/* ------------------------------------------------------------------ */
/* Production workspace                                                */
/* ------------------------------------------------------------------ */

async function openProduction(jobId, tab = "overview") {
  showView("detail");
  history.replaceState(null, "", `#${encodeURIComponent(jobId)}${tab !== "overview" ? ":" + tab : ""}`);
  $("#production-detail").innerHTML = loadingState("Loading production…");
  try {
    const [job, events, transitions] = await Promise.all([
      api(`/jobs/${encodeURIComponent(jobId)}`),
      api(`/jobs/${encodeURIComponent(jobId)}/events?limit=30`),
      api(`/jobs/${encodeURIComponent(jobId)}/transitions`),
    ]);
    state.selectedJob = job;
    state.workspace = {
      jobId, tab, job,
      events: Array.isArray(events) ? events : [],
      transitions: Array.isArray(transitions) ? transitions : [],
      data: {}, loaded: {},
    };
    renderWorkspace();
  } catch (error) {
    $("#production-detail").innerHTML = emptyState("Could not open this production.", error.message);
    showToast(error.message, true);
  }
}

async function refreshWorkspace(keepTab = true) {
  const ws = state.workspace;
  if (!ws) return;
  await openProduction(ws.jobId, keepTab ? ws.tab : "overview");
}

function transitionRowMeta(item) {
  return `<span>${escapeHtml(item.actor || "system")}</span>
    <span>${escapeHtml(dateLabel(item.created_at))}</span>
    ${item.reason ? `<span>${escapeHtml(item.reason)}</span>` : ""}`;
}

function pausedFromState(transitions) {
  for (const item of transitions) {
    if (item.to_state === "PAUSED_ALLOWANCE_EXHAUSTED") return item.from_state;
  }
  return null;
}

function actionBar(job, transitions, data) {
  const parts = [];
  const stopped = STOPPED_STATES.has(job.current_state);
  const current = job.current_state;
  const button = (action, label, cls = "button-primary") =>
    `<button class="button ${cls}" data-action="${action}" type="button">${escapeHtml(label)}</button>`;

  if (current === "IDEA") {
    parts.push(button("pipeline-run", "Run content pipeline"));
    parts.push(button("advance-research", "Enter research", "button-quiet"));
    parts.push('<span class="action-note">The pipeline drafts a script, breaks it into scenes and builds a validated manifest. It checkpoints before manifest build so you can resume later.</span>');
  } else if (current === "RESEARCHING") {
    parts.push(button("script-generate", "Generate script"));
    parts.push(button("pipeline-run", "Run full pipeline", "button-quiet"));
  } else if (current === "SCRIPT_READY") {
    parts.push(button("script-approve", "Approve script", "button-quiet"));
    parts.push(button("manifest-build", "Build & validate manifest"));
    parts.push(button("pipeline-resume", "Resume pipeline (build manifest)", "button-quiet"));
    parts.push('<span class="action-note">Manifest validation is the gate: a production-ready manifest moves this record into Planning.</span>');
  } else if (current === "PLANNING" || current === "ASSET_PRODUCTION") {
    parts.push(button("genreq-new", "New asset request"));
    parts.push(button("asset-register", "Register / import asset", "button-quiet"));
    parts.push(button("timeline-build", "Build timeline", "button-quiet"));
    parts.push(button("render-new", "Render", current === "ASSET_PRODUCTION" ? "button-primary" : "button-quiet"));
    parts.push('<span class="action-note">Create or import registered assets, then assemble a timeline and render. Retries never restart completed work.</span>');
  } else if (current === "RENDERING") {
    parts.push(button("render-new", "Render"));
    parts.push('<span class="action-note">Renders execute deterministically from the validated timeline; identical inputs reuse the completed render.</span>');
  } else if (current === "QA") {
    parts.push(button("qa-run", "Run QA on the latest render"));
    parts.push(button("open-review", "Open review workspace", "button-quiet"));
    parts.push(button("send-review", "Send to review", "button-quiet"));
    parts.push('<span class="action-note">QA evaluates the actual rendered bytes and records an immutable report with findings. Blocking findings should be resolved or turned into a revision before review.</span>');
  } else if (current === "REVIEW_REQUIRED") {
    parts.push(button("open-review", "Open review"));
    parts.push('<span class="action-note">Inspect the QA report and findings, then approve the current render or request a revision. Approval binds to the exact render checksum.</span>');
  } else if (current === "REVISION_REQUIRED") {
    parts.push(button("revision-resume", "Resume revision"));
    parts.push('<span class="action-note">Revision returns the production to Create or Assemble; upstream completed stages are preserved.</span>');
  } else if (current === "APPROVED") {
    parts.push(button("approval-verify-active", "Verify approval"));
    parts.push('<span class="action-note">Verification re-hashes the approved output bytes and checks the bound render identity in the Review workspace. Release stays authorization-gated (P4).</span>');
  } else if (current === "PAUSED_ALLOWANCE_EXHAUSTED") {
    const from = pausedFromState(transitions);
    parts.push(button("resume-production", from ? `Resume to ${stateLabel(from)}` : "Resume production"));
    parts.push(`<span class="action-note">Paused at ${escapeHtml(from ? stateLabel(from) : "an earlier stage")}. Completed stages and assets are preserved; the allowance ledger is checked on the next provider action.</span>`);
  } else if (current === "FAILED") {
    const failedRenders = (data.assembly?.renders?.renders || []).filter((r) => r.status === "FAILED");
    const failedRequests = (data.assets?.genRequests || []).filter((r) => r.status === "FAILED");
    for (const render of failedRenders) {
      parts.push(`<button class="button button-primary" data-action="render-retry" data-render-id="${escapeHtml(render.render_id)}" type="button">Retry failed render ${escapeHtml(shortId(render.render_id))}…</button>`);
    }
    for (const request of failedRequests) {
      parts.push(`<button class="button button-primary" data-action="genreq-retry" data-request-id="${escapeHtml(request.request_id)}" type="button">Retry failed asset request ${escapeHtml(shortId(request.request_id))}…</button>`);
    }
    parts.push('<span class="action-note">The production stays in its stage; failed operations are retried at the operation level, so completed upstream work is never discarded.</span>');
  } else if (["CANCELLED", "REJECTED", "ARCHIVED"].includes(current)) {
    parts.push(`<span class="action-note">${escapeHtml(stateLabel(current))} production. This is a stopped record — its history remains inspectable.</span>`);
  } else if (["UPLOAD_PENDING", "UPLOADING", "UPLOADED_PRIVATE", "SCHEDULED"].includes(current)) {
    parts.push('<span class="action-note">Release and distribution arrive with P4 under separate authorization; the Studio does not publish to external platforms.</span>');
  } else if (current === "PUBLISHED") {
    parts.push('<span class="action-note">This production is published. Its render identity and history remain inspectable.</span>');
  }
  if (!stopped && current !== "PUBLISHED") {
    parts.push(`<span class="pill muted">Lifecycle: ${escapeHtml(lifecycleFor(current))}</span>`);
  }
  return parts.join("");
}

function stageTrackHtml(job, transitions) {
  const stages = [
    ["INTAKE", "Brief"], ["RESEARCH", "Research"], ["SCRIPT", "Script"],
    ["PLANNING", "Plan"], ["ASSET_PRODUCTION", "Assets"], ["RENDERING", "Render"],
    ["QA", "QA"], ["REVIEW", "Review"], ["APPROVAL", "Approval"], ["PUBLISH", "Release"],
  ];
  const stoppedStates = new Set(["FAILED", "CANCELLED", "ARCHIVED", "PAUSED_ALLOWANCE_EXHAUSTED"]);
  const stopTransition = stoppedStates.has(job.current_state)
    ? [...transitions].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
      .find((item) => item.to_state === job.current_state)
    : null;
  const lastActiveState = stopTransition?.from_state;
  const currentStage = lastActiveState
    ? STAGE_FOR_STATE[lastActiveState] || job.current_stage || "INTAKE"
    : job.current_stage || STAGE_FOR_STATE[job.current_state] || "INTAKE";
  const stageCaption = job.current_state === "FAILED" ? "Failed here"
    : job.current_state === "PAUSED_ALLOWANCE_EXHAUSTED" ? "Paused here"
    : job.current_state === "CANCELLED" ? "Stopped here"
    : job.current_state === "ARCHIVED" ? "Archived here"
    : "Current stage";
  const currentIndex = stages.findIndex(([key]) => key === currentStage);
  return stages.map(([key, label], index) => {
    const completed = job.current_state === "PUBLISHED" || (currentIndex >= 0 && index < currentIndex);
    const current = job.current_state !== "PUBLISHED" && index === currentIndex;
    const stageClass = completed ? "done" : current ? "current" : "upcoming";
    const stateText = completed ? "Passed" : current ? stageCaption : "Upcoming";
    return `<div class="stage-step ${stageClass}"><b>${String(index + 1).padStart(2, "0")}</b><strong>${label}</strong><small>${stateText}</small></div>`;
  }).join("");
}

function renderWorkspace() {
  const ws = state.workspace;
  const { job, transitions, events } = ws;
  const tone = stateTone(job.current_state);
  const eventMarkup = events.length ? events.map((event) => {
    const detail = event.detail_json ? JSON.stringify(event.detail_json) : "";
    return `
    <div class="event-item">
      <div class="event-title">${escapeHtml(String(event.operation || "Production event").replaceAll("_", " "))}</div>
      <div class="event-meta">${escapeHtml(event.outcome || "Recorded")} · ${escapeHtml(dateLabel(event.created_at))}</div>
      ${detail ? `<div class="event-detail">${escapeHtml(detail)}</div>` : ""}
    </div>`;
  }).join("") : '<div class="empty-state">No activity has been recorded for this production yet.</div>';

  const tabs = WORKSPACE_TABS.map(([key, label]) => {
    const hints = { content: "Plan", assets: "Create", assembly: "Assemble", review: "Review" };
    return `<button class="workspace-tab ${ws.tab === key ? "active" : ""}" data-tab="${key}" type="button">${label}${hints[key] ? `<span class="tab-hint">${hints[key]}</span>` : ""}</button>`;
  }).join("");

  $("#production-detail").innerHTML = `
    <div class="detail-heading">
      <div>
        <div class="eyebrow">PRODUCTION RECORD</div>
        <h1>${escapeHtml(job.title || "Untitled production")}</h1>
        <div class="detail-id">${escapeHtml(job.job_id)}</div>
      </div>
      <span class="state-pill ${tone}">${escapeHtml(stateLabel(job.current_state))}</span>
    </div>
    <div class="detail-summary">
      <div class="summary-item"><span>${STOPPED_STATES.has(job.current_state) ? "LAST ACTIVE STAGE" : "CURRENT STAGE"}</span><strong>${escapeHtml(job.current_stage || "—")}</strong></div>
      <div class="summary-item"><span>FORMAT</span><strong>${escapeHtml(profileLabel(job))} · v${escapeHtml(job.profile_version ?? "—")}</strong></div>
      <div class="summary-item"><span>CREATED</span><strong>${escapeHtml(dateLabel(job.created_at))}</strong></div>
    </div>
    <div class="action-bar" id="workspace-action-bar">${actionBar(job, transitions, ws.data)}</div>
    <div class="workspace-tabs" role="tablist">${tabs}</div>
    <div id="workspace-panel">${loadingState()}</div>
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Production activity</h2>
        <p class="card-sub">Append-only events from the production database.</p>
        <div class="event-list">${eventMarkup}</div>
      </section>
      <section class="workspace-card">
        <h2>Stage history</h2>
        <p class="card-sub">Every recorded transition, newest first.</p>
        <div class="stack-list">${transitions.length ? transitions.map((item) => `
          <div class="stack-row">
            <div class="row-top"><span class="row-title">${escapeHtml(item.from_state)} → ${escapeHtml(item.to_state)}</span>
            <span class="pill muted">${escapeHtml(item.actor || "system")}</span></div>
            <div class="row-meta">${transitionRowMeta(item)}</div>
          </div>`).join("") : '<div class="empty-state">No transitions recorded yet.</div>'}</div>
      </section>
    </div>`;

  renderWorkspaceTab();
}

async function ensureTabData(tab) {
  const ws = state.workspace;
  const jobId = encodeURIComponent(ws.jobId);
  const fetches = {
    overview: [],
    content: [
      ["idea", `/jobs/${jobId}/idea`, { optional: true }],
      ["scripts", `/jobs/${jobId}/scripts`, { optional: true }],
      ["breakdown", `/jobs/${jobId}/scenes`, { optional: true }],
      ["manifests", `/jobs/${jobId}/manifests`, { optional: true }],
    ],
    assets: [
      ["genRequests", `/jobs/${jobId}/generation-requests`, { optional: true }],
      ["assets", `/jobs/${jobId}/assets`, { optional: true }],
      ["references", `/jobs/${jobId}/references`, { optional: true }],
      ["allowance", "/allowance/status", { optional: true }],
    ],
    assembly: [
      ["timelines", `/jobs/${jobId}/timelines`, { optional: true }],
      ["subtitles", `/jobs/${jobId}/subtitles`, { optional: true }],
      ["renders", `/jobs/${jobId}/renders`, { optional: true }],
    ],
    review: [
      ["renders", `/jobs/${jobId}/renders`, { optional: true }],
      ["qaReports", `/jobs/${jobId}/qa-reports`, { optional: true }],
      ["findings", `/jobs/${jobId}/findings`, { optional: true }],
      ["reviews", `/jobs/${jobId}/reviews`, { optional: true }],
      ["revisions", `/jobs/${jobId}/revisions`, { optional: true }],
      ["approvals", `/jobs/${jobId}/approvals`, { optional: true }],
      ["gate", `/jobs/${jobId}/review-gate`, { optional: true }],
    ],
  };
  const plan = fetches[tab] || [];
  ws.data[tab] = ws.data[tab] || {};
  if (!ws.loaded[tab]) {
    ws.loaded[tab] = true;
    await Promise.all(plan.map(async ([key, path]) => {
      if (!path) return;
      try {
        ws.data[tab][key] = await api(path);
      } catch (err) {
        ws.data[tab][key] = null;
      }
    }));
  } else {
    await Promise.all(plan.map(async ([key, path]) => {
      if (!path) return;
      try { ws.data[tab][key] = await api(path); } catch { ws.data[tab][key] = null; }
    }));
  }
}

async function renderWorkspaceTab() {
  const ws = state.workspace;
  const panel = $("#workspace-panel");
  panel.innerHTML = loadingState("Loading workspace…");
  try {
    await ensureTabData(ws.tab);
  } catch (error) {
    panel.innerHTML = emptyState("This workspace could not be loaded.", error.message);
    return;
  }
  const renderers = { overview: renderOverviewTab, content: renderContentTab, assets: renderAssetsTab, assembly: renderAssemblyTab, review: renderReviewTab };
  const section = document.createElement("div");
  section.innerHTML = (renderers[ws.tab] || renderOverviewTab)();
  panel.replaceChildren(section);
}

function renderOverviewTab() {
  const ws = state.workspace;
  const { job, transitions } = ws;
  return `
    <section class="workspace-card stage-card">
      <h2>Pipeline progress</h2>
      <div class="stage-track">${stageTrackHtml(job, transitions)}</div>
      <div class="detail-side-note">Progress comes from the production record. QA report layers and distribution arrive in later product phases.</div>
    </section>
    <section class="workspace-card">
      <h2>Production brief</h2>
      <div class="brief-text">${escapeHtml(job.idea_text || "No brief was added when this production was created.")}</div>
      <div class="detail-side-note">The production record and its state live in the application database; the Studio keeps no separate copy.</div>
    </section>`;
}

/* ---------------------------- content tab --------------------------- */

function renderContentTab() {
  const ws = state.workspace;
  const job = ws.job;
  const data = ws.data.content || {};
  const idea = data.idea?.idea || null;
  const scripts = Array.isArray(data.scripts) ? data.scripts : [];
  const breakdown = data.breakdown || null;
  const manifests = Array.isArray(data.manifests) ? data.manifests : [];
  const writable = ["RESEARCHING", "SCRIPT_READY"].includes(job.current_state);

  const pipelineNote = job.current_state === "IDEA"
    ? "The embedded LangGraph pipeline runs intake → script → approval → breakdown, pausing before manifest build for a checkpoint you can resume."
    : job.current_state === "SCRIPT_READY"
      ? "The pipeline is checkpointed before manifest build. Resume it to build and validate the manifest."
      : "Pipeline work for this production is recorded in the activity feed.";

  const scriptRows = scripts.length ? scripts.map((script) => `
    <div class="stack-row ${script.approved ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">Script v${escapeHtml(script.version)} · ${escapeHtml(script.source || "generated")}</span>
        <span class="pill ${script.approved ? "good" : "muted"}">${script.approved ? "Approved" : "Draft"}</span>
      </div>
      <div class="row-meta">
        <span>${escapeHtml(script.content?.title || "Untitled script")}</span>
        <span>${escapeHtml(script.content?.scenes?.length ?? 0)} scenes</span>
        <span>${escapeHtml(dateLabel(script.created_at))}</span>
        ${script.change_note ? `<span>${escapeHtml(script.change_note)}</span>` : ""}
      </div>
      <div class="row-actions">
        <button class="button button-quiet button-small" data-action="script-view" data-script-id="${escapeHtml(script.script_id)}" type="button">View</button>
        ${writable ? `<button class="button button-quiet button-small" data-action="script-edit" data-script-id="${escapeHtml(script.script_id)}" type="button">Edit as new version</button>` : ""}
        ${job.current_state === "SCRIPT_READY" && !script.approved ? `<button class="button button-primary button-small" data-action="script-approve" data-script-id="${escapeHtml(script.script_id)}" type="button">Approve this version</button>` : ""}
      </div>
    </div>`).join("") : emptyState("No script yet.", writable ? "Generate a script from the brief, or run the content pipeline." : "Script work happens while the production is in Research or Script ready.");

  const sceneRows = breakdown?.scenes?.length ? breakdown.scenes.map((scene) => `
    <div class="scene-block">
      <h3>${escapeHtml(scene.scene_ref || scene.scene_id)} · ${escapeHtml(scene.narrative_purpose || scene.description || "Scene")}</h3>
      <p class="scene-desc">${escapeHtml(scene.description || "")}</p>
      ${(scene.shots || []).map((shot) => `
        <div class="shot-row">
          <strong>${escapeHtml(shot.shot_id)}</strong> · ${escapeHtml(shot.route_id || "route not assigned")}
          ${shot.route_config?.provider_id ? ` · provider ${escapeHtml(shot.route_config.provider_id)}` : ""}
          ${shot.duration_seconds ? ` · ${escapeHtml(secondsLabel(shot.duration_seconds))}` : ""}
          ${shot.required_assets?.length ? ` · needs ${escapeHtml(shot.required_assets.join(", "))}` : ""}
        </div>`).join("")}
    </div>`).join("") : emptyState("No scene breakdown yet.", "Approve a script, then build the breakdown (or let the pipeline do it).");

  const manifestRows = manifests.length ? manifests.map((manifest) => `
    <div class="stack-row ${manifest.validated ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">Manifest v${escapeHtml(manifest.version)}</span>
        <span class="pill ${manifest.validated ? "good" : "warn"}">${manifest.validated ? "Production-ready" : "Not validated"}</span>
      </div>
      <div class="row-meta">
        <span>${escapeHtml(shortId(manifest.manifest_id))}</span>
        <span>sha256 ${escapeHtml(String(manifest.content_hash || "").slice(0, 16))}…</span>
        <span>${escapeHtml(dateLabel(manifest.created_at))}</span>
      </div>
      <div class="row-actions">
        <button class="button button-quiet button-small" data-action="manifest-view" data-manifest-id="${escapeHtml(manifest.manifest_id)}" type="button">View document</button>
        ${!manifest.validated ? `<button class="button button-primary button-small" data-action="manifest-validate" data-manifest-id="${escapeHtml(manifest.manifest_id)}" type="button">Validate</button>` : ""}
      </div>
    </div>`).join("") : emptyState("No manifest yet.", "Build one from the approved script + breakdown; validation is the gate to Planning.");

  return `
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Idea & brief</h2>
        <p class="card-sub">${idea ? "Originating idea record (M2 intake)." : "This production was created from a brief without a separate idea record."}</p>
        ${idea ? `<div class="kv">
          <span>IDEA</span><strong>${escapeHtml(idea.idea_id)}</strong>
          <span>AUDIENCE</span><strong>${escapeHtml(idea.intended_audience || "—")}</strong>
          <span>LANGUAGE</span><strong>${escapeHtml(idea.language || "—")}</strong>
          ${idea.target_duration_seconds ? `<span>TARGET</span><strong>${escapeHtml(secondsLabel(idea.target_duration_seconds))}</strong>` : ""}
          ${idea.creative_direction ? `<span>DIRECTION</span><strong>${escapeHtml(idea.creative_direction)}</strong>` : ""}
        </div>` : '<div class="badge-note">The brief lives on the production record. New productions created in the Studio always carry a full idea record.</div>'}
        <div class="badge-note">${escapeHtml(pipelineNote)}</div>
        <div class="card-actions">
          ${job.current_state === "IDEA" ? '<button class="button button-primary" data-action="pipeline-run" type="button">Run content pipeline</button>' : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Scripts</h2>
        <p class="card-sub">Versioned on the mock text lane; manual edits become new versions.</p>
        <div class="stack-list">${scriptRows}</div>
        <div class="card-actions">
          ${writable ? '<button class="button button-primary" data-action="script-generate" type="button">Generate script</button>' : ""}
        </div>
      </section>
    </div>
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Scene breakdown</h2>
        <p class="card-sub">Scenes and shots with their production routes.</p>
        <div class="stack-list">${sceneRows}</div>
        <div class="card-actions">
          ${["SCRIPT_READY", "PLANNING"].includes(job.current_state) ? '<button class="button button-quiet" data-action="breakdown-build" type="button">Build / rebuild breakdown</button>' : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Manifests</h2>
        <p class="card-sub">Immutable planning documents; validation gates the transition to Planning.</p>
        <div class="stack-list">${manifestRows}</div>
        <div class="card-actions">
          ${job.current_state === "SCRIPT_READY" ? '<button class="button button-primary" data-action="manifest-build" type="button">Build & validate manifest</button>' : ""}
        </div>
      </section>
    </div>`;
}

async function runPipeline(resume = false) {
  const ws = state.workspace;
  await api(`/jobs/${encodeURIComponent(ws.jobId)}/content-pipeline`, {
    method: "POST", body: JSON.stringify({ resume }),
  });
  showToast(resume ? "Pipeline resumed — manifest built and validated." : "Content pipeline ran to its checkpoint.");
  await refreshWorkspace();
}

async function generateScript() {
  openDialog({
    title: "Generate script",
    intro: "Runs the connected mock text lane. The result is stored as a new immutable script version.",
    submitLabel: "Generate",
    fields: [
      { name: "change_note", label: "Change note (optional)", placeholder: "e.g. first draft from the brief" },
    ],
    onSubmit: async (values) => {
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scripts/generate`, {
        method: "POST",
        body: JSON.stringify({ provider_id: "mock_text", change_note: values.change_note || null }),
      });
      showToast("Script generated and stored as a new version.");
      await refreshWorkspace();
    },
  });
}

async function approveScript(scriptId = null) {
  await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scripts/approve`, {
    method: "POST", body: JSON.stringify({ script_id: scriptId }),
  });
  showToast("Script approved — you can now build the scene breakdown and manifest.");
  await refreshWorkspace();
}

async function editScript(scriptId) {
  const script = await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scripts/${encodeURIComponent(scriptId)}`);
  openDialog({
    title: `Edit script v${script.version} as a new version`,
    intro: "Manual edits are validated like generated scripts and stored as a NEW version; previous versions are preserved.",
    submitLabel: "Save new version",
    fields: [
      { name: "content", label: "Script content (JSON)", type: "textarea", rows: 14, required: true, value: JSON.stringify(script.content, null, 2) },
      { name: "change_note", label: "Change note", required: true, placeholder: "What did you change and why?" },
    ],
    onSubmit: async (values) => {
      let content;
      try { content = JSON.parse(values.content); }
      catch { throw new Error("Script content must be valid JSON."); }
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scripts/${encodeURIComponent(scriptId)}/manual-edit`, {
        method: "POST", body: JSON.stringify({ content, change_note: values.change_note }),
      });
      showToast("Manual edit stored as a new script version.");
      await refreshWorkspace();
    },
  });
}

async function viewScript(scriptId) {
  const content = await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scripts/${encodeURIComponent(scriptId)}/content`);
  viewerDialog(`Script ${scriptId.slice(0, 16)}…`, "CONTENT VIEWER", [
    { title: "Structured script document", code: jsonBlock(content) },
  ]);
}

async function buildBreakdown() {
  await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/scene-breakdown`, { method: "POST", body: JSON.stringify({}) });
  showToast("Scene breakdown built from the approved script.");
  await refreshWorkspace();
}

async function buildManifest() {
  const result = await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/manifest/build`, {
    method: "POST", body: JSON.stringify({}),
  });
  const validation = result.validation || {};
  const blockers = validation.blockers || [];
  const errors = validation.errors || [];
  if (validation.production_ready) {
    showToast("Manifest built and validated — production is ready for Planning.");
  } else {
    showToast(`Manifest built but not production-ready (${errors.length} errors, ${blockers.length} blockers).`, true);
  }
  await refreshWorkspace();
}

async function validateManifest(manifestId) {
  const result = await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/manifests/${encodeURIComponent(manifestId)}/validate`, {
    method: "POST", body: JSON.stringify({}),
  });
  if (result.production_ready) showToast("Manifest is production-ready.");
  else showToast(`Validation found ${result.errors?.length || 0} errors and ${result.blockers?.length || 0} blockers.`, true);
  await refreshWorkspace();
}

async function viewManifest(manifestId) {
  const content = await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/manifests/${encodeURIComponent(manifestId)}/content`);
  viewerDialog(`Manifest ${manifestId.slice(0, 16)}…`, "CONTENT VIEWER", [
    { title: "Immutable manifest document", code: jsonBlock(content) },
  ]);
}

/* ---------------------------- assets tab ---------------------------- */

function renderAssetsTab() {
  const ws = state.workspace;
  const job = ws.job;
  const data = ws.data.assets || {};
  const requests = Array.isArray(data.genRequests) ? data.genRequests : [];
  const assets = Array.isArray(data.assets) ? data.assets : [];
  const refs = Array.isArray(data.references) ? data.references : [];
  const flowWindow = data.allowance?.windows?.[0];
  const creationAllowed = ["PLANNING", "ASSET_PRODUCTION"].includes(job.current_state);

  const requestRows = requests.length ? requests.map((req) => {
    const failure = req.failure || {};
    return `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">${escapeHtml(req.operation)} · ${escapeHtml(req.provider_id)}</span>
        <span class="pill ${genReqTone(req.status)}">${escapeHtml(GENREQ_LABELS[req.status] || req.status)}</span>
      </div>
      <div class="row-meta">
        <span>${escapeHtml(shortId(req.request_id))}</span>
        <span>attempt ${escapeHtml(req.attempt ?? 0)}</span>
        ${req.scene_id ? `<span>scene ${escapeHtml(shortId(req.scene_id))}</span>` : ""}
        ${req.prompt ? `<span>${escapeHtml(String(req.prompt).slice(0, 90))}</span>` : ""}
        ${failure.error_class ? `<span class="pill bad">${escapeHtml(failure.error_class)}</span>` : ""}
        ${(failure.reasons || []).map((r) => `<span>${escapeHtml(r.code || "")}</span>`).join("")}
      </div>
      <div class="row-actions">
        ${["REQUESTED", "REJECTED"].includes(req.status) ? `<button class="button button-quiet button-small" data-action="genreq-validate" data-request-id="${escapeHtml(req.request_id)}" type="button">Validate</button>` : ""}
        ${["READY"].includes(req.status) ? `<button class="button button-primary button-small" data-action="genreq-execute" data-request-id="${escapeHtml(req.request_id)}" type="button">Execute</button>` : ""}
        ${["IMPORT_REQUIRED"].includes(req.status) ? `<button class="button button-primary button-small" data-action="genreq-import" data-request-id="${escapeHtml(req.request_id)}" type="button">Import produced media</button>` : ""}
        ${["FAILED"].includes(req.status) ? `<button class="button button-primary button-small" data-action="genreq-retry" data-request-id="${escapeHtml(req.request_id)}" type="button">Retry</button>` : ""}
        ${["REQUESTED", "READY"].includes(req.status) ? `<button class="button button-danger button-small" data-action="genreq-cancel" data-request-id="${escapeHtml(req.request_id)}" type="button">Cancel</button>` : ""}
        ${req.output_asset_ids?.length ? `<span class="pill good">${escapeHtml(req.output_asset_ids.length)} asset(s) registered</span>` : ""}
      </div>
    </div>`;
  }).join("") : emptyState("No asset requests yet.", creationAllowed ? "Request generation on a connected lane, or register material you produced elsewhere." : "Asset work starts once the production is in Planning.");

  const assetTiles = assets.length ? `<div class="asset-grid">${assets.map((asset) => assetTile(asset)).join("")}</div>`
    : emptyState("No registered assets yet.", "Generated and imported material appears here with checksums and provenance.");

  const refRows = refs.length ? refs.map((ref) => `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">${escapeHtml(ref.reference_category || "Reference")} · ${escapeHtml(ref.file_name || ref.reference_id)}</span>
        <span class="pill ${ref.approval_status === "VALIDATED" || ref.approval_status === "APPROVED" ? "good" : "warn"}">${escapeHtml(ref.approval_status || "—")}</span>
      </div>
      <div class="row-meta">
        <span>${escapeHtml(shortId(ref.reference_id))}</span>
        <span>${escapeHtml(ref.asset_type || "")}</span>
        <span>sha256 ${escapeHtml(String(ref.sha256 || "").slice(0, 16))}…</span>
      </div>
    </div>`).join("") : emptyState("No references attached to this production.", "References are managed in the Creative library and attached during planning.");

  return `
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Generation requests</h2>
        <p class="card-sub">Provider-independent lifecycle: validate → execute on connected mock lanes, or import human-produced media.</p>
        <div class="stack-list">${requestRows}</div>
        <div class="card-actions">
          ${creationAllowed ? '<button class="button button-primary" data-action="genreq-new" type="button">New asset request</button>' : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Registered assets</h2>
        <p class="card-sub">Every media object with checksum, source and approval status.</p>
        ${assetTiles}
        <div class="card-actions">
          ${creationAllowed ? '<button class="button button-quiet" data-action="asset-register" type="button">Register / import asset</button>' : ""}
        </div>
      </section>
    </div>
    <div class="workspace-grid two">
      <section class="workspace-card">
        <h2>Production references</h2>
        <p class="card-sub">Reference material linked to this production.</p>
        <div class="stack-list">${refRows}</div>
      </section>
      <section class="workspace-card">
        <h2>Allowance</h2>
        <p class="card-sub">Provider usage is metered by the allowance ledger.</p>
        ${flowWindow ? `<div class="kv">
          <span>WINDOW</span><strong>${escapeHtml(flowWindow.window_type || "—")}</strong>
          <span>REMAINING</span><strong>${escapeHtml(`${flowWindow.remaining} / ${flowWindow.units_granted} ${flowWindow.units_type || "units"}`)}</strong>
        </div>` : '<div class="badge-note warn">No allowance window is active for the flow lane.</div>'}
      </section>
    </div>`;
}

function assetTile(asset) {
  const mime = asset.mime_type || "";
  const fileUrl = `/assets/${encodeURIComponent(asset.asset_id)}/file`;
  let preview;
  if (mime.startsWith("image/")) {
    preview = `<img src="${escapeHtml(fileUrl)}" alt="${escapeHtml(asset.file_name)}" loading="lazy">`;
  } else if (mime.startsWith("video/")) {
    preview = `<video src="${escapeHtml(fileUrl)}" controls preload="metadata"></video>`;
  } else if (mime.startsWith("audio/")) {
    preview = `<audio src="${escapeHtml(fileUrl)}" controls preload="metadata"></audio>`;
  } else {
    preview = `<span class="asset-no-preview">${escapeHtml(asset.asset_type || "ASSET")}<br>no inline preview</span>`;
  }
  const approval = asset.approval_status || "—";
  const approvalTone = ["VALIDATED", "APPROVED"].includes(approval) ? "good" : approval === "SUPERSEDED" ? "muted" : "warn";
  return `
    <div class="asset-tile">
      <div class="asset-thumb">${preview}</div>
      <div class="row-top"><span class="row-title">${escapeHtml(asset.file_name || asset.asset_id)}</span>
        <span class="pill ${approvalTone}">${escapeHtml(approval)}</span></div>
      <div class="row-meta">
        <span>${escapeHtml(asset.asset_type || "")}</span>
        <span>${escapeHtml(asset.source_type || "")}</span>
        ${asset.duration_seconds ? `<span>${escapeHtml(secondsLabel(asset.duration_seconds))}</span>` : ""}
        ${asset.width ? `<span>${escapeHtml(asset.width)}×${escapeHtml(asset.height)}</span>` : ""}
        <span>${escapeHtml(bytesLabel(asset.file_size))}</span>
        <span>sha256 ${escapeHtml(String(asset.sha256 || "").slice(0, 12))}…</span>
      </div>
      <div class="row-actions">
        <a class="button button-quiet button-small" href="${escapeHtml(fileUrl)}" target="_blank" rel="noreferrer">Open file</a>
        ${asset.source_type === "external_import" && !["VALIDATED", "APPROVED", "SUPERSEDED"].includes(approval)
          ? `<button class="button button-primary button-small" data-action="asset-validate" data-asset-id="${escapeHtml(asset.asset_id)}" type="button">Validate</button>` : ""}
      </div>
    </div>`;
}

function connectedLanes() {
  return state.providersList.filter((declaration) => declaration.connected && declaration.lane === "mock");
}

async function newGenerationRequest() {
  const ws = state.workspace;
  const lanes = connectedLanes();
  await ensureTabData("content");
  const scenes = ws.data.content?.breakdown?.scenes || [];
  const voices = await api("/voice-profiles").catch(() => []);
  const lane = lanes[0];
  openDialog({
    title: "New asset request",
    intro: "Requests run through capability + rights validation before execution. Only connected mock lanes can execute; human-assisted lanes yield an import task.",
    submitLabel: "Create request",
    fields: [
      { name: "provider_id", label: "Provider lane", type: "select", required: true,
        options: lanes.map((item) => ({ value: item.provider_id, label: `${item.provider_id} · ${item.operations.join(", ")}` })) },
      { name: "operation", label: "Operation", type: "select", required: true,
        options: lane ? [...lane.operations].map((op) => ({ value: op, label: op })) : [] },
      { name: "prompt", label: "Prompt / direction", type: "textarea", rows: 3, placeholder: "What should this asset show or say?" },
      { name: "scene_id", label: "Scene (optional)", type: "select", options: [{ value: "", label: "No scene binding" }].concat(scenes.map((scene) => ({ value: scene.scene_id, label: scene.scene_ref || scene.scene_id }))) },
      { name: "shot_id", label: "Shot (optional)", type: "select", options: [{ value: "", label: "No shot binding" }] },
      { name: "voice_profile_id", label: "Voice profile (speech only)", type: "select", options: [{ value: "", label: "None" }].concat((Array.isArray(voices) ? voices : []).map((v) => ({ value: v.voice_profile_id, label: `${v.name} (${v.intended_role})` }))) },
    ],
    after: (form) => {
      const provider = form.elements.provider_id;
      const operation = form.elements.operation;
      const syncOps = () => {
        const chosen = lanes.find((item) => item.provider_id === provider.value);
        operation.innerHTML = (chosen ? [...chosen.operations] : []).map((op) => `<option value="${escapeHtml(op)}">${escapeHtml(op)}</option>`).join("");
      };
      provider.addEventListener("change", syncOps);
      syncOps();
      const scene = form.elements.scene_id;
      const shot = form.elements.shot_id;
      const syncShots = () => {
        const chosen = scenes.find((item) => item.scene_id === scene.value);
        const rows = (chosen?.shots || []).map((shotItem) => ({ value: shotItem.shot_id, label: shotItem.shot_id }));
        shot.innerHTML = [{ value: "", label: "No shot binding" }].concat(rows)
          .map((opt) => `<option value="${escapeHtml(opt.value)}">${escapeHtml(opt.label)}</option>`).join("");
      };
      scene.addEventListener("change", syncShots);
      syncShots();
    },
    onSubmit: async (values) => {
      const body = {
        provider_id: values.provider_id, operation: values.operation,
        prompt: values.prompt || null,
        scene_id: values.scene_id || null, shot_id: values.shot_id || null,
        voice_profile_id: values.voice_profile_id || null,
      };
      const manifest = latestValidatedManifest();
      if (manifest) { body.manifest_id = manifest.manifest_id; body.manifest_version = manifest.version; }
      await api(`/jobs/${encodeURIComponent(ws.jobId)}/generation-requests`, {
        method: "POST", body: JSON.stringify(body),
      });
      showToast("Asset request created. Validate it before execution.");
      await refreshWorkspace();
    },
  });
}

function latestValidatedManifest() {
  const manifests = state.workspace.data.content?.manifests || [];
  return manifests.find((m) => m.validated) || manifests[0] || null;
}

async function genReqValidate(requestId) {
  const result = await api(`/generation-requests/${encodeURIComponent(requestId)}/validate`, { method: "POST", body: JSON.stringify({}) });
  if (result.status === "READY") showToast("Request validated — ready to execute.");
  else if (result.status === "IMPORT_REQUIRED") showToast("Human-assisted lane: import the produced media to complete.");
  else showToast(`Request rejected: ${(result.reasons || []).map((r) => r.code).join(", ") || result.status}`, true);
  await refreshWorkspace();
}

async function genReqExecute(requestId) {
  const result = await api(`/generation-requests/${encodeURIComponent(requestId)}/execute`, { method: "POST", body: JSON.stringify({}) });
  showToast(result.status === "COMPLETED" ? "Generation completed — asset registered with provenance." : `Generation ended: ${result.status}`, result.status !== "COMPLETED");
  await refreshWorkspace();
}

async function genReqRetry(requestId) {
  const result = await api(`/generation-requests/${encodeURIComponent(requestId)}/retry`, { method: "POST", body: JSON.stringify({}) });
  showToast(result.status === "COMPLETED" ? "Retry completed — no duplicate registrations." : `Retry ended: ${result.status}`, result.status !== "COMPLETED");
  await refreshWorkspace();
}

async function genReqCancel(requestId) {
  await api(`/generation-requests/${encodeURIComponent(requestId)}/cancel`, { method: "POST", body: JSON.stringify({ reason: "cancelled in Studio" }) });
  showToast("Request cancelled.");
  await refreshWorkspace();
}

async function genReqImport(requestId) {
  openDialog({
    title: "Import produced media",
    intro: "Human-assisted lanes: register the produced file into the SAME asset registry with provenance and license metadata (required for imported sources).",
    submitLabel: "Register import",
    fields: [
      { name: "file", label: "Media file", type: "file", required: true },
      { name: "source_type", label: "Source type", type: "select", options: [
        { value: "external_import", label: "external_import" }, { value: "flow_manual", label: "flow_manual" }] },
      { name: "license_metadata", label: "License metadata (JSON)", type: "textarea", rows: 3, required: true,
        value: JSON.stringify({ license_ref: "owner-produced via creative UI", source_attribution: "human-assisted lane" }, null, 2) },
      { name: "notes", label: "Notes (optional)", placeholder: "e.g. generated in Flow, imported on …" },
    ],
    onSubmit: async (values) => {
      const formData = new FormData();
      formData.append("file", values.file);
      formData.append("source_type", values.source_type);
      formData.append("license_metadata", values.license_metadata);
      if (values.notes) formData.append("notes", values.notes);
      await apiForm(`/generation-requests/${encodeURIComponent(requestId)}/import`, formData);
      showToast("Imported media registered with provenance and rights metadata.");
      await refreshWorkspace();
    },
  });
}

async function registerAsset() {
  openDialog({
    title: "Register / import asset",
    intro: "Registers a file into the job-scoped asset tree with checksum and provenance. Imported sources require license metadata before VALIDATED.",
    submitLabel: "Register",
    fields: [
      { name: "file", label: "File", type: "file", required: true },
      { name: "asset_type", label: "Asset type", type: "select", required: true, options: ASSET_TYPES.map((t) => ({ value: t, label: t })) },
      { name: "source_type", label: "Source type", type: "select", options: SOURCE_TYPES.map((t) => ({ value: t, label: t })) },
      { name: "mime_type", label: "MIME type", placeholder: "e.g. image/png", required: true },
      { name: "generation_prompt", label: "Prompt / description (optional)" },
      { name: "license_metadata", label: "License metadata (JSON, required for imported sources)", type: "textarea", rows: 3,
        placeholder: '{"license_ref": "...", "source_attribution": "..."}' },
    ],
    onSubmit: async (values) => {
      const formData = new FormData();
      formData.append("file", values.file);
      formData.append("asset_type", values.asset_type);
      formData.append("source_type", values.source_type);
      formData.append("mime_type", values.mime_type);
      if (values.generation_prompt) formData.append("generation_prompt", values.generation_prompt);
      if (values.license_metadata) {
        try { JSON.parse(values.license_metadata); }
        catch { throw new Error("License metadata must be valid JSON."); }
        formData.append("license_metadata", values.license_metadata);
      }
      await apiForm(`/jobs/${encodeURIComponent(state.workspace.jobId)}/assets`, formData);
      showToast("Asset registered into the production asset tree.");
      await refreshWorkspace();
    },
  });
}

async function assetValidate(assetId) {
  await api(`/assets/${encodeURIComponent(assetId)}/approval`, {
    method: "POST", body: JSON.stringify({ approval_status: "VALIDATED" }),
  });
  showToast("Asset validated.");
  await refreshWorkspace();
}

/* ---------------------------- assembly tab -------------------------- */

function renderAssemblyTab() {
  const ws = state.workspace;
  const job = ws.job;
  const data = ws.data.assembly || {};
  const timelines = data.timelines?.timelines || [];
  const subtitles = data.subtitles?.subtitle_tracks || [];
  const renders = data.renders?.renders || [];
  const canAssemble = ["PLANNING", "ASSET_PRODUCTION", "RENDERING"].includes(job.current_state);

  const timelineRows = timelines.length ? timelines.map((timeline) => `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">Timeline v${escapeHtml(timeline.version)}</span>
        <span class="pill info">${escapeHtml(shortId(timeline.timeline_id))}</span>
      </div>
      <div class="row-meta">
        <span>manifest v${escapeHtml(timeline.manifest_version)}</span>
        <span>sha256 ${escapeHtml(String(timeline.content_hash || "").slice(0, 16))}…</span>
        <span>${escapeHtml(dateLabel(timeline.created_at))}</span>
      </div>
      <div class="row-actions">
        <button class="button button-quiet button-small" data-action="timeline-view" data-timeline-id="${escapeHtml(timeline.timeline_id)}" type="button">View document</button>
        ${canAssemble ? `<button class="button button-primary button-small" data-action="render-new" data-timeline-id="${escapeHtml(timeline.timeline_id)}" type="button">Render this timeline</button>` : ""}
      </div>
    </div>`).join("") : emptyState("No timeline yet.", "Timelines are built from the latest validated manifest, with optional audio tracks and subtitles.");

  const subtitleRows = subtitles.length ? subtitles.map((track) => `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">${escapeHtml(track.file_name || track.subtitle_id)}</span>
        <span class="pill ${track.timing_verified ? "good" : "warn"}">${track.timing_verified ? "Timing verified" : "Unverified timing"}</span>
      </div>
      <div class="row-meta">
        <span>${escapeHtml(track.format || "")}</span>
        <span>${escapeHtml(track.timing_source || "")}</span>
        ${track.language ? `<span>${escapeHtml(track.language)}</span>` : ""}
      </div>
    </div>`).join("") : emptyState("No subtitle tracks.", "Timing must come from real audio (measured, muxed, imported or transcribed) — estimated timing is refused by the engine.");

  const renderRows = renders.length ? renders.map((render) => renderCard(render)).join("")
    : emptyState("No renders yet.", "Request a render from a built timeline; the engine runs FFmpeg locally and registers the output as an asset.");

  return `
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Timelines</h2>
        <p class="card-sub">Versioned assembly documents derived from the validated manifest.</p>
        <div class="stack-list">${timelineRows}</div>
        <div class="card-actions">
          ${canAssemble ? '<button class="button button-primary" data-action="timeline-build" type="button">Build timeline</button>' : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Subtitles</h2>
        <p class="card-sub">Timing policy is enforced: only measured timing marks as verified.</p>
        <div class="stack-list">${subtitleRows}</div>
        <div class="card-actions">
          ${canAssemble ? '<button class="button button-quiet" data-action="subtitle-register" type="button">Register subtitles</button>' : ""}
        </div>
      </section>
    </div>
    <section class="workspace-card">
      <h2>Renders</h2>
      <p class="card-sub">Render identity = timeline hash + asset checksums + settings + FFmpeg version. Identical inputs reuse; any change creates a new identity.</p>
      <div class="stack-list">${renderRows}</div>
      <div class="card-actions">
        ${canAssemble && timelines.length ? '<button class="button button-primary" data-action="render-new" type="button">Render latest timeline</button>' : ""}
      </div>
    </section>`;
}

function renderCard(render) {
  const status = render.status;
  const tone = status === "COMPLETED" ? "good" : status === "FAILED" ? "bad" : status === "RENDERING" ? "info" : "muted";
  const previewHtml = (render.previews || []).length ? `
    <div class="asset-grid" style="margin-top:10px">
      ${render.previews.map((preview) => previewTile(preview)).join("")}
    </div>` : "";
  return `
    <div class="stack-row ${status === "COMPLETED" ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">Render ${escapeHtml(shortId(render.render_id))}</span>
        <span class="pill ${tone}">${escapeHtml(status)}</span>
      </div>
      <div class="row-meta">
        <span>timeline v${escapeHtml(render.timeline_version)}</span>
        <span>attempt ${escapeHtml(render.attempt ?? 0)}</span>
        ${render.render_identity ? `<span>identity ${escapeHtml(String(render.render_identity).slice(0, 16))}…</span>` : ""}
        ${render.output_sha256 ? `<span>output sha256 ${escapeHtml(String(render.output_sha256).slice(0, 16))}…</span>` : ""}
        ${render.output_duration_seconds ? `<span>${escapeHtml(secondsLabel(render.output_duration_seconds))}</span>` : ""}
        ${render.output_width ? `<span>${escapeHtml(render.output_width)}×${escapeHtml(render.output_height)}</span>` : ""}
        ${render.output_file_size ? `<span>${escapeHtml(bytesLabel(render.output_file_size))}</span>` : ""}
        <span>${escapeHtml(dateLabel(render.created_at))}</span>
      </div>
      ${render.error_detail ? `<div class="badge-note warn" style="margin-top:9px">${escapeHtml(render.error_detail)}</div>` : ""}
      <div class="row-actions">
        ${status === "COMPLETED" ? `<a class="button button-quiet button-small" href="/renders/${encodeURIComponent(render.render_id)}/file" target="_blank" rel="noreferrer">Open video</a>` : ""}
        ${status === "COMPLETED" ? `<button class="button button-quiet button-small" data-action="render-command" data-render-id="${escapeHtml(render.render_id)}" type="button">View FFmpeg command</button>` : ""}
        ${status === "COMPLETED" ? `<button class="button button-quiet button-small" data-action="preview-generate" data-render-id="${escapeHtml(render.render_id)}" type="button">Generate preview</button>` : ""}
        ${["FAILED", "PENDING", "RENDERING"].includes(status) ? `<button class="button button-primary button-small" data-action="render-execute" data-render-id="${escapeHtml(render.render_id)}" type="button">${status === "FAILED" ? "Safe retry render" : "Execute render"}</button>` : ""}
      </div>
      ${previewHtml}
    </div>`;
}

function previewTile(preview) {
  const url = `/assets/${encodeURIComponent(preview.asset_id)}/file`;
  const media = preview.kind === "FRAME"
    ? `<img src="${escapeHtml(url)}" alt="render frame" loading="lazy">`
    : `<video src="${escapeHtml(url)}" controls preload="metadata"></video>`;
  return `
    <div class="asset-tile">
      <div class="asset-thumb">${media}</div>
      <div class="row-meta"><span>${escapeHtml(preview.kind)}</span><span>${escapeHtml(dateLabel(preview.created_at))}</span></div>
    </div>`;
}

async function buildTimeline() {
  const ws = state.workspace;
  await ensureTabData("assets");
  await ensureTabData("assembly");
  const audioChoices = (ws.data.assets?.assets || []).filter((asset) => ["AUDIO", "MUSIC", "SOUND_EFFECT", "VIDEO"].includes(asset.asset_type));
  const subtitleTracks = ws.data.assembly?.subtitles?.subtitle_tracks || [];
  openDialog({
    title: "Build timeline",
    intro: "Assembles a versioned timeline from the latest validated manifest. Audio tracks are optional; subtitle timing must be measured (verified) or imported.",
    submitLabel: "Build timeline",
    customHtml: `
      <label class="field-label">Audio track 1 (optional)</label>
      <div class="audio-row">
        <div class="field-inline"><label for="wf-at1-kind">Kind</label>
          <select class="text-input" id="wf-at1-kind" name="at1_kind">${AUDIO_KINDS.map((k) => `<option value="${k}">${k}</option>`).join("")}</select></div>
        <div class="field-inline"><label for="wf-at1-asset">Asset</label>
          <select class="text-input" id="wf-at1-asset" name="at1_asset">
            <option value="">None</option>
            ${audioChoices.map((asset) => `<option value="${escapeHtml(asset.asset_id)}">${escapeHtml(asset.file_name)} · ${escapeHtml(asset.asset_type)}</option>`).join("")}
          </select></div>
        <div class="field-inline"><label for="wf-at1-start">Start (s)</label>
          <input class="text-input" id="wf-at1-start" name="at1_start" type="number" step="0.1" min="0" value="0"></div>
        <div class="field-inline"><label for="wf-at1-vol">Volume (dB)</label>
          <input class="text-input" id="wf-at1-vol" name="at1_vol" type="number" step="0.5" min="-60" max="12" placeholder="default"></div>
      </div>
      <label class="field-label">Audio track 2 (optional)</label>
      <div class="audio-row">
        <div class="field-inline"><label for="wf-at2-kind">Kind</label>
          <select class="text-input" id="wf-at2-kind" name="at2_kind">${AUDIO_KINDS.map((k) => `<option value="${k}">${k}</option>`).join("")}</select></div>
        <div class="field-inline"><label for="wf-at2-asset">Asset</label>
          <select class="text-input" id="wf-at2-asset" name="at2_asset">
            <option value="">None</option>
            ${audioChoices.map((asset) => `<option value="${escapeHtml(asset.asset_id)}">${escapeHtml(asset.file_name)} · ${escapeHtml(asset.asset_type)}</option>`).join("")}
          </select></div>
        <div class="field-inline"><label for="wf-at2-start">Start (s)</label>
          <input class="text-input" id="wf-at2-start" name="at2_start" type="number" step="0.1" min="0" value="0"></div>
        <div class="field-inline"><label for="wf-at2-vol">Volume (dB)</label>
          <input class="text-input" id="wf-at2-vol" name="at2_vol" type="number" step="0.5" min="-60" max="12" placeholder="default"></div>
      </div>
      <label class="field-label" for="wf-subtitle">Subtitle track (optional)</label>
      <select class="text-input" id="wf-subtitle" name="subtitle_id">
        <option value="">None</option>
        ${subtitleTracks.map((track) => `<option value="${escapeHtml(track.subtitle_id)}">${escapeHtml(track.file_name || track.subtitle_id)} · ${escapeHtml(track.timing_source)}</option>`).join("")}
      </select>
      <label class="check-row"><input type="checkbox" id="wf-burn-in" name="burn_in" checked> Burn subtitles into the render</label>
    `,
    readValues: (form, values) => {
      values.audio_tracks = [];
      for (const slot of ["at1", "at2"]) {
        const assetId = form.elements[`${slot}_asset`]?.value;
        if (!assetId) continue;
        const volume = form.elements[`${slot}_vol`]?.value;
        values.audio_tracks.push({
          kind: form.elements[`${slot}_kind`]?.value || "NARRATION",
          asset_id: assetId,
          start_seconds: Number(form.elements[`${slot}_start`]?.value || 0),
          volume_db: volume === "" ? null : Number(volume),
        });
      }
    },
    onSubmit: async (values) => {
      const body = {
        audio_tracks: values.audio_tracks,
        subtitle_id: values.subtitle_id || null,
        subtitle_burn_in: values.burn_in !== false,
      };
      await api(`/jobs/${encodeURIComponent(ws.jobId)}/timelines`, { method: "POST", body: JSON.stringify(body) });
      showToast("Timeline built as a new immutable version.");
      await refreshWorkspace();
    },
  });
}

async function viewTimeline(timelineId) {
  const content = await api(`/timelines/${encodeURIComponent(timelineId)}/content`);
  viewerDialog(`Timeline ${timelineId.slice(0, 16)}…`, "CONTENT VIEWER", [
    { title: "Timeline document (deterministic assembly input)", code: jsonBlock(content) },
  ]);
}

async function registerSubtitles() {
  openDialog({
    title: "Register subtitles",
    intro: "Paste an SRT/VTT document or timed cues. Timing derived by even spreading is refused by the engine.",
    submitLabel: "Register",
    fields: [
      { name: "timing_source", label: "Timing source", type: "select", required: true, options: [
        { value: "manual_imported", label: "manual_imported (editor-exported timings)" },
        { value: "muxed", label: "muxed (measured from narration audio)" },
        { value: "transcription", label: "transcription" },
        { value: "alignment", label: "alignment" }] },
      { name: "fmt", label: "Format", type: "select", options: [{ value: "srt", label: "srt" }, { value: "vtt", label: "vtt" }] },
      { name: "document", label: "Document (paste SRT/VTT)", type: "textarea", rows: 8, placeholder: "1\n00:00:00,000 --> 00:00:03,000\n…" },
      { name: "cues", label: "…or timed cues (JSON)", type: "textarea", rows: 5, placeholder: '[{"start_seconds": 0, "end_seconds": 3, "text": "…"}]' },
      { name: "language", label: "Language (optional)", placeholder: "en" },
    ],
    onSubmit: async (values) => {
      const body = { timing_source: values.timing_source, fmt: values.fmt, language: values.language || null };
      if (values.document) body.document = values.document;
      if (values.cues) {
        try { body.cues = JSON.parse(values.cues); }
        catch { throw new Error("Cues must be valid JSON."); }
      }
      if (!body.document && !body.cues) throw new Error("Provide a document or timed cues.");
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/subtitles`, { method: "POST", body: JSON.stringify(body) });
      showToast("Subtitle track registered.");
      await refreshWorkspace();
    },
  });
}

async function requestRender(timelineId = null) {
  const ws = state.workspace;
  await ensureTabData("assembly");
  const timelines = (ws.data.assembly?.timelines?.timelines || [])
    .filter((timeline) => !timelineId || timeline.timeline_id === timelineId);
  const options = (timelineId ? timelines : ws.data.assembly?.timelines?.timelines || [])
    .map((timeline) => ({ value: timeline.timeline_id, label: `v${timeline.version} · ${timeline.timeline_id.slice(0, 14)}…` }));
  openDialog({
    title: "Request render",
    intro: "FFmpeg renders synchronously and registers the output as a VIDEO asset bound to this render identity. Identical inputs reuse the completed render.",
    submitLabel: "Render",
    fields: [
      { name: "timeline_id", label: "Timeline", type: "select", options: options.length ? options : [{ value: "", label: "No timelines yet" }] },
      { name: "preview", label: "Render low-resolution preview instead", type: "checkbox" },
      { name: "scale", label: "Preview scale (px width)", type: "number", value: 320, min: 80, max: 960 },
    ],
    onSubmit: async (values) => {
      const settings = values.preview ? { preview: true, preview_scale: values.scale || 320 } : null;
      const result = await api(`/jobs/${encodeURIComponent(ws.jobId)}/renders`, {
        method: "POST",
        body: JSON.stringify({ timeline_id: values.timeline_id || timelineId || null, settings }),
      });
      const render = result.render;
      if (render.status === "COMPLETED") showToast(result.reused ? "Render reused — identical inputs, identity unchanged." : "Render completed and registered.");
      else showToast(`Render ended: ${render.status}${render.error_detail ? ` — ${String(render.error_detail).slice(0, 120)}` : ""}`, render.status !== "COMPLETED");
      await refreshWorkspace();
    },
  });
}

async function executeRender(renderId) {
  const result = await api(`/renders/${encodeURIComponent(renderId)}/execute`, { method: "POST", body: JSON.stringify({}) });
  const render = result.render;
  showToast(render.status === "COMPLETED" ? (result.reused ? "Render reused (idempotent)." : "Render completed.") : `Render ended: ${render.status}`, render.status !== "COMPLETED");
  await refreshWorkspace();
}

async function generatePreview(renderId) {
  openDialog({
    title: "Generate preview",
    intro: "Previews are tied to the exact render id: a representative frame or a low-resolution video.",
    submitLabel: "Generate",
    fields: [
      { name: "kind", label: "Kind", type: "select", options: [{ value: "FRAME", label: "FRAME (representative still)" }, { value: "PREVIEW_VIDEO", label: "PREVIEW_VIDEO (low-resolution)" }] },
    ],
    onSubmit: async (values) => {
      await api(`/renders/${encodeURIComponent(renderId)}/previews`, { method: "POST", body: JSON.stringify({ kind: values.kind }) });
      showToast("Preview generated and tied to this render id.");
      await refreshWorkspace();
    },
  });
}

async function viewRenderCommand(renderId) {
  const result = await api(`/renders/${encodeURIComponent(renderId)}/command`);
  viewerDialog("FFmpeg command", "REPRODUCIBILITY", [
    { title: "Recorded argv for this render", meta: `<span>ffmpeg ${escapeHtml(result.ffmpeg_version || "")}</span>`, code: escapeHtml((result.argv || []).join(" \\\n  ")) },
  ]);
}

/* ---------------------------- review tab ---------------------------- */

const QA_OVERALL_TONE = { PASSED: "good", PASSED_WITH_WARNINGS: "warn", FAILED: "bad" };
const CHECK_TONE = { PASS: "good", FAIL: "bad", WARN: "warn", UNASSESSED: "muted" };
const SEVERITY_TONE = { BLOCKER: "bad", WARNING: "warn", INFO: "muted" };
const REVIEW_ASPECT_FIELDS = [
  ["story_coherence", "Story coherence"], ["visual_consistency", "Visual consistency"],
  ["character_continuity", "Character continuity"], ["voice_quality", "Voice quality"],
  ["audio_balance", "Audio balance"], ["pacing", "Pacing"],
  ["subtitle_readability", "Subtitle readability"], ["overall_presentation", "Overall presentation"],
];
/* states in which the QA engine accepts a new report (mirror of the
   server-side QA_RUN_STATES guard) */
const QA_RUNNABLE_STATES = new Set(["PLANNING", "ASSET_PRODUCTION", "RENDERING",
  "QA", "REVIEW_REQUIRED", "REVISION_REQUIRED"]);

function selectedReviewRender() {
  const ws = state.workspace;
  const renders = (ws.data.review?.renders?.renders || []).filter((r) => r.status === "COMPLETED");
  if (!renders.length) return null;
  return renders.find((r) => r.render_id === ws.reviewRenderId) || renders[renders.length - 1];
}

function qaReportForRender(renderId) {
  const reports = state.workspace.data.review?.qaReports?.qa_reports || [];
  return reports.filter((r) => r.render_id === renderId).slice(-1)[0] || null;
}

function findingsForRender(renderId) {
  return (state.workspace.data.review?.findings?.findings || [])
    .filter((f) => f.render_id === renderId);
}

function renderReviewTab() {
  const ws = state.workspace;
  const job = ws.job;
  const data = ws.data.review || {};
  const renders = (data.renders?.renders || []).filter((r) => r.status === "COMPLETED");
  const render = selectedReviewRender();
  const reports = (data.qaReports?.qa_reports || []).filter((r) => r.render_id === render?.render_id);
  const findings = render ? findingsForRender(render.render_id) : [];
  const reviews = (data.reviews?.reviews || []).filter((r) => r.render_id === render?.render_id);
  const revisions = data.revisions?.revisions || [];
  const approvals = data.approvals?.approvals || [];
  const gate = data.gate && data.gate.render_id === render?.render_id ? data.gate : null;

  const selector = renders.length ? `
    <div class="render-selector">
      <label class="field-label" for="review-render-select">Render under review</label>
      <select class="text-input" id="review-render-select" data-action-ignore>
        ${renders.map((r) => `<option value="${escapeHtml(r.render_id)}" ${r.render_id === render.render_id ? "selected" : ""}>
          ${escapeHtml(shortId(r.render_id))} · timeline v${escapeHtml(r.timeline_version)} · ${escapeHtml(dateLabel(r.created_at))}</option>`).join("")}
      </select>
    </div>` : "";

  const renderCard = render ? `
    <video class="review-player" src="/renders/${encodeURIComponent(render.render_id)}/file" controls preload="metadata"></video>
    <div class="kv">
      <span>RENDER ID</span><strong>${escapeHtml(render.render_id)}</strong>
      <span>RENDER IDENTITY</span><strong>${escapeHtml(render.render_identity || "—")}</strong>
      <span>OUTPUT SHA256</span><strong>${escapeHtml(render.output_sha256 || "—")}</strong>
      <span>DURATION · SIZE</span><strong>${escapeHtml(secondsLabel(render.output_duration_seconds))} · ${escapeHtml(bytesLabel(render.output_file_size))}</strong>
      <span>TIMELINE VERSION</span><strong>v${escapeHtml(render.timeline_version)}</strong>
    </div>` : `<div class="empty-state">No completed render yet. Assemble and render in the Assembly tab first.</div>`;

  const latest = qaReportForRender(render?.render_id);
  const qaSummary = latest ? `
    <div class="row-top" style="margin-bottom:8px">
      <span class="pill ${QA_OVERALL_TONE[latest.overall_status] || "muted"}">${escapeHtml(latest.overall_status.replaceAll("_", " "))}</span>
      <span class="row-meta-inline">${escapeHtml(latest.passed_count)} passed · ${escapeHtml(latest.warning_count)} warnings · ${escapeHtml(latest.failed_count)} failed · ${escapeHtml(latest.unassessed_count)} unassessed</span>
    </div>
    <div class="row-meta"><span>report ${escapeHtml(shortId(latest.report_id))}</span><span>policy ${escapeHtml(latest.policy_id)}@${escapeHtml(latest.policy_version)}</span><span>${escapeHtml(dateLabel(latest.created_at))}</span></div>
    <div class="row-meta"><span>report sha256 ${escapeHtml(String(latest.report_sha256).slice(0, 16))}…</span><span>bound to ${escapeHtml(shortId(latest.render_identity))}… / ${escapeHtml(String(latest.output_sha256).slice(0, 12))}…</span></div>`
    : '<div class="empty-state">No QA report for this render yet. Run QA to assess the actual output bytes.</div>';

  const checkRows = latest ? latest.checks.map((check) => `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">${escapeHtml(check.title || check.check_id)}</span>
        <span class="pill ${CHECK_TONE[check.status] || "muted"}">${escapeHtml(check.status)}</span>
      </div>
      <div class="row-meta"><span>${escapeHtml(check.category)}</span><span>${escapeHtml(check.message)}</span></div>
    </div>`).join("") : "";

  const openFindings = findings.filter((f) => ["OPEN", "ACKNOWLEDGED"].includes(f.status));
  const findingRows = findings.length ? findings.map((f) => `
    <div class="stack-row ${["OPEN", "ACKNOWLEDGED"].includes(f.status) ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">${escapeHtml(f.title)}</span>
        <span class="pill ${SEVERITY_TONE[f.severity] || "muted"}">${escapeHtml(f.severity)}</span>
        <span class="pill muted">${escapeHtml(f.status)}</span>
      </div>
      <div class="row-meta"><span>${escapeHtml(f.category)} · ${escapeHtml(f.check_id)}</span><span>${escapeHtml(f.message)}</span></div>
      ${["OPEN", "ACKNOWLEDGED"].includes(f.status) ? `
      <div class="row-actions">
        ${f.status === "OPEN" ? `<button class="button button-quiet button-small" data-action="finding-ack" data-finding-id="${escapeHtml(f.finding_id)}" data-report-id="${escapeHtml(f.report_id)}" type="button">Acknowledge</button>` : ""}
        <button class="button button-primary button-small" data-action="finding-resolve" data-finding-id="${escapeHtml(f.finding_id)}" data-report-id="${escapeHtml(f.report_id)}" type="button">Mark resolved</button>
        ${f.severity !== "BLOCKER" ? `<button class="button button-quiet button-small" data-action="finding-waive" data-finding-id="${escapeHtml(f.finding_id)}" data-report-id="${escapeHtml(f.report_id)}" type="button">Waive with justification</button>` : ""}
      </div>` : `<div class="row-meta"><span>${escapeHtml(f.resolution_note || "")}</span><span>${escapeHtml(f.resolved_by || "")} · ${escapeHtml(dateLabel(f.resolved_at))}</span></div>`}
    </div>`).join("") : '<div class="empty-state">No findings recorded for this render.</div>';

  const reviewRows = reviews.length ? reviews.map((review) => `
    <div class="stack-row">
      <div class="row-top">
        <span class="row-title">${escapeHtml(review.decision ? review.decision.replaceAll("_", " ") : "Editorial observation")}</span>
        <span class="pill ${review.decision === "APPROVE" ? "good" : review.decision === "REQUEST_REVISION" ? "warn" : "muted"}">${escapeHtml(review.reviewer)}</span>
      </div>
      <div class="row-meta">${review.notes ? `<span>${escapeHtml(review.notes)}</span>` : "<span>—</span>"}
        <span>${escapeHtml(dateLabel(review.created_at))}</span></div>
      ${review.observations ? `<div class="row-meta">${Object.entries(review.observations).filter(([, v]) => v).map(([k, v]) => `<span>${escapeHtml(k.replaceAll("_", " "))}: ${escapeHtml(v)}</span>`).join("")}</div>` : ""}
    </div>`).join("") : '<div class="empty-state">No editorial reviews recorded for this render yet.</div>';

  const revisionRows = revisions.length ? revisions.map((rev) => `
    <div class="stack-row ${rev.status === "IN_PROGRESS" ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">${escapeHtml(rev.title)}</span>
        <span class="pill ${rev.status === "COMPLETED" ? "good" : rev.status === "CANCELLED" ? "muted" : "warn"}">${escapeHtml(rev.status)}</span>
        <span class="pill muted">${escapeHtml(rev.origin)}</span>
      </div>
      <div class="row-meta">
        ${rev.source_render_id ? `<span>from ${escapeHtml(shortId(rev.source_render_id))}…</span>` : ""}
        ${rev.resulting_render_id ? `<span>→ render ${escapeHtml(shortId(rev.resulting_render_id))}… (identity ${escapeHtml(String(rev.resulting_render_identity || "").slice(0, 12))}…)</span>` : ""}
        ${rev.target_scope ? `<span>scope ${escapeHtml(rev.target_scope)}</span>` : ""}
        ${rev.cancelled_reason ? `<span>cancelled: ${escapeHtml(rev.cancelled_reason)}</span>` : ""}
        <span>${escapeHtml(dateLabel(rev.created_at))}</span>
      </div>
      <div class="row-meta">${escapeHtml(rev.description)}</div>
      <div class="row-actions">
        ${rev.status === "OPEN" && job.current_state === "REVISION_REQUIRED" ? `<button class="button button-primary button-small" data-action="revision-start" data-revision-id="${escapeHtml(rev.revision_id)}" type="button">Start revision</button>` : ""}
        ${rev.status === "IN_PROGRESS" ? `<button class="button button-primary button-small" data-action="revision-complete" data-revision-id="${escapeHtml(rev.revision_id)}" type="button">Complete with a render</button>` : ""}
        ${["OPEN", "IN_PROGRESS"].includes(rev.status) ? `<button class="button button-quiet button-small" data-action="revision-cancel" data-revision-id="${escapeHtml(rev.revision_id)}" type="button">Cancel</button>` : ""}
      </div>
    </div>`).join("") : '<div class="empty-state">No revision requests. Revisions preserve the previous render and its history.</div>';

  const activeApproval = approvals.find((a) => a.render_id === render?.render_id && a.status === "ACTIVE");
  const approvalRows = approvals.length ? approvals.map((approval) => `
    <div class="stack-row ${approval.status === "ACTIVE" ? "selected" : ""}">
      <div class="row-top">
        <span class="row-title">${escapeHtml(shortId(approval.render_id))}…</span>
        <span class="pill ${approval.status === "ACTIVE" ? "good" : "muted"}">${escapeHtml(approval.status)}</span>
      </div>
      <div class="row-meta">
        <span>approver ${escapeHtml(approval.approver)}</span>
        <span>${escapeHtml(dateLabel(approval.created_at))}</span>
        <span>sha256 ${escapeHtml(String(approval.output_sha256).slice(0, 16))}…</span>
        ${approval.qa_report_id ? `<span>QA ${escapeHtml(shortId(approval.qa_report_id))}…</span>` : "<span>no QA report</span>"}
        ${approval.review_id ? `<span>review ${escapeHtml(shortId(approval.review_id))}…</span>` : ""}
      </div>
      ${approval.approval_note ? `<div class="row-meta"><span>${escapeHtml(approval.approval_note)}</span></div>` : ""}
      ${approval.verified_at ? `<div class="row-meta"><span>verified ${escapeHtml(dateLabel(approval.verified_at))} against ${escapeHtml(String(approval.verified_sha256 || "").slice(0, 16))}…</span></div>` : ""}
      ${approval.invalidated_reason ? `<div class="badge-note warn">${escapeHtml(approval.invalidated_reason)}</div>` : ""}
      ${approval.status === "ACTIVE" ? `<div class="row-actions"><button class="button button-primary button-small" data-action="approval-verify" data-approval-id="${escapeHtml(approval.approval_id)}" type="button">Verify checksum now</button></div>` : ""}
    </div>`).join("") : '<div class="empty-state">No approvals yet. Approval binds to the exact render identity and checksum.</div>';

  const gateBlock = gate ? (gate.can_approve
    ? '<div class="badge-note">Approval gate clear: no blocking findings, no open revision, latest QA report not failed.</div>'
    : `<div class="badge-note warn">Approval gate blockers: <ul style="margin:6px 0 0 18px">${gate.blockers.map((b) => `<li>${escapeHtml(b.detail)}</li>`).join("")}</ul></div>`) : "";

  return `
    <div class="render-selector">${selector}</div>
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Render under review</h2>
        <p class="card-sub">${render ? `Playback and evidence come from the canonical render registry — the exact bytes a decision binds to.` : "Assemble a timeline and render it first."}</p>
        ${renderCard}
        <div class="card-actions">
          ${render ? `<button class="button button-quiet button-small" data-action="preview-generate" data-render-id="${escapeHtml(render.render_id)}" type="button">Generate frame preview</button>
          <button class="button button-quiet button-small" data-action="render-command" data-render-id="${escapeHtml(render.render_id)}" type="button">Inspect FFmpeg command</button>` : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Quality assurance</h2>
        <p class="card-sub">Automated checks evaluate the actual output bytes with FFprobe/FFmpeg measurements; results are immutable reports with findings.</p>
        ${qaSummary}
        <div class="card-actions">
          ${render && QA_RUNNABLE_STATES.has(job.current_state) ? `<button class="button button-primary" data-action="qa-run" type="button">${latest ? "Re-run QA (new report)" : "Run QA"}</button>` : ""}
        </div>
        ${latest ? `<h3 class="sub-heading">Checks</h3><div class="stack-list">${checkRows}</div>` : ""}
      </section>
    </div>
    <section class="workspace-card">
      <h2>Findings</h2>
      <p class="card-sub">BLOCKER findings prevent approval. Warnings can be waived only with a recorded justification; resolution is forward-only and audited.</p>
      ${openFindings.length ? `<div class="badge-note warn" style="margin-bottom:10px">${openFindings.length} unresolved finding(s) on this render.</div>` : ""}
      <div class="stack-list">${findingRows}</div>
    </section>
    <div class="workspace-grid">
      <section class="workspace-card">
        <h2>Editorial review</h2>
        <p class="card-sub">Human judgement — story, pacing, continuity — stays clearly separate from automated QA. Reviews are immutable.</p>
        <div class="stack-list">${reviewRows}</div>
        <div class="card-actions">
          ${render ? `<button class="button button-quiet button-small" data-action="review-note" data-render-id="${escapeHtml(render.render_id)}" type="button">Record observations</button>` : ""}
          ${job.current_state === "REVIEW_REQUIRED" && render ? `<button class="button button-primary button-small" data-action="review-approve" data-render-id="${escapeHtml(render.render_id)}" type="button">Approve this render</button>
          <button class="button button-quiet button-small" data-action="review-revision" data-render-id="${escapeHtml(render.render_id)}" type="button">Request revision</button>` : ""}
        </div>
      </section>
      <section class="workspace-card">
        <h2>Revisions</h2>
        <p class="card-sub">A revision tracks the correction work and links to the new render; the previous render is never overwritten.</p>
        <div class="stack-list">${revisionRows}</div>
      </section>
    </div>
    <section class="workspace-card">
      <h2>Approval</h2>
      <p class="card-sub">The approval binds to the exact render identity + checksum, the QA report and review that informed it, and who decided. A new render invalidates it.</p>
      ${gateBlock}
      <div class="card-actions">
        ${gate && gate.can_approve && render ? `<button class="button button-primary" data-action="review-approve" data-render-id="${escapeHtml(render.render_id)}" type="button">Approve render ${escapeHtml(shortId(render.render_id))}…</button>` : ""}
        ${activeApproval && job.current_state === "APPROVED" ? `<button class="button button-primary button-small" data-action="approval-verify" data-approval-id="${escapeHtml(activeApproval.approval_id)}" type="button">Verify approval against output bytes</button>` : ""}
      </div>
      <div class="stack-list" style="margin-top:12px">${approvalRows}</div>
      <div class="badge-note" style="margin-top:12px">Distribution (P4) is separately authorized; the Studio never uploads to external platforms. Verification here is the consumption-time gate a publisher would call.</div>
    </section>`;
}

async function runQAReport() {
  const ws = state.workspace;
  const render = selectedReviewRender();
  if (!render) throw new Error("No completed render to assess.");
  const timelines = (ws.data.assembly?.timelines?.timelines
    || await api(`/jobs/${encodeURIComponent(ws.jobId)}/timelines`).then((r) => r.timelines).catch(() => []));
  const latestTimeline = timelines[timelines.length - 1];
  const scenes = latestTimeline
    ? (await api(`/timelines/${encodeURIComponent(latestTimeline.timeline_id)}/content`)).scenes || []
    : [];
  const sceneIds = scenes.map((s) => s.scene_id);
  const DISCLOSURE_CLASSES = [
    ["NO_AI_CONTENT", "No AI-generated content in this scene"],
    ["CLEARLY_UNREALISTIC_OR_STYLISED", "Clearly unrealistic / stylised (generally no disclosure)"],
    ["REALISTIC_SYNTHETIC", "Realistic synthetic content (discloses)"],
    ["AI_MUSIC_MAIN_FOCUS", "AI-generated music in main focus (discloses)"],
    ["UNASSESSED", "Not assessed yet"],
  ];
  const declarationsHtml = sceneIds.length ? sceneIds.map((sceneId, index) => `
    <div class="disclosure-row">
      <div class="row-top"><span class="row-title">Scene ${escapeHtml(String(index + 1))}</span><span class="pill muted">${escapeHtml(shortId(sceneId))}</span></div>
      <div class="field-inline"><label for="wf-disc-${index}">Content class</label>
        <select class="text-input" id="wf-disc-${index}" name="disc_class_${index}">
          ${DISCLOSURE_CLASSES.map(([value, label]) => `<option value="${value}" ${value === "UNASSESSED" ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}
        </select></div>
      <label class="check-row"><input type="checkbox" id="wf-disc-int-${index}" name="disc_int_${index}"> Disclosure intended for this scene</label>
    </div>`).join("")
    : '<div class="badge-note">No timeline scenes available; the QA report will record the disclosure assessment as not yet recorded.</div>';
  openDialog({
    title: "Run QA report",
    intro: `QA evaluates the actual output of render ${shortId(render.render_id)}… against the default policy and records an immutable report. Per-scene AI-content declarations below follow the content-conditional disclosure rule (the engine applies the rule; it does not detect AI content).`,
    submitLabel: "Run QA",
    customHtml: declarationsHtml,
    onSubmit: async () => {
      const declarations = sceneIds.map((sceneId, index) => {
        const cls = $(`#wf-disc-${index}`)?.value || "UNASSESSED";
        return { scene_id: sceneId, content_class: cls,
                 disclosure_intended: $(`#wf-disc-int-${index}`)?.checked || false };
      }).filter((d) => d.content_class !== "UNASSESSED" || d.disclosure_intended);
      const result = await api(`/jobs/${encodeURIComponent(ws.jobId)}/qa-reports`, {
        method: "POST",
        body: JSON.stringify({ render_id: render.render_id, disclosure_declarations: declarations }),
      });
      const report = result.report;
      showToast(`QA report recorded: ${report.overall_status.replaceAll("_", " ").toLowerCase()}`
        + ` (${report.failed_count} failed, ${report.warning_count} warnings).`,
        report.overall_status === "FAILED");
      await refreshWorkspace();
    },
  });
}

async function resolveFinding(findingId, reportId, toStatus) {
  const needsNote = toStatus !== "ACKNOWLEDGED";
  openDialog({
    title: toStatus === "WAIVED" ? "Waive finding" : toStatus === "RESOLVED" ? "Resolve finding" : "Acknowledge finding",
    intro: needsNote
      ? "Resolution is forward-only and audited. A recorded justification is required."
      : "Acknowledging records that you have seen the finding; it stays unresolved.",
    submitLabel: toStatus === "WAIVED" ? "Waive" : toStatus === "RESOLVED" ? "Resolve" : "Acknowledge",
    fields: [{ name: "note", label: needsNote ? "Justification (required)" : "Note (optional)", type: "textarea", rows: 3, required: needsNote }],
    onSubmit: async (values) => {
      await api(`/qa-reports/${encodeURIComponent(reportId)}/findings/${encodeURIComponent(findingId)}/resolution`, {
        method: "POST", body: JSON.stringify({ to_status: toStatus, note: values.note || null }),
      });
      showToast(`Finding ${toStatus.toLowerCase()}.`);
      await refreshWorkspace();
    },
  });
}

async function recordReviewNotes(renderId) {
  openDialog({
    title: "Record editorial observations",
    intro: "Subjective human evaluation, kept separate from the automated QA report. Leave aspects empty when not assessed.",
    submitLabel: "Record observations",
    fields: [
      { name: "notes", label: "Overall notes", type: "textarea", rows: 3 },
      ...REVIEW_ASPECT_FIELDS.map(([name, label]) => ({ name, label: `${label} (optional)` })),
    ],
    onSubmit: async (values) => {
      const observations = {};
      for (const [name] of REVIEW_ASPECT_FIELDS) {
        if (values[name]) observations[name] = values[name];
      }
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/reviews`, {
        method: "POST",
        body: JSON.stringify({ render_id: renderId, reviewer: "studio-operator",
                               decision: null, notes: values.notes || null,
                               observations: Object.keys(observations).length ? observations : null }),
      });
      showToast("Editorial observations recorded (immutable review history).");
      await refreshWorkspace();
    },
  });
}

async function approveRender(renderId) {
  await ensureTabData("review");
  const gate = state.workspace.data.review?.gate;
  const render = selectedReviewRender();
  const target = renderId || render?.render_id;
  openDialog({
    title: "Approve render",
    intro: render
      ? `Approval binds to render ${target.slice(0, 14)}…, identity ${String(render.render_identity).slice(0, 16)}… and checksum ${String(render.output_sha256).slice(0, 16)}…. A new render invalidates it.`
      : "No completed render found.",
    submitLabel: "Approve",
    fields: [
      { name: "note", label: "Approval note (recorded with the decision)", placeholder: "e.g. reviewed cut 2, approved for release prep" },
    ],
    onSubmit: async (values) => {
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/approvals`, {
        method: "POST",
        body: JSON.stringify({ render_id: target, approver: "studio-operator",
                               note: values.note || null,
                               review_observations: null }),
      });
      showToast("Render approved — the decision is bound to the exact checksum.");
      await refreshWorkspace();
    },
  });
}

async function requestRevision(renderId) {
  openDialog({
    title: "Request revision",
    intro: "Creates a revision request linked to this render and moves the production to REVISION_REQUIRED. The previous render and its history are preserved.",
    submitLabel: "Request revision",
    fields: [
      { name: "title", label: "Summary", required: true, placeholder: "e.g. narration timing drifts in scene 2" },
      { name: "description", label: "What needs to change?", type: "textarea", rows: 4, required: true },
    ],
    onSubmit: async (values) => {
      await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/reviews`, {
        method: "POST",
        body: JSON.stringify({ render_id: renderId, reviewer: "studio-operator",
                               decision: "REQUEST_REVISION",
                               notes: values.title, revision_title: values.title,
                               revision_description: values.description }),
      });
      showToast("Revision requested — the production returns to the work stage when you start it.");
      await refreshWorkspace();
    },
  });
}

async function startRevision(revisionId) {
  openDialog({
    title: "Start revision",
    intro: "Resumes the production into the affected stage through the approved state machine; completed upstream work is preserved.",
    submitLabel: "Start",
    fields: [
      { name: "target", label: "Resume into", type: "select", options: [
        { value: "ASSET_PRODUCTION", label: "Create assets (regenerate affected assets)" },
        { value: "RENDERING", label: "Assemble & re-render" }] },
    ],
    onSubmit: async (values) => {
      await api(`/revisions/${encodeURIComponent(revisionId)}/start`, {
        method: "POST", body: JSON.stringify({ target_scope: values.target }) });
      showToast("Revision started; the production is back in the work stage.");
      await refreshWorkspace();
    },
  });
}

async function completeRevision(revisionId) {
  const ws = state.workspace;
  const renders = (ws.data.review?.renders?.renders || []).filter((r) => r.status === "COMPLETED");
  openDialog({
    title: "Complete revision",
    intro: "Completing requires the DISTINCT new render produced by the correction work — same identity as the source render is refused.",
    submitLabel: "Complete",
    fields: [
      { name: "render_id", label: "Resulting render", type: "select",
        options: renders.map((r) => ({ value: r.render_id, label: `${shortId(r.render_id)} · timeline v${r.timeline_version} · ${dateLabel(r.created_at)}` })) },
    ],
    onSubmit: async (values) => {
      await api(`/revisions/${encodeURIComponent(revisionId)}/complete`, {
        method: "POST", body: JSON.stringify({ render_id: values.render_id }) });
      showToast("Revision completed and linked to the new render.");
      await refreshWorkspace();
    },
  });
}

async function cancelRevision(revisionId) {
  openDialog({
    title: "Cancel revision",
    intro: "Cancelling records the reason and closes the request without producing a new render.",
    submitLabel: "Cancel revision",
    fields: [{ name: "reason", label: "Reason (required)", required: true }],
    onSubmit: async (values) => {
      await api(`/revisions/${encodeURIComponent(revisionId)}/cancel`, {
        method: "POST", body: JSON.stringify({ reason: values.reason }) });
      showToast("Revision cancelled.");
      await refreshWorkspace();
    },
  });
}

async function verifyApproval(approvalId) {
  const result = await api(`/approvals/${encodeURIComponent(approvalId)}/verify`, {
    method: "POST", body: JSON.stringify({}) });
  showToast("Approval verified: output bytes match the approved checksum."
    + (result.status === "ACTIVE" ? "" : ` (${result.status})`));
  await refreshWorkspace();
}

/* ---------------------------- lifecycle actions --------------------- */

async function transitionJob(toState, reason) {
  await api(`/jobs/${encodeURIComponent(state.workspace.jobId)}/transitions`, {
    method: "POST", body: JSON.stringify({ to_state: toState, actor: "studio-operator", reason: reason || null }),
  });
  showToast(`Production moved to ${stateLabel(toState)}.`);
  await refreshWorkspace();
}

async function resumeRevision() {
  const ws = state.workspace;
  const openRevisions = (ws.data.review?.revisions?.revisions || [])
    .filter((rev) => ["OPEN", "IN_PROGRESS"].includes(rev.status));
  openDialog({
    title: "Resume revision",
    intro: openRevisions.length
      ? "Starts the tracked revision request and resumes the production into the affected stage. Completed upstream work is preserved; only affected stages run again."
      : "No tracked revision request exists yet — this records a revision note and resumes the production into the chosen stage. Completed upstream work is preserved; only affected stages run again.",
    submitLabel: "Resume",
    fields: [
      { name: "target", label: "Resume into", type: "select", options: [
        { value: "ASSET_PRODUCTION", label: "Create assets (regenerate affected assets)" },
        { value: "RENDERING", label: "Assemble & re-render" }] },
      { name: "reason", label: "Revision note", required: true, placeholder: "What needs to change?" },
    ],
    onSubmit: async (values) => {
      const tracked = openRevisions.find((rev) => rev.status === "OPEN");
      if (tracked) {
        await api(`/revisions/${encodeURIComponent(tracked.revision_id)}/start`, {
          method: "POST", body: JSON.stringify({ target_scope: values.target }) });
        showToast("Revision started; the production is back in the work stage.");
        await refreshWorkspace();
      } else {
        const created = await api(`/jobs/${encodeURIComponent(ws.jobId)}/revisions`, {
          method: "POST",
          body: JSON.stringify({ title: values.reason.slice(0, 120),
                                 description: values.reason,
                                 origin: "OPERATOR",
                                 source_render_id: selectedReviewRender()?.render_id || null }) });
        await api(`/revisions/${encodeURIComponent(created.revision_id)}/start`, {
          method: "POST", body: JSON.stringify({ target_scope: values.target }) });
        showToast("Revision recorded and started; the production is back in the work stage.");
        await refreshWorkspace();
      }
    },
  });
}

/* ------------------------------------------------------------------ */
/* Creative library                                                    */
/* ------------------------------------------------------------------ */

async function loadCreative() {
  showView("creative");
  history.replaceState(null, "", "#creative");
  const body = $("#creative-body");
  if (!state.creative) body.innerHTML = loadingState("Loading creative library…");
  const results = await Promise.allSettled([
    api("/characters"),
    api("/voice-profiles"),
    api("/references"),
    api("/rights"),
  ]);
  state.creative = {
    characters: results[0].status === "fulfilled" && Array.isArray(results[0].value) ? results[0].value : [],
    voiceProfiles: results[1].status === "fulfilled" && Array.isArray(results[1].value) ? results[1].value : [],
    references: results[2].status === "fulfilled" && Array.isArray(results[2].value) ? results[2].value : [],
    rights: results[3].status === "fulfilled" && Array.isArray(results[3].value) ? results[3].value : [],
  };
  renderCreative();
  const failed = results.find((r) => r.status === "rejected");
  if (failed) showToast("Creative library could not be fully loaded: " + failed.reason.message, true);
}

function renderCreative() {
  const creative = state.creative;
  const laneRows = state.providersList.map((lane) => `
    <tr><td>${escapeHtml(lane.provider_id)}</td>
      <td>${escapeHtml(lane.lane)}</td>
      <td>${lane.connected ? '<span class="pill good">connected</span>' : '<span class="pill muted">declared</span>'}</td>
      <td>${lane.paid ? '<span class="pill bad">paid</span>' : '<span class="pill muted">free</span>'}</td>
      <td>${escapeHtml((lane.operations || []).join(", "))}</td>
      <td>${escapeHtml(lane.licensing_status || "")}</td></tr>`).join("");

  $("#creative-body").innerHTML = `
    <div class="workspace-grid two">
      <section class="workspace-card">
        <h2>Characters <button class="button button-primary button-small" data-action="char-new" type="button">New character</button></h2>
        <p class="card-sub">Persistent identity with versioned visual + voice design. Approved versions are never silently altered.</p>
        <div class="stack-list">${creative.characters.length ? creative.characters.map((character) => `
          <div class="stack-row">
            <div class="row-top">
              <span class="row-title">${escapeHtml(character.name)}</span>
              <span class="pill ${character.status === "ACTIVE" ? "good" : "muted"}">${escapeHtml(character.status)}</span>
            </div>
            <div class="row-meta"><span>${escapeHtml(character.narrative_role || character.description || "")}</span>
              <span>${escapeHtml(shortId(character.character_id))}</span></div>
            <div class="row-actions">
              <button class="button button-quiet button-small" data-action="char-versions" data-character-id="${escapeHtml(character.character_id)}" type="button">Versions</button>
              <button class="button button-quiet button-small" data-action="char-revise" data-character-id="${escapeHtml(character.character_id)}" type="button">Revise</button>
            </div>
          </div>`).join("") : emptyState("No characters yet.", "Create a character to anchor visual identity across scenes.")}</div>
      </section>
      <section class="workspace-card">
        <h2>Voice profiles <button class="button button-primary button-small" data-action="voice-new" type="button">New voice profile</button></h2>
        <p class="card-sub">Provider-independent voice identities used by speech generation requests.</p>
        <div class="stack-list">${creative.voiceProfiles.length ? creative.voiceProfiles.map((voice) => `
          <div class="stack-row">
            <div class="row-top">
              <span class="row-title">${escapeHtml(voice.name)}</span>
              <span class="pill ${voice.status === "ACTIVE" ? "good" : "muted"}">${escapeHtml(voice.status || "ACTIVE")}</span>
            </div>
            <div class="row-meta">
              <span>${escapeHtml(voice.intended_role)}</span>
              <span>${escapeHtml(voice.language || "")}</span>
              ${voice.speaking_pace ? `<span>${escapeHtml(voice.speaking_pace)}</span>` : ""}
            </div>
            <div class="row-actions">
              <button class="button button-quiet button-small" data-action="voice-archive" data-voice-id="${escapeHtml(voice.voice_profile_id)}" type="button">Archive</button>
            </div>
          </div>`).join("") : emptyState("No voice profiles yet.", "Create one to request narration or dialogue.")}</div>
      </section>
    </div>
    <div class="workspace-grid two">
      <section class="workspace-card">
        <h2>References <button class="button button-primary button-small" data-action="ref-register" type="button">Register reference</button></h2>
        <p class="card-sub">Every reference is a registered asset with checksum, category and license gate.</p>
        <div class="stack-list">${creative.references.length ? creative.references.map((ref) => `
          <div class="stack-row">
            <div class="row-top">
              <span class="row-title">${escapeHtml(ref.file_name || ref.reference_id)}</span>
              <span class="pill ${["VALIDATED", "APPROVED"].includes(ref.approval_status) ? "good" : ref.approval_status === "SUPERSEDED" ? "muted" : "warn"}">${escapeHtml(ref.approval_status || "—")}</span>
            </div>
            <div class="row-meta">
              <span>${escapeHtml(ref.reference_category || "")}</span>
              ${ref.character_id ? `<span>character ${escapeHtml(shortId(ref.character_id))}</span>` : ""}
              <span>sha256 ${escapeHtml(String(ref.sha256 || "").slice(0, 12))}…</span>
            </div>
            <div class="row-actions">
              ${!["VALIDATED", "APPROVED", "SUPERSEDED"].includes(ref.approval_status) ? `<button class="button button-primary button-small" data-action="ref-approve" data-reference-id="${escapeHtml(ref.reference_id)}" type="button">Validate</button>` : ""}
            </div>
          </div>`).join("") : emptyState("No references yet.", "Register face sheets, environments or style frames.")}</div>
      </section>
      <section class="workspace-card">
        <h2>Rights & provenance <button class="button button-quiet button-small" data-action="rights-assert" type="button">Record rights status</button></h2>
        <p class="card-sub">CLEARED requires evidence; PROHIBITED blocks generation.</p>
        <div class="stack-list">${creative.rights.length ? creative.rights.map((right) => `
          <div class="stack-row">
            <div class="row-top">
              <span class="row-title">${escapeHtml(right.subject_type)} ${escapeHtml(shortId(right.subject_id))}</span>
              <span class="pill ${right.rights_status === "CLEARED" ? "good" : right.rights_status === "PROHIBITED" ? "bad" : "warn"}">${escapeHtml(right.rights_status)}</span>
            </div>
            <div class="row-meta">${right.notes ? `<span>${escapeHtml(right.notes)}</span>` : ""}
              <span>${escapeHtml(dateLabel(right.created_at))}</span></div>
          </div>`).join("") : emptyState("No rights records yet.", "Record the rights status of imported or generated material.")}</div>
      </section>
    </div>
    <section class="workspace-card">
      <h2>Provider lanes</h2>
      <p class="card-sub">Capability declarations served by the application registry — the Studio never contacts providers directly.</p>
      <table class="mini-table">
        <thead><tr><th>Lane</th><th>Mode</th><th>Connection</th><th>Class</th><th>Operations</th><th>Licensing</th></tr></thead>
        <tbody>${laneRows}</tbody>
      </table>
    </section>`;
}

async function newCharacter() {
  openDialog({
    title: "New character",
    intro: "Characters persist identity; visual/voice design lives in versions.",
    submitLabel: "Create",
    fields: [
      { name: "name", label: "Name", required: true },
      { name: "description", label: "Description", type: "textarea", rows: 3, required: true },
      { name: "narrative_role", label: "Narrative role (optional)", placeholder: "e.g. protagonist" },
    ],
    onSubmit: async (values) => {
      await api("/characters", { method: "POST", body: JSON.stringify(values) });
      showToast("Character created.");
      await loadCreative();
    },
  });
}

async function charVersions(characterId) {
  const versions = await api(`/characters/${encodeURIComponent(characterId)}/versions`);
  viewerDialog("Character versions", "CREATIVE REGISTRY", versions.map((version) => ({
    title: `v${version.version} · ${version.status}`,
    pill: version.status === "APPROVED" ? "good" : version.status === "FROZEN" ? "info" : "muted",
    pillText: version.status,
    meta: `<span>${escapeHtml(dateLabel(version.created_at))}</span>${version.change_note ? `<span>${escapeHtml(version.change_note)}</span>` : ""}`,
    code: jsonBlock({ visual_identity: version.visual_identity, voice_identity: version.voice_identity, continuity_rules: version.continuity_rules }),
  })));
}

async function reviseCharacter(characterId) {
  openDialog({
    title: "Revise character",
    intro: "A revision creates a NEW version; the previous approved version stays intact.",
    submitLabel: "Create revision",
    fields: [
      { name: "change_note", label: "Change note", required: true },
      { name: "visual_identity", label: "Visual identity (JSON, optional)", type: "textarea", rows: 4, placeholder: '{"appearance": "…", "clothing_and_accessories": "…"}' },
    ],
    onSubmit: async (values) => {
      const body = { change_note: values.change_note };
      if (values.visual_identity) {
        try { body.visual_identity = JSON.parse(values.visual_identity); }
        catch { throw new Error("Visual identity must be valid JSON."); }
      }
      await api(`/characters/${encodeURIComponent(characterId)}/revise`, { method: "POST", body: JSON.stringify(body) });
      showToast("Character revision stored as a new version.");
      await loadCreative();
    },
  });
}

async function newVoiceProfile() {
  openDialog({
    title: "New voice profile",
    intro: "Voice identity is provider-independent; cloning consent is enforced by the registry.",
    submitLabel: "Create",
    fields: [
      { name: "name", label: "Name", required: true },
      { name: "intended_role", label: "Intended role", type: "select", required: true, options: [{ value: "NARRATION", label: "NARRATION" }, { value: "CHARACTER", label: "CHARACTER" }] },
      { name: "language", label: "Language", required: true, value: "en" },
      { name: "speaking_pace", label: "Speaking pace (optional)", placeholder: "e.g. 150 wpm" },
      { name: "delivery_instructions", label: "Delivery instructions (optional)" },
    ],
    onSubmit: async (values) => {
      await api("/voice-profiles", { method: "POST", body: JSON.stringify(values) });
      showToast("Voice profile created.");
      await loadCreative();
    },
  });
}

async function archiveVoiceProfile(voiceId) {
  await api(`/voice-profiles/${encodeURIComponent(voiceId)}/archive`, { method: "POST", body: JSON.stringify({}) });
  showToast("Voice profile archived.");
  await loadCreative();
}

async function registerReference() {
  openDialog({
    title: "Register reference",
    intro: "References are registered assets — checksummed, categorized and license-gated.",
    submitLabel: "Register",
    fields: [
      { name: "file", label: "File", type: "file", required: true },
      { name: "reference_category", label: "Category", type: "select", required: true, options: REFERENCE_CATEGORIES.map((c) => ({ value: c, label: c })) },
      { name: "character_id", label: "Character ID (optional)", placeholder: "char_…" },
      { name: "environment_label", label: "Environment label (optional)" },
      { name: "mime_type", label: "MIME type", required: true, placeholder: "image/png" },
      { name: "license_metadata", label: "License metadata (JSON, required for imported sources)", type: "textarea", rows: 3,
        value: JSON.stringify({ license_ref: "owner-produced", source_attribution: "studio reference" }, null, 2) },
    ],
    onSubmit: async (values) => {
      const formData = new FormData();
      formData.append("file", values.file);
      formData.append("reference_category", values.reference_category);
      if (values.character_id) formData.append("character_id", values.character_id);
      if (values.environment_label) formData.append("environment_label", values.environment_label);
      formData.append("mime_type", values.mime_type);
      formData.append("license_metadata", values.license_metadata || "{}");
      await apiForm("/references", formData);
      showToast("Reference registered.");
      await loadCreative();
    },
  });
}

async function approveReference(referenceId) {
  await api(`/references/${encodeURIComponent(referenceId)}/approval`, {
    method: "POST", body: JSON.stringify({ status: "VALIDATED" }),
  });
  showToast("Reference validated.");
  await loadCreative();
}

async function assertRights() {
  openDialog({
    title: "Record rights status",
    intro: "Rights claims are recorded with evidence rules. PROHIBITED blocks generation requests that reference the subject.",
    submitLabel: "Record",
    fields: [
      { name: "subject_type", label: "Subject type", type: "select", required: true, options: RIGHTS_SUBJECTS.map((s) => ({ value: s, label: s })) },
      { name: "subject_id", label: "Subject ID", required: true, placeholder: "asset_… / reference_… / char_ver_…" },
      { name: "rights_status", label: "Rights status", type: "select", required: true, options: RIGHTS_STATUSES.map((s) => ({ value: s, label: s })) },
      { name: "notes", label: "Notes (optional)" },
    ],
    onSubmit: async (values) => {
      await api("/rights", { method: "POST", body: JSON.stringify(values) });
      showToast("Rights status recorded.");
      await loadCreative();
    },
  });
}

/* ------------------------------------------------------------------ */
/* Event wiring                                                        */
/* ------------------------------------------------------------------ */

$$("[data-view]").forEach((button) => button.addEventListener("click", () => {
  const view = button.dataset.view;
  if (view === "creative") { loadCreative(); return; }
  showView(view);
  history.replaceState(null, "", view === "overview" ? "#overview" : "#productions");
}));

$$(".filter-button").forEach((button) => button.addEventListener("click", () => {
  state.filter = button.dataset.filter;
  $$(".filter-button").forEach((item) => item.classList.toggle("active", item.dataset.filter === state.filter));
  renderJobs();
}));

$("#production-search").addEventListener("input", (event) => {
  state.query = event.target.value.trim();
  renderJobs();
});

$("#production-profile").addEventListener("change", updateProfileHint);
$("#new-production-form").addEventListener("submit", createProduction);
$("#close-new").addEventListener("click", () => $("#new-production-dialog").close());
$("#cancel-new").addEventListener("click", () => $("#new-production-dialog").close());
$("#back-to-productions").addEventListener("click", () => {
  history.replaceState(null, "", "#productions");
  showView("productions");
});

document.addEventListener("change", (event) => {
  if (event.target.id === "review-render-select" && state.workspace) {
    state.workspace.reviewRenderId = event.target.value;
    renderWorkspaceTab();
  }
});

document.addEventListener("click", (event) => {
  const trigger = event.target.closest("[data-open-new]");
  if (trigger) { openNewProduction(); return; }
  const tab = event.target.closest("[data-tab]");
  if (tab && state.workspace) {
    state.workspace.tab = tab.dataset.tab;
    renderWorkspace();
    history.replaceState(null, "", `#${encodeURIComponent(state.workspace.jobId)}${state.workspace.tab !== "overview" ? ":" + state.workspace.tab : ""}`);
    return;
  }
  const actionButton = event.target.closest("[data-action]");
  if (!actionButton) return;
  handleAction(actionButton.dataset.action, actionButton.dataset);
});

async function handleAction(action, dataset) {
  const ws = state.workspace;
  try {
    switch (action) {
      case "pipeline-run": return await runPipeline(false);
      case "pipeline-resume": return await runPipeline(true);
      case "advance-research": return await transitionJob("RESEARCHING", "operator accepted the idea into research");
      case "script-generate": return await generateScript();
      case "script-approve": return await approveScript(dataset.scriptId || null);
      case "script-edit": return await editScript(dataset.scriptId);
      case "script-view": return await viewScript(dataset.scriptId);
      case "breakdown-build": return await buildBreakdown();
      case "manifest-build": return await buildManifest();
      case "manifest-validate": return await validateManifest(dataset.manifestId);
      case "manifest-view": return await viewManifest(dataset.manifestId);
      case "genreq-new": return await newGenerationRequest();
      case "genreq-validate": return await genReqValidate(dataset.requestId);
      case "genreq-execute": return await genReqExecute(dataset.requestId);
      case "genreq-retry": return await genReqRetry(dataset.requestId);
      case "genreq-cancel": return await genReqCancel(dataset.requestId);
      case "genreq-import": return await genReqImport(dataset.requestId);
      case "asset-register": return await registerAsset();
      case "asset-validate": return await assetValidate(dataset.assetId);
      case "timeline-build": return await buildTimeline();
      case "timeline-view": return await viewTimeline(dataset.timelineId);
      case "subtitle-register": return await registerSubtitles();
      case "render-new": return await requestRender(dataset.timelineId || null);
      case "render-execute": return await executeRender(dataset.renderId);
      case "render-retry": return await executeRender(dataset.renderId);
      case "preview-generate": return await generatePreview(dataset.renderId);
      case "render-command": return await viewRenderCommand(dataset.renderId);
      case "send-review": return await transitionJob("REVIEW_REQUIRED", "operator sent the rendered cut to review");
      case "open-review": return await switchTab("review");
      case "qa-run": return await runQAReport();
      case "finding-ack": return await resolveFinding(dataset.findingId, dataset.reportId, "ACKNOWLEDGED");
      case "finding-resolve": return await resolveFinding(dataset.findingId, dataset.reportId, "RESOLVED");
      case "finding-waive": return await resolveFinding(dataset.findingId, dataset.reportId, "WAIVED");
      case "review-note": return await recordReviewNotes(dataset.renderId);
      case "review-approve": return await approveRender(dataset.renderId || null);
      case "review-revision": return await requestRevision(dataset.renderId);
      case "revision-resume": return await resumeRevision();
      case "revision-start": return await startRevision(dataset.revisionId);
      case "revision-complete": return await completeRevision(dataset.revisionId);
      case "revision-cancel": return await cancelRevision(dataset.revisionId);
      case "approval-verify": return await verifyApproval(dataset.approvalId);
      case "approval-verify-active": {
        const approvals = await api(`/jobs/${encodeURIComponent(ws.jobId)}/approvals`);
        const active = (approvals.approvals || []).find((a) => a.status === "ACTIVE");
        if (!active) throw new Error("No ACTIVE approval to verify.");
        return await verifyApproval(active.approval_id);
      }
      case "resume-production": {
        const from = pausedFromState(ws.transitions);
        if (!from) throw new Error("No paused-from state found in transition history.");
        return await transitionJob(from, "operator resumed after allowance pause");
      }
      case "char-new": return await newCharacter();
      case "char-versions": return await charVersions(dataset.characterId);
      case "char-revise": return await reviseCharacter(dataset.characterId);
      case "voice-new": return await newVoiceProfile();
      case "voice-archive": return await archiveVoiceProfile(dataset.voiceId);
      case "ref-register": return await registerReference();
      case "ref-approve": return await approveReference(dataset.referenceId);
      case "rights-assert": return await assertRights();
      default: return;
    }
  } catch (error) {
    showToast(error.message, true);
  }
}

async function switchTab(tab) {
  if (!state.workspace) return;
  state.workspace.tab = tab;
  renderWorkspace();
  history.replaceState(null, "", `#${encodeURIComponent(state.workspace.jobId)}${tab !== "overview" ? ":" + tab : ""}`);
}

/* ------------------------------------------------------------------ */
/* Router                                                              */
/* ------------------------------------------------------------------ */

const initialHash = decodeURIComponent(location.hash.slice(1));
const [initialTarget, initialTab] = initialHash.split(":");
if (initialTarget && !["overview", "productions", "creative"].includes(initialTarget)) {
  showView("detail");
  loadStudio().then(() => openProduction(initialTarget, initialTab || "overview"));
} else if (initialTarget === "creative") {
  loadStudio().then(() => loadCreative());
} else {
  showView(initialTarget === "productions" ? "productions" : "overview");
  loadStudio();
}
