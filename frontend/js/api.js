const BASE = "/api";

async function request(method, path, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(BASE + path, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  if (res.status === 204) return null;
  return res.json();
}

const api = {
  auth: {
    status: () => request("GET", "/auth/status"),
    loginUrl: () => BASE + "/auth/login",
  },
  folders: {
    tree: () => request("GET", "/folders"),
  },
  documents: {
    list: (params = {}) => {
      const q = new URLSearchParams(params).toString();
      return request("GET", "/documents" + (q ? "?" + q : ""));
    },
    get: (id) => request("GET", `/documents/${id}`),
    sync: () => request("POST", "/documents/sync"),
    syncStatus: () => request("GET", "/documents/sync/status"),
  },
  analyses: {
    list: (docId) => request("GET", `/documents/${docId}/analyses`),
    trigger: (docId, templateId) => request("POST", `/documents/${docId}/analyses`, { template_id: templateId }),
    get: (id) => request("GET", `/analyses/${id}`),
    createTasks: (id) => request("POST", `/analyses/${id}/tasks`),
    delete: (id) => request("DELETE", `/analyses/${id}`),
  },
  templates: {
    list: () => request("GET", "/templates"),
    get: (id) => request("GET", `/templates/${id}`),
    create: (data) => request("POST", "/templates", data),
    update: (id, data) => request("PATCH", `/templates/${id}`, data),
    delete: (id) => request("DELETE", `/templates/${id}`),
    createVersion: (id, promptText) => request("POST", `/templates/${id}/versions`, { prompt_text: promptText }),
    setActiveVersion: (templateId, versionId) => request("PATCH", `/templates/${templateId}/versions/${versionId}`, {}),
  },
  tasks: {
    list: (params = {}) => {
      const q = new URLSearchParams(params).toString();
      return request("GET", "/tasks" + (q ? "?" + q : ""));
    },
    create: (data) => request("POST", "/tasks", data),
    update: (id, data) => request("PATCH", `/tasks/${id}`, data),
    delete: (id) => request("DELETE", `/tasks/${id}`),
    bulkTag: (data) => request("POST", "/tasks/bulk-tag", data),
  },
  tags: {
    list: () => request("GET", "/tags"),
  },
  snaps: {
    list:   (params = {}) => { const q = new URLSearchParams(params).toString(); return request("GET", "/snaps" + (q ? "?" + q : "")); },
    create: (data)        => request("POST", "/snaps", data),
    get:    (id)          => request("GET", `/snaps/${id}`),
    update: (id, data)    => request("PATCH", `/snaps/${id}`, data),
    delete: (id)          => request("DELETE", `/snaps/${id}`),
  },
};

// ---- Toast utility ----
function toast(msg, type = "") {
  const el = document.createElement("div");
  el.className = "toast" + (type ? " " + type : "");
  el.textContent = msg;
  document.getElementById("toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

// ---- MIME icon ----
function mimeIcon(mimeType) {
  if (mimeType === "application/pdf") return "📄";
  if (mimeType.startsWith("image/")) return "🖼️";
  return "📎";
}

// ---- Relative time ----
function relativeTime(isoString) {
  if (!isoString) return null;
  const diff = Date.now() - new Date(isoString).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

// ---- Close modals on Escape ----
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  document.querySelectorAll(".modal-backdrop").forEach(el => {
    if (el.style.display !== "none") el.style.display = "none";
  });
});

// ---- Nav active state ----
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.getAttribute("href") === window.location.pathname) {
      a.classList.add("active");
    }
  });
});
