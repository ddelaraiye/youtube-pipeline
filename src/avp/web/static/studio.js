const state = {
  jobs: [],
  profiles: [],
  providers: null,
  allowance: null,
  health: null,
  mediaTools: null,
  jobsError: null,
  selectedJob: null,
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

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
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

function dateLabel(value) {
  if (!value) return "Date not recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function shortId(value) {
  return value ? value.slice(0, 19) : "—";
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 3400);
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

  $$("[data-job-id]").forEach((button) => {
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
  state.allowance = results[4].status === "fulfilled" ? results[4].value : null;
  state.mediaTools = results[5].status === "fulfilled" ? results[5].value : null;

  renderSystem();
  renderJobs();
  renderProfileOptions();

  if (!state.health) showToast("The Studio could not connect to the AVP service.", true);
  if (results[1].status === "rejected") showToast("Productions could not be loaded: " + results[1].reason.message, true);
}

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
  const ideaText = $("#production-brief").value.trim();
  const profile = state.profiles.find((item) => item.profile_id === $("#production-profile").value);
  if (!title) {
    $("#form-error").textContent = "Give this production a title.";
    return;
  }
  if (!profile) {
    $("#form-error").textContent = "No production format is available.";
    return;
  }

  const button = $("#create-production");
  button.disabled = true;
  button.textContent = "Creating…";
  $("#form-error").textContent = "";
  try {
    const job = await api("/jobs", {
      method: "POST",
      body: JSON.stringify({
        title,
        idea_text: ideaText || null,
        profile_id: profile.profile_id,
        profile_version: profile.version,
      }),
    });
    $("#new-production-dialog").close();
    await loadStudio();
    await openProduction(job.job_id);
    showToast("Production created and saved to your studio.");
  } catch (error) {
    $("#form-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.innerHTML = 'Create production <span>→</span>';
  }
}

async function openProduction(jobId) {
  showView("detail");
  history.replaceState(null, "", `#${encodeURIComponent(jobId)}`);
  $("#production-detail").innerHTML = '<div class="loading-state">Loading production…</div>';
  try {
    const [job, events, transitions] = await Promise.all([
      api(`/jobs/${encodeURIComponent(jobId)}`),
      api(`/jobs/${encodeURIComponent(jobId)}/events?limit=30`),
      api(`/jobs/${encodeURIComponent(jobId)}/transitions`),
    ]);
    state.selectedJob = job;
    renderProductionDetail(
      job,
      Array.isArray(events) ? events : [],
      Array.isArray(transitions) ? transitions : [],
    );
  } catch (error) {
    $("#production-detail").innerHTML = emptyState("Could not open this production.", error.message);
    showToast(error.message, true);
  }
}

function renderProductionDetail(job, events, transitions) {
  const tone = stateTone(job.current_state);
  const stageForState = {
    IDEA: "INTAKE", RESEARCHING: "RESEARCH", SCRIPT_READY: "SCRIPT",
    PLANNING: "PLANNING", ASSET_PRODUCTION: "ASSET_PRODUCTION",
    RENDERING: "RENDERING", QA: "QA", REVIEW_REQUIRED: "REVIEW",
    REVISION_REQUIRED: "REVIEW", APPROVED: "APPROVAL",
    APPROVAL_VERIFIED: "PUBLISH", UPLOAD_PENDING: "PUBLISH",
    UPLOADING: "PUBLISH", UPLOADED_PRIVATE: "PUBLISH",
    SCHEDULED: "PUBLISH", PUBLISHED: "PUBLISH", REJECTED: "REVIEW",
  };
  const stoppedStates = new Set(["FAILED", "CANCELLED", "ARCHIVED", "PAUSED_ALLOWANCE_EXHAUSTED"]);
  const stopTransition = stoppedStates.has(job.current_state)
    ? [...transitions].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
      .find((item) => item.to_state === job.current_state)
    : null;
  const lastActiveState = stopTransition?.from_state;
  const currentStage = lastActiveState
    ? stageForState[lastActiveState] || job.current_stage || "INTAKE"
    : job.current_stage || stageForState[job.current_state] || "INTAKE";
  const stageCaption = job.current_state === "FAILED" ? "Failed here"
    : job.current_state === "PAUSED_ALLOWANCE_EXHAUSTED" ? "Paused here"
    : job.current_state === "CANCELLED" ? "Stopped here"
    : job.current_state === "ARCHIVED" ? "Archived here"
    : "Current stage";
  const eventMarkup = events.length ? events.map((event) => {
    const detail = event.detail_json ? JSON.stringify(event.detail_json) : "";
    return `
    <div class="event-item">
      <div class="event-title">${escapeHtml(String(event.operation || "Production event").replaceAll("_", " "))}</div>
      <div class="event-meta">${escapeHtml(event.outcome || "Recorded")} · ${escapeHtml(dateLabel(event.created_at))}</div>
      ${detail ? `<div class="event-detail">${escapeHtml(detail)}</div>` : ""}
    </div>`;
  }).join("") : '<div class="empty-state">No activity has been recorded for this production yet.</div>';

  const stages = [
    ["INTAKE", "Brief"],
    ["RESEARCH", "Research"],
    ["SCRIPT", "Script"],
    ["PLANNING", "Plan"],
    ["ASSET_PRODUCTION", "Assets"],
    ["RENDERING", "Render"],
    ["QA", "QA"],
    ["REVIEW", "Review"],
    ["APPROVAL", "Approval"],
    ["PUBLISH", "Release"],
  ];
  const currentIndex = stages.findIndex(([key]) => key === currentStage);
  const stageMarkup = stages.map(([key, label], index) => {
    const completed = job.current_state === "PUBLISHED" || (currentIndex >= 0 && index < currentIndex);
    const current = job.current_state !== "PUBLISHED" && index === currentIndex;
    const stageClass = completed ? "done" : current ? "current" : "upcoming";
    const stateText = completed ? "Passed" : current ? stageCaption : "Upcoming";
    return `<div class="stage-step ${stageClass}"><b>${String(index + 1).padStart(2, "0")}</b><strong>${label}</strong><small>${stateText}</small></div>`;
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
      <div class="summary-item"><span>${stoppedStates.has(job.current_state) ? "LAST ACTIVE STAGE" : "CURRENT STAGE"}</span><strong>${escapeHtml(currentStage)}</strong></div>
      <div class="summary-item"><span>FORMAT</span><strong>${escapeHtml(profileLabel(job))} · v${escapeHtml(job.profile_version ?? "—")}</strong></div>
      <div class="summary-item"><span>CREATED</span><strong>${escapeHtml(dateLabel(job.created_at))}</strong></div>
    </div>
    <section class="detail-card stage-card">
      <h2>Pipeline progress</h2>
      <div class="stage-track">${stageMarkup}</div>
      <div class="detail-side-note">Progress is derived from the production's recorded stage. QA and distribution workspaces will become actionable in later product phases.</div>
    </section>
    <div class="detail-grid">
      <section class="detail-card">
        <h2>Production brief</h2>
        <div class="brief-text">${escapeHtml(job.idea_text || "No brief was added when this production was created.")}</div>
        <div class="detail-side-note">The production record and its state are stored by the AVP application. The Studio does not create a separate copy of this work.</div>
      </section>
      <section class="detail-card">
        <h2>Production activity</h2>
        <div class="event-list">${eventMarkup}</div>
      </section>
    </div>`;
}

function setFilter(filter) {
  state.filter = filter;
  $$(".filter-button").forEach((button) => button.classList.toggle("active", button.dataset.filter === filter));
  renderJobs();
}

$$("[data-view]").forEach((button) => button.addEventListener("click", () => {
  showView(button.dataset.view);
  history.replaceState(null, "", button.dataset.view === "overview" ? "#overview" : "#productions");
}));
$$(".filter-button").forEach((button) => button.addEventListener("click", () => setFilter(button.dataset.filter)));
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

document.addEventListener("click", (event) => {
  const trigger = event.target.closest("[data-open-new]");
  if (trigger) openNewProduction();
});

const initialJobId = decodeURIComponent(location.hash.slice(1));
if (initialJobId && !["overview", "productions"].includes(initialJobId)) {
  showView("detail");
  loadStudio().then(() => openProduction(initialJobId));
} else {
  showView(initialJobId === "productions" ? "productions" : "overview");
  loadStudio();
}
