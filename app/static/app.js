/* Telegram Group Year Recap - Browser UI Controller */

const state = {
  chats: [],
  currentYear: new Date().getFullYear(),
  selectedChatId: null,
  selectedYear: new Date().getFullYear(),
  status: null,
  promptsData: null,
  categories: [],
  latestRecapContent: "",
  recaps: [],
  infographics: [],
  selectedInfographicIds: new Set(),
};

// ---- Helpers ----

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = typeof data === "object" && data?.detail ? data.detail : String(data);
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return data;
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 4200);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderSimpleMarkdown(md) {
  const lines = String(md || "").split("\n");
  let html = "";
  let inList = false;

  const inline = (s) =>
    escapeHtml(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

  for (const raw of lines) {
    const line = raw.trimEnd();
    if (/^###\s+/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${inline(line.replace(/^###\s+/, ""))}</h3>`;
    } else if (/^##\s+/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${inline(line.replace(/^##\s+/, ""))}</h2>`;
    } else if (/^#\s+/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h1>${inline(line.replace(/^#\s+/, ""))}</h1>`;
    } else if (/^[-*]\s+/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${inline(line.replace(/^[-*]\s+/, ""))}</li>`;
    } else if (/^>\s+/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<blockquote>${inline(line.replace(/^>\s+/, ""))}</blockquote>`;
    } else if (line.trim() === "") {
      if (inList) { html += "</ul>"; inList = false; }
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${inline(line)}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

// ---- Navigation ----

function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
}

// ---- Loaders ----

async function loadStatus() {
  const status = await api("/api/status");
  state.status = status;
  state.currentYear = status.current_year;

  // Sidebar pills
  const botPill = document.getElementById("botStatusPill");
  const botOnline = status.bot.running;
  botPill.innerHTML = `
    <span class="dot ${botOnline ? "online" : "offline"}"></span>
    <span class="pill-text">Bot: ${botOnline ? "@" + escapeHtml(status.bot.bot_username || "running") : "Stopped"}</span>
  `;

  const llmPill = document.getElementById("llmStatusPill");
  const llmOnline = status.llm.online;
  llmPill.innerHTML = `
    <span class="dot ${llmOnline ? "online" : "offline"}"></span>
    <span class="pill-text">LLM: ${llmOnline ? escapeHtml(status.llm.active_model) : "Offline"}</span>
  `;

  // Badges in Settings & Recap
  const botBadge = document.getElementById("botDetailBadge");
  botBadge.textContent = botOnline ? `Running (@${status.bot.bot_username || "bot"})` : "Stopped";
  botBadge.className = `badge ${botOnline ? "online" : "offline"}`;

  const llmBadge = document.getElementById("llmDetailBadge");
  llmBadge.textContent = llmOnline ? `Online (${status.llm.provider})` : "Offline";
  llmBadge.className = `badge ${llmOnline ? "online" : "offline"}`;

  document.getElementById("activeModelBadge").textContent = llmOnline
    ? `Local ${status.llm.provider} online · ${status.llm.models.length} model(s) ready`
    : `Local LLM offline (${status.llm.base_url}) — start Ollama to generate`;

  // Populate live Ollama model dropdowns in both Settings and AI Recap tabs
  populateModelSelects(
    status.llm.models || [],
    status.llm.recommended_models || [],
    status.llm.active_model
  );

  // Recommended RTX 4070 models grid
  const installedSet = new Set(status.llm.models || []);
  const recGrid = document.getElementById("recommendedModelsGrid");
  recGrid.innerHTML = (status.llm.recommended_models || [])
    .map(
      (m) => `
      <div class="rec-model-card" data-model="${escapeHtml(m.name)}">
        <div class="rec-model-name">${escapeHtml(m.name)} ${installedSet.has(m.name) ? "✅" : ""}</div>
        <div class="rec-model-vram">${escapeHtml(m.tier)} · ${escapeHtml(m.vram)}</div>
        <div class="rec-model-note">${escapeHtml(m.note)}</div>
      </div>`
    )
    .join("");
  recGrid.querySelectorAll(".rec-model-card").forEach((card) => {
    card.addEventListener("click", () => {
      setModelSelectValue(document.getElementById("llmModelSelect"), card.dataset.model);
      setModelSelectValue(document.getElementById("recapModelSelect"), card.dataset.model);
      showToast(`Selected model ${card.dataset.model}. Click "Save & Test LLM" to persist.`);
    });
  });
}

function setModelSelectValue(selectEl, modelName) {
  if (!selectEl || !modelName) return;
  const exists = [...selectEl.options].some((o) => o.value === modelName);
  if (!exists) {
    const opt = document.createElement("option");
    opt.value = modelName;
    opt.textContent = `${modelName} (configured)`;
    selectEl.prepend(opt);
  }
  selectEl.value = modelName;
}

function populateModelSelects(installedModels, recommendedModels, activeModel) {
  const installed = installedModels || [];
  const installedSet = new Set(installed);
  const notInstalledRecs = (recommendedModels || []).filter((m) => !installedSet.has(m.name));

  const buildOptionsHtml = (currentVal) => {
    let html = "";
    if (installed.length > 0) {
      html += `<optgroup label="Installed in Ollama (${installed.length} ready)">`;
      for (const m of installed) {
        html += `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`;
      }
      html += `</optgroup>`;
    }
    if (notInstalledRecs.length > 0) {
      html += `<optgroup label="Recommended for RTX 4070 (run ollama pull first)">`;
      for (const m of notInstalledRecs) {
        html += `<option value="${escapeHtml(m.name)}">${escapeHtml(m.name)} — ${escapeHtml(m.tier)} (not pulled)</option>`;
      }
      html += `</optgroup>`;
    }
    if (!html) {
      const fallback = currentVal || "gemma4:12b";
      html = `<option value="${escapeHtml(fallback)}">${escapeHtml(fallback)}</option>`;
    }
    return html;
  };

  for (const id of ["llmModelSelect", "recapModelSelect"]) {
    const sel = document.getElementById(id);
    if (!sel) continue;
    const target = sel.value || activeModel || installed[0] || "gemma4:12b";
    sel.innerHTML = buildOptionsHtml(target);
    setModelSelectValue(sel, activeModel || target);
  }
}

async function refreshModelsFromOllama(useSettingsUrl = false) {
  const baseUrlInput = document.getElementById("llmBaseUrlInput")?.value?.trim();
  const qs = useSettingsUrl && baseUrlInput ? `?base_url=${encodeURIComponent(baseUrlInput)}` : "";
  try {
    const data = await api(`/api/llm/models${qs}`);
    populateModelSelects(
      data.models || [],
      data.recommended_models || [],
      data.active_model
    );
    if (data.online) {
      showToast(`Loaded ${(data.models || []).length} installed model(s) from ${data.provider}!`);
    } else {
      showToast(`Could not reach Ollama at ${data.base_url}: ${data.error || "offline"}`, true);
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

async function loadChats() {
  const data = await api("/api/chats");
  state.chats = data.chats || [];
  state.currentYear = data.current_year || state.currentYear;

  const chatSelect = document.getElementById("chatSelect");
  if (state.chats.length === 0) {
    chatSelect.innerHTML = `<option value="">No groups yet</option>`;
    state.selectedChatId = null;
    updateYearSelect([state.currentYear]);
    document.getElementById("emptyState").classList.remove("hidden");
    document.getElementById("dashboardContent").classList.add("hidden");
    return;
  }

  chatSelect.innerHTML = state.chats
    .map(
      (c) =>
        `<option value="${c.chat_id}">${escapeHtml(c.title)} (${c.total_messages} msgs)</option>`
    )
    .join("");

  const stillExists = state.chats.some((c) => String(c.chat_id) === String(state.selectedChatId));
  if (!stillExists) {
    state.selectedChatId = state.chats[0].chat_id;
  }
  chatSelect.value = String(state.selectedChatId);

  const activeChat = state.chats.find((c) => String(c.chat_id) === String(state.selectedChatId));
  updateYearSelect(activeChat?.available_years || [state.currentYear]);

  document.getElementById("emptyState").classList.add("hidden");
  document.getElementById("dashboardContent").classList.remove("hidden");
  await loadAnalytics();
  await loadRecapHistory();
  await loadInfographics();
}

function updateYearSelect(years) {
  const yearSelect = document.getElementById("yearSelect");
  const list = years.length ? years : [state.currentYear];
  yearSelect.innerHTML = list.map((y) => `<option value="${y}">${y}</option>`).join("");
  if (!list.includes(Number(state.selectedYear))) {
    state.selectedYear = list[0];
  }
  yearSelect.value = String(state.selectedYear);
}

async function loadAnalytics() {
  if (!state.selectedChatId) return;
  const data = await api(
    `/api/chats/${state.selectedChatId}/analytics?year=${state.selectedYear}`
  );
  const ov = data.overview;

  document.getElementById("periodBadge").textContent = `${data.period_start} → ${data.period_end}`;
  document.getElementById("memberCountLabel").textContent = `${ov.active_members} active members`;

  // KPIs
  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Total Messages</div>
      <div class="kpi-value">${ov.total_messages.toLocaleString()}</div>
      <div class="kpi-sub">${ov.total_words.toLocaleString()} total words</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Active Members</div>
      <div class="kpi-value">${ov.active_members}</div>
      <div class="kpi-sub">${ov.active_days} active days (${ov.avg_messages_per_active_day}/day)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Busiest Day</div>
      <div class="kpi-value">${ov.busiest_day ? escapeHtml(ov.busiest_day.date) : "—"}</div>
      <div class="kpi-sub">${ov.busiest_day ? ov.busiest_day.count + " messages" : "No activity"}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Peak Hour & Streak</div>
      <div class="kpi-value">${ov.busiest_hour ? escapeHtml(ov.busiest_hour.hour) : "—"}</div>
      <div class="kpi-sub">Longest streak: ${ov.longest_streak_days} days</div>
    </div>
  `;

  // Monthly chart
  renderBarChart(
    document.getElementById("monthlyChart"),
    data.monthly_activity.map((m) => ({ label: m.month, value: m.count })),
    false
  );

  // Hourly chart
  renderBarChart(
    document.getElementById("hourlyChart"),
    data.hourly_activity.map((h) => ({ label: h.hour.slice(0, 2), value: h.count })),
    true
  );

  // Awards preview (Gold / Silver / Bronze podiums)
  const awardsGrid = document.getElementById("awardsGrid");
  if (!data.awards_preview.length) {
    awardsGrid.innerHTML = `<p class="muted">No messages in ${state.selectedYear} yet.</p>`;
  } else {
    const medalIcons = ["🥇", "🥈", "🥉"];
    awardsGrid.innerHTML = data.awards_preview
      .map((a) => {
        const podium = Array.isArray(a.podium) ? a.podium.slice(0, 3) : [];
        const runnersHtml =
          podium.length > 1
            ? `<div class="muted" style="font-size:0.8rem;margin-top:4px;">${podium
                .slice(1)
                .map(
                  (p, i) =>
                    `${medalIcons[i + 1]} ${escapeHtml(p.name)} (${escapeHtml(String(p.value))})`
                )
                .join(" · ")}</div>`
            : "";
        return `
        <div class="award-tile">
          <div class="award-emoji">${escapeHtml(a.emoji)}</div>
          <div>
            <div class="award-title">${escapeHtml(a.title)}</div>
            <div class="award-winner">${podium.length > 1 ? "🥇 " : ""}${escapeHtml(a.winner)}</div>
            <div class="award-detail">${escapeHtml(a.detail)}</div>
            ${runnersHtml}
          </div>
        </div>`;
      })
      .join("");
  }

  // Member leaderboard
  const tbody = document.getElementById("memberTableBody");
  tbody.innerHTML = data.members
    .map(
      (m, i) => `
      <tr>
        <td>${i + 1}</td>
        <td>
          <strong>${escapeHtml(m.display_name)}</strong>
          ${m.username ? `<div class="muted">@${escapeHtml(m.username)}</div>` : ""}
        </td>
        <td>${m.message_count.toLocaleString()}</td>
        <td>
          <div class="share-bar">
            <div class="share-track"><div class="share-fill" style="width:${m.share_pct}%"></div></div>
            <span>${m.share_pct}%</span>
          </div>
        </td>
        <td>${m.night_owl_count}</td>
        <td>${m.podcast_total}</td>
        <td>${m.meme_total}</td>
        <td>${m.caps_count}</td>
        <td>${m.longest_burst}</td>
        <td>${escapeHtml((m.top_emojis || []).join(" ") || "—")}</td>
      </tr>`
    )
    .join("");
}

function renderBarChart(container, items, compact) {
  const maxVal = Math.max(...items.map((i) => i.value), 1);
  container.innerHTML = items
    .map((item, idx) => {
      const pct = Math.max((item.value / maxVal) * 100, item.value > 0 ? 4 : 1);
      const showLbl = !compact || idx % 3 === 0;
      return `
        <div class="bar-col" title="${escapeHtml(item.label)}: ${item.value} messages">
          ${!compact && item.value > 0 ? `<div class="bar-val">${item.value}</div>` : ""}
          <div class="bar-fill" style="height:${pct}%"></div>
          <div class="bar-lbl">${showLbl ? escapeHtml(item.label) : ""}</div>
        </div>`;
    })
    .join("");
}

// ---- Prompts & Categories ----

async function loadPrompts() {
  const data = await api("/api/prompts");
  state.promptsData = data;
  state.categories = data.categories || [];

  document.getElementById("systemPromptInput").value = data.system_prompt || "";
  document.getElementById("defaultLangSelect").value = data.language || "auto";
  document.getElementById("recapLangSelect").value = data.language || "auto";
  document.getElementById("effectivePromptPreview").textContent = data.effective_preview || "";

  // Preset chips
  const presetsBar = document.getElementById("presetsBar");
  presetsBar.innerHTML = Object.entries(data.presets || {})
    .map(
      ([key, preset]) =>
        `<button class="preset-chip" data-preset="${escapeHtml(key)}" title="${escapeHtml(
          preset.description
        )}">${escapeHtml(preset.name)}</button>`
    )
    .join("");

  presetsBar.querySelectorAll(".preset-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = data.presets[btn.dataset.preset];
      if (p) {
        document.getElementById("systemPromptInput").value = p.prompt;
        showToast(`Loaded preset: ${p.name}. Click "Save Prompt & Categories" to apply.`);
      }
    });
  });

  renderCategoriesList();
}

function renderCategoriesList() {
  const list = document.getElementById("categoriesList");
  list.innerHTML = state.categories
    .map(
      (cat, idx) => `
      <div class="category-row" data-idx="${idx}">
        <input type="checkbox" class="cat-enabled" ${cat.enabled ? "checked" : ""} />
        <input type="text" class="cat-emoji" value="${escapeHtml(cat.emoji)}" maxlength="4" />
        <input type="text" class="cat-title" value="${escapeHtml(cat.title)}" placeholder="Category title" />
        <input type="text" class="cat-desc" value="${escapeHtml(cat.description)}" placeholder="How should the LLM judge this category?" />
        <button class="btn btn-danger cat-remove" title="Remove">✕</button>
      </div>`
    )
    .join("");

  list.querySelectorAll(".category-row").forEach((row) => {
    const idx = Number(row.dataset.idx);
    row.querySelector(".cat-enabled").addEventListener("change", (e) => {
      state.categories[idx].enabled = e.target.checked;
    });
    row.querySelector(".cat-emoji").addEventListener("input", (e) => {
      state.categories[idx].emoji = e.target.value;
    });
    row.querySelector(".cat-title").addEventListener("input", (e) => {
      state.categories[idx].title = e.target.value;
    });
    row.querySelector(".cat-desc").addEventListener("input", (e) => {
      state.categories[idx].description = e.target.value;
    });
    row.querySelector(".cat-remove").addEventListener("click", () => {
      state.categories.splice(idx, 1);
      renderCategoriesList();
    });
  });
}

async function savePrompts() {
  const system_prompt = document.getElementById("systemPromptInput").value.trim();
  const language = document.getElementById("defaultLangSelect").value;
  if (system_prompt.length < 10) {
    showToast("System prompt is too short.", true);
    return;
  }
  const updated = await api("/api/prompts", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      system_prompt,
      categories: state.categories,
      language,
    }),
  });
  document.getElementById("effectivePromptPreview").textContent = updated.effective_preview || "";
  document.getElementById("recapLangSelect").value = updated.language || "auto";
  showToast("System prompt & categories saved!");
}

// ---- Settings ----

async function loadSettings() {
  const s = await api("/api/settings");
  document.getElementById("llmBaseUrlInput").value = s.llm_base_url;
  setModelSelectValue(document.getElementById("llmModelSelect"), s.llm_model);
  document.getElementById("llmNumCtxInput").value = s.llm_num_ctx;
  document.getElementById("llmTempInput").value = s.llm_temperature;
  setModelSelectValue(document.getElementById("recapModelSelect"), s.llm_model);
  document.getElementById("recapTempSlider").value = s.llm_temperature;
  document.getElementById("tempValueLabel").textContent = s.llm_temperature;

  document.getElementById("botTokenHint").textContent = s.telegram_bot_token_configured
    ? `Saved token: ${s.telegram_bot_token_masked} (enter a new token to replace)`
    : "No bot token saved yet.";

  // Whisper transcription settings
  document.getElementById("whisperEnabledCheck").checked = Boolean(s.transcription_enabled);
  document.getElementById("whisperVideosCheck").checked = Boolean(s.transcription_transcribe_videos);
  document.getElementById("whisperModelSelect").value = s.transcription_model || "large-v3-turbo";
  document.getElementById("whisperDeviceSelect").value = s.transcription_device || "auto";
  const wBadge = document.getElementById("whisperDetailBadge");
  wBadge.textContent = s.transcription_available
    ? (s.transcription_enabled ? "Ready (faster-whisper)" : "Disabled")
    : "Not installed";
  wBadge.className = `badge ${s.transcription_available && s.transcription_enabled ? "online" : "offline"}`;

  // Downloader bots
  document.getElementById("downloaderBotsInput").value = (s.downloader_bots || []).join("\n");
}

// ---- Recaps ----

async function generateRecap() {
  if (!state.selectedChatId) {
    showToast("Select or load a Telegram group first.", true);
    return;
  }
  const btn = document.getElementById("generateRecapBtn");
  const spinner = document.getElementById("recapSpinner");
  btn.disabled = true;
  spinner.classList.remove("hidden");

  try {
    const model = document.getElementById("recapModelSelect").value.trim() || null;
    const temperature = parseFloat(document.getElementById("recapTempSlider").value);
    const language = document.getElementById("recapLangSelect").value;

    const result = await api(`/api/chats/${state.selectedChatId}/recap`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        year: Number(state.selectedYear),
        model,
        temperature,
        language,
      }),
    });

    displayRecap(result);
    await loadRecapHistory();
    showToast(`Generated ${result.year} Year Recap using ${result.model}!`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    btn.disabled = false;
    spinner.classList.add("hidden");
  }
}

function displayRecap(recap) {
  state.latestRecapContent = recap.content || "";
  document.getElementById("recapOutputCard").classList.remove("hidden");
  document.getElementById("recapOutputTitle").textContent = `${recap.chat_title || "Group"} — ${recap.year} Year Recap`;
  document.getElementById("recapOutputMeta").textContent = `Model: ${recap.model}${recap.created_at ? " · " + recap.created_at.slice(0, 19).replace("T", " ") + " UTC" : ""}`;
  document.getElementById("recapMarkdownView").innerHTML = renderSimpleMarkdown(recap.content);
  updateSendButtonLabels();
}

async function loadRecapHistory() {
  const qs = state.selectedChatId ? `?chat_id=${state.selectedChatId}` : "";
  const data = await api(`/api/recaps${qs}`);
  state.recaps = data.recaps || [];
  const container = document.getElementById("recapHistoryList");

  if (!state.recaps.length) {
    container.innerHTML = `<p class="muted">No saved recaps yet for this group.</p>`;
    return;
  }

  container.innerHTML = state.recaps
    .map(
      (r, idx) => `
      <div class="history-item" data-idx="${idx}">
        <div>
          <strong>${escapeHtml(r.chat_title || "Group")} (${r.year})</strong>
          <div class="muted">Model: ${escapeHtml(r.model)} · ${escapeHtml(r.created_at.slice(0, 19).replace("T", " "))} UTC</div>
        </div>
        <span class="btn btn-secondary">View</span>
      </div>`
    )
    .join("");

  container.querySelectorAll(".history-item").forEach((el) => {
    el.addEventListener("click", () => {
      displayRecap(state.recaps[Number(el.dataset.idx)]);
      updateSendButtonLabels();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });
}

// ---- Infographics (Generate, Review, Lightbox, Send Package) ----

async function loadInfographics() {
  if (!state.selectedChatId) {
    state.infographics = [];
    state.selectedInfographicIds = new Set();
    renderInfographics();
    return;
  }
  try {
    const data = await api(
      `/api/chats/${state.selectedChatId}/infographics?year=${state.selectedYear}`
    );
    state.infographics = data.images || [];
    state.selectedInfographicIds = new Set(state.infographics.map((img) => img.id));
    renderInfographics();
  } catch (err) {
    state.infographics = [];
    state.selectedInfographicIds = new Set();
    renderInfographics();
  }
}

async function generateInfographics() {
  if (!state.selectedChatId) {
    showToast("Select or load a Telegram group first.", true);
    return;
  }
  const btn = document.getElementById("generateInfographicsBtn");
  btn.disabled = true;
  const oldText = btn.textContent;
  btn.textContent = "🎨 Rendering PNGs...";
  try {
    const language = document.getElementById("recapLangSelect")?.value || "auto";
    const data = await api(`/api/chats/${state.selectedChatId}/infographics`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ year: Number(state.selectedYear), language }),
    });
    state.infographics = data.images || [];
    state.selectedInfographicIds = new Set(state.infographics.map((img) => img.id));
    renderInfographics();
    showToast(`Generated ${state.infographics.length} infographic PNG cards! Review them below before sending.`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = oldText;
  }
}

function renderInfographics() {
  const empty = document.getElementById("infographicsEmpty");
  const grid = document.getElementById("infographicsGrid");
  const meta = document.getElementById("infographicsMeta");

  if (!state.infographics.length) {
    empty.classList.remove("hidden");
    grid.classList.add("hidden");
    grid.innerHTML = "";
    meta.textContent =
      "Generate high-res 1080×1350 PNG cards, preview them, and choose which ones the bot sends to the group";
    updateSendButtonLabels();
    return;
  }

  empty.classList.add("hidden");
  grid.classList.remove("hidden");
  meta.textContent = `${state.selectedInfographicIds.size} of ${state.infographics.length} card(s) selected to send · Click any image to zoom & review`;

  grid.innerHTML = state.infographics
    .map((img) => {
      const checked = state.selectedInfographicIds.has(img.id);
      return `
        <div class="infographic-tile ${checked ? "selected" : ""}" data-id="${escapeHtml(img.id)}">
          <div class="infographic-thumb-wrap" data-zoom-id="${escapeHtml(img.id)}">
            <img src="${escapeHtml(img.url)}" alt="${escapeHtml(img.title)}" loading="lazy" />
            <span class="infographic-zoom-badge">🔍 Zoom</span>
          </div>
          <div class="infographic-meta">
            <label class="infographic-check">
              <input type="checkbox" class="infographic-toggle" data-id="${escapeHtml(img.id)}" ${checked ? "checked" : ""} />
              <span>${escapeHtml(img.title)}</span>
            </label>
            <div class="muted" style="font-size:0.76rem;">${escapeHtml(img.subtitle)}</div>
            <div class="infographic-actions">
              <button class="btn btn-secondary" data-zoom-id="${escapeHtml(img.id)}">👁️ Review</button>
              <a class="btn btn-secondary" href="${escapeHtml(img.url)}" download="${escapeHtml(img.filename)}">⬇️ PNG</a>
            </div>
          </div>
        </div>`;
    })
    .join("");

  grid.querySelectorAll(".infographic-toggle").forEach((cb) => {
    cb.addEventListener("change", (e) => {
      const id = e.target.dataset.id;
      if (e.target.checked) {
        state.selectedInfographicIds.add(id);
      } else {
        state.selectedInfographicIds.delete(id);
      }
      renderInfographics();
    });
  });

  grid.querySelectorAll("[data-zoom-id]").forEach((el) => {
    el.addEventListener("click", () => {
      const target = state.infographics.find((i) => i.id === el.dataset.zoomId);
      if (target) openLightbox(target);
    });
  });

  updateSendButtonLabels();
}

function updateSendButtonLabels() {
  const imgCount = state.selectedInfographicIds.size;
  const hasText = Boolean((state.latestRecapContent || "").trim());
  const parts = [];
  if (imgCount > 0) parts.push(`${imgCount} Image${imgCount > 1 ? "s" : ""}`);
  if (hasText) parts.push("Text Recap");
  const label = parts.length
    ? `✈️ Send ${parts.join(" + ")} to Group`
    : "✈️ Send to Telegram Group";

  const pkgBtn = document.getElementById("sendPackageBtn");
  const txtBtn = document.getElementById("sendTelegramBtn");
  if (pkgBtn) pkgBtn.textContent = label;
  if (txtBtn) txtBtn.textContent = label;
}

function openLightbox(img) {
  document.getElementById("lightboxTitle").textContent = `${img.title} (${img.width}×${img.height} PNG)`;
  document.getElementById("lightboxImg").src = img.url;
  const dl = document.getElementById("lightboxDownload");
  dl.href = img.url;
  dl.download = img.filename;
  document.getElementById("imageLightbox").classList.remove("hidden");
}

function closeLightbox() {
  document.getElementById("imageLightbox").classList.add("hidden");
}

async function sendReviewedPackageToTelegram() {
  if (!state.selectedChatId) {
    showToast("Select a Telegram group first.", true);
    return;
  }
  const imageIds = state.infographics
    .filter((img) => state.selectedInfographicIds.has(img.id))
    .map((img) => img.id);
  const content = (state.latestRecapContent || "").trim();

  if (!imageIds.length && !content) {
    showToast("Generate infographic images and/or a text recap first before sending.", true);
    return;
  }

  const summaryParts = [];
  if (imageIds.length) summaryParts.push(`${imageIds.length} infographic image(s) as a photo album`);
  if (content) summaryParts.push("the reviewed AI text recap");

  if (!confirm(`Send ${summaryParts.join(" + ")} to this Telegram group now?`)) {
    return;
  }

  try {
    const res = await api(`/api/chats/${state.selectedChatId}/send-recap`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content,
        year: Number(state.selectedYear),
        image_ids: imageIds,
      }),
    });
    showToast(
      `Sent to Telegram group: ${res.images_sent} image(s) and ${res.chunks_sent} text message(s)!`
    );
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---- Wire Events ----

function initEvents() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.jump));
  });

  document.getElementById("chatSelect").addEventListener("change", async (e) => {
    state.selectedChatId = Number(e.target.value);
    const activeChat = state.chats.find((c) => c.chat_id === state.selectedChatId);
    updateYearSelect(activeChat?.available_years || [state.currentYear]);
    await loadAnalytics();
    await loadRecapHistory();
    await loadInfographics();
  });

  document.getElementById("yearSelect").addEventListener("change", async (e) => {
    state.selectedYear = Number(e.target.value);
    await loadAnalytics();
    await loadInfographics();
  });

  document.getElementById("refreshBtn").addEventListener("click", async () => {
    await Promise.all([loadStatus(), loadChats()]);
    showToast("Refreshed!");
  });

  document.getElementById("quickRecapBtn").addEventListener("click", () => {
    switchTab("recap");
    generateInfographics();
    generateRecap();
  });

  document.getElementById("generateRecapBtn").addEventListener("click", generateRecap);
  document.getElementById("generateInfographicsBtn").addEventListener("click", generateInfographics);

  document.getElementById("toggleAllInfographicsBtn").addEventListener("click", () => {
    if (!state.infographics.length) return;
    if (state.selectedInfographicIds.size === state.infographics.length) {
      state.selectedInfographicIds.clear();
    } else {
      state.selectedInfographicIds = new Set(state.infographics.map((i) => i.id));
    }
    renderInfographics();
  });

  document.getElementById("sendPackageBtn").addEventListener("click", sendReviewedPackageToTelegram);
  document.getElementById("sendTelegramBtn").addEventListener("click", sendReviewedPackageToTelegram);

  document.getElementById("lightboxCloseBtn").addEventListener("click", closeLightbox);
  document.getElementById("imageLightbox").addEventListener("click", (e) => {
    if (e.target.id === "imageLightbox") closeLightbox();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeLightbox();
  });

  document.getElementById("recapTempSlider").addEventListener("input", (e) => {
    document.getElementById("tempValueLabel").textContent = e.target.value;
  });

  document.getElementById("copyRecapBtn").addEventListener("click", async () => {
    await navigator.clipboard.writeText(state.latestRecapContent);
    showToast("Recap copied to clipboard!");
  });

  document.getElementById("downloadRecapBtn").addEventListener("click", () => {
    const blob = new Blob([state.latestRecapContent], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `telegram-recap-${state.selectedYear}.md`;
    a.click();
    URL.revokeObjectURL(url);
  });

  // Prompt controls
  document.getElementById("savePromptsBtn").addEventListener("click", () => {
    savePrompts().catch((e) => showToast(e.message, true));
  });

  document.getElementById("resetPromptsBtn").addEventListener("click", async () => {
    await api("/api/prompts/reset", { method: "POST" });
    await loadPrompts();
    showToast("Reset system prompt & funny categories to defaults.");
  });

  document.getElementById("addCategoryBtn").addEventListener("click", () => {
    state.categories.push({
      id: `custom_${Date.now()}`,
      emoji: "🌟",
      title: "Custom Category",
      description: "Describe what metric or inside joke the LLM should award here.",
      enabled: true,
    });
    renderCategoriesList();
  });

  // Bot settings
  document.getElementById("saveBotTokenBtn").addEventListener("click", async () => {
    const token = document.getElementById("botTokenInput").value.trim();
    if (!token) {
      showToast("Enter a Telegram Bot Token first.", true);
      return;
    }
    try {
      await api("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ telegram_bot_token: token }),
      });
      document.getElementById("botTokenInput").value = "";
      await loadSettings();
      showToast("Bot token saved! Click Start Bot to connect.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("startBotBtn").addEventListener("click", async () => {
    try {
      const res = await api("/api/bot/start", { method: "POST" });
      await loadStatus();
      if (res.running) {
        showToast(`Bot @${res.bot_username} is now running!`);
      } else {
        showToast(res.last_error || "Bot failed to start.", true);
      }
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("stopBotBtn").addEventListener("click", async () => {
    await api("/api/bot/stop", { method: "POST" });
    await loadStatus();
    showToast("Telegram bot stopped.");
  });

  // Refresh Ollama models buttons
  document.getElementById("refreshSettingsModelsBtn").addEventListener("click", () => {
    refreshModelsFromOllama(true);
  });
  document.getElementById("refreshRecapModelsBtn").addEventListener("click", () => {
    refreshModelsFromOllama(false);
  });

  // LLM settings
  document.getElementById("saveLlmBtn").addEventListener("click", async () => {
    try {
      await api("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          llm_base_url: document.getElementById("llmBaseUrlInput").value.trim(),
          llm_model: document.getElementById("llmModelSelect").value.trim(),
          llm_num_ctx: Number(document.getElementById("llmNumCtxInput").value),
          llm_temperature: Number(document.getElementById("llmTempInput").value),
        }),
      });
      await loadSettings();
      await loadStatus();
      showToast(
        state.status?.llm?.online
          ? `Connected to local ${state.status.llm.provider}!`
          : "Settings saved, but local LLM server appears offline.",
        !state.status?.llm?.online
      );
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Whisper transcription settings
  document.getElementById("saveTranscriptionBtn").addEventListener("click", async () => {
    try {
      await api("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          transcription_enabled: document.getElementById("whisperEnabledCheck").checked,
          transcription_model: document.getElementById("whisperModelSelect").value,
          transcription_device: document.getElementById("whisperDeviceSelect").value,
          transcription_transcribe_videos: document.getElementById("whisperVideosCheck").checked,
        }),
      });
      await loadSettings();
      showToast("Voice & video transcription settings saved!");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Downloader bots attribution settings
  document.getElementById("saveDownloaderBotsBtn").addEventListener("click", async () => {
    const lines = document
      .getElementById("downloaderBotsInput")
      .value.split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    try {
      await api("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ downloader_bots: lines }),
      });
      await loadSettings();
      showToast(`Saved ${lines.length} downloader bot pattern(s)!`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Import JSON
  document.getElementById("uploadJsonBtn").addEventListener("click", async () => {
    const fileInput = document.getElementById("jsonFileInput");
    if (!fileInput.files.length) {
      showToast("Choose a Telegram Desktop result.json file first.", true);
      return;
    }
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    const yf = document.getElementById("importYearFilter").value.trim();
    if (yf) fd.append("year_filter", yf);

    try {
      const res = await api("/api/import/telegram-json", { method: "POST", body: fd });
      const extra = res.downloader_bot_attributed
        ? ` (${res.downloader_bot_attributed} downloader-bot video(s) attributed to senders)`
        : "";
      showToast(`Imported ${res.total_messages_imported} messages${extra}!`);
      fileInput.value = "";
      await loadChats();
      switchTab("dashboard");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Import Local Folder (with optional Whisper transcription)
  document.getElementById("importFolderBtn").addEventListener("click", async () => {
    const folderPath = document.getElementById("exportFolderPathInput").value.trim();
    if (!folderPath) {
      showToast("Enter the local path to your Telegram Desktop export folder first.", true);
      return;
    }
    const btn = document.getElementById("importFolderBtn");
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "⏳ Importing & Transcribing...";
    try {
      const yfRaw = document.getElementById("importYearFilter").value.trim();
      const res = await api("/api/import/telegram-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          folder_path: folderPath,
          year_filter: yfRaw ? Number(yfRaw) : null,
          transcribe_media: document.getElementById("folderTranscribeCheck").checked,
        }),
      });
      showToast(
        `Imported ${res.total_messages_imported} msgs · ${res.downloader_bot_attributed || 0} bot video(s) attributed · ${res.transcribed_count || 0} voice/video transcribed!`
      );
      await loadChats();
      switchTab("dashboard");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  });

  // Demo group
  const loadDemo = async () => {
    try {
      const res = await api("/api/demo/load", { method: "POST" });
      state.selectedChatId = res.chat_id;
      state.selectedYear = res.year;
      await loadChats();
      switchTab("dashboard");
      showToast(`Loaded demo group (${res.messages_created} messages for ${res.year})!`);
    } catch (err) {
      showToast(err.message, true);
    }
  };
  document.getElementById("loadDemoEmptyBtn").addEventListener("click", loadDemo);
  document.getElementById("loadDemoSettingsBtn").addEventListener("click", loadDemo);

  document.getElementById("deleteChatBtn").addEventListener("click", async () => {
    if (!state.selectedChatId) return;
    if (!confirm("Delete the currently selected group and all its stored messages?")) return;
    await api(`/api/chats/${state.selectedChatId}`, { method: "DELETE" });
    state.selectedChatId = null;
    await loadChats();
    showToast("Group deleted.");
  });
}

// ---- Boot ----

async function boot() {
  initEvents();
  try {
    await Promise.all([loadStatus(), loadSettings(), loadPrompts(), loadChats()]);
  } catch (err) {
    showToast(`Startup error: ${err.message}`, true);
  }
}

boot();
