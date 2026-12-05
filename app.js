(() => {
  "use strict";

  const TARGET_STORIES = 10;
  const THEME_STORAGE_KEY = "hilltop-dispatch-theme";

  const SOURCE_COLORS = {
    "the-hoya": "#041e42",
    "georgetown-edu": "#1b365d",
    "georgetown-voice": "#7c2d12",
    "guhoyas": "#0f4c81",
    "national-press": "#4b5563",
  };

  // Verified fallback snapshot if user is offline or opens without server.py & CORS proxies fail
  const FALLBACK_ITEMS = [
    {
      id: "fallback-1",
      title: "Three Georgetown Students Named 2027 Rhodes Scholars",
      summary: "Seniors Maya Luthi and Elizabeth Koenck alongside graduate student Jupiter Huang were selected for the prestigious Rhodes Scholarship to study at Oxford.",
      url: "https://www.georgetown.edu/news/",
      source: "Georgetown University",
      feed_id: "georgetown-edu",
      category: "University News",
      published_at: "2026-11-23T15:00:00Z",
      reading_minutes: 4,
      reading_label: "4 min read",
    },
    {
      id: "fallback-2",
      title: "Wes Moore Commemorates GU272, Descendants",
      summary: "Maryland Governor Wes Moore reflected on historical memory, reconciliation, and ongoing partnerships with descendants of the 272 enslaved people sold by Maryland Jesuits in 1838.",
      url: "https://thehoya.com/",
      source: "The Hoya",
      feed_id: "the-hoya",
      category: "Campus News",
      published_at: "2026-11-24T12:20:00Z",
      reading_minutes: 5,
      reading_label: "5 min read",
    },
    {
      id: "fallback-3",
      title: "Georgetown Launches 'The Two Year Stay' Housing Pilot for Juniors and Seniors",
      summary: "The new pilot allows rising juniors to select four-person apartments in Byrnes and Hayden halls with locked-in housing and pricing consistency across two years.",
      url: "https://georgetownvoice.com/",
      source: "The Georgetown Voice",
      feed_id: "georgetown-voice",
      category: "Student Magazine",
      published_at: "2026-11-21T16:30:00Z",
      reading_minutes: 4,
      reading_label: "4 min read",
    },
    {
      id: "fallback-4",
      title: "University Reviews International Student CPT Policies After Federal Court Ruling",
      summary: "Following a temporary federal injunction blocking DHS restrictions on Curricular Practical Training, the Office of Global Services announced a policy review.",
      url: "https://thehoya.com/",
      source: "The Hoya",
      feed_id: "the-hoya",
      category: "Campus Policy",
      published_at: "2026-11-20T14:00:00Z",
      reading_minutes: 4,
      reading_label: "4 min read",
    },
    {
      id: "fallback-5",
      title: "President Peñalver Joins Cal Newport and Helen Toner for 'Tool or Tyrant' AI Forum",
      summary: "Faculty, students, and Georgetown CSET leaders gathered on the Hilltop to examine how universities and policymakers can govern rapidly advancing AI systems.",
      url: "https://www.georgetown.edu/news/",
      source: "Georgetown University",
      feed_id: "georgetown-edu",
      category: "AI & Research",
      published_at: "2026-11-19T18:15:00Z",
      reading_minutes: 5,
      reading_label: "5 min read",
    },
    {
      id: "fallback-6",
      title: "Faculty Senate Briefed on Five-Year Strategic Vision and Capitol Campus Expansion",
      summary: "University leadership outlined research competitiveness initiatives, an institutional AI framework, and next milestones for Georgetown's Capitol Campus.",
      url: "https://thehoya.com/",
      source: "The Hoya",
      feed_id: "the-hoya",
      category: "Administration",
      published_at: "2026-11-18T17:00:00Z",
      reading_minutes: 6,
      reading_label: "6 min read",
    },
    {
      id: "fallback-7",
      title: "Georgetown Study Links Providing Emotional Support to Younger-Looking Brains",
      summary: "Psychology research led by Prof. Casey Brown indicates that regularly supporting others emotionally correlates with measurable markers of brain health.",
      url: "https://www.georgetown.edu/news/",
      source: "Georgetown University",
      feed_id: "georgetown-edu",
      category: "Research",
      published_at: "2026-11-17T13:45:00Z",
      reading_minutes: 3,
      reading_label: "3 min read",
    },
    {
      id: "fallback-8",
      title: "With Glass and Embroidery, Georgetown Art Exhibits Explore Identity and Memory",
      summary: "Campus galleries showcase works by contemporary artists blending traditional textile craft and sculptural glass to examine personal and collective histories.",
      url: "https://georgetownvoice.com/",
      source: "The Georgetown Voice",
      feed_id: "georgetown-voice",
      category: "Arts & Culture",
      published_at: "2026-11-16T15:10:00Z",
      reading_minutes: 5,
      reading_label: "5 min read",
    },
    {
      id: "fallback-9",
      title: "Georgetown Faces Nationally Ranked Opposition at Rady Children's Invitational",
      summary: "Men's basketball prepares for non-conference tournament play as the Hoyas test their revamped rotation against top-ten competition.",
      url: "https://guhoyas.com/",
      source: "GU Hoyas Athletics",
      feed_id: "guhoyas",
      category: "Hoyas Sports",
      published_at: "2026-11-22T20:00:00Z",
      reading_minutes: 3,
      reading_label: "3 min read",
    },
    {
      id: "fallback-10",
      title: "Georgetown Concludes 'Called to Be' Campaign With $3.15 Billion Raised",
      summary: "The eight-year university-wide fundraising campaign surpassed its goal to expand financial aid, faculty chairs, and interdisciplinary centers.",
      url: "https://www.georgetown.edu/",
      source: "Higher Ed Press",
      feed_id: "national-press",
      category: "In the News",
      published_at: "2026-10-30T14:30:00Z",
      reading_minutes: 4,
      reading_label: "4 min read",
    },
  ];

  const state = {
    sourceFilter: "all",
    loading: false,
    items: [],
  };

  const els = {
    grid: document.getElementById("news-grid"),
    refreshBtn: document.getElementById("refresh-btn"),
    refreshLabel: document.getElementById("refresh-label"),
    statusPill: document.getElementById("status-pill"),
    statusText: document.getElementById("status-text"),
    lastUpdated: document.getElementById("last-updated"),
    editionDate: document.getElementById("edition-date"),
    themeToggle: document.getElementById("theme-toggle"),
    filterChips: document.querySelectorAll(".filter-chip"),
    noticeBanner: document.getElementById("notice-banner"),
    noticeMessage: document.getElementById("notice-message"),
    noticeRetry: document.getElementById("notice-retry"),
  };

  function initTheme() {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved || (prefersDark ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "light";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_STORAGE_KEY, next);
  }

  function formatEditionDate() {
    const now = new Date();
    els.editionDate.textContent = now.toLocaleDateString("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    });
  }

  function formatRelativeTime(isoString) {
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "Recent";
    const diffSeconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    if (diffSeconds < 60) return "Just now";
    const minutes = Math.floor(diffSeconds / 60);
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    const days = Math.floor(hours / 24);
    if (days < 7) return `${days}d ago`;
    return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  }

  function getMonogram(source) {
    const words = (source || "GU")
      .replace(/[^a-zA-Z0-9\s]/g, " ")
      .trim()
      .split(/\s+/)
      .filter((w) => w.toLowerCase() !== "the");
    if (words.length >= 2) {
      return (words[0][0] + words[1][0]).toUpperCase();
    }
    return (words[0] || "GU").slice(0, 2).toUpperCase();
  }

  function getSourceColor(item) {
    if (SOURCE_COLORS[item.feed_id]) return SOURCE_COLORS[item.feed_id];
    const palette = ["#041e42", "#1b365d", "#7c2d12", "#0f4c81", "#334155"];
    let hash = 0;
    for (const ch of item.source || "") {
      hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
    }
    return palette[hash % palette.length];
  }

  function renderSkeletons() {
    els.grid.setAttribute("aria-busy", "true");
    els.grid.innerHTML = Array.from({ length: TARGET_STORIES }, (_, i) => {
      const featuredClass = i === 0 ? " is-featured" : "";
      return `
        <article class="news-card skeleton-card${featuredClass}" aria-hidden="true">
          <div class="skeleton-line w-35"></div>
          <div class="skeleton-line w-90"></div>
          <div class="skeleton-line w-75"></div>
          <div class="skeleton-line w-100"></div>
          <div class="skeleton-line w-60"></div>
        </article>
      `;
    }).join("");
  }

  function createClockSvg() {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <polyline points="12 7 12 12 15 14" />
      </svg>
    `;
  }

  function renderCards(items) {
    els.grid.setAttribute("aria-busy", "false");
    if (!items.length) {
      els.grid.innerHTML = `
        <div class="empty-state">
          <h2>No stories found for this filter</h2>
          <p>Try switching back to All Sources or refreshing the feed.</p>
          <button id="empty-reset" class="refresh-btn" type="button">Show All Sources</button>
        </div>
      `;
      const resetBtn = document.getElementById("empty-reset");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => selectFilter("all"));
      }
      return;
    }

    const fragment = document.createDocumentFragment();
    items.forEach((item, index) => {
      const card = document.createElement("article");
      const isFeatured = index === 0 && state.sourceFilter === "all";
      card.className = `news-card${isFeatured ? " is-featured" : ""}`;
      card.style.animationDelay = `${Math.min(index * 45, 360)}ms`;

      const topMeta = document.createElement("div");
      topMeta.className = "card-meta-top";

      const metaLeft = document.createElement("div");
      metaLeft.className = "card-meta-left";

      const catBadge = document.createElement("span");
      catBadge.className = "card-category";
      catBadge.textContent = item.category || "Georgetown News";

      const timeEl = document.createElement("time");
      timeEl.className = "card-time";
      timeEl.dateTime = item.published_at || "";
      timeEl.textContent = formatRelativeTime(item.published_at);

      metaLeft.append(catBadge, timeEl);

      const indexEl = document.createElement("span");
      indexEl.className = "card-index";
      indexEl.textContent = String(index + 1).padStart(2, "0");

      topMeta.append(metaLeft, indexEl);

      const body = document.createElement("div");
      body.className = "card-body";

      const titleEl = document.createElement("h2");
      titleEl.className = "card-title";

      const linkEl = document.createElement("a");
      linkEl.className = "card-link";
      linkEl.href = item.url;
      linkEl.target = "_blank";
      linkEl.rel = "noopener noreferrer";
      linkEl.textContent = item.title;
      titleEl.appendChild(linkEl);

      const summaryEl = document.createElement("p");
      summaryEl.className = "card-summary";
      summaryEl.textContent = item.summary;

      body.append(titleEl, summaryEl);

      const footer = document.createElement("footer");
      footer.className = "card-footer";

      const sourceBadge = document.createElement("div");
      sourceBadge.className = "source-badge";

      const monogram = document.createElement("span");
      monogram.className = "source-monogram";
      monogram.style.backgroundColor = getSourceColor(item);
      monogram.textContent = getMonogram(item.source);

      const sourceName = document.createElement("span");
      sourceName.className = "source-name";
      sourceName.textContent = item.source;

      sourceBadge.append(monogram, sourceName);

      const readTime = document.createElement("span");
      readTime.className = "reading-time";
      readTime.title = item.reading_exact
        ? `Calculated from ${item.word_count} words at 220 WPM`
        : "Estimated reading time";
      readTime.innerHTML = `${createClockSvg()}<span>${item.reading_label || `${item.reading_minutes || 3} min read`}</span>`;

      footer.append(sourceBadge, readTime);
      card.append(topMeta, body, footer);
      fragment.appendChild(card);
    });

    els.grid.replaceChildren(fragment);
  }

  function setStatus(mode, text, fetchedAt) {
    els.statusPill.classList.remove("is-live", "is-offline", "is-loading");
    els.statusPill.classList.add(mode);
    els.statusText.textContent = text;

    if (fetchedAt) {
      const dt = new Date(fetchedAt);
      const formatted = Number.isNaN(dt.getTime())
        ? "just now"
        : dt.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
      els.lastUpdated.textContent = `Updated ${formatted}`;
    }
  }

  function showNotice(message) {
    if (!message) {
      els.noticeBanner.hidden = true;
      return;
    }
    els.noticeMessage.textContent = message;
    els.noticeBanner.hidden = false;
  }

  function stripHtmlClient(htmlStr) {
    const doc = new DOMParser().parseFromString(htmlStr || "", "text/html");
    return (doc.body.textContent || "").replace(/\s+/g, " ").trim();
  }

  function estimateClientReadingTime(text, fallbackMinutes = 4) {
    const words = text ? text.split(/\s+/).filter(Boolean).length : 0;
    if (words >= 120) {
      return {
        minutes: Math.max(1, Math.ceil(words / 220)),
        exact: true,
        words,
      };
    }
    return { minutes: fallbackMinutes, exact: false, words };
  }

  async function fetchViaClientFallback(sourceFilter) {
    // Used only if opened directly via file:// without server.py
    const feeds = [
      {
        id: "the-hoya",
        source: "The Hoya",
        category: "Campus News",
        rss: "https://thehoya.com/feed/",
        defaultMin: 4,
      },
      {
        id: "national-press",
        source: null,
        category: "In the News",
        rss: "https://news.google.com/rss/search?q=%22Georgetown+University%22&hl=en-US&gl=US&ceid=US:en",
        defaultMin: 3,
      },
      {
        id: "guhoyas",
        source: "GU Hoyas Athletics",
        category: "Hoyas Sports",
        rss: "https://guhoyas.com/rss.aspx",
        defaultMin: 3,
      },
    ];

    const activeFeeds = sourceFilter === "all"
      ? feeds
      : feeds.filter((f) => f.id === sourceFilter);

    const results = await Promise.allSettled(
      activeFeeds.map(async (cfg) => {
        const endpoint = `https://api.rss2json.com/v1/api.json?rss_url=${encodeURIComponent(cfg.rss)}`;
        const resp = await fetch(endpoint);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        if (data.status !== "ok" || !Array.isArray(data.items)) {
          throw new Error("Invalid feed response");
        }
        return data.items.map((entry, idx) => {
          const fullText = stripHtmlClient(entry.content || entry.description || "");
          const rt = estimateClientReadingTime(fullText, cfg.defaultMin);
          let title = stripHtmlClient(entry.title || "");
          let source = cfg.source || entry.author || "Georgetown News";
          if (!cfg.source && title.includes(" - ")) {
            const parts = title.split(" - ");
            source = parts.pop().trim() || source;
            title = parts.join(" - ").trim();
          }
          const summaryText = fullText && !fullText.includes(title)
            ? fullText.slice(0, 180) + (fullText.length > 180 ? "…" : "")
            : `Latest Georgetown University coverage from ${source}.`;
          return {
            id: `${cfg.id}-${idx}`,
            title,
            summary: summaryText,
            url: entry.link,
            source,
            feed_id: cfg.id,
            category: cfg.category,
            published_at: entry.pubDate ? new Date(entry.pubDate.replace(" ", "T") + "Z").toISOString() : new Date().toISOString(),
            reading_minutes: rt.minutes,
            reading_label: `${rt.minutes} min read`,
            reading_exact: rt.exact,
            word_count: rt.words,
          };
        });
      })
    );

    const collected = results
      .filter((r) => r.status === "fulfilled")
      .flatMap((r) => r.value)
      .sort((a, b) => new Date(b.published_at) - new Date(a.published_at));

    if (!collected.length) {
      throw new Error("All client feeds failed");
    }

    const seen = new Set();
    return collected.filter((item) => {
      const key = item.title.toLowerCase().replace(/[^a-z0-9]/g, "");
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    }).slice(0, TARGET_STORIES);
  }

  async function loadNews(forceRefresh = false) {
    if (state.loading) return;
    state.loading = true;
    els.refreshBtn.disabled = true;
    els.refreshBtn.classList.add("is-spinning");
    els.refreshLabel.textContent = "Refreshing…";
    setStatus("is-loading", "Collecting news…");
    showNotice("");
    renderSkeletons();

    try {
      let items = [];
      let fetchedAt = new Date().toISOString();
      let liveMode = true;

      if (window.location.protocol.startsWith("http")) {
        const params = new URLSearchParams({
          limit: String(TARGET_STORIES),
          source: state.sourceFilter,
          refresh: forceRefresh ? "1" : "0",
        });
        const resp = await fetch(`/api/news?${params.toString()}`, { cache: "no-store" });
        if (!resp.ok) throw new Error(`Server returned ${resp.status}`);
        const payload = await resp.json();
        items = Array.isArray(payload.items) ? payload.items : [];
        fetchedAt = payload.fetched_at || fetchedAt;
      } else {
        items = await fetchViaClientFallback(state.sourceFilter);
      }

      if (!items.length && state.sourceFilter === "all") {
        throw new Error("No live stories returned");
      }

      state.items = items;
      renderCards(items);
      setStatus(
        liveMode ? "is-live" : "is-offline",
        `Live Feed · ${items.length} ${items.length === 1 ? "Story" : "Stories"}`,
        fetchedAt
      );
    } catch (err) {
      console.warn("Falling back to offline snapshot:", err);
      const filteredFallback = state.sourceFilter === "all"
        ? FALLBACK_ITEMS
        : FALLBACK_ITEMS.filter((item) => item.feed_id === state.sourceFilter);

      state.items = filteredFallback.slice(0, TARGET_STORIES);
      renderCards(state.items);
      setStatus("is-offline", `Offline Snapshot · ${state.items.length} Stories`, new Date().toISOString());
      showNotice("Live RSS feeds could not be reached right now, so a saved Georgetown snapshot is displayed.");
    } finally {
      state.loading = false;
      els.refreshBtn.disabled = false;
      els.refreshBtn.classList.remove("is-spinning");
      els.refreshLabel.textContent = "Refresh";
    }
  }

  function selectFilter(source) {
    if (state.sourceFilter === source) return;
    state.sourceFilter = source;
    els.filterChips.forEach((chip) => {
      chip.classList.toggle("is-active", chip.dataset.source === source);
    });
    loadNews(false);
  }

  function bindEvents() {
    els.themeToggle.addEventListener("click", toggleTheme);
    els.refreshBtn.addEventListener("click", () => loadNews(true));
    els.noticeRetry.addEventListener("click", () => loadNews(true));

    els.filterChips.forEach((chip) => {
      chip.addEventListener("click", () => selectFilter(chip.dataset.source || "all"));
    });

    document.addEventListener("keydown", (event) => {
      if (
        event.key.toLowerCase() === "r" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName || "")
      ) {
        event.preventDefault();
        loadNews(true);
      }
    });
  }

  initTheme();
  formatEditionDate();
  bindEvents();
  loadNews(false);
})();
