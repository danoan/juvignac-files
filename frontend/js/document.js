const params = new URLSearchParams(window.location.search);
const DOC_ID = params.get("id");

let templates = [];
let pollInterval = null;

async function init() {
  if (!DOC_ID) { window.location.href = "/"; return; }

  const [doc, tmpls] = await Promise.all([
    api.documents.get(DOC_ID),
    api.templates.list(),
  ]);

  templates = tmpls;

  // Breadcrumb + title
  document.title = doc.name + " — Juvignac";
  document.getElementById("doc-title").textContent = doc.name;
  document.getElementById("doc-link").href = doc.drive_url;
  document.getElementById("snap-it-btn").addEventListener("click", () => {
    window.location.href = `/snaps.html?doc_id=${DOC_ID}`;
  });

  // Drive preview iframe
  const previewUrl = `https://drive.google.com/file/d/${doc.drive_file_id}/preview`;
  document.getElementById("preview-frame").src = previewUrl;

  // Analysis buttons
  renderAnalysisButtons();

  // Load existing analyses
  await loadAnalyses();
}

function renderAnalysisButtons() {
  const container = document.getElementById("analysis-actions");
  container.innerHTML = "";
  for (const t of templates) {
    const btn = document.createElement("button");
    btn.className = "btn btn-outline";
    btn.textContent = t.name;
    btn.addEventListener("click", () => runAnalysis(t.id, btn));
    container.appendChild(btn);
  }
}

async function runAnalysis(templateId, btn) {
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Running…';
  try {
    const analysis = await api.analyses.trigger(DOC_ID, templateId);
    toast("Analysis started");
    prependAnalysisItem(analysis);
    startPolling(analysis.id);
  } catch (e) {
    toast(e.message, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = templates.find(t => t.id === templateId)?.name || "Run";
  }
}

async function loadAnalyses() {
  const list = document.getElementById("analysis-list");
  list.innerHTML = '<div class="empty"><span class="spinner"></span></div>';
  try {
    const analyses = await api.analyses.list(DOC_ID);
    list.innerHTML = "";
    if (analyses.length === 0) {
      list.innerHTML = '<div class="empty"><p>No analyses yet. Run one above.</p></div>';
      return;
    }
    for (const a of analyses) {
      prependAnalysisItem(a, false);
      if (a.status === "running" || a.status === "pending") {
        startPolling(a.id);
      }
    }
  } catch (e) {
    list.innerHTML = `<div class="empty"><p>${e.message}</p></div>`;
  }
}

function prependAnalysisItem(analysis, prepend = true) {
  const list = document.getElementById("analysis-list");
  const emptyEl = list.querySelector(".empty");
  if (emptyEl) emptyEl.remove();

  const existing = document.getElementById("analysis-" + analysis.id);
  if (existing) { updateAnalysisItem(existing, analysis); return; }

  const item = document.createElement("div");
  item.className = "analysis-item";
  item.id = "analysis-" + analysis.id;
  item.innerHTML = buildAnalysisItemHtml(analysis);
  attachAnalysisItemEvents(item, analysis);

  if (prepend) {
    list.prepend(item);
  } else {
    list.appendChild(item);
  }
}

function buildAnalysisItemHtml(analysis) {
  const statusBadge = statusToBadge(analysis.status);
  const date = new Date(analysis.created_at).toLocaleString();
  const createTasksBtn = (analysis.status === "done" && analysis.template_name === "Action Points")
    ? `<button class="btn btn-outline" style="font-size:11px;padding:3px 8px;" data-create-tasks="${analysis.id}">+ Create tasks</button>`
    : "";
  const canDelete = analysis.status !== "running";
  const deleteBtn = canDelete
    ? `<button class="btn btn-ghost" style="font-size:11px;padding:3px 6px;color:var(--text-muted);" data-delete-analysis="${analysis.id}" title="Delete analysis">✕</button>`
    : "";
  return `
    <div class="analysis-item-header">
      <span style="font-weight:500;font-size:13px;">${escHtml(analysis.template_name || "Analysis")}</span>
      <span style="display:flex;gap:8px;align-items:center;flex-shrink:0;">
        ${createTasksBtn}
        ${statusBadge}
        <span style="font-size:11px;color:var(--text-muted)">${date}</span>
        ${deleteBtn}
      </span>
    </div>`;
}

function attachAnalysisItemEvents(el, analysis) {
  el.querySelector(".analysis-item-header").addEventListener("click", (e) => {
    if (e.target.closest("[data-create-tasks]")) return;
    openAnalysisModal(analysis);
  });
  const createBtn = el.querySelector("[data-create-tasks]");
  if (createBtn) {
    createBtn.addEventListener("click", async () => {
      createBtn.disabled = true;
      createBtn.textContent = "Creating…";
      try {
        const result = await api.analyses.createTasks(createBtn.dataset.createTasks);
        toast(`${result.created} task(s) created`, "success");
        createBtn.remove();
      } catch (e) {
        toast(e.message, "error");
        createBtn.disabled = false;
        createBtn.textContent = "+ Create tasks";
      }
    });
  }
  const deleteBtn = el.querySelector("[data-delete-analysis]");
  if (deleteBtn) {
    deleteBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      if (!confirm("Delete this analysis? Any tasks created from it will be kept.")) return;
      deleteBtn.disabled = true;
      try {
        await api.analyses.delete(deleteBtn.dataset.deleteAnalysis);
        el.remove();
        toast("Analysis deleted");
      } catch (err) {
        toast(err.message, "error");
        deleteBtn.disabled = false;
      }
    });
  }
}

function updateAnalysisItem(el, analysis) {
  el.innerHTML = buildAnalysisItemHtml(analysis);
  attachAnalysisItemEvents(el, analysis);
}

function statusToBadge(status) {
  const map = {
    pending: "badge-gray",
    running: "badge-blue",
    done: "badge-green",
    error: "badge-red",
  };
  return `<span class="badge ${map[status] || "badge-gray"}">${status}</span>`;
}

function startPolling(analysisId) {
  const interval = setInterval(async () => {
    try {
      const a = await api.analyses.get(analysisId);
      const el = document.getElementById("analysis-" + analysisId);
      if (el) updateAnalysisItem(el, a);
      if (a.status === "done" || a.status === "error") {
        clearInterval(interval);
      }
    } catch {
      clearInterval(interval);
    }
  }, 2000);
}

// ---- Analysis modal: JSON tree renderer ----

const JSON_STRING_CLAMP = 240;

function renderJsonTree(value) {
  return `<div class="json-view">${renderJsonEntries(value)}</div>`;
}

function renderJsonEntries(value) {
  if (Array.isArray(value)) {
    if (value.length === 0) return `<div class="json-empty">Empty list</div>`;
    return value.map((v, i) => renderJsonRow(String(i), v, true)).join("");
  }
  if (value !== null && typeof value === "object") {
    const keys = Object.keys(value);
    if (keys.length === 0) return `<div class="json-empty">Empty object</div>`;
    return keys.map((k) => renderJsonRow(k, value[k], false)).join("");
  }
  return `<div class="json-row"><div class="json-row-head">${renderJsonValue(value)}</div></div>`;
}

function renderJsonRow(key, value, isArrayItem) {
  const keyClass = isArrayItem ? "json-index" : "json-key";
  const keyLabel = isArrayItem ? escHtml(key) : `"${escHtml(key)}"`;
  const isContainer = value !== null && typeof value === "object";
  const isLongString = typeof value === "string" &&
    (value.length > JSON_STRING_CLAMP || value.includes("\n"));

  if (isContainer) {
    const count = Array.isArray(value) ? value.length : Object.keys(value).length;
    const noun = Array.isArray(value) ? "item" : "key";
    const summary = count === 0 ? "empty" : `${count} ${noun}${count === 1 ? "" : "s"}`;
    return `
      <div class="json-row">
        <div class="json-row-head">
          <button type="button" class="json-toggle" aria-expanded="true">▾</button>
          <span class="${keyClass}">${keyLabel}</span><span class="json-colon">:</span>
          <span class="json-summary">${summary}</span>
        </div>
        <div class="json-children">${renderJsonEntries(value)}</div>
      </div>`;
  }

  if (isLongString) {
    return `
      <div class="json-row">
        <div class="json-row-head">
          <span class="${keyClass}">${keyLabel}</span><span class="json-colon">:</span>
        </div>
        <div class="json-children">${renderJsonStringBlock(value)}</div>
      </div>`;
  }

  return `
    <div class="json-row">
      <div class="json-row-head">
        <span class="${keyClass}">${keyLabel}</span><span class="json-colon">:</span>
        ${renderJsonValue(value)}
      </div>
    </div>`;
}

function renderJsonValue(value) {
  if (value === null) return `<span class="json-value json-null">null</span>`;
  if (typeof value === "string") return `<span class="json-value json-string">"${escHtml(value)}"</span>`;
  if (typeof value === "number") return `<span class="json-value json-number">${value}</span>`;
  if (typeof value === "boolean") return `<span class="json-value json-bool">${value}</span>`;
  return `<span class="json-value">${escHtml(String(value))}</span>`;
}

function renderJsonStringBlock(str) {
  const escaped = escHtml(str).replace(/\n/g, "<br>");
  return `
    <div class="json-string-block">
      <div class="json-string-text">"${escaped}"</div>
      <button type="button" class="json-string-toggle">Show more</button>
    </div>`;
}

function onJsonTreeClick(e) {
  const toggleBtn = e.target.closest(".json-toggle");
  if (toggleBtn) {
    const row = toggleBtn.closest(".json-row");
    const expanded = !row.classList.toggle("json-collapsed");
    toggleBtn.setAttribute("aria-expanded", String(expanded));
    toggleBtn.textContent = expanded ? "▾" : "▸";
    return;
  }

  const stringToggle = e.target.closest(".json-string-toggle");
  if (stringToggle) {
    const block = stringToggle.closest(".json-string-block");
    const expanded = block.classList.toggle("expanded");
    stringToggle.textContent = expanded ? "Show less" : "Show more";
  }
}

function openAnalysisModal(analysis) {
  document.getElementById("analysis-modal-title").textContent =
    analysis.template_name || "Analysis";
  document.getElementById("analysis-modal-meta").textContent =
    new Date(analysis.created_at).toLocaleString() + " · " + analysis.status;

  const body = document.getElementById("analysis-modal-body");

  if (analysis.status === "pending" || analysis.status === "running") {
    body.innerHTML = '<span class="spinner"></span> Running…';
  } else if (analysis.status === "error") {
    body.innerHTML = `<span style="color:var(--red)">Error: ${escHtml(analysis.content || "")}</span>`;
  } else if (!analysis.content) {
    body.innerHTML = "No content.";
  } else {
    try {
      const data = JSON.parse(analysis.content);
      body.innerHTML = renderJsonTree(data);
    } catch {
      body.innerHTML = `<p style="white-space:pre-wrap">${escHtml(analysis.content)}</p>`;
    }
  }

  document.getElementById("analysis-modal-backdrop").style.display = "flex";
}

function closeAnalysisModal() {
  document.getElementById("analysis-modal-backdrop").style.display = "none";
}

function escHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", () => {
  init();
  document.getElementById("analysis-modal-close").addEventListener("click", closeAnalysisModal);
  document.getElementById("analysis-modal-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeAnalysisModal();
  });
  document.getElementById("analysis-modal-body").addEventListener("click", onJsonTreeClick);
});
