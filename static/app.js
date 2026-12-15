const state = {
  power: "unknown",
  muted: false,
  volume: 15,
  apps: [],
  prefs: { favorites: [], recent: [], order: [] },
  editMode: false,
  tvKey: sessionStorage.getItem("tv_key") || "",
};

const els = {
  statusDot: document.getElementById("statusDot"),
  nowPlaying: document.getElementById("nowPlaying"),
  btnPower: document.getElementById("btnPower"),
  btnPicOff: document.getElementById("btnPicOff"),
  btnCleanup: document.getElementById("btnCleanup"),
  btnEditApps: document.getElementById("btnEditApps"),
  favoritesSection: document.getElementById("favoritesSection"),
  favoritesGrid: document.getElementById("favoritesGrid"),
  recentSection: document.getElementById("recentSection"),
  recentGrid: document.getElementById("recentGrid"),
  appsGrid: document.getElementById("appsGrid"),
  appSearch: document.getElementById("appSearch"),
  inputsList: document.getElementById("inputsList"),
  volumeSlider: document.getElementById("volumeSlider"),
  volValue: document.getElementById("volValue"),
  btnMute: document.getElementById("btnMute"),
  muteIcon: document.getElementById("muteIcon"),
  textForm: document.getElementById("textForm"),
  tvTextInput: document.getElementById("tvTextInput"),
  lockOverlay: document.getElementById("lockOverlay"),
  lockForm: document.getElementById("lockForm"),
  keyInput: document.getElementById("keyInput"),
  lockError: document.getElementById("lockError"),
  toast: document.getElementById("toast"),
};

let toastTimer = null;
function showToast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.remove("show"), 1800);
}

function showLock(errorMsg = "") {
  els.lockError.textContent = errorMsg;
  els.lockOverlay.classList.remove("hidden");
  els.keyInput.focus();
}

function hideLock() {
  els.lockError.textContent = "";
  els.lockOverlay.classList.add("hidden");
}

function authHeaders(extra = {}) {
  return { ...extra, "X-TV-Key": state.tvKey };
}

async function apiGet(url) {
  const res = await fetch(url, { headers: authHeaders() });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    sessionStorage.removeItem("tv_key");
    state.tvKey = "";
    showLock(data.error || "Invalid TV key");
    throw new Error("Unauthorized");
  }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    sessionStorage.removeItem("tv_key");
    state.tvKey = "";
    showLock(data.error || "Invalid TV key");
    throw new Error("Unauthorized");
  }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function sendIrcc(command) {
  try {
    await apiPost("/api/ircc", { command });
  } catch {
    showToast(`Failed: ${command}`);
  }
}

/* Tabs */
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`panel-${target}`).classList.add("active");
  });
});

/* Sync TV State */
async function refreshState() {
  if (!state.tvKey) return;
  try {
    const data = await apiGet("/api/state");
    state.power = data.power;
    const isActive = data.power === "active";

    els.statusDot.className = `status-dot ${isActive ? "active" : "standby"}`;
    els.btnPower.classList.toggle("is-on", isActive);
    els.btnPower.classList.toggle("is-off", !isActive);

    if (!isActive) {
      els.nowPlaying.textContent = "Standby";
    } else if (data.playing && data.playing.title) {
      els.nowPlaying.textContent = data.playing.title;
    } else if (data.playing && data.playing.uri) {
      els.nowPlaying.textContent = data.playing.uri;
    } else {
      els.nowPlaying.textContent = "Smart TV Active";
    }

    if (data.volume) {
      state.volume = data.volume.volume ?? state.volume;
      state.muted = Boolean(data.volume.mute);
      els.volumeSlider.value = state.volume;
      els.volValue.textContent = state.volume;
      els.muteIcon.innerHTML = state.muted ? "&#128263;" : "&#128266;";
    }
  } catch (err) {
    if (err.message !== "Unauthorized") {
      els.statusDot.className = "status-dot";
      els.nowPlaying.textContent = "TV Unreachable";
    }
  }
}

/* Apps, Favorites, Recents, Reorder */
async function savePrefs() {
  try {
    await apiPost("/api/prefs", state.prefs);
  } catch {
    showToast("Could not save app layout");
  }
}

function getOrderedApps() {
  const map = new Map(state.apps.map((a) => [a.uri, a]));
  const ordered = [];
  state.prefs.order.forEach((uri) => {
    if (map.has(uri)) {
      ordered.push(map.get(uri));
      map.delete(uri);
    }
  });
  map.forEach((app) => ordered.push(app));
  return ordered;
}

function createAppCard(app, showEditControls = false) {
  const card = document.createElement("div");
  card.className = "app-card";
  card.innerHTML = `
    <img src="${app.icon}" alt="" loading="lazy" />
    <span class="app-name"></span>
  `;
  card.querySelector(".app-name").textContent = app.title;

  if (showEditControls) {
    const isFav = state.prefs.favorites.includes(app.uri);
    const bar = document.createElement("div");
    bar.className = "app-edit-bar";
    bar.innerHTML = `
      <button type="button" class="mini-edit-btn" data-act="left">&#9664;</button>
      <button type="button" class="mini-edit-btn ${isFav ? "starred" : ""}" data-act="fav">${isFav ? "&#9733;" : "&#9734;"}</button>
      <button type="button" class="mini-edit-btn" data-act="right">&#9654;</button>
    `;
    bar.addEventListener("click", async (e) => {
      e.stopPropagation();
      const act = e.target.dataset.act;
      if (!act) return;
      if (act === "fav") {
        if (isFav) {
          state.prefs.favorites = state.prefs.favorites.filter((u) => u !== app.uri);
        } else {
          state.prefs.favorites.push(app.uri);
        }
      } else {
        const list = getOrderedApps().map((a) => a.uri);
        const idx = list.indexOf(app.uri);
        const target = act === "left" ? idx - 1 : idx + 1;
        if (target >= 0 && target < list.length) {
          [list[idx], list[target]] = [list[target], list[idx]];
          state.prefs.order = list;
        }
      }
      renderAllApps();
      await savePrefs();
    });
    card.appendChild(bar);
  } else {
    card.addEventListener("click", async () => {
      try {
        showToast(`Opening ${app.title}...`);
        const res = await apiPost("/api/app/launch", { uri: app.uri });
        if (res.recent) {
          state.prefs.recent = res.recent;
          renderAllApps();
        }
        setTimeout(refreshState, 900);
      } catch {
        showToast(`Could not open ${app.title}`);
      }
    });
  }

  return card;
}

function renderAllApps() {
  const query = els.appSearch.value.trim().toLowerCase();
  const ordered = getOrderedApps();
  const byUri = new Map(ordered.map((a) => [a.uri, a]));

  // Favorites
  const favApps = state.prefs.favorites
    .map((u) => byUri.get(u))
    .filter((a) => a && a.title.toLowerCase().includes(query));
  els.favoritesSection.classList.toggle("hidden", favApps.length === 0);
  els.favoritesGrid.innerHTML = "";
  favApps.forEach((app) => els.favoritesGrid.appendChild(createAppCard(app, false)));

  // Recent
  const recentApps = state.prefs.recent
    .map((u) => byUri.get(u))
    .filter((a) => a && a.title.toLowerCase().includes(query))
    .slice(0, 3);
  els.recentSection.classList.toggle("hidden", recentApps.length === 0 || state.editMode);
  els.recentGrid.innerHTML = "";
  recentApps.forEach((app) => els.recentGrid.appendChild(createAppCard(app, false)));

  // All Apps
  const filtered = ordered.filter((a) => a.title.toLowerCase().includes(query));
  if (!filtered.length) {
    els.appsGrid.innerHTML = '<div class="loading-msg">No matching apps</div>';
    return;
  }
  els.appsGrid.innerHTML = "";
  filtered.forEach((app) => els.appsGrid.appendChild(createAppCard(app, state.editMode)));
}

els.btnEditApps.addEventListener("click", () => {
  state.editMode = !state.editMode;
  els.btnEditApps.classList.toggle("active", state.editMode);
  els.btnEditApps.textContent = state.editMode ? "Done" : "Edit";
  renderAllApps();
});

els.appSearch.addEventListener("input", renderAllApps);

async function loadAppsAndPrefs() {
  try {
    const [appsData, prefsData] = await Promise.all([apiGet("/api/apps"), apiGet("/api/prefs")]);
    state.apps = appsData.apps || [];
    state.prefs = prefsData || { favorites: [], recent: [], order: [] };
    renderAllApps();
  } catch {
    els.appsGrid.innerHTML = '<div class="loading-msg">Turn TV on to load apps</div>';
  }
}

/* Inputs */
async function loadInputs() {
  try {
    const data = await apiGet("/api/inputs");
    const inputs = data.inputs || [];
    els.inputsList.innerHTML = "";
    inputs.forEach((inp) => {
      const btn = document.createElement("button");
      btn.className = "input-card";
      const label = inp.label ? `${inp.title} (${inp.label})` : inp.title;
      btn.innerHTML = `
        <span></span>
        <span class="input-badge ${inp.connection ? "connected" : ""}">
          ${inp.connection ? "Connected" : "Idle"}
        </span>
      `;
      btn.querySelector("span").textContent = label;
      btn.addEventListener("click", async () => {
        try {
          showToast(`Switching to ${inp.title}...`);
          await apiPost("/api/input/switch", { uri: inp.uri });
          setTimeout(refreshState, 700);
        } catch {
          showToast(`Failed to switch to ${inp.title}`);
        }
      });
      els.inputsList.appendChild(btn);
    });
  } catch {
    els.inputsList.innerHTML = '<div class="loading-msg">Turn TV on to load inputs</div>';
  }
}

/* Volume, Power, Cleanup */
let volumeTimer = null;
els.volumeSlider.addEventListener("input", (e) => {
  const vol = Number(e.target.value);
  els.volValue.textContent = vol;
  clearTimeout(volumeTimer);
  volumeTimer = setTimeout(async () => {
    try {
      await apiPost("/api/audio/volume", { volume: vol });
    } catch {
      showToast("Volume change failed");
    }
  }, 120);
});

els.btnMute.addEventListener("click", async () => {
  try {
    const nextMute = !state.muted;
    await apiPost("/api/audio/mute", { mute: nextMute });
    state.muted = nextMute;
    els.muteIcon.innerHTML = nextMute ? "&#128263;" : "&#128266;";
  } catch {
    showToast("Mute failed");
  }
});

els.btnPower.addEventListener("click", async () => {
  const turnOn = state.power !== "active";
  try {
    showToast(turnOn ? "Waking TV..." : "Turning TV off...");
    await apiPost("/api/power", { status: turnOn });
    setTimeout(() => {
      refreshState();
      if (turnOn) {
        loadAppsAndPrefs();
        loadInputs();
      }
    }, 1500);
  } catch {
    showToast("Power command failed");
  }
});

els.btnPicOff.addEventListener("click", () => {
  showToast("Toggling Picture Off");
  sendIrcc("PicOff");
});

els.btnCleanup.addEventListener("click", async () => {
  try {
    showToast("Clearing background apps...");
    await apiPost("/api/adb/cleanup", {});
    showToast("Background apps cleared");
  } catch (err) {
    showToast("ADB cleanup failed (check TV prompt)");
  }
});

/* IRCC Buttons */
document.querySelectorAll("[data-ircc]").forEach((btn) => {
  btn.addEventListener("click", () => sendIrcc(btn.dataset.ircc));
});

/* ADB Keyboard */
els.textForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = els.tvTextInput.value;
  if (!text) return;
  try {
    await apiPost("/api/adb/text", { text });
    els.tvTextInput.value = "";
    showToast("Typed on TV");
  } catch {
    showToast("ADB text failed (allow debugging on TV)");
  }
});

document.querySelectorAll("[data-adb-key]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    try {
      await apiPost("/api/adb/key", { key: btn.dataset.adbKey });
    } catch {
      showToast("ADB key failed");
    }
  });
});

/* Session Unlock */
async function initSession() {
  if (!state.tvKey) {
    showLock();
    return;
  }
  hideLock();
  await refreshState();
  if (state.tvKey) {
    loadAppsAndPrefs();
    loadInputs();
  }
}

els.lockForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const key = els.keyInput.value.trim();
  if (!key) return;
  state.tvKey = key;
  sessionStorage.setItem("tv_key", key);
  els.keyInput.value = "";
  await initSession();
});

initSession();
setInterval(refreshState, 5000);
