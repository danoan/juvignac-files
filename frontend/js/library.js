let selectedFolderId = null;
let folderTree = [];
let expandedFolders = new Set();

async function init() {
  await refreshSyncStatus();
  await loadTree();
  await loadDocuments();
}

async function loadTree() {
  try {
    folderTree = await api.folders.tree();
    renderTree();
  } catch (e) {
    console.error(e);
  }
}

function renderTree() {
  const container = document.getElementById("folder-tree");
  container.innerHTML = "";
  if (folderTree.length === 0) {
    container.innerHTML = '<li style="padding:8px 16px;color:var(--text-muted);font-size:12px;">No folders synced yet</li>';
    return;
  }
  renderFolderNodes(container, folderTree, 0);
}

function renderFolderNodes(ul, nodes, depth) {
  for (const node of nodes) {
    const li = document.createElement("li");
    li.style.listStyle = "none";

    const row = document.createElement("div");
    row.className = "folder-item" + (selectedFolderId === node.id ? " selected" : "");
    row.style.paddingLeft = (16 + depth * 16) + "px";

    const toggle = document.createElement("span");
    toggle.className = "toggle";
    toggle.textContent = node.children.length > 0 ? (expandedFolders.has(node.id) ? "▾" : "▸") : "";

    const icon = document.createElement("span");
    icon.className = "icon";
    icon.textContent = "📁";

    const label = document.createElement("span");
    label.className = "label";
    label.textContent = node.name;

    const count = document.createElement("span");
    count.className = "count";
    count.textContent = node.document_count;

    row.appendChild(toggle);
    row.appendChild(icon);
    row.appendChild(label);
    row.appendChild(count);

    row.addEventListener("click", (e) => {
      e.stopPropagation();
      if (node.children.length > 0 && e.target === toggle) {
        if (expandedFolders.has(node.id)) {
          expandedFolders.delete(node.id);
        } else {
          expandedFolders.add(node.id);
        }
        renderTree();
        return;
      }
      selectedFolderId = node.id;
      renderTree();
      loadDocuments();
    });

    li.appendChild(row);

    if (node.children.length > 0 && expandedFolders.has(node.id)) {
      const childUl = document.createElement("ul");
      childUl.className = "folder-children";
      renderFolderNodes(childUl, node.children, depth + 1);
      li.appendChild(childUl);
    }

    ul.appendChild(li);
  }
}

async function loadDocuments() {
  const panel = document.getElementById("doc-panel-content");
  panel.innerHTML = '<div class="empty"><span class="spinner"></span></div>';

  const params = {};
  if (selectedFolderId) params.folder_id = selectedFolderId;

  const search = document.getElementById("search-input").value.trim();
  if (search) params.search = search;

  try {
    const docs = await api.documents.list(params);
    renderDocuments(docs);
  } catch (e) {
    panel.innerHTML = `<div class="empty"><p>Error loading documents: ${e.message}</p></div>`;
  }
}

function renderDocuments(docs) {
  const panel = document.getElementById("doc-panel-content");
  panel.innerHTML = "";

  if (docs.length === 0) {
    panel.innerHTML = `
      <div class="empty">
        <span class="empty-icon">📂</span>
        <p>No documents found.</p>
        <p>Select a folder or sync Drive to get started.</p>
      </div>`;
    return;
  }

  const grid = document.createElement("div");
  grid.className = "doc-grid";

  for (const doc of docs) {
    const card = document.createElement("div");
    card.className = "doc-card";
    card.innerHTML = `
      <div class="doc-icon">${mimeIcon(doc.mime_type)}</div>
      <div class="doc-name">${escHtml(doc.name)}</div>
      <div class="doc-meta">
        <span class="badge badge-gray">${escHtml(doc.mime_type.split("/")[1] || doc.mime_type)}</span>
        ${doc.page_count != null ? `<span>${doc.page_count}p</span>` : ""}
        <span>${doc.analysis_count} analysis${doc.analysis_count !== 1 ? "es" : ""}</span>
      </div>`;
    card.addEventListener("click", () => {
      window.location.href = `/document.html?id=${doc.id}`;
    });
    grid.appendChild(card);
  }

  panel.appendChild(grid);
}

async function refreshSyncStatus() {
  try {
    const data = await api.documents.syncStatus();
    const label = document.getElementById("sync-label");
    if (data.last_synced_at) {
      const ago = relativeTime(data.last_synced_at);
      const diffDays = (Date.now() - new Date(data.last_synced_at).getTime()) / 86400000;
      label.textContent = "Last synced: " + ago;
      label.className = "sync-label" + (diffDays > 7 ? " stale" : "");
    } else {
      label.textContent = "Never synced";
      label.className = "sync-label stale";
    }
  } catch (e) {
    console.error(e);
  }
}

async function syncDrive() {
  const btn = document.getElementById("sync-btn");
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Syncing…';
  try {
    await api.documents.sync();
    toast("Sync started — refreshing in a moment…");
    setTimeout(async () => {
      await loadTree();
      await loadDocuments();
      await refreshSyncStatus();
      btn.disabled = false;
      btn.innerHTML = "Sync Drive";
    }, 2000);
  } catch (e) {
    toast(e.message, "error");
    btn.disabled = false;
    btn.innerHTML = "Sync Drive";
  }
}

function escHtml(str) {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

document.addEventListener("DOMContentLoaded", async () => {
  // Check auth
  const { authenticated } = await api.auth.status();
  if (!authenticated) {
    document.getElementById("auth-banner").style.display = "flex";
  }

  document.getElementById("sync-btn").addEventListener("click", syncDrive);
  document.getElementById("search-input").addEventListener("input", () => loadDocuments());

  init();
});
