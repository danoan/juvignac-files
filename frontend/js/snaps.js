const urlParams = new URLSearchParams(window.location.search);
const PRESELECT_DOC_ID = urlParams.get("doc_id");

let allSnaps = [];
let allDocuments = [];
let openSnapId = null;
const pollingIntervals = {};

async function init() {
  try {
    [allSnaps, allDocuments] = await Promise.all([
      api.snaps.list(),
      api.documents.list(),
    ]);
    renderSnaps();
    for (const snap of allSnaps) {
      if (snap.status === "pending" || snap.status === "running") {
        startPolling(snap.id);
      }
    }
    if (PRESELECT_DOC_ID) openNewSnapModal(PRESELECT_DOC_ID);
  } catch (e) {
    toast(e.message, "error");
  }
}

// ---- Render ----

function renderSnaps() {
  const container = document.getElementById("snaps-content");
  if (allSnaps.length === 0) {
    container.innerHTML = `<div class="empty"><p>No snaps yet. Click <strong>+ New Snap</strong> to create one.</p></div>`;
    return;
  }

  // Group by document_id
  const groups = {};
  for (const snap of allSnaps) {
    if (!groups[snap.document_id]) groups[snap.document_id] = [];
    groups[snap.document_id].push(snap);
  }

  // Sort groups by document name
  const sortedDocIds = Object.keys(groups).sort((a, b) => {
    const na = groups[a][0].document_name || "";
    const nb = groups[b][0].document_name || "";
    return na.localeCompare(nb);
  });

  container.innerHTML = "";
  for (const docId of sortedDocIds) {
    const snaps = groups[docId];
    const docName = snaps[0].document_name || "Unknown document";

    const section = document.createElement("div");
    section.className = "snap-group";
    section.innerHTML = `
      <div class="snap-group-title">
        <span>${escHtml(docName)}</span>
        <span class="board-col-count">${snaps.length}</span>
      </div>
      <div class="snap-cards"></div>`;

    const cardsEl = section.querySelector(".snap-cards");
    for (const snap of snaps) {
      cardsEl.appendChild(buildSnapCard(snap));
    }
    container.appendChild(section);
  }
}

function buildSnapCard(snap) {
  const card = document.createElement("div");
  card.className = "snap-card";
  card.id = "snap-" + snap.id;

  const isRunning = snap.status === "pending" || snap.status === "running";
  const statusBadge = statusToBadge(snap.status);
  const date = new Date(snap.created_at).toLocaleDateString();
  const titleHtml = isRunning
    ? `<span class="spinner" style="vertical-align:middle;"></span> <span style="color:var(--text-muted);font-size:13px;">Processing…</span>`
    : `<span class="snap-card-title">${escHtml(snap.title || "Untitled")}</span>`;

  card.innerHTML = `
    <div class="snap-card-header">
      ${titleHtml}
      ${statusBadge}
    </div>
    <div class="snap-card-instructions">${escHtml(snap.instructions)}</div>
    <div class="snap-card-date">${date}</div>`;

  if (!isRunning) {
    card.style.cursor = "pointer";
    card.addEventListener("click", () => openSnapDetail(snap.id));
  }

  return card;
}

function updateSnapCard(snap) {
  const existing = document.getElementById("snap-" + snap.id);
  if (!existing) { renderSnaps(); return; }
  const updated = buildSnapCard(snap);
  existing.replaceWith(updated);
}

function statusToBadge(status) {
  const map = { pending: "badge-gray", running: "badge-blue", done: "badge-green", error: "badge-red" };
  return `<span class="badge ${map[status] || "badge-gray"}">${status}</span>`;
}

// ---- Polling ----

function startPolling(snapId) {
  if (pollingIntervals[snapId]) return;
  pollingIntervals[snapId] = setInterval(async () => {
    try {
      const snap = await api.snaps.get(snapId);
      allSnaps = allSnaps.map(s => s.id === snapId ? snap : s);
      updateSnapCard(snap);
      if (snap.status === "done" || snap.status === "error") {
        clearInterval(pollingIntervals[snapId]);
        delete pollingIntervals[snapId];
        if (snap.status === "error") toast(`Snap failed: ${snap.content}`, "error");
      }
    } catch {
      clearInterval(pollingIntervals[snapId]);
      delete pollingIntervals[snapId];
    }
  }, 2000);
}

// ---- New snap modal ----

function openNewSnapModal(preselectDocId) {
  const select = document.getElementById("snap-doc-select");
  select.innerHTML = allDocuments.map(d =>
    `<option value="${d.id}"${d.id === preselectDocId ? " selected" : ""}>${escHtml(d.name)}</option>`
  ).join("");
  document.getElementById("snap-instructions-input").value = "";
  document.getElementById("snap-modal-backdrop").style.display = "flex";
  document.getElementById("snap-instructions-input").focus();
}

function closeNewSnapModal() {
  document.getElementById("snap-modal-backdrop").style.display = "none";
  document.getElementById("new-snap-form").reset();
}

async function submitNewSnap(e) {
  e.preventDefault();
  const document_id = document.getElementById("snap-doc-select").value;
  const instructions = document.getElementById("snap-instructions-input").value.trim();
  if (!document_id || !instructions) return;

  const submitBtn = e.target.querySelector("[type=submit]");
  submitBtn.disabled = true;
  try {
    const snap = await api.snaps.create({ document_id, instructions });
    allSnaps.unshift(snap);
    closeNewSnapModal();
    toast("Snap started");
    renderSnaps();
    startPolling(snap.id);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    submitBtn.disabled = false;
  }
}

// ---- Snap detail modal ----

function openSnapDetail(snapId) {
  openSnapId = snapId;
  renderSnapDetail();
  document.getElementById("snap-detail-backdrop").style.display = "flex";
}

function closeSnapDetail() {
  document.getElementById("snap-detail-backdrop").style.display = "none";
  openSnapId = null;
}

function renderSnapDetail() {
  const snap = allSnaps.find(s => s.id === openSnapId);
  if (!snap) return;

  // Title area with inline edit
  const titleArea = document.getElementById("snap-detail-title-area");
  titleArea.innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;">
      <h3 id="sd-title-text" style="font-size:16px;font-weight:600;margin:0;">${escHtml(snap.title || "Untitled")}</h3>
      <button class="btn btn-ghost" id="sd-edit-btn" style="font-size:11px;padding:2px 6px;" title="Edit title">Edit</button>
    </div>`;

  document.getElementById("sd-edit-btn").addEventListener("click", () => startTitleEdit(snap));

  // Instructions
  document.getElementById("snap-detail-instructions").innerHTML =
    `<div class="snap-instructions-label">Instructions</div>
     <p style="white-space:pre-wrap;color:var(--text-muted);font-size:13px;">${escHtml(snap.instructions)}</p>`;

  // Content
  const contentEl = document.getElementById("snap-detail-content");
  if (snap.status === "pending" || snap.status === "running") {
    contentEl.innerHTML = `<div style="padding:20px 0;text-align:center;"><span class="spinner"></span> Processing…</div>`;
  } else if (snap.status === "error") {
    contentEl.innerHTML = `<p style="color:var(--red);">Error: ${escHtml(snap.content || "")}</p>`;
  } else {
    contentEl.innerHTML = `<p style="white-space:pre-wrap;line-height:1.7;">${escHtml(snap.content || "")}</p>`;
  }

  // Meta
  document.getElementById("snap-detail-meta").innerHTML =
    `<span style="font-size:12px;color:var(--text-muted);">
       ${escHtml(snap.document_name || "")} · Created ${new Date(snap.created_at).toLocaleString()}
     </span>`;

  // Delete button
  const deleteBtn = document.getElementById("snap-detail-delete");
  deleteBtn.onclick = () => deleteSnap(snap.id);
}

function startTitleEdit(snap) {
  const titleArea = document.getElementById("snap-detail-title-area");
  titleArea.innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;flex:1;">
      <input id="sd-title-input" type="text" value="${escHtml(snap.title || "")}" style="font-size:15px;font-weight:600;flex:1;">
      <button class="btn btn-primary" id="sd-save-btn" style="font-size:12px;padding:4px 10px;">Save</button>
      <button class="btn btn-outline" id="sd-cancel-btn" style="font-size:12px;padding:4px 10px;">Cancel</button>
    </div>`;

  const input = document.getElementById("sd-title-input");
  input.focus();
  input.select();

  document.getElementById("sd-save-btn").addEventListener("click", () => saveTitle(snap.id, input.value.trim()));
  document.getElementById("sd-cancel-btn").addEventListener("click", () => renderSnapDetail());
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); saveTitle(snap.id, input.value.trim()); }
    if (e.key === "Escape") renderSnapDetail();
  });
}

async function saveTitle(snapId, newTitle) {
  if (!newTitle) return;
  try {
    const updated = await api.snaps.update(snapId, { title: newTitle });
    allSnaps = allSnaps.map(s => s.id === snapId ? updated : s);
    renderSnapDetail();
    updateSnapCard(updated);
    toast("Title updated");
  } catch (err) {
    toast(err.message, "error");
  }
}

async function deleteSnap(snapId) {
  if (!confirm("Delete this snap?")) return;
  try {
    await api.snaps.delete(snapId);
    allSnaps = allSnaps.filter(s => s.id !== snapId);
    closeSnapDetail();
    renderSnaps();
    toast("Snap deleted");
  } catch (err) {
    toast(err.message, "error");
  }
}

// ---- Helpers ----

function escHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("new-snap-btn").addEventListener("click", () => openNewSnapModal(null));
  document.getElementById("snap-modal-cancel").addEventListener("click", closeNewSnapModal);
  document.getElementById("new-snap-form").addEventListener("submit", submitNewSnap);
  document.getElementById("snap-modal-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeNewSnapModal();
  });
  document.getElementById("snap-detail-close").addEventListener("click", closeSnapDetail);
  document.getElementById("snap-detail-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeSnapDetail();
  });
  init();
});
