const STATUSES = ["todo", "in_progress", "done"];
const STATUS_LABELS = { todo: "To Do", in_progress: "In Progress", done: "Done" };

let allTasks = [];
let allTags = [];
let activeTags = new Set();
let selectedTaskIds = new Set();
let modalTagNames = [];

async function init() {
  try {
    [allTasks, allTags] = await Promise.all([api.tasks.list(), api.tags.list()]);
    renderTagFilterBar();
    renderBoard();
  } catch (e) {
    toast(e.message, "error");
  }
}

// ---- Tag filter bar ----

function renderTagFilterBar() {
  const bar = document.getElementById("tag-filter-bar");
  const chipsEl = document.getElementById("tag-chips");
  const clearBtn = document.getElementById("clear-filter-btn");

  if (allTags.length === 0) {
    bar.style.display = "none";
    return;
  }

  bar.style.display = "flex";
  chipsEl.innerHTML = "";
  for (const tag of allTags) {
    const chip = document.createElement("button");
    chip.className = "tag-chip" + (activeTags.has(tag.name) ? " active" : "");
    chip.textContent = tag.name;
    chip.addEventListener("click", () => toggleActiveTag(tag.name));
    chipsEl.appendChild(chip);
  }
  clearBtn.style.display = activeTags.size > 0 ? "" : "none";
}

function toggleActiveTag(name) {
  if (activeTags.has(name)) activeTags.delete(name);
  else activeTags.add(name);
  renderTagFilterBar();
  renderBoard();
}

// ---- Board ----

function renderBoard() {
  const visible = activeTags.size === 0
    ? allTasks
    : allTasks.filter(t => t.tags && [...activeTags].every(name => t.tags.some(tag => tag.name === name)));

  for (const status of STATUSES) {
    const cards = visible.filter(t => t.status === status);
    const col = document.getElementById("col-" + status);
    const countEl = document.getElementById("count-" + status);
    countEl.textContent = cards.length;
    col.innerHTML = "";
    if (cards.length === 0) {
      col.innerHTML = '<div style="color:var(--text-muted);font-size:12px;text-align:center;padding:20px 0;">No tasks</div>';
    } else {
      for (const task of cards) {
        col.appendChild(buildTaskCard(task));
      }
    }
  }
}

function buildTaskCard(task) {
  const card = document.createElement("div");
  card.className = "task-card";
  card.id = "task-" + task.id;
  if (selectedTaskIds.has(task.id)) card.classList.add("selected");

  const dueInfo = task.due_date ? formatDue(task.due_date) : null;
  const tagsHtml = task.tags && task.tags.length > 0
    ? `<div class="task-tags">${task.tags.map(t => `<span class="task-tag">${escHtml(t.name)}<button type="button" class="task-tag-remove" data-remove-tag="${escHtml(t.name)}" title="Remove tag">✕</button></span>`).join("")}</div>`
    : "";

  card.innerHTML = `
    <div class="task-card-top">
      <input type="checkbox" class="task-checkbox" ${selectedTaskIds.has(task.id) ? "checked" : ""} title="Select for bulk action">
    </div>
    <div class="task-title">${escHtml(task.title)}</div>
    ${task.description ? `<div class="task-desc">${escHtml(task.description)}</div>` : ""}
    ${tagsHtml}
    <div class="task-footer">
      <div style="display:flex;flex-direction:column;gap:4px;flex:1;min-width:0;">
        ${task.document_name ? `<a class="task-doc" href="/document.html?id=${task.document_id}" title="${escHtml(task.document_name)}">📄 ${escHtml(task.document_name)}</a>` : ""}
        ${dueInfo ? `<span class="task-due ${dueInfo.cls}">📅 ${dueInfo.label}</span>` : ""}
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-shrink:0;">
        <select class="task-status-select" data-task-id="${task.id}" title="Change status">
          ${STATUSES.map(s => `<option value="${s}"${s === task.status ? " selected" : ""}>${STATUS_LABELS[s]}</option>`).join("")}
        </select>
        <button class="btn btn-ghost" data-delete-id="${task.id}" title="Delete task" style="color:var(--red);padding:3px 6px;">✕</button>
      </div>
    </div>`;

  card.querySelectorAll("[data-remove-tag]").forEach(btn => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const tagName = btn.dataset.removeTag;
      const remaining = (task.tags || []).filter(t => t.name !== tagName).map(t => t.name);
      btn.disabled = true;
      try {
        const updated = await api.tasks.update(task.id, { tag_names: remaining });
        allTasks = allTasks.map(t => t.id === task.id ? { ...t, ...updated } : t);
        renderBoard();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
      }
    });
  });

  card.querySelector(".task-checkbox").addEventListener("change", (e) => {
    e.stopPropagation();
    toggleTaskSelection(task.id);
  });

  card.querySelector(".task-status-select").addEventListener("change", async (e) => {
    await updateStatus(task.id, e.target.value);
  });

  card.querySelector("[data-delete-id]").addEventListener("click", async () => {
    if (!confirm(`Delete "${task.title}"?`)) return;
    await deleteTask(task.id);
  });

  card.addEventListener("click", (e) => {
    if (e.target.closest("button, select, a, input")) return;
    openTaskModal(task.id);
  });

  return card;
}

// ---- Task selection / bulk tagging ----

function toggleTaskSelection(taskId) {
  if (selectedTaskIds.has(taskId)) selectedTaskIds.delete(taskId);
  else selectedTaskIds.add(taskId);
  renderBulkBar();
  // Update checkbox and card style without full re-render
  const card = document.getElementById("task-" + taskId);
  if (card) {
    card.classList.toggle("selected", selectedTaskIds.has(taskId));
    const cb = card.querySelector(".task-checkbox");
    if (cb) cb.checked = selectedTaskIds.has(taskId);
  }
}

function renderBulkBar() {
  const bar = document.getElementById("bulk-bar");
  const countEl = document.getElementById("bulk-count");
  if (selectedTaskIds.size === 0) {
    bar.style.display = "none";
  } else {
    bar.style.display = "flex";
    countEl.textContent = `${selectedTaskIds.size} task${selectedTaskIds.size > 1 ? "s" : ""} selected`;
  }
}

async function applyBulkTags() {
  const input = document.getElementById("bulk-tag-input");
  const raw = input.value.trim();
  if (!raw) { toast("Enter at least one tag name", "error"); return; }
  const tag_names = raw.split(",").map(s => s.trim()).filter(Boolean);
  if (tag_names.length === 0) return;

  const btn = document.getElementById("bulk-apply-btn");
  btn.disabled = true;
  try {
    const result = await api.tasks.bulkTag({ task_ids: [...selectedTaskIds], tag_names });
    input.value = "";
    toast(`Tag${tag_names.length > 1 ? "s" : ""} applied to ${result.updated} task${result.updated > 1 ? "s" : ""}`, "success");
    await reload();
  } catch (e) {
    toast(e.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function clearSelection() {
  selectedTaskIds.clear();
  renderBulkBar();
  renderBoard();
}

// ---- Task CRUD ----

async function updateStatus(taskId, newStatus) {
  try {
    const updated = await api.tasks.update(taskId, { status: newStatus });
    allTasks = allTasks.map(t => t.id === taskId ? { ...t, ...updated } : t);
    renderBoard();
  } catch (e) {
    toast(e.message, "error");
  }
}

async function deleteTask(taskId) {
  try {
    await api.tasks.delete(taskId);
    allTasks = allTasks.filter(t => t.id !== taskId);
    selectedTaskIds.delete(taskId);
    renderBulkBar();
    renderBoard();
    toast("Task deleted");
  } catch (e) {
    toast(e.message, "error");
  }
}

async function reload() {
  [allTasks, allTags] = await Promise.all([api.tasks.list(), api.tags.list()]);
  renderTagFilterBar();
  renderBoard();
}

// ---- Modal tag input ----

function renderModalTags() {
  const area = document.getElementById("modal-tag-area");
  // Remove existing chips (keep the input)
  area.querySelectorAll(".tag-removable").forEach(el => el.remove());
  const input = document.getElementById("modal-tag-input");
  for (const name of modalTagNames) {
    const chip = document.createElement("span");
    chip.className = "tag-removable";
    chip.innerHTML = `${escHtml(name)}<button type="button" title="Remove">✕</button>`;
    chip.querySelector("button").addEventListener("click", () => {
      modalTagNames = modalTagNames.filter(n => n !== name);
      renderModalTags();
    });
    area.insertBefore(chip, input);
  }
}

function addModalTag(name) {
  name = name.trim();
  if (!name || modalTagNames.includes(name)) return;
  modalTagNames.push(name);
  renderModalTags();
}

// ---- New task modal ----

function openNewTaskModal() {
  modalTagNames = [];
  renderModalTags();
  document.getElementById("modal-backdrop").style.display = "flex";
  document.getElementById("task-title-input").focus();
}

function closeModal() {
  document.getElementById("modal-backdrop").style.display = "none";
  document.getElementById("new-task-form").reset();
  modalTagNames = [];
  renderModalTags();
}

async function submitNewTask(e) {
  e.preventDefault();
  const title = document.getElementById("task-title-input").value.trim();
  const description = document.getElementById("task-desc-input").value.trim();
  const due_date = document.getElementById("task-due-input").value || null;
  // Flush any typed-but-not-confirmed tag
  const tagInput = document.getElementById("modal-tag-input");
  if (tagInput.value.trim()) addModalTag(tagInput.value);
  if (!title) return;
  try {
    await api.tasks.create({ title, description, due_date, tag_names: [...modalTagNames] });
    closeModal();
    toast("Task created", "success");
    await reload();
  } catch (e) {
    toast(e.message, "error");
  }
}

// ---- Task detail modal ----

let openTaskId = null;
let navList = [];      // filtered+ordered tasks available for arrow navigation
let navIndex = -1;

function buildNavList() {
  const filtered = activeTags.size === 0
    ? allTasks
    : allTasks.filter(t => t.tags && [...activeTags].every(name => t.tags.some(tag => tag.name === name)));
  const ordered = [];
  for (const status of STATUSES) ordered.push(...filtered.filter(t => t.status === status));
  return ordered;
}

function openTaskModal(taskId) {
  navList = buildNavList();
  navIndex = navList.findIndex(t => t.id === taskId);
  openTaskId = taskId;
  renderTaskModal();
  document.getElementById("task-detail-backdrop").style.display = "flex";
}

function navigateTaskModal(dir) {
  const newIndex = navIndex + dir;
  if (newIndex < 0 || newIndex >= navList.length) return;
  navIndex = newIndex;
  openTaskId = navList[navIndex].id;
  renderTaskModal();
}

function renderTaskModal() {
  const task = allTasks.find(t => t.id === openTaskId);
  if (!task) return;

  document.getElementById("td-title").textContent = task.title;

  // Description
  const descEl = document.getElementById("td-desc");
  descEl.innerHTML = task.description
    ? `<p style="white-space:pre-wrap;line-height:1.7;">${escHtml(task.description)}</p>`
    : `<p style="color:var(--text-muted);font-style:italic;">No description.</p>`;

  // Tags
  const tagsEl = document.getElementById("td-tags");
  if (task.tags && task.tags.length > 0) {
    tagsEl.innerHTML = "";
    const row = document.createElement("div");
    row.className = "task-tags";
    for (const tag of task.tags) {
      const chip = document.createElement("span");
      chip.className = "task-tag";
      chip.innerHTML = `${escHtml(tag.name)}<button type="button" class="task-tag-remove" title="Remove tag">✕</button>`;
      chip.querySelector("button").addEventListener("click", async () => {
        const remaining = task.tags.filter(t => t.name !== tag.name).map(t => t.name);
        try {
          const updated = await api.tasks.update(task.id, { tag_names: remaining });
          allTasks = allTasks.map(t => t.id === task.id ? { ...t, ...updated } : t);
          renderBoard();
          renderTaskModal();
        } catch (err) {
          toast(err.message, "error");
        }
      });
      row.appendChild(chip);
    }
    tagsEl.appendChild(row);
  } else {
    tagsEl.innerHTML = "";
  }

  // Meta: status, due date, document, dates
  const dueInfo = task.due_date ? formatDue(task.due_date) : null;
  const statusBadgeMap = { todo: "badge-gray", in_progress: "badge-blue", done: "badge-green" };
  document.getElementById("td-meta").innerHTML = `
    <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:13px;color:var(--text-muted);">
      <span>Status: <span class="badge ${statusBadgeMap[task.status] || "badge-gray"}">${STATUS_LABELS[task.status] || task.status}</span></span>
      ${dueInfo ? `<span>Due: <span class="task-due ${dueInfo.cls}" style="font-size:13px;">${dueInfo.label}</span></span>` : ""}
      ${task.document_name ? `<span>Source: <a class="task-doc" href="/document.html?id=${task.document_id}" style="font-size:13px;">${escHtml(task.document_name)}</a></span>` : ""}
      <span style="margin-left:auto;">Created ${new Date(task.created_at).toLocaleDateString()}</span>
    </div>`;

  // Navigation counter + button states
  document.getElementById("td-counter").textContent =
    navList.length > 1 ? `${navIndex + 1} / ${navList.length}` : "";
  document.getElementById("td-prev").disabled = navIndex <= 0;
  document.getElementById("td-next").disabled = navIndex >= navList.length - 1;
}

function closeTaskModal() {
  document.getElementById("task-detail-backdrop").style.display = "none";
  openTaskId = null;
}

// ---- Helpers ----

function formatDue(dueDateStr) {
  const due = new Date(dueDateStr + "T00:00:00");
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const diff = Math.floor((due - today) / 86400000);
  const label = due.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  if (diff < 0) return { label: label + " (overdue)", cls: "overdue" };
  if (diff <= 3) return { label: label + " (soon)", cls: "soon" };
  return { label, cls: "" };
}

function escHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("task-detail-close").addEventListener("click", closeTaskModal);
  document.getElementById("task-detail-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeTaskModal();
  });
  document.getElementById("td-prev").addEventListener("click", () => navigateTaskModal(-1));
  document.getElementById("td-next").addEventListener("click", () => navigateTaskModal(1));

  document.addEventListener("keydown", (e) => {
    if (document.getElementById("task-detail-backdrop").style.display === "none") return;
    if (e.key === "ArrowLeft")  { e.preventDefault(); navigateTaskModal(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); navigateTaskModal(1); }
  });

  document.getElementById("new-task-btn").addEventListener("click", openNewTaskModal);
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  document.getElementById("new-task-form").addEventListener("submit", submitNewTask);
  document.getElementById("modal-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeModal();
  });

  // Modal tag input: Enter or comma adds tag
  document.getElementById("modal-tag-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addModalTag(e.target.value);
      e.target.value = "";
    } else if (e.key === ",") {
      e.preventDefault();
      addModalTag(e.target.value);
      e.target.value = "";
    }
  });

  // Bulk bar actions
  document.getElementById("bulk-apply-btn").addEventListener("click", applyBulkTags);
  document.getElementById("bulk-clear-btn").addEventListener("click", clearSelection);

  // Clear filters
  document.getElementById("clear-filter-btn").addEventListener("click", () => {
    activeTags.clear();
    renderTagFilterBar();
    renderBoard();
  });

  init();
});
