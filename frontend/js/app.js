import { apiFetch, clearSession, getSavedUser, getToken, prepareImagePayload, saveSession } from "./api.js";
import { getLang, setLang, speakText, statusLabel, stopSpeaking, t } from "./i18n.js";
import { canvasToLatLng, captureBrowserGPS, extractExifGpsFromFile, findNearestWard, renderBengaluruMap } from "./map.js";
import { enqueueOfflineComplaint, getOfflineQueue, removeOfflineItem } from "./offline.js";

const state = {
  user: getSavedUser(),
  activeTab: "public",
  meta: { departments: [], categories: {}, wards: [], limits: {} },
  analytics: { total_verified: 0, suppressed_false_claims: 0, by_status: {}, by_ward: {}, pins: [] },
  publicComplaints: [],
  citizenComplaints: [],
  citizenShowSuppressed: false,
  adminComplaints: [],
  adminShowSuppressed: false,
  adminRegistrations: [],
  deptStaff: [],
  deptSummary: [],
  deptComplaints: [],
  deptOnlyMine: false,
  verifierComplaints: [],
  notifications: [],
  prototypes: [],
  selectedGps: { lat: 12.978412, lng: 77.640845, accuracy_m: 15, source: "ward_center_default" },
  mapHitTargets: [],
  authMode: "login",
  currentDetailComplaint: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.background = isError ? "#991b1b" : "#0f172a";
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3600);
}

function deptName(deptId) {
  const found = (state.meta.departments || []).find((d) => d.id === deptId);
  return found ? found.name : deptId || "-";
}

function catLabel(cat) {
  return (state.meta.categories[cat] && state.meta.categories[cat].label) || cat;
}

function applyTranslations() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (key) el.setAttribute("placeholder", t(key));
  });
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === getLang());
  });
  updateAuthHeader();
  updateNetworkPill();
}

function updateNetworkPill() {
  const pill = document.getElementById("netStatusPill");
  if (!pill) return;
  if (navigator.onLine) {
    pill.textContent = t("online");
    pill.classList.remove("offline");
  } else {
    pill.textContent = t("offline_mode");
    pill.classList.add("offline");
  }
}

function updateAuthHeader() {
  const btnLabel = document.getElementById("authBtnLabel");
  const notifBtn = document.getElementById("notifBtn");
  const banner = document.getElementById("sessionBanner");
  if (state.user && getToken()) {
    btnLabel.textContent = `${state.user.name} (${t("logout_btn")})`;
    notifBtn.classList.remove("hidden");
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <div>
        <strong>Logged in as:</strong> ${esc(state.user.name)}
        <span class="code-chip" style="margin-left:6px;">${esc(state.user.role.toUpperCase())}</span>
        ${state.user.designation ? `<span style="margin-left:6px;">• ${esc(state.user.designation)}</span>` : ""}
        ${state.user.department_id ? `<span style="margin-left:6px;">• ${esc(deptName(state.user.department_id))}</span>` : ""}
      </div>
      <button class="btn btn-secondary btn-sm" id="bannerLogoutBtn">${t("logout_btn")}</button>
    `;
    document.getElementById("bannerLogoutBtn").onclick = logout;
  } else {
    btnLabel.textContent = t("login_btn");
    notifBtn.classList.add("hidden");
    banner.classList.add("hidden");
  }
}

function logout() {
  clearSession();
  state.user = null;
  state.notifications = [];
  updateAuthHeader();
  renderAllRoleGates();
  showToast("Logged out successfully.");
}

async function refreshOfflineQueueBadge() {
  const queue = await getOfflineQueue();
  const btn = document.getElementById("syncQueueBtn");
  const txt = document.getElementById("queueCountText");
  if (queue.length > 0) {
    btn.classList.remove("hidden");
    txt.textContent = `${queue.length} offline queued`;
  } else {
    btn.classList.add("hidden");
  }
}

async function syncOfflineReports() {
  if (!navigator.onLine || !getToken() || !state.user || state.user.role !== "citizen") return;
  const queue = await getOfflineQueue();
  if (!queue.length) return;
  let synced = 0;
  for (const item of queue) {
    try {
      await apiFetch("/api/complaints", { method: "POST", body: item });
      await removeOfflineItem(item.local_id);
      synced += 1;
    } catch {
      break;
    }
  }
  await refreshOfflineQueueBadge();
  if (synced > 0) {
    showToast(`Synced ${synced} offline report(s) to Bengaluru server!`);
    await refreshDashboardData();
  }
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".role-tab").forEach((el) => {
    el.classList.toggle("active", el.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((el) => {
    el.classList.toggle("hidden", el.id !== `panel-${tab}`);
  });
  if (tab === "public") {
    drawMap();
  }
  renderAllRoleGates();
  loadTabData(tab);
}

function renderRoleGate(panelRole, promptElId, workspaceElId, title, desc) {
  const promptEl = document.getElementById(promptElId);
  const workEl = document.getElementById(workspaceElId);
  const ok = state.user && getToken() && state.user.role === panelRole;
  if (ok) {
    promptEl.classList.add("hidden");
    workEl.classList.remove("hidden");
  } else {
    workEl.classList.add("hidden");
    promptEl.classList.remove("hidden");
    promptEl.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px;">
        <div>
          <h3 style="margin:0 0 4px;">${esc(title)}</h3>
          <p style="margin:0; color:var(--text-muted); font-size:13px;">${esc(desc)}</p>
        </div>
        <button class="btn btn-primary" data-open-auth="${panelRole}">Login as ${esc(panelRole.toUpperCase())}</button>
      </div>
    `;
    promptEl.querySelector("[data-open-auth]").onclick = () => openAuthModal(panelRole);
  }
}

function renderAllRoleGates() {
  renderRoleGate(
    "citizen",
    "citizenAuthPrompt",
    "citizenWorkspace",
    "Citizen Login Required",
    "Sign in or register freely as a Bengaluru Citizen to submit AI-verified hazard photos with precise GPS and track notifications."
  );
  renderRoleGate(
    "admin",
    "adminAuthPrompt",
    "adminWorkspace",
    "Admin Control Login Required (Limited Access)",
    "Sign in with an authorized BBMP Nodal Admin account to approve Department/Verifier registrations, assign vacant officers, and set completion deadlines."
  );
  renderRoleGate(
    "department",
    "deptAuthPrompt",
    "deptWorkspace",
    "Department Staff Login Required",
    "Sign in with an Admin-approved Department Staff account (BBMP Roads, BESCOM, SWM, BWSSB) or register for Admin approval."
  );
  renderRoleGate(
    "verifier",
    "verifierAuthPrompt",
    "verifierWorkspace",
    "Independent Verifier Login Required (Limited Access)",
    "Sign in with an Admin-approved Verifier account to inspect Before/After proof and certify genuine work or flag false claims."
  );
}

function populateSelectOptions() {
  const wardSelects = ["repWard", "authWard"];
  for (const id of wardSelects) {
    const sel = document.getElementById(id);
    if (!sel) continue;
    sel.innerHTML = state.meta.wards
      .map((w) => `<option value="${esc(w.name)}">${esc(w.name)}</option>`)
      .join("");
  }
  const deptOpts = state.meta.departments
    .map((d) => `<option value="${esc(d.id)}">${esc(d.name)}</option>`)
    .join("");
  const authDept = document.getElementById("authDept");
  if (authDept) authDept.innerHTML = deptOpts;

  const deptFilter = document.getElementById("deptFilterSelect");
  if (deptFilter) {
    deptFilter.innerHTML = `<option value="">All Allied Departments</option>${deptOpts}`;
  }
}

function drawMap() {
  const canvas = document.getElementById("bengaluruMapCanvas");
  if (!canvas) return;
  const selPt = state.activeTab === "citizen" ? state.selectedGps : null;
  state.mapHitTargets = renderBengaluruMap(canvas, state.meta.wards, state.analytics.pins || [], selPt);
}

function renderStats() {
  const a = state.analytics;
  const bs = a.by_status || {};
  document.getElementById("statVerified").textContent = a.total_verified ?? 0;
  const active = (bs.pending_admin || 0) + (bs.assigned || 0) + (bs.in_progress || 0) + (bs.pending_verification || 0) + (bs.rework_required || 0);
  document.getElementById("statActive").textContent = active;
  document.getElementById("statClosed").textContent = bs.verified_closed || 0;
  document.getElementById("statSuppressed").textContent = a.suppressed_false_claims ?? 0;

  const wb = document.getElementById("wardBreakdown");
  if (wb) {
    const entries = Object.entries(a.by_ward || {}).sort((x, y) => y[1] - x[1]).slice(0, 6);
    wb.innerHTML = entries.length
      ? `<strong>Active Wards:</strong> ` + entries.map(([w, c]) => `<span class="code-chip" style="margin:2px;">${esc(w.split(" (")[0])}: ${c}</span>`).join(" ")
      : "No ward complaints yet.";
  }
}

function complaintCardHtml(c, options = {}) {
  const { allowUpvote = false, adminAssign = false, deptActions = false, verifierActions = false } = options;
  const officerText = c.assigned_officer_name
    ? `${esc(c.assigned_officer_name)} (${esc(c.assigned_officer_designation || "Officer")})`
    : "Unassigned";

  let actionArea = "";

  if (allowUpvote && state.user && state.user.role === "citizen" && c.ai_verified) {
    actionArea += `<button class="btn btn-secondary btn-sm upvote-btn" data-id="${c.id}">👍 ${t("me_too")} (${c.upvotes})</button>`;
  }

  if (adminAssign && c.ai_verified && c.status !== "verified_closed") {
    const matchingVacant = state.deptStaff.filter((s) => s.availability_status === "vacant" && s.department_id === c.department_id);
    const otherVacant = state.deptStaff.filter((s) => s.availability_status === "vacant" && s.department_id !== c.department_id);
    const vacantOpts = [
      ...matchingVacant.map((s) => `<option value="${s.id}">⭐ ${esc(s.name)} — ${esc(s.designation)} (${esc(deptName(s.department_id))}) [VACANT]</option>`),
      ...otherVacant.map((s) => `<option value="${s.id}">${esc(s.name)} — ${esc(s.designation)} (${esc(deptName(s.department_id))}) [VACANT]</option>`),
    ].join("");

    actionArea += `
      <div class="assign-box" style="border-top:1px solid var(--border); padding-top:10px; margin-top:6px;">
        <div style="font-size:12px; font-weight:700; margin-bottom:6px;">Admin Assignment &amp; Deadline (Admin-Only SLA)</div>
        ${
          vacantOpts
            ? `<select class="assign-officer-sel" data-id="${c.id}" style="margin-bottom:6px;">${vacantOpts}</select>
               <div class="grid-2" style="gap:6px; margin-bottom:6px;">
                 <input type="number" class="assign-hours-inp" data-id="${c.id}" min="1" max="720" value="24" placeholder="SLA Hours" />
                 <button class="btn btn-primary btn-sm assign-submit-btn" data-id="${c.id}">Assign &amp; Set SLA</button>
               </div>`
            : `<div class="alert-banner alert-danger" style="margin:0; padding:7px 10px; font-size:12px;">
                 ⚠ Zero vacant officers available right now. Wait for a Verifier to close an active job or approve new staff!
               </div>`
        }
      </div>
    `;
  }

  if (deptActions && ["assigned", "in_progress", "rework_required"].includes(c.status)) {
    actionArea += `
      <div style="border-top:1px solid var(--border); padding-top:10px; margin-top:6px; display:flex; flex-direction:column; gap:6px;">
        ${c.status !== "in_progress" ? `<button class="btn btn-amber btn-sm dept-start-btn" data-id="${c.id}">🚧 Mark Work In Progress</button>` : ""}
        <input type="text" class="dept-note-inp" data-id="${c.id}" placeholder="Resolution notes (e.g. pothole filled & compacted)" />
        <label style="font-size:11px; font-weight:700;">After-Work Proof Photo (Mandatory):</label>
        <input type="file" class="dept-proof-inp" data-id="${c.id}" accept="image/*" capture="environment" />
        <button class="btn btn-primary btn-sm dept-done-btn" data-id="${c.id}">📤 Submit Completion for Verification</button>
      </div>
    `;
  }

  if (verifierActions && c.status === "pending_verification") {
    actionArea += `
      <div style="border-top:1px solid var(--border); padding-top:10px; margin-top:6px;">
        <div class="compare-grid" style="margin-bottom:8px;">
          <div class="compare-box">
            <div style="font-size:11px; font-weight:700; margin-bottom:4px;">BEFORE (Citizen Upload)</div>
            <img src="${esc(c.photo_path)}" alt="Before hazard" />
          </div>
          <div class="compare-box">
            <div style="font-size:11px; font-weight:700; margin-bottom:4px;">AFTER (Department Proof)</div>
            <img src="${esc(c.resolution_photo_path || c.photo_path)}" alt="After proof" />
          </div>
        </div>
        <div style="font-size:12px; margin-bottom:6px;"><strong>Dept Remarks:</strong> ${esc(c.resolution_notes || "-")}</div>
        <input type="text" class="ver-note-inp" data-id="${c.id}" placeholder="Field verification remarks..." style="margin-bottom:6px;" />
        <div class="grid-2" style="gap:8px;">
          <button class="btn btn-success btn-sm ver-confirm-btn" data-id="${c.id}">✅ Confirm Work Done</button>
          <button class="btn btn-danger btn-sm ver-false-btn" data-id="${c.id}">🚩 Flag False Claim</button>
        </div>
      </div>
    `;
  }

  return `
    <article class="complaint-card">
      <div class="complaint-top">
        <span class="code-chip">${esc(c.complaint_code)}</span>
        <span class="status-pill st-${esc(c.status)}">${esc(statusLabel(c.status))}</span>
      </div>
      ${!verifierActions ? `<img class="complaint-img" src="${esc(c.photo_path)}" alt="${esc(c.title)}" loading="lazy" />` : ""}
      <div>
        <div style="font-weight:700; font-size:15px;">${esc(c.title)}</div>
        <div style="font-size:12px; color:var(--text-muted); margin-top:2px;">${esc(c.description)}</div>
      </div>
      <div class="meta-list">
        <div><strong>Category:</strong> ${esc(catLabel(c.category))} • <strong>Dept:</strong> ${esc(deptName(c.department_id))}</div>
        <div><strong>Ward:</strong> ${esc(c.ward)}</div>
        <div><strong>${t("gps_lbl")}:</strong> ${Number(c.gps_lat).toFixed(6)}, ${Number(c.gps_lng).toFixed(6)}</div>
        <div><strong>${t("uploaded_lbl")}:</strong> ${esc(c.uploaded_at_ist)}</div>
        <div><strong>${t("officer_lbl")}:</strong> ${officerText}</div>
        ${c.deadline_at_ist ? `<div><strong>${t("deadline_lbl")}:</strong> ${esc(c.deadline_at_ist)} ${c.is_overdue ? `<span class="status-pill st-rework_required">OVERDUE</span>` : ""}</div>` : ""}
        <div><strong>AI Verification:</strong> ${c.ai_verified ? `✅ ${c.ai_confidence}% (${esc(c.ai_method)})` : `⛔ Suppressed (${esc(c.ai_verdict_reason)})`}</div>
      </div>
      <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:auto;">
        <button class="btn btn-secondary btn-sm view-detail-btn" data-code="${esc(c.complaint_code)}">📜 ${t("view_details")}</button>
        <button class="btn btn-secondary btn-sm speak-card-btn" data-code="${esc(c.complaint_code)}">🔊</button>
        ${allowUpvote && !(state.user && state.user.role === "citizen") ? `<span class="code-chip">👍 ${c.upvotes}</span>` : ""}
      </div>
      ${actionArea}
    </article>
  `;
}

function bindCardEvents(container) {
  if (!container) return;
  container.querySelectorAll(".view-detail-btn").forEach((btn) => {
    btn.onclick = () => openComplaintByCode(btn.dataset.code);
  });
  container.querySelectorAll(".speak-card-btn").forEach((btn) => {
    btn.onclick = () => {
      const card = btn.closest("article.complaint-card");
      if (card) speakText(extractReadableFromElement(card));
    };
  });
  container.querySelectorAll(".upvote-btn").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await apiFetch(`/api/complaints/${btn.dataset.id}/upvote`, { method: "POST", body: {} });
        showToast("Upvoted hazard (+1 Me Too)!");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
  container.querySelectorAll(".assign-submit-btn").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.id;
      const sel = container.querySelector(`.assign-officer-sel[data-id="${id}"]`);
      const hrs = container.querySelector(`.assign-hours-inp[data-id="${id}"]`);
      try {
        await apiFetch(`/api/complaints/${id}/assign`, {
          method: "POST",
          body: { officer_id: Number(sel.value), deadline_hours: Number(hrs.value || 24) },
        });
        showToast("Assigned to vacant officer with SLA deadline!");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
  container.querySelectorAll(".dept-start-btn").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await apiFetch(`/api/complaints/${btn.dataset.id}/department-update`, {
          method: "POST",
          body: { action_type: "start_work", notes: "Field repair team started work." },
        });
        showToast("Status updated to Work In Progress.");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
  container.querySelectorAll(".dept-done-btn").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.id;
      const noteEl = container.querySelector(`.dept-note-inp[data-id="${id}"]`);
      const fileEl = container.querySelector(`.dept-proof-inp[data-id="${id}"]`);
      const file = fileEl && fileEl.files && fileEl.files[0];
      if (!file) {
        showToast("Please select an After-Work proof photo first.", true);
        return;
      }
      try {
        const imgPayload = await prepareImagePayload(file);
        await apiFetch(`/api/complaints/${id}/department-update`, {
          method: "POST",
          body: {
            action_type: "submit_completion",
            notes: (noteEl && noteEl.value) || "Hazard repaired.",
            proof_b64: imgPayload.photo_b64,
            proof_filename: imgPayload.photo_filename,
          },
        });
        showToast("Submitted completion proof to Independent Verifier!");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
  container.querySelectorAll(".ver-confirm-btn").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.id;
      const note = container.querySelector(`.ver-note-inp[data-id="${id}"]`)?.value || "Verified genuine completion.";
      try {
        await apiFetch(`/api/complaints/${id}/verify`, {
          method: "POST",
          body: { verdict: "verified_done", notes: note },
        });
        showToast("Verified & Closed! Officer freed and Admin notified.");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
  container.querySelectorAll(".ver-false-btn").forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.id;
      const note = container.querySelector(`.ver-note-inp[data-id="${id}"]`)?.value || "";
      if (!note.trim()) {
        showToast("Please enter remarks explaining why this is a False Claim.", true);
        return;
      }
      try {
        await apiFetch(`/api/complaints/${id}/verify`, {
          method: "POST",
          body: { verdict: "false_claim", notes: note },
        });
        showToast("False Claim flagged! Returned for rework and alerts sent.");
        await refreshDashboardData();
      } catch (err) {
        showToast(err.message, true);
      }
    };
  });
}

async function openComplaintByCode(code) {
  const clean = (code || "").trim().toUpperCase();
  if (!clean) return;
  try {
    const data = await apiFetch(`/api/complaints/track/${encodeURIComponent(clean)}`);
    const c = data.complaint;
    state.currentDetailComplaint = c;
    document.getElementById("detailModalTitle").textContent = `${c.complaint_code} — ${c.title}`;
    const historyHtml = (c.history || [])
      .map(
        (h) => `
        <div class="tl-item">
          <div class="tl-time">${esc(h.timestamp_ist)} • <strong>${esc(h.action)}</strong></div>
          <div class="tl-title">${esc(h.actor_name)} (${esc(h.actor_designation || h.actor_role)})</div>
          ${
            h.assigned_officer_name
              ? `<div style="font-size:12px; color:var(--primary-dark);"><strong>Assigned Officer:</strong> ${esc(h.assigned_officer_name)} — ${esc(h.assigned_officer_designation || "")}</div>`
              : ""
          }
          <div class="tl-notes">${esc(h.notes)}</div>
        </div>
      `
      )
      .join("");

    document.getElementById("detailModalBody").innerHTML = `
      <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:12px;">
        <span class="status-pill st-${esc(c.status)}">${esc(statusLabel(c.status))}</span>
        <span class="code-chip">${esc(catLabel(c.category))}</span>
        <span class="code-chip">${esc(deptName(c.department_id))}</span>
        <span class="code-chip">👍 ${c.upvotes} Me Too</span>
      </div>
      <div class="compare-grid" style="margin-bottom:12px;">
        <div class="compare-box">
          <div style="font-size:11px; font-weight:700; margin-bottom:4px;">CITIZEN PHOTO (${esc(c.uploaded_at_ist)})</div>
          <img src="${esc(c.photo_path)}" alt="Complaint photo" />
        </div>
        <div class="compare-box">
          <div style="font-size:11px; font-weight:700; margin-bottom:4px;">RESOLUTION PROOF ${c.resolved_at_ist ? `(${esc(c.resolved_at_ist)})` : "(Pending)"}</div>
          ${
            c.resolution_photo_path
              ? `<img src="${esc(c.resolution_photo_path)}" alt="Resolution proof" />`
              : `<div style="height:180px; display:grid; place-items:center; color:var(--text-muted); font-size:12px;">Awaiting Department Completion</div>`
          }
        </div>
      </div>
      <div class="card" style="background:var(--surface-alt); margin-bottom:12px;">
        <div class="meta-list">
          <div><strong>Location:</strong> ${esc(c.street_address)} — ${esc(c.ward)}</div>
          <div><strong>Exact GPS:</strong> ${Number(c.gps_lat).toFixed(6)}, ${Number(c.gps_lng).toFixed(6)} (${esc(c.gps_source)}, ±${c.gps_accuracy_m || "?"}m)</div>
          <div><strong>Assigned Officer:</strong> ${c.assigned_officer_name ? `${esc(c.assigned_officer_name)} — ${esc(c.assigned_officer_designation)}` : "Not yet assigned"}</div>
          <div><strong>Admin SLA Deadline:</strong> ${esc(c.deadline_at_ist || "Not set yet")}</div>
          <div><strong>AI Verification:</strong> ${esc(c.ai_verdict_reason)} (Confidence: ${c.ai_confidence}%)</div>
          ${c.verifier_name ? `<div><strong>Verifier Verdict:</strong> ${esc(c.verifier_name)} — ${esc(c.verification_verdict)} (${esc(c.verification_notes)})</div>` : ""}
        </div>
      </div>
      <h3 style="margin:0 0 8px; font-size:15px;">${t("history_lbl")}</h3>
      <div class="timeline">${historyHtml}</div>
    `;
    document.getElementById("detailModal").classList.add("open");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function loadTabData(tab) {
  try {
    if (tab === "public") {
      const q = document.getElementById("publicSearchInput").value.trim();
      const st = document.getElementById("publicStatusFilter").value;
      const res = await apiFetch(`/api/complaints?scope=public&q=${encodeURIComponent(q)}&status=${encodeURIComponent(st)}`);
      state.publicComplaints = res.complaints || [];
      const grid = document.getElementById("publicComplaintsGrid");
      grid.innerHTML = state.publicComplaints.length
        ? state.publicComplaints.map((c) => complaintCardHtml(c, { allowUpvote: true })).join("")
        : `<div class="card">${esc(t("no_complaints_public"))}</div>`;
      bindCardEvents(grid);
    }

    if (tab === "citizen" && state.user && state.user.role === "citizen") {
      const scope = state.citizenShowSuppressed ? "suppressed" : "mine";
      const res = await apiFetch(`/api/complaints?scope=${scope}`);
      state.citizenComplaints = res.complaints || [];
      const list = document.getElementById("citizenComplaintsList");
      list.innerHTML = state.citizenComplaints.length
        ? state.citizenComplaints.map((c) => complaintCardHtml(c)).join("")
        : `<div style="color:var(--text-muted); font-size:13px;">${esc(t("no_complaints_mine"))}</div>`;
      bindCardEvents(list);
    }

    if (tab === "admin" && state.user && state.user.role === "admin") {
      const [regRes, staffRes, compRes, protoRes] = await Promise.all([
        apiFetch("/api/admin/registrations"),
        apiFetch("/api/department/staff"),
        apiFetch(`/api/complaints?scope=${state.adminShowSuppressed ? "suppressed" : "public"}`),
        apiFetch("/api/ai/prototypes"),
      ]);
      state.adminRegistrations = regRes.registrations || [];
      state.deptStaff = staffRes.staff || [];
      state.deptSummary = staffRes.department_summary || [];
      state.adminComplaints = compRes.complaints || [];
      state.prototypes = protoRes.prototypes || [];
      renderAdminPanel();
    }

    if (tab === "department" && state.user && state.user.role === "department") {
      const deptFilter = document.getElementById("deptFilterSelect").value;
      const [staffRes, compRes] = await Promise.all([
        apiFetch(`/api/department/staff?department_id=${encodeURIComponent(deptFilter)}`),
        apiFetch(`/api/complaints?scope=${state.deptOnlyMine ? "mine" : "public"}&department_id=${encodeURIComponent(deptFilter)}`),
      ]);
      state.deptStaff = staffRes.staff || [];
      state.deptSummary = staffRes.department_summary || [];
      state.deptComplaints = compRes.complaints || [];
      renderDepartmentPanel();
    }

    if (tab === "verifier" && state.user && state.user.role === "verifier") {
      const res = await apiFetch("/api/complaints?scope=public&status=pending_verification");
      state.verifierComplaints = res.complaints || [];
      const grid = document.getElementById("verifierComplaintsGrid");
      grid.innerHTML = state.verifierComplaints.length
        ? state.verifierComplaints.map((c) => complaintCardHtml(c, { verifierActions: true })).join("")
        : `<div class="card">No complaints currently awaiting field verification.</div>`;
      bindCardEvents(grid);
    }
  } catch (err) {
    if (err.status === 401) {
      logout();
    }
  }
}

function renderAdminPanel() {
  // Highlight all-staff-assigned & recent staff-freed alerts
  const alertsEl = document.getElementById("adminAlertsStrip");
  const fullDepts = state.deptSummary.filter((d) => d.all_assigned);
  const recentAdminNotifs = state.notifications.filter((n) => !n.is_read && ["all_staff_assigned", "staff_freed", "false_claim"].includes(n.notif_type)).slice(0, 3);
  alertsEl.innerHTML = [
    ...fullDepts.map(
      (d) => `<div class="alert-banner alert-danger">⚠ ALL STAFF ASSIGNED in ${esc(d.name)} (${d.assigned_staff}/${d.total_staff} occupied — 0 vacant).</div>`
    ),
    ...recentAdminNotifs.map(
      (n) => `<div class="alert-banner alert-warn">🔔 <strong>${esc(n.title)}:</strong> ${esc(n.message)}</div>`
    ),
  ].join("");

  // Registrations list
  const regEl = document.getElementById("adminRegistrationsList");
  const pending = state.adminRegistrations.filter((r) => r.approval_status === "pending");
  const others = state.adminRegistrations.filter((r) => r.approval_status !== "pending").slice(0, 6);
  const rows = [...pending, ...others];
  regEl.innerHTML = rows.length
    ? rows
        .map(
          (r) => `
      <div style="border:1px solid var(--border); border-radius:10px; padding:10px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px;">
        <div>
          <div style="font-weight:700; font-size:13px;">${esc(r.name)} <span class="code-chip">${esc(r.role.toUpperCase())}</span></div>
          <div style="font-size:12px; color:var(--text-muted);">${esc(r.designation || "-")} ${r.department_id ? `• ${esc(deptName(r.department_id))}` : ""} • ID: ${esc(r.employee_id || "-")}</div>
          <div style="font-size:11px; color:var(--text-muted);">${esc(r.email)} • Status: <strong>${esc(r.approval_status.toUpperCase())}</strong></div>
        </div>
        ${
          r.approval_status === "pending"
            ? `<div style="display:flex; gap:6px;">
                 <button class="btn btn-success btn-sm reg-approve-btn" data-id="${r.id}">Approve</button>
                 <button class="btn btn-danger btn-sm reg-reject-btn" data-id="${r.id}">Reject</button>
               </div>`
            : `<span class="status-pill ${r.approval_status === "approved" ? "st-verified_closed" : "st-rework_required"}">${esc(r.approval_status)}</span>`
        }
      </div>
    `
        )
        .join("")
    : `<div style="color:var(--text-muted); font-size:13px;">No staff or verifier registrations yet.</div>`;

  regEl.querySelectorAll(".reg-approve-btn").forEach((b) => {
    b.onclick = () => decideRegistration(b.dataset.id, "approved");
  });
  regEl.querySelectorAll(".reg-reject-btn").forEach((b) => {
    b.onclick = () => decideRegistration(b.dataset.id, "rejected");
  });

  // Department staffing summary
  const sumEl = document.getElementById("adminDeptSummary");
  sumEl.innerHTML = state.deptSummary
    .map(
      (d) => `
      <div style="border:1px solid var(--border); border-radius:10px; padding:10px; display:flex; justify-content:space-between; align-items:center;">
        <div>
          <div style="font-weight:700; font-size:13px;">${esc(d.name)}</div>
          <div style="font-size:12px; color:var(--text-muted);">Total: ${d.total_staff} • Assigned: ${d.assigned_staff} • Vacant: ${d.vacant_staff}</div>
        </div>
        ${d.all_assigned ? `<span class="assigned-pill">ALL STAFF ASSIGNED</span>` : `<span class="vacant-pill">${d.vacant_staff} VACANT</span>`}
      </div>
    `
    )
    .join("");

  document.getElementById("protoCountChip").textContent = `${state.prototypes.length} prototypes`;

  const grid = document.getElementById("adminComplaintsGrid");
  grid.innerHTML = state.adminComplaints.length
    ? state.adminComplaints.map((c) => complaintCardHtml(c, { adminAssign: !state.adminShowSuppressed })).join("")
    : `<div class="card">No complaints in this view.</div>`;
  bindCardEvents(grid);
}

async function decideRegistration(userId, decision) {
  try {
    await apiFetch(`/api/admin/registrations/${userId}/decision`, {
      method: "POST",
      body: { decision },
    });
    showToast(`Registration ${decision}!`);
    await loadTabData("admin");
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderDepartmentPanel() {
  const roster = document.getElementById("deptRosterGrid");
  roster.innerHTML = state.deptStaff
    .map(
      (s) => `
      <div style="border:1px solid var(--border); border-radius:10px; padding:10px; background:var(--surface-alt);">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
          <strong style="font-size:13px;">${esc(s.name)}</strong>
          <span class="${s.availability_status === "vacant" ? "vacant-pill" : "assigned-pill"}">${esc(s.availability_status.toUpperCase())}</span>
        </div>
        <div style="font-size:12px; color:var(--text-muted); margin-top:2px;">${esc(s.designation)}</div>
        <div style="font-size:11px; color:var(--text-muted);">${esc(deptName(s.department_id))} • ID: ${esc(s.employee_id || "-")} • Active Tasks: ${s.active_task_count}</div>
      </div>
    `
    )
    .join("");

  const grid = document.getElementById("deptComplaintsGrid");
  grid.innerHTML = state.deptComplaints.length
    ? state.deptComplaints.map((c) => complaintCardHtml(c, { deptActions: true })).join("")
    : `<div class="card">No tasks matching this filter.</div>`;
  bindCardEvents(grid);
}

async function loadNotifications() {
  if (!state.user || !getToken()) return;
  try {
    const res = await apiFetch("/api/notifications");
    state.notifications = res.notifications || [];
    const unread = state.notifications.filter((n) => !n.is_read).length;
    const badge = document.getElementById("notifBadge");
    badge.textContent = unread;
    badge.classList.toggle("hidden", unread === 0);
  } catch {
    // ignore when offline
  }
}

function openNotificationsModal() {
  const body = document.getElementById("notifModalBody");
  body.innerHTML = state.notifications.length
    ? state.notifications
        .map(
          (n) => `
      <div style="border:1px solid var(--border); border-radius:10px; padding:10px; background:${n.is_read ? "#fff" : "#f0fdfa"};">
        <div style="display:flex; justify-content:space-between; gap:8px;">
          <strong style="font-size:13px;">${esc(n.title)}</strong>
          <span style="font-size:11px; color:var(--text-muted);">${esc(n.created_at_ist)}</span>
        </div>
        <div style="font-size:12px; color:var(--text-muted); margin-top:3px;">${esc(n.message)}</div>
        ${n.complaint_code ? `<button class="btn btn-secondary btn-sm notif-track-btn" data-code="${esc(n.complaint_code)}" style="margin-top:6px;">Open ${esc(n.complaint_code)}</button>` : ""}
      </div>
    `
        )
        .join("")
    : `<div style="color:var(--text-muted);">No notifications yet.</div>`;

  body.querySelectorAll(".notif-track-btn").forEach((b) => {
    b.onclick = () => {
      document.getElementById("notifModal").classList.remove("open");
      openComplaintByCode(b.dataset.code);
    };
  });
  document.getElementById("notifModal").classList.add("open");
}

function openAuthModal(presetRole = "citizen") {
  document.getElementById("authRole").value = presetRole;
  syncAuthFormVisibility();
  document.getElementById("authModal").classList.add("open");
}

function syncAuthFormVisibility() {
  const role = document.getElementById("authRole").value;
  const isReg = state.authMode === "register";
  document.getElementById("modeLoginBtn").className = isReg ? "btn btn-secondary" : "btn btn-primary";
  document.getElementById("modeRegisterBtn").className = isReg ? "btn btn-primary" : "btn btn-secondary";
  document.getElementById("registerExtraFields").classList.toggle("hidden", !isReg);
  document.getElementById("staffExtraFields").classList.toggle("hidden", !(isReg && (role === "department" || role === "verifier")));
  document.getElementById("authDept").parentElement.classList.toggle("hidden", role !== "department");
  document.getElementById("adminSetupGroup").classList.toggle("hidden", !(isReg && role === "admin"));
  document.getElementById("authSubmitBtn").textContent = isReg ? "Register Account" : "Sign In";
}

async function refreshDashboardData() {
  try {
    const [health, meta, analytics] = await Promise.all([
      apiFetch("/api/health"),
      apiFetch("/api/meta"),
      apiFetch("/api/analytics"),
    ]);
    state.meta = meta;
    state.analytics = analytics;
    document.getElementById("aiModeChip").textContent =
      health.ai_mode === "gemini_vision_zero_shot" ? "Gemini Zero-Shot + One-Shot" : "Offline Zero-Shot + One-Shot AI";
    populateSelectOptions();
    renderStats();
    drawMap();
  } catch {
    // Offline fallback: keep cached metadata
  }
  await loadNotifications();
  await loadTabData(state.activeTab);
}

function extractReadableFromElement(rootEl) {
  if (!rootEl) return "";
  const parts = [];
  const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent) return NodeFilter.FILTER_REJECT;
      const tag = parent.tagName;
      if (tag === "SCRIPT" || tag === "STYLE" || tag === "OPTION" || tag === "BUTTON") {
        return NodeFilter.FILTER_REJECT;
      }
      if (parent.closest(".hidden") || parent.closest("button")) {
        return NodeFilter.FILTER_REJECT;
      }
      const style = window.getComputedStyle(parent);
      if (style.display === "none" || style.visibility === "hidden") {
        return NodeFilter.FILTER_REJECT;
      }
      const txt = (node.nodeValue || "").trim();
      return txt ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });

  let cur;
  while ((cur = walker.nextNode())) {
    const tVal = cur.nodeValue.replace(/\s+/g, " ").trim();
    if (tVal && tVal !== "✕") {
      parts.push(tVal);
    }
  }
  return parts.join(". ");
}

function collectVisibleReadableText() {
  // If any modal is open, read all visible contents inside that modal
  const openModal = document.querySelector(".modal-backdrop.open .modal");
  if (openModal) {
    return extractReadableFromElement(openModal);
  }
  // Otherwise read Hero + Session Banner + KPI stats + entire active tab panel
  const sections = [
    document.querySelector(".hero"),
    document.getElementById("sessionBanner"),
    document.querySelector("main > section.grid-4"),
    document.querySelector(`.tab-panel:not(.hidden)`),
  ];
  return sections
    .map((sec) => extractReadableFromElement(sec))
    .filter(Boolean)
    .join(". ");
}

function setupEventListeners() {
  // Language switcher (English, Kannada, Hindi)
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.onclick = () => {
      stopSpeaking();
      setLang(btn.dataset.lang);
      applyTranslations();
      loadTabData(state.activeTab);
    };
  });

  // Global Read Aloud — reads ALL displayed visible contents on the current view or open modal
  document.getElementById("globalReadBtn").onclick = () => {
    const text = collectVisibleReadableText();
    speakText(text);
  };

  document.getElementById("detailReadBtn").onclick = () => {
    const bodyEl = document.getElementById("detailModalBody");
    const titleEl = document.getElementById("detailModalTitle");
    const fullText = extractReadableFromElement(titleEl) + ". " + extractReadableFromElement(bodyEl);
    speakText(fullText);
  };

  // Track by ID
  document.getElementById("trackBtn").onclick = () => openComplaintByCode(document.getElementById("trackCodeInput").value);
  document.getElementById("trackCodeInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") openComplaintByCode(e.target.value);
  });

  // Tabs
  document.querySelectorAll(".role-tab").forEach((btn) => {
    btn.onclick = () => switchTab(btn.dataset.tab);
  });

  // Public filters
  document.getElementById("publicSearchInput").oninput = () => loadTabData("public");
  document.getElementById("publicStatusFilter").onchange = () => loadTabData("public");

  // Map click -> open pin or set GPS if in citizen tab
  const mapCanvas = document.getElementById("bengaluruMapCanvas");
  mapCanvas.onclick = (ev) => {
    const rect = mapCanvas.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const y = ev.clientY - rect.top;
    for (const target of state.mapHitTargets) {
      if (Math.hypot(x - target.x, y - target.y) <= target.r) {
        openComplaintByCode(target.pin.complaint_code);
        return;
      }
    }
    const coords = canvasToLatLng(x, y, mapCanvas.width, mapCanvas.height);
    state.selectedGps = { ...coords, accuracy_m: 25, source: "offline_map_pin" };
    document.getElementById("repLat").value = coords.lat;
    document.getElementById("repLng").value = coords.lng;
    document.getElementById("repWard").value = findNearestWard(coords.lat, coords.lng, state.meta.wards);
    drawMap();
  };

  // Auth modal
  document.getElementById("authActionBtn").onclick = () => {
    if (state.user && getToken()) logout();
    else openAuthModal("citizen");
  };
  document.getElementById("closeAuthModalBtn").onclick = () => document.getElementById("authModal").classList.remove("open");
  document.getElementById("closeDetailModalBtn").onclick = () => document.getElementById("detailModal").classList.remove("open");
  document.getElementById("notifBtn").onclick = openNotificationsModal;
  document.getElementById("closeNotifModalBtn").onclick = () => document.getElementById("notifModal").classList.remove("open");
  document.getElementById("markAllReadBtn").onclick = async () => {
    await apiFetch("/api/notifications/read", { method: "POST", body: {} });
    await loadNotifications();
    openNotificationsModal();
  };

  document.getElementById("modeLoginBtn").onclick = () => {
    state.authMode = "login";
    syncAuthFormVisibility();
  };
  document.getElementById("modeRegisterBtn").onclick = () => {
    state.authMode = "register";
    syncAuthFormVisibility();
  };
  document.getElementById("authRole").onchange = syncAuthFormVisibility;

  document.querySelectorAll(".demo-fill").forEach((btn) => {
    btn.onclick = () => {
      state.authMode = "login";
      syncAuthFormVisibility();
      document.getElementById("authRole").value = btn.dataset.role;
      document.getElementById("authEmail").value = btn.dataset.email;
      document.getElementById("authPassword").value = btn.dataset.pass;
    };
  });

  document.getElementById("authForm").onsubmit = async (e) => {
    e.preventDefault();
    const role = document.getElementById("authRole").value;
    const email = document.getElementById("authEmail").value.trim();
    const password = document.getElementById("authPassword").value;
    try {
      if (state.authMode === "login") {
        const res = await apiFetch("/api/auth/login", { method: "POST", body: { role, email, password } });
        saveSession(res.token, res.user);
        state.user = res.user;
        document.getElementById("authModal").classList.remove("open");
        updateAuthHeader();
        renderAllRoleGates();
        showToast(`Welcome, ${res.user.name}!`);
        switchTab(res.user.role);
        await loadNotifications();
      } else {
        const body = {
          role,
          name: document.getElementById("authName").value.trim(),
          phone: document.getElementById("authPhone").value.trim(),
          ward: document.getElementById("authWard").value,
          department_id: document.getElementById("authDept").value,
          designation: document.getElementById("authDesig").value.trim(),
          employee_id: document.getElementById("authEmpId").value.trim(),
          setup_code: document.getElementById("authSetupCode").value.trim(),
          email,
          password,
        };
        const res = await apiFetch("/api/auth/register", { method: "POST", body });
        if (res.pending_approval) {
          showToast(res.message);
          state.authMode = "login";
          syncAuthFormVisibility();
        } else {
          saveSession(res.token, res.user);
          state.user = res.user;
          document.getElementById("authModal").classList.remove("open");
          updateAuthHeader();
          renderAllRoleGates();
          showToast(`Registered & signed in as ${res.user.name}!`);
          switchTab(res.user.role || "citizen");
        }
      }
    } catch (err) {
      showToast(err.message, true);
    }
  };

  // Citizen GPS + Photo Preview + Submit
  document.getElementById("repWard").onchange = (e) => {
    const w = state.meta.wards.find((x) => x.name === e.target.value);
    if (w) {
      state.selectedGps = { lat: w.lat, lng: w.lng, accuracy_m: 35, source: "ward_center_fallback" };
      document.getElementById("repLat").value = w.lat;
      document.getElementById("repLng").value = w.lng;
      document.getElementById("gpsMetaInfo").textContent = `Ward center selected (${w.lat}, ${w.lng}). Click Capture Exact GPS for live device coordinates.`;
    }
  };

  document.getElementById("captureGpsBtn").onclick = async () => {
    const infoEl = document.getElementById("gpsMetaInfo");
    infoEl.textContent = "Acquiring high-accuracy GPS signal...";
    try {
      const gps = await captureBrowserGPS();
      state.selectedGps = gps;
      document.getElementById("repLat").value = gps.lat;
      document.getElementById("repLng").value = gps.lng;
      document.getElementById("repWard").value = findNearestWard(gps.lat, gps.lng, state.meta.wards);
      infoEl.textContent = `Exact GPS locked: ${gps.lat}, ${gps.lng} (±${gps.accuracy_m}m)`;
    } catch {
      const ward = state.meta.wards.find((w) => w.name === document.getElementById("repWard").value) || state.meta.wards[0];
      if (ward) {
        state.selectedGps = { lat: ward.lat, lng: ward.lng, accuracy_m: 40, source: "ward_center_fallback" };
        document.getElementById("repLat").value = ward.lat;
        document.getElementById("repLng").value = ward.lng;
        infoEl.textContent = `Browser GPS denied/unavailable — using ${ward.name} coordinates (${ward.lat}, ${ward.lng}).`;
      }
    }
  };

  document.getElementById("repPhoto").onchange = async (e) => {
    const file = e.target.files && e.target.files[0];
    const prev = document.getElementById("repPreviewImg");
    if (!file) {
      prev.classList.add("hidden");
      return;
    }
    prev.src = URL.createObjectURL(file);
    prev.classList.remove("hidden");

    const exifGps = await extractExifGpsFromFile(file);
    if (exifGps) {
      state.selectedGps = { ...exifGps, accuracy_m: 10 };
      document.getElementById("repLat").value = exifGps.lat;
      document.getElementById("repLng").value = exifGps.lng;
      document.getElementById("repWard").value = findNearestWard(exifGps.lat, exifGps.lng, state.meta.wards);
      document.getElementById("gpsMetaInfo").textContent = `Extracted Photo EXIF GPS: ${exifGps.lat}, ${exifGps.lng}`;
    }
  };

  document.getElementById("reportForm").onsubmit = async (e) => {
    e.preventDefault();
    const file = document.getElementById("repPhoto").files[0];
    if (!file) {
      showToast("Please capture or upload a hazard photo.", true);
      return;
    }
    const btn = document.getElementById("submitReportBtn");
    btn.disabled = true;
    const verdictBox = document.getElementById("aiVerdictBanner");
    verdictBox.classList.add("hidden");

    try {
      const imgPayload = await prepareImagePayload(file);
      const payload = {
        category: document.getElementById("repCategory").value,
        ward: document.getElementById("repWard").value,
        title: document.getElementById("repTitle").value.trim(),
        description: document.getElementById("repDesc").value.trim(),
        street_address: document.getElementById("repStreet").value.trim(),
        gps_lat: Number(document.getElementById("repLat").value),
        gps_lng: Number(document.getElementById("repLng").value),
        gps_accuracy_m: state.selectedGps.accuracy_m || 20,
        gps_source: state.selectedGps.source || "manual_or_gps",
        ...imgPayload,
      };

      if (!navigator.onLine) {
        await enqueueOfflineComplaint(payload);
        await refreshOfflineQueueBadge();
        showToast("Offline: Complaint saved to local IndexedDB queue. Will auto-sync when online!");
        document.getElementById("reportForm").reset();
        document.getElementById("repPreviewImg").classList.add("hidden");
        return;
      }

      const res = await apiFetch("/api/complaints", { method: "POST", body: payload });
      verdictBox.classList.remove("hidden");
      if (res.accepted) {
        verdictBox.className = "ai-box pass";
        verdictBox.innerHTML = `
          <strong>✅ AI Verified &amp; Complaint Registered!</strong><br/>
          Unique Complaint ID: <span class="code-chip">${esc(res.complaint.complaint_code)}</span><br/>
          ${esc(res.ai_result.reason)}<br/>
          <small>Timestamp: ${esc(res.complaint.uploaded_at_ist)} • GPS: ${res.complaint.gps_lat}, ${res.complaint.gps_lng}</small>
        `;
        document.getElementById("reportForm").reset();
        document.getElementById("repPreviewImg").classList.add("hidden");
        showToast(`Complaint ${res.complaint.complaint_code} registered!`);
      } else {
        verdictBox.className = "ai-box fail";
        verdictBox.innerHTML = `
          <strong>⛔ AI Suppressed Invalid / False Submission (${esc(res.complaint.complaint_code)})</strong><br/>
          ${esc(res.ai_result.reason)}
        `;
        showToast("AI suppressed non-hazard / false photo.", true);
      }
      await refreshDashboardData();
    } catch (err) {
      if (!navigator.onLine || err.message.includes("Failed to fetch")) {
        showToast("Connection lost — saving to offline queue...", true);
      } else {
        showToast(err.message, true);
      }
    } finally {
      btn.disabled = false;
    }
  };

  // Toggle suppressed views
  document.getElementById("toggleSuppressedCitizenBtn").onclick = () => {
    state.citizenShowSuppressed = !state.citizenShowSuppressed;
    document.getElementById("toggleSuppressedCitizenBtn").textContent = state.citizenShowSuppressed ? "Show My Active" : "Show Suppressed";
    loadTabData("citizen");
  };
  document.getElementById("adminViewVerifiedBtn").onclick = () => {
    state.adminShowSuppressed = false;
    loadTabData("admin");
  };
  document.getElementById("adminViewSuppressedBtn").onclick = () => {
    state.adminShowSuppressed = true;
    loadTabData("admin");
  };

  // One-Shot AI Trainer
  document.getElementById("oneShotForm").onsubmit = async (e) => {
    e.preventDefault();
    const file = document.getElementById("protoPhoto").files[0];
    if (!file) return;
    try {
      const img = await prepareImagePayload(file);
      await apiFetch("/api/ai/prototypes", {
        method: "POST",
        body: {
          label: document.getElementById("protoLabel").value,
          description: document.getElementById("protoDesc").value.trim(),
          is_hazard: true,
          ...img,
        },
      });
      showToast("Added new One-Shot reference prototype to AI model!");
      document.getElementById("oneShotForm").reset();
      await loadTabData("admin");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  // Department filters
  document.getElementById("deptFilterSelect").onchange = () => loadTabData("department");
  document.getElementById("deptAllTasksBtn").onclick = () => {
    state.deptOnlyMine = false;
    loadTabData("department");
  };
  document.getElementById("deptMyTasksBtn").onclick = () => {
    state.deptOnlyMine = true;
    loadTabData("department");
  };

  // Offline / Online listeners & Sync button
  document.getElementById("syncQueueBtn").onclick = syncOfflineReports;
  window.addEventListener("online", () => {
    updateNetworkPill();
    syncOfflineReports();
  });
  window.addEventListener("offline", updateNetworkPill);
  window.addEventListener("resize", drawMap);
}

function startLiveClock() {
  const tick = () => {
    const el = document.getElementById("liveClockChip");
    if (el) {
      el.textContent = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) + " IST";
    }
  };
  tick();
  setInterval(tick, 1000);
}

async function boot() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  setupEventListeners();
  applyTranslations();
  renderAllRoleGates();
  startLiveClock();
  await refreshOfflineQueueBadge();
  await refreshDashboardData();

  // Set default GPS fields to first ward
  if (state.meta.wards.length) {
    const w = state.meta.wards[0];
    document.getElementById("repLat").value = w.lat;
    document.getElementById("repLng").value = w.lng;
    document.getElementById("gpsMetaInfo").textContent = `Default ward coordinates (${w.lat}, ${w.lng}). Click Capture Exact GPS for live position.`;
  }
}

boot();
