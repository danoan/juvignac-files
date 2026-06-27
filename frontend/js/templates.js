let allTemplates = [];
let selectedTemplateId = null;

async function init() {
  await loadTemplates();
}

async function loadTemplates() {
  try {
    allTemplates = await api.templates.list();
    renderList();
    if (allTemplates.length > 0) {
      selectTemplate(allTemplates[0].id);
    }
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderList() {
  const list = document.getElementById("template-list");
  list.innerHTML = "";
  for (const t of allTemplates) {
    const row = document.createElement("div");
    row.className = "template-row" + (t.id === selectedTemplateId ? " selected" : "");
    row.innerHTML = `
      <span class="template-name">${escHtml(t.name)}</span>
      ${t.is_builtin ? '<span class="lock" title="Built-in">🔒</span>' : ""}`;
    row.addEventListener("click", () => selectTemplate(t.id));
    list.appendChild(row);
  }
}

async function selectTemplate(id) {
  selectedTemplateId = id;
  renderList();
  const t = await api.templates.get(id);
  renderDetail(t);
}

function renderDetail(t) {
  const detail = document.getElementById("template-detail");
  const activeVersion = t.versions.find(v => v.is_active);

  detail.innerHTML = `
    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:16px;margin-bottom:4px;">
      <h2>${escHtml(t.name)}</h2>
      <div style="display:flex;gap:8px;flex-shrink:0;">
        ${!t.is_builtin ? `<button class="btn btn-danger btn-sm" id="delete-template-btn">Delete</button>` : ""}
      </div>
    </div>
    <p class="template-desc">${escHtml(t.description) || '<em>No description</em>'}</p>

    <div style="display:flex;gap:16px;margin-bottom:20px;">
      <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
        <input type="checkbox" id="produces-tasks-toggle" ${t.produces_tasks ? "checked" : ""} ${t.is_builtin ? "disabled" : ""}>
        <span style="font-size:13px;">Produces tasks</span>
      </label>
    </div>

    <div class="section-title">Version History</div>
    <div class="version-list" id="version-list">
      ${t.versions.slice().reverse().map(v => `
        <div class="version-row ${v.is_active ? "active-version" : ""}" data-version-id="${v.id}">
          <div class="version-meta">
            <div class="version-num">v${v.version_number} ${v.is_active ? '<span class="badge badge-blue" style="margin-left:4px;">Active</span>' : ""}</div>
            <div class="version-date">${new Date(v.created_at).toLocaleString()}</div>
            <div class="version-preview">${escHtml(v.prompt_text)}</div>
          </div>
          ${!v.is_active ? `<button class="btn btn-outline" style="font-size:11px;padding:3px 8px;" data-set-active="${v.id}">Set active</button>` : ""}
        </div>`).join("")}
    </div>

    <div class="section-title">New Prompt Version</div>
    <div class="prompt-editor">
      <div class="form-group">
        <textarea id="new-prompt-text" rows="6" placeholder="Enter the prompt text…">${escHtml(activeVersion?.prompt_text || "")}</textarea>
      </div>
      <button class="btn btn-primary" id="save-version-btn">Save as new version</button>
    </div>`;

  // Attach events
  detail.querySelectorAll("[data-set-active]").forEach(btn => {
    btn.addEventListener("click", async () => {
      try {
        await api.templates.setActiveVersion(t.id, btn.dataset.setActive);
        toast("Version set as active", "success");
        selectTemplate(t.id);
      } catch (e) {
        toast(e.message, "error");
      }
    });
  });

  detail.querySelector("#save-version-btn").addEventListener("click", async () => {
    const text = detail.querySelector("#new-prompt-text").value.trim();
    if (!text) { toast("Prompt text cannot be empty", "error"); return; }
    try {
      await api.templates.createVersion(t.id, text);
      toast("New version saved and activated", "success");
      selectTemplate(t.id);
    } catch (e) {
      toast(e.message, "error");
    }
  });

  const ptToggle = detail.querySelector("#produces-tasks-toggle");
  if (ptToggle && !t.is_builtin) {
    ptToggle.addEventListener("change", async () => {
      try {
        await api.templates.update(t.id, { produces_tasks: ptToggle.checked });
        toast("Saved", "success");
      } catch (e) {
        toast(e.message, "error");
        ptToggle.checked = !ptToggle.checked;
      }
    });
  }

  const deleteBtn = detail.querySelector("#delete-template-btn");
  if (deleteBtn) {
    deleteBtn.addEventListener("click", async () => {
      if (!confirm(`Delete template "${t.name}"?`)) return;
      try {
        await api.templates.delete(t.id);
        allTemplates = allTemplates.filter(x => x.id !== t.id);
        selectedTemplateId = null;
        renderList();
        detail.innerHTML = '<div class="empty"><p>Select a template</p></div>';
        toast("Template deleted");
        if (allTemplates.length > 0) selectTemplate(allTemplates[0].id);
      } catch (e) {
        toast(e.message, "error");
      }
    });
  }
}

// New template modal
function openModal() {
  document.getElementById("modal-backdrop").style.display = "flex";
  document.getElementById("new-template-name").focus();
}

function closeModal() {
  document.getElementById("modal-backdrop").style.display = "none";
  document.getElementById("new-template-form").reset();
}

async function submitNewTemplate(e) {
  e.preventDefault();
  const name = document.getElementById("new-template-name").value.trim();
  const description = document.getElementById("new-template-desc").value.trim();
  const produces_tasks = document.getElementById("new-template-tasks").checked;
  if (!name) return;
  try {
    const t = await api.templates.create({ name, description, produces_tasks });
    closeModal();
    toast("Template created", "success");
    await loadTemplates();
    selectTemplate(t.id);
  } catch (e) {
    toast(e.message, "error");
  }
}

function escHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("new-template-btn").addEventListener("click", openModal);
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  document.getElementById("new-template-form").addEventListener("submit", submitNewTemplate);
  document.getElementById("modal-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeModal();
  });
  init();
});
