(() => {
  "use strict";

  const LS_BOOKMARKS = "omni_bookmarks_v1";
  const LS_JOURNAL = "omni_journal_v1";
  const LS_SETTINGS = "omni_settings_v1";
  const LS_CACHE = "omni_feed_cache_v1";

  const state = {
    feed: null,
    activeView: "Feed",
    activeGroup: "all",
    activeCategory: "all",
    search: "",
    selectedMood: "平静",
    bookmarks: loadJson(LS_BOOKMARKS, []),
    journals: loadJson(LS_JOURNAL, []),
    settings: Object.assign(
      {
        feedUrl: "",
        serverToken: "",
        gistId: "",
        gistToken: "",
        autoRefreshSec: 30,
      },
      loadJson(LS_SETTINGS, {})
    ),
    currentItem: null,
    sseConnected: false,
    isLoadingFeed: false,
    lastGeneratedAt: "",
  };

  let pollTimer = null;
  let sseSource = null;

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch {}
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      el.hidden = true;
    }, 2400);
  }

  function formatTime(iso) {
    if (!iso) return "";
    const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/);
    if (!m) return iso.slice(0, 16);
    const today = new Date();
    const dStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    return `${m[1]}-${m[2]}-${m[3]}` === dStr ? `今天 ${m[4]}` : `${m[2]}-${m[3]} ${m[4]}`;
  }

  function getCategoryMap() {
    const map = new Map();
    for (const c of state.feed?.categories || []) {
      map.set(c.slug, c);
    }
    return map;
  }

  // ---------------- Theme (Modern Web Guidance dark-mode-toggle) ----------------
  function applyTheme(choice) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (choice === "light" || choice === "dark") {
      try { localStorage.setItem("color-scheme", choice); } catch {}
      meta.content = choice;
    } else {
      try { localStorage.removeItem("color-scheme"); } catch {}
      meta.content = "light dark";
    }
    updateThemeButtons();
  }

  function updateThemeButtons() {
    let saved = "system";
    try { saved = localStorage.getItem("color-scheme") || "system"; } catch {}
    document.querySelectorAll(".seg-btn[data-theme]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.theme === saved);
    });
  }

  function updateRefreshButtons() {
    const sec = Number(state.settings.autoRefreshSec ?? 30);
    document.querySelectorAll(".seg-btn[data-refresh]").forEach((btn) => {
      btn.classList.toggle("is-active", Number(btn.dataset.refresh) === sec);
    });
    updateLivePill();
  }

  function updateLivePill() {
    const pill = document.getElementById("liveStatusPill");
    const txt = document.getElementById("liveStatusText");
    if (!pill || !txt) return;
    const sec = Number(state.settings.autoRefreshSec ?? 30);
    if (state.sseConnected) {
      pill.classList.add("is-live");
      txt.textContent = "SSE 实时";
    } else if (sec > 0) {
      pill.classList.add("is-live");
      txt.textContent = sec >= 60 ? `实时 ${sec / 60}分` : `实时 ${sec}s`;
    } else {
      pill.classList.remove("is-live");
      txt.textContent = "手动刷新";
    }
  }

  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme") {
      document.querySelector('meta[name="color-scheme"]').content = e.newValue ?? "light dark";
      updateThemeButtons();
    }
  });

  // ---------------- Safari Light-Dismiss Fallback for <dialog closedby="any"> ----------------
  function wireDialogLightDismiss(dialog) {
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dialog.addEventListener("click", (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const inside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!inside) dialog.close();
      });
    }
  }

  // ---------------- Real-Time Auto-Refresh & SSE Stream ----------------
  function resolveStreamUrl() {
    if (state.settings.feedUrl) {
      if (state.settings.feedUrl.endsWith("/api/feed")) {
        return state.settings.feedUrl.replace(/\/api\/feed$/, "/api/stream");
      }
      return null;
    }
    return "./api/stream";
  }

  function startSSE() {
    stopSSE();
    const streamUrl = resolveStreamUrl();
    if (!streamUrl || typeof EventSource === "undefined") return;
    if (Number(state.settings.autoRefreshSec ?? 30) === 0) return;

    try {
      const es = new EventSource(streamUrl);
      sseSource = es;
      es.addEventListener("connected", () => {
        state.sseConnected = true;
        updateLivePill();
      });
      es.addEventListener("feed_updated", () => {
        loadFeed(false, true);
      });
      es.onerror = () => {
        // Static GitHub Pages has no /api/stream: close cleanly and rely on silent polling
        state.sseConnected = false;
        updateLivePill();
        stopSSE();
      };
    } catch {
      state.sseConnected = false;
      updateLivePill();
    }
  }

  function stopSSE() {
    if (sseSource) {
      try { sseSource.close(); } catch {}
      sseSource = null;
    }
    state.sseConnected = false;
    updateLivePill();
  }

  function restartAutoRefresh() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
    const sec = Number(state.settings.autoRefreshSec ?? 30);
    updateLivePill();
    if (sec <= 0 || document.visibilityState !== "visible") {
      stopSSE();
      return;
    }
    if (!sseSource) startSSE();
    pollTimer = setInterval(() => {
      if (document.visibilityState === "visible" && navigator.onLine !== false) {
        loadFeed(false, true);
      }
    }, sec * 1000);
  }

  // ---------------- Feed Loading ----------------
  async function loadFeed(triggerServerRefresh = false, silent = false) {
    if (state.isLoadingFeed) return;
    state.isLoadingFeed = true;
    const sub = document.getElementById("statusSubtitle");
    if (!silent) {
      sub.textContent = "正在拉取 17 类最新情报…";
    }

    try {
      // Optional live refresh on self-hosted server
      if (triggerServerRefresh && !state.settings.feedUrl) {
        try {
          await fetch("./api/refresh", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: "breaking", no_push: true }),
          });
        } catch {}
      }

      const sep = state.settings.feedUrl?.includes("?") ? "&" : "?";
      const urls = state.settings.feedUrl
        ? [`${state.settings.feedUrl}${sep}t=${Date.now()}`]
        : [`./api/feed?t=${Date.now()}`, `./data/feed.json?t=${Date.now()}`];

      let data = null;
      for (const u of urls) {
        try {
          const res = await fetch(u, { cache: "no-store" });
          if (res.ok) {
            data = await res.json();
            break;
          }
        } catch {}
      }

      if (!data) {
        if (!silent) {
          data = loadJson(LS_CACHE, null);
          if (data) showToast("当前离线，已显示最近缓存数据");
        } else {
          return;
        }
      } else {
        saveJson(LS_CACHE, data);
      }

      if (!data) {
        sub.textContent = "暂无数据，请先运行抓取流水线";
        return;
      }

      const prevGen = state.lastGeneratedAt;
      const prevIds = new Set((state.feed?.items || []).map((x) => x.id));
      const newCount = prevIds.size
        ? (data.items || []).filter((x) => !prevIds.has(x.id)).length
        : 0;

      // Silent auto-refresh: skip heavy DOM repaint if feed hasn't changed
      if (silent && prevGen && data.generated_at === prevGen && newCount === 0) {
        return;
      }

      state.feed = data;
      state.lastGeneratedAt = data.generated_at || "";
      sub.textContent = `${data.solar_term || ""} · 更新于 ${formatTime(data.generated_at)} · 共 ${data.total_items || 0} 条`;
      renderAll();
      if (!silent) {
        handleDeepLinkHash();
      } else if (newCount > 0) {
        showToast(`✨ 实时自动刷新：新增 ${newCount} 条最新情报`);
      }
    } finally {
      state.isLoadingFeed = false;
    }
  }

  // ---------------- Rendering ----------------
  function renderAll() {
    renderBreaking();
    renderCategoryStrip();
    renderFeedList();
    renderCategoryGrid();
    renderJournalPrompt();
    renderJournalList();
    renderBookmarks();
    renderSystemInfo();
  }

  function renderBreaking() {
    const banner = document.getElementById("breakingBanner");
    const list = document.getElementById("breakingList");
    const breaking = (state.feed?.breaking || []).slice(0, 4);
    if (!breaking.length || state.search) {
      banner.hidden = true;
      return;
    }
    banner.hidden = false;
    document.getElementById("breakingCount").textContent = `${breaking.length} 条重点`;
    list.replaceChildren();
    for (const item of breaking) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "breaking-row";
      const titleSpan = document.createElement("span");
      titleSpan.textContent = (item.priority === 0 ? "🔴 " : "⚡ ") + item.title;
      const t = document.createElement("time");
      t.textContent = formatTime(item.published_at);
      btn.append(titleSpan, t);
      btn.addEventListener("click", () => openReader(item));
      list.appendChild(btn);
    }
  }

  function renderCategoryStrip() {
    const strip = document.getElementById("categoryStrip");
    strip.replaceChildren();
    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "chip" + (state.activeCategory === "all" ? " is-active" : "");
    allBtn.textContent = "全部";
    allBtn.addEventListener("click", () => {
      state.activeCategory = "all";
      renderCategoryStrip();
      renderFeedList();
    });
    strip.appendChild(allBtn);

    for (const c of state.feed?.categories || []) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip" + (state.activeCategory === c.slug ? " is-active" : "");
      btn.textContent = `${c.num}.${c.icon}${c.short_name}`;
      btn.addEventListener("click", () => {
        state.activeCategory = c.slug;
        state.activeGroup = "all";
        updateGroupChips();
        renderCategoryStrip();
        renderFeedList();
      });
      strip.appendChild(btn);
    }
  }

  function createFeedCard(item, catMap, index) {
    const cat = catMap.get(item.category);
    const article = document.createElement("article");
    article.className = "feed-card" + (index >= 4 ? " deferred-card" : "");
    article.tabIndex = 0;

    const top = document.createElement("div");
    top.className = "card-top";

    const badge = document.createElement("span");
    badge.className = "cat-badge";
    badge.textContent = cat ? `${cat.num}. ${cat.icon} ${cat.name}` : item.category;
    top.appendChild(badge);

    const rightBadges = document.createElement("span");
    rightBadges.className = "card-badges";

    if (item.original_lang && item.original_lang !== "zh") {
      const langNames = { en: "英译中", ja: "日译中", de: "德译中", fr: "法译中", es: "西译中", auto: "外译中" };
      const lp = document.createElement("span");
      lp.className = "lang-pill";
      lp.textContent = `🌍 ${item.region || "全球"} · ${langNames[item.original_lang] || "外译中"}`;
      rightBadges.appendChild(lp);
    }

    if (item.priority === 0 || item.priority === 1) {
      const prio = document.createElement("span");
      prio.className = item.priority === 0 ? "prio-p0" : "prio-p1";
      prio.textContent = item.priority === 0 ? "P0 重大突发" : "P1 重要必读";
      rightBadges.appendChild(prio);
    }
    if (rightBadges.childNodes.length) {
      top.appendChild(rightBadges);
    }

    const title = document.createElement("h3");
    title.className = "card-title";
    title.textContent = item.title;

    const summary = document.createElement("p");
    summary.className = "card-summary";
    summary.textContent = item.summary;

    article.append(top, title, summary);

    if (item.ai_insight) {
      const ins = document.createElement("div");
      ins.className = "card-insight";
      ins.textContent = `💡 AI干货：${item.ai_insight}`;
      article.appendChild(ins);
    }

    const meta = document.createElement("div");
    meta.className = "card-meta";
    const src = document.createElement("span");
    src.textContent = item.region && item.region !== "中国" ? `${item.source} (${item.region})` : item.source;
    const tm = document.createElement("time");
    tm.textContent = formatTime(item.published_at);
    meta.append(src, tm);
    article.appendChild(meta);

    article.addEventListener("click", () => openReader(item));
    article.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openReader(item);
      }
    });
    return article;
  }

  function renderFeedList() {
    const container = document.getElementById("feedList");
    const catMap = getCategoryMap();
    const q = state.search.trim().toLowerCase();

    const filtered = (state.feed?.items || []).filter((it) => {
      if (state.activeCategory !== "all" && it.category !== state.activeCategory) return false;
      if (state.activeGroup === "breaking" && it.priority > 1) return false;
      if (state.activeGroup === "global" && (!it.original_lang || it.original_lang === "zh") && it.region === "中国") return false;
      if (state.activeGroup === "realtime" && catMap.get(it.category)?.group !== "realtime") return false;
      if (state.activeGroup === "knowledge" && catMap.get(it.category)?.group !== "knowledge") return false;
      if (q) {
        const hay = `${it.title} ${it.original_title || ""} ${it.summary} ${it.content} ${it.source} ${it.region || ""} ${(it.tags || []).join(" ")}`.toLowerCase();
        return hay.includes(q);
      }
      return true;
    });

    container.replaceChildren();
    if (!filtered.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "该筛选条件下暂无内容，点右上角 🔄 刷新试试";
      container.appendChild(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    filtered.forEach((it, idx) => frag.appendChild(createFeedCard(it, catMap, idx)));
    container.appendChild(frag);
  }

  function renderCategoryGrid() {
    const grid = document.getElementById("categoryGrid");
    const counts = state.feed?.category_counts || {};
    grid.replaceChildren();
    for (const c of state.feed?.categories || []) {
      const tile = document.createElement("button");
      tile.type = "button";
      tile.className = "cat-tile";

      const top = document.createElement("div");
      top.className = "cat-tile-top";
      const icon = document.createElement("span");
      icon.className = "cat-tile-icon";
      icon.textContent = c.icon;
      const cnt = document.createElement("span");
      cnt.className = "cat-tile-count";
      cnt.textContent = c.slug === "life_journal" ? `${state.journals.length} 篇日记` : `${counts[c.slug] || 0} 条`;
      top.append(icon, cnt);

      const name = document.createElement("div");
      name.className = "cat-tile-name";
      name.textContent = `${c.num}. ${c.name}`;

      const desc = document.createElement("div");
      desc.className = "cat-tile-desc";
      desc.textContent = c.description;

      tile.append(top, name, desc);
      tile.addEventListener("click", () => {
        if (c.slug === "life_journal") {
          switchView("Journal");
        } else {
          state.activeCategory = c.slug;
          state.activeGroup = "all";
          updateGroupChips();
          switchView("Feed");
          renderCategoryStrip();
          renderFeedList();
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      });
      grid.appendChild(tile);
    }
  }

  // ---------------- Article Reader Dialog ----------------
  function isBookmarked(id) {
    return state.bookmarks.some((b) => b.id === id);
  }

  function openReader(item) {
    state.currentItem = item;
    const cat = getCategoryMap().get(item.category);
    document.getElementById("readerBadge").textContent = cat
      ? `${cat.num}. ${cat.icon} ${cat.name}`
      : item.category;
    document.getElementById("readerTitle").textContent = item.title;
    const regionPart = item.region && item.region !== "中国" ? ` · 🌍 ${item.region}` : "";
    document.getElementById("readerMeta").textContent = `${item.source}${regionPart} · ${formatTime(item.published_at)}`;

    const insBox = document.getElementById("readerInsight");
    if (item.ai_insight) {
      insBox.hidden = false;
      insBox.textContent = `💡 AI 核心提炼：${item.ai_insight}`;
    } else {
      insBox.hidden = true;
    }

    document.getElementById("readerBody").textContent = item.content || item.summary;

    const tagsWrap = document.getElementById("readerTags");
    tagsWrap.replaceChildren();
    for (const tag of item.tags || []) {
      const span = document.createElement("span");
      span.className = "tag-pill";
      span.textContent = `#${tag}`;
      tagsWrap.appendChild(span);
    }

    const bmBtn = document.getElementById("readerBookmarkBtn");
    bmBtn.textContent = isBookmarked(item.id) ? "★ 已收藏" : "☆ 收藏";

    const linkEl = document.getElementById("readerSourceLink");
    if (item.url && /^https?:\/\//i.test(item.url)) {
      linkEl.href = item.url;
      linkEl.hidden = false;
    } else {
      linkEl.hidden = true;
    }

    document.getElementById("readerDialog").showModal();
  }

  function handleDeepLinkHash() {
    const hash = window.location.hash || "";
    const m = hash.match(/item=([^&]+)/);
    if (!m || !state.feed?.items) return;
    const id = decodeURIComponent(m[1]);
    const found = state.feed.items.find((it) => it.id === id);
    if (found) {
      openReader(found);
      history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }

  // ---------------- 12. 记录生活 (Life Journal + Cloud Sync) ----------------
  function renderJournalPrompt() {
    const promptItem = (state.feed?.items || []).find((it) => it.category === "life_journal");
    document.getElementById("journalPromptBody").textContent =
      promptItem?.content ||
      "1. 今天哪件小事让你觉得舒心或值得感激？\n2. 今天学到了什么新认知？\n3. 明天最重要的一件事是什么？";
  }

  function renderJournalList() {
    const list = document.getElementById("journalList");
    list.replaceChildren();
    if (!state.journals.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "还没有生活记录，写下今天的第一条微日记吧 ✍️";
      list.appendChild(empty);
      return;
    }

    const sorted = [...state.journals].sort((a, b) => (b.updated_at || b.date).localeCompare(a.updated_at || a.date));
    for (const entry of sorted) {
      const card = document.createElement("article");
      card.className = "journal-item";

      const head = document.createElement("div");
      head.className = "journal-item-head";
      const left = document.createElement("span");
      left.textContent = `${entry.date} · ${entry.mood || "平静"}`;
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-danger-link";
      delBtn.textContent = "删除";
      delBtn.addEventListener("click", () => deleteJournalEntry(entry.id));
      head.append(left, delBtn);
      card.appendChild(head);

      if (entry.title) {
        const h3 = document.createElement("h3");
        h3.className = "card-title";
        h3.textContent = entry.title;
        card.appendChild(h3);
      }

      const body = document.createElement("div");
      body.className = "journal-item-body";
      body.textContent = entry.body;
      card.appendChild(body);

      if ((entry.tags || []).length) {
        const tagRow = document.createElement("div");
        tagRow.className = "tag-row";
        for (const t of entry.tags) {
          const pill = document.createElement("span");
          pill.className = "tag-pill";
          pill.textContent = `#${t}`;
          tagRow.appendChild(pill);
        }
        card.appendChild(tagRow);
      }
      list.appendChild(card);
    }
  }

  async function addJournalEntry(title, body, tags) {
    const now = new Date();
    const date = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    const entry = {
      id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
      date,
      mood: state.selectedMood,
      title: title.trim(),
      body: body.trim(),
      tags,
      created_at: now.toISOString(),
      updated_at: now.toISOString(),
    };
    state.journals.unshift(entry);
    saveJson(LS_JOURNAL, state.journals);
    renderJournalList();
    renderCategoryGrid();
    showToast("已保存到「记录生活」");

    // Push to self-hosted API if running on self-hosted server
    try {
      const headers = { "Content-Type": "application/json" };
      if (state.settings.serverToken) headers.Authorization = `Bearer ${state.settings.serverToken}`;
      await fetch("./api/journal", { method: "POST", headers, body: JSON.stringify(entry) });
    } catch {}
  }

  async function deleteJournalEntry(id) {
    state.journals = state.journals.filter((j) => j.id !== id);
    saveJson(LS_JOURNAL, state.journals);
    renderJournalList();
    renderCategoryGrid();
    showToast("已删除该条记录");
    try {
      const headers = {};
      if (state.settings.serverToken) headers.Authorization = `Bearer ${state.settings.serverToken}`;
      await fetch(`./api/journal/${encodeURIComponent(id)}`, { method: "DELETE", headers });
    } catch {}
  }

  function mergeJournals(remoteList) {
    const map = new Map();
    for (const item of [...state.journals, ...(remoteList || [])]) {
      const prev = map.get(item.id);
      if (!prev || (item.updated_at || "") > (prev.updated_at || "")) {
        map.set(item.id, item);
      }
    }
    state.journals = Array.from(map.values()).sort((a, b) =>
      (b.updated_at || b.date).localeCompare(a.updated_at || a.date)
    );
    saveJson(LS_JOURNAL, state.journals);
    renderJournalList();
    renderCategoryGrid();
  }

  async function syncJournals() {
    // Mode A: Private GitHub Gist zero-server sync (works across Redmi K70 & iPhone 16 Pro!)
    if (state.settings.gistToken) {
      showToast("正在通过私人 Gist 同步双机日记…");
      try {
        const headers = {
          Authorization: `Bearer ${state.settings.gistToken}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
        };
        if (state.settings.gistId) {
          const getRes = await fetch(`https://api.github.com/gists/${state.settings.gistId}`, { headers });
          if (getRes.ok) {
            const gist = await getRes.json();
            const raw = gist.files?.["omni_life_journal.json"]?.content;
            if (raw) mergeJournals(JSON.parse(raw));
          }
          const patchRes = await fetch(`https://api.github.com/gists/${state.settings.gistId}`, {
            method: "PATCH",
            headers,
            body: JSON.stringify({
              files: { "omni_life_journal.json": { content: JSON.stringify(state.journals, null, 2) } },
            }),
          });
          if (!patchRes.ok) throw new Error(`HTTP ${patchRes.status}`);
          showToast("✅ 私人 Gist 双向同步成功");
          return;
        } else {
          const createRes = await fetch("https://api.github.com/gists", {
            method: "POST",
            headers,
            body: JSON.stringify({
              description: "Omni Info Pulse Private Life Journal Sync",
              public: false,
              files: { "omni_life_journal.json": { content: JSON.stringify(state.journals, null, 2) } },
            }),
          });
          if (!createRes.ok) throw new Error(`HTTP ${createRes.status}`);
          const created = await createRes.json();
          state.settings.gistId = created.id;
          saveJson(LS_SETTINGS, state.settings);
          document.getElementById("gistIdInput").value = created.id;
          showToast(`✅ 已创建私人 Gist (${created.id.slice(0, 8)}…)，另一台手机填入相同 ID 即可同步`);
          return;
        }
      } catch (err) {
        showToast(`Gist 同步失败：${err.message}`);
        return;
      }
    }

    // Mode B: Self-hosted Server SQLite API
    try {
      const headers = {};
      if (state.settings.serverToken) headers.Authorization = `Bearer ${state.settings.serverToken}`;
      const res = await fetch("./api/journal", { headers });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      mergeJournals(data.entries || []);
      for (const entry of state.journals) {
        await fetch("./api/journal", {
          method: "POST",
          headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify(entry),
        });
      }
      showToast("✅ 已与自建服务器完成双机同步");
    } catch {
      showToast("请在 ⚙️ 设置中配置私人 Gist 或连接自建服务器开启云同步");
    }
  }

  function exportJournalsMarkdown() {
    if (!state.journals.length) {
      showToast("暂无可导出的生活记录");
      return;
    }
    const lines = ["# 📔 我的生活记录本（Omni 情报站导出）\n"];
    for (const j of state.journals) {
      lines.push(`## ${j.date}｜${j.mood || "平静"}${j.title ? " · " + j.title : ""}`);
      if ((j.tags || []).length) lines.push(`标签：${j.tags.map((t) => "#" + t).join(" ")}`);
      lines.push(`\n${j.body}\n\n---\n`);
    }
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `life-journal-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
    showToast("已导出 Markdown 日记文件");
  }

  // ---------------- Bookmarks ----------------
  function renderBookmarks() {
    const list = document.getElementById("bookmarkList");
    const catMap = getCategoryMap();
    list.replaceChildren();
    if (!state.bookmarks.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "还没有收藏的干货，点开任意卡片点击 ☆ 收藏即可离线保存";
      list.appendChild(empty);
      return;
    }
    state.bookmarks.forEach((it, idx) => list.appendChild(createFeedCard(it, catMap, idx)));
  }

  function renderSystemInfo() {
    const box = document.getElementById("systemInfoBox");
    if (!state.feed) return;
    const ch = (state.feed.push_channels || []).join("、") || "仅 Web / 红米 APK 离线轮询";
    box.textContent =
      `最近抓取时间：${state.feed.generated_at || "-"}\n` +
      `当前二十四节气：${state.feed.solar_term || "-"}\n` +
      `AI 精炼引擎：${state.feed.ai_provider || "rules-only"}\n` +
      `已启用推送通道：${ch}`;
  }

  // ---------------- Navigation & Event Wiring ----------------
  function switchView(viewName) {
    state.activeView = viewName;
    for (const v of ["Feed", "Categories", "Journal", "Bookmarks"]) {
      document.getElementById(`view${v}`).hidden = v !== viewName;
    }
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.view === viewName);
    });
    document.getElementById("searchBarWrap").hidden = viewName !== "Feed";
  }

  function updateGroupChips() {
    document.querySelectorAll(".filter-tabs .chip").forEach((c) => {
      c.classList.toggle("is-active", c.dataset.group === state.activeGroup);
    });
  }

  function init() {
    wireDialogLightDismiss(document.getElementById("readerDialog"));
    wireDialogLightDismiss(document.getElementById("settingsDialog"));
    updateThemeButtons();

    // Bottom navigation
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    // Quick group filters
    document.querySelectorAll(".filter-tabs .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeGroup = btn.dataset.group;
        state.activeCategory = "all";
        updateGroupChips();
        renderCategoryStrip();
        renderFeedList();
      });
    });

    // Search
    const searchInput = document.getElementById("searchInput");
    const clearBtn = document.getElementById("clearSearchBtn");
    searchInput.addEventListener("input", () => {
      state.search = searchInput.value;
      clearBtn.hidden = !state.search;
      renderBreaking();
      renderFeedList();
    });
    clearBtn.addEventListener("click", () => {
      searchInput.value = "";
      state.search = "";
      clearBtn.hidden = true;
      renderBreaking();
      renderFeedList();
    });

    // Header actions
    document.getElementById("liveStatusPill").addEventListener("click", () => {
      loadFeed(true, false);
      showToast("正在实时同步最新情报…");
    });

    document.getElementById("refreshBtn").addEventListener("click", () => {
      loadFeed(true, false);
      showToast("正在刷新最新资讯…");
    });

    document.getElementById("settingsBtn").addEventListener("click", () => {
      document.getElementById("feedUrlInput").value = state.settings.feedUrl || "";
      document.getElementById("serverTokenInput").value = state.settings.serverToken || "";
      document.getElementById("gistIdInput").value = state.settings.gistId || "";
      document.getElementById("gistTokenInput").value = state.settings.gistToken || "";
      updateThemeButtons();
      updateRefreshButtons();
      document.getElementById("settingsDialog").showModal();
    });

    document.getElementById("closeSettingsBtn").addEventListener("click", () => {
      document.getElementById("settingsDialog").close();
    });

    document.querySelectorAll(".seg-btn[data-theme]").forEach((btn) => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.theme));
    });

    document.querySelectorAll(".seg-btn[data-refresh]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.settings.autoRefreshSec = Number(btn.dataset.refresh);
        saveJson(LS_SETTINGS, state.settings);
        updateRefreshButtons();
        restartAutoRefresh();
        showToast(
          state.settings.autoRefreshSec > 0
            ? `已开启每 ${state.settings.autoRefreshSec} 秒实时自动刷新`
            : "已切换为手动刷新"
        );
      });
    });

    document.getElementById("saveSettingsBtn").addEventListener("click", () => {
      state.settings = Object.assign({}, state.settings, {
        feedUrl: document.getElementById("feedUrlInput").value.trim(),
        serverToken: document.getElementById("serverTokenInput").value.trim(),
        gistId: document.getElementById("gistIdInput").value.trim(),
        gistToken: document.getElementById("gistTokenInput").value.trim(),
      });
      saveJson(LS_SETTINGS, state.settings);
      document.getElementById("settingsDialog").close();
      showToast("设置已保存");
      stopSSE();
      loadFeed(false, false);
      restartAutoRefresh();
    });

    // Reader dialog actions
    document.getElementById("closeReaderBtn").addEventListener("click", () => {
      document.getElementById("readerDialog").close();
    });

    document.getElementById("readerBookmarkBtn").addEventListener("click", () => {
      const it = state.currentItem;
      if (!it) return;
      if (isBookmarked(it.id)) {
        state.bookmarks = state.bookmarks.filter((b) => b.id !== it.id);
        showToast("已取消收藏");
      } else {
        state.bookmarks.unshift(it);
        showToast("已加入离线收藏夹");
      }
      saveJson(LS_BOOKMARKS, state.bookmarks);
      document.getElementById("readerBookmarkBtn").textContent = isBookmarked(it.id) ? "★ 已收藏" : "☆ 收藏";
      renderBookmarks();
    });

    document.getElementById("readerQuoteBtn").addEventListener("click", () => {
      const it = state.currentItem;
      if (!it) return;
      document.getElementById("readerDialog").close();
      switchView("Journal");
      document.getElementById("journalTitle").value = `摘录｜${it.title.slice(0, 32)}`;
      document.getElementById("journalBody").value = `【摘录自：${it.source}】\n${it.ai_insight || it.summary}\n\n我的思考：`;
      document.getElementById("journalBody").focus();
    });

    // Journal form
    document.querySelectorAll(".mood-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedMood = btn.dataset.mood;
        document.querySelectorAll(".mood-chip").forEach((b) => b.classList.toggle("is-active", b === btn));
      });
    });

    document.getElementById("journalForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const titleEl = document.getElementById("journalTitle");
      const bodyEl = document.getElementById("journalBody");
      const tagsEl = document.getElementById("journalTags");
      if (!bodyEl.value.trim()) return;
      const tags = tagsEl.value
        .split(/[\s,，]+/)
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 5);
      addJournalEntry(titleEl.value, bodyEl.value, tags);
      titleEl.value = "";
      bodyEl.value = "";
      tagsEl.value = "";
    });

    document.getElementById("syncJournalBtn").addEventListener("click", syncJournals);
    document.getElementById("exportJournalBtn").addEventListener("click", exportJournalsMarkdown);

    // Battery-friendly visibility-aware real-time auto-refresh
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") {
        if (Number(state.settings.autoRefreshSec ?? 30) > 0) {
          loadFeed(false, true);
        }
        restartAutoRefresh();
      } else {
        restartAutoRefresh();
      }
    });

    window.addEventListener("online", () => {
      if (Number(state.settings.autoRefreshSec ?? 30) > 0) {
        loadFeed(false, true);
        restartAutoRefresh();
      }
    });

    // Bridge for Redmi K70 native APK FeedPollService foreground push
    window.omniAutoRefresh = () => loadFeed(false, true);

    // Register Service Worker for offline PWA support
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }

    window.addEventListener("hashchange", handleDeepLinkHash);
    updateRefreshButtons();
    loadFeed(false, false);
    restartAutoRefresh();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
