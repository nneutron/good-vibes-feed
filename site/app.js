(() => {
  "use strict";

  // Colors come from the design's six theme colors; new sections borrow the closest one.
  const THEMES = {
    satire:      { label: "Satire",          glyph: "☺", cls: "t-music" },
    spisesteder: { label: "Spisesteder",     glyph: "◒", cls: "t-recipes" },
    mode:    { label: "Dansk mode",          glyph: "✿", cls: "t-fashion" },
    videos:  { label: "Virale videoer",      glyph: "▶", cls: "t-videos" },
    fashion: { label: "Dansk mode",          glyph: "✿", cls: "t-fashion" },
    recipes: { label: "Trending opskrifter", glyph: "◒", cls: "t-recipes" },
    home:    { label: "Interiør & hygge",    glyph: "⌂", cls: "t-home" },
    music:   { label: "Trending musik",      glyph: "♪", cls: "t-music" },
    weekend: { label: "Weekendidéer",        glyph: "☀", cls: "t-weekend" },
  };

  const PLATFORMS = { youtube: "YouTube", instagram: "Instagram" };

  function embedUrl(item) {
    const id = encodeURIComponent(item.video_id);
    if (item.platform === "instagram") return `https://www.instagram.com/reel/${id}/embed/`;
    return `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
  }

  // Likes, saves and hides live only in this browser.
  const STORE_KEY = "goodvibes.v1";
  const store = load();
  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(STORE_KEY)) || {};
      return { liked: s.liked || {}, saved: s.saved || {}, hidden: s.hidden || {} };
    } catch {
      return { liked: {}, saved: {}, hidden: {} };
    }
  }
  function persist() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch { /* private mode */ }
  }

  const $ = (id) => document.getElementById(id);
  const feedEl = $("feed");
  const filtersEl = $("filters");
  const template = $("card-template");
  const player = $("player");

  let items = [];
  let isMock = false;
  let filter = "all";

  function greeting() {
    const h = new Date().getHours();
    if (h < 5) return "Godnat ☾";
    if (h < 10) return "Godmorgen ☀";
    if (h < 12) return "God formiddag ☀";
    if (h < 18) return "God eftermiddag";
    return "Godaften";
  }

  function formatDate(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return "";
    return d.toLocaleDateString("da-DK", { weekday: "long", day: "numeric", month: "long" });
  }

  function daysAgo(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return "";
    const days = Math.floor((Date.now() - d) / 86400000);
    if (days <= 0) return "I dag";
    if (days === 1) return "I går";
    return `For ${days} dage siden`;
  }

  function duration(sec) {
    if (!sec) return "";
    const m = Math.floor(sec / 60), s = sec % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function renderFilters() {
    const present = [...new Set(items.map((i) => i.section))].filter((s) => THEMES[s]);
    const options = [["all", "Alle"], ...present.map((s) => [s, THEMES[s].label]), ["saved", "Gemte"]];
    filtersEl.replaceChildren(...options.map(([id, label]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.textContent = label;
      b.setAttribute("aria-pressed", String(id === filter));
      b.addEventListener("click", () => { filter = id; renderFilters(); renderFeed(); });
      return b;
    }));
  }

  function visibleItems() {
    return items.filter((i) => {
      if (store.hidden[i.id]) return false;
      if (filter === "saved") return !!store.saved[i.id];
      if (filter === "all") return true;
      return i.section === filter;
    });
  }

  function makeCard(item) {
    const theme = THEMES[item.section] || THEMES.videos;
    const node = template.content.firstElementChild.cloneNode(true);
    node.classList.add(theme.cls);
    const img = node.querySelector("img");
    if (item.thumbnail) {
      img.referrerPolicy = "no-referrer";
      img.addEventListener("error", () => img.remove());
      img.src = item.thumbnail;
    } else img.remove();
    node.querySelector(".tag").textContent = `${theme.glyph} ${theme.label}`;
    node.querySelector(".card-title").textContent = item.title;
    const note = node.querySelector(".card-note");
    if (item.note) note.textContent = item.note; else note.remove();
    node.querySelector(".card-meta").textContent =
      [PLATFORMS[item.platform], daysAgo(item.published_at), duration(item.duration)].filter(Boolean).join(" · ");

    const like = node.querySelector(".like");
    const save = node.querySelector(".save");
    like.setAttribute("aria-pressed", String(!!store.liked[item.id]));
    save.setAttribute("aria-pressed", String(!!store.saved[item.id]));

    node.querySelector(".card-open").addEventListener("click", () => openPlayer(item));
    like.addEventListener("click", () => {
      toggle("liked", item.id);
      like.setAttribute("aria-pressed", String(!!store.liked[item.id]));
    });
    save.addEventListener("click", () => {
      toggle("saved", item.id);
      save.setAttribute("aria-pressed", String(!!store.saved[item.id]));
      if (filter === "saved") renderFeed();
    });
    node.querySelector(".hide").addEventListener("click", () => {
      store.hidden[item.id] = Date.now();
      persist();
      node.classList.add("leaving");
      const done = () => { renderFeed(); };
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) done();
      else setTimeout(done, 240);
    });
    return node;
  }

  function toggle(kind, id) {
    if (store[kind][id]) delete store[kind][id];
    else store[kind][id] = Date.now();
    persist();
  }

  function renderFeed() {
    const list = visibleItems();
    feedEl.replaceChildren(...list.map(makeCard));
    const empty = list.length === 0;
    $("empty").hidden = !empty;
    if (empty) {
      if (filter === "saved") {
        $("empty-title").textContent = "Intet gemt endnu";
        $("empty-text").textContent = "Tryk på bogmærket på et kort for at gemme det til senere.";
      } else {
        $("empty-title").textContent = "Her er stille lige nu";
        $("empty-text").textContent = "Kig forbi igen på mandag, så er der nye trends.";
      }
    }
    const hiddenCount = items.filter((i) => store.hidden[i.id]).length;
    $("restore").hidden = hiddenCount === 0;
  }

  function openPlayer(item) {
    const theme = THEMES[item.section] || THEMES.videos;
    const tag = $("player-tag");
    tag.className = `tag ${theme.cls}`;
    tag.textContent = `${theme.glyph} ${theme.label}`;
    $("player-title").textContent = item.title;
    $("player-note").textContent = item.note || "";
    const frame = $("player-frame");
    frame.replaceChildren();
    frame.dataset.platform = item.platform || "youtube";
    const link = $("player-link");
    if (item.video_id) {
      const iframe = document.createElement("iframe");
      iframe.src = embedUrl(item);
      iframe.title = item.title;
      iframe.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
      iframe.allowFullscreen = true;
      frame.append(iframe);
      frame.hidden = false;
      link.href = item.url;
      link.textContent = `Åbn på ${PLATFORMS[item.platform] || "nettet"}`;
      link.hidden = false;
    } else {
      frame.hidden = true;
      link.hidden = true;
    }
    player.showModal();
  }

  function closePlayer() {
    player.close();
  }
  player.addEventListener("close", () => $("player-frame").replaceChildren());
  player.addEventListener("click", (e) => { if (e.target === player) closePlayer(); });
  $("player-close").addEventListener("click", closePlayer);

  $("restore").addEventListener("click", () => {
    store.hidden = {};
    persist();
    renderFeed();
  });

  async function init() {
    $("greeting").textContent = greeting();
    try {
      const res = await fetch("feed.json", { cache: "no-cache" });
      const feed = await res.json();
      isMock = !!feed.mock;
      items = (feed.sections || []).flatMap((s) =>
        (s.items || []).map((i) => ({ ...i, section: i.section || s.id })));
      const updated = formatDate(feed.generated_at);
      $("updated").textContent = updated ? `Opdateret ${updated}` : "";
      if (feed.sheet) {
        const a = $("sheet-link");
        a.href = feed.sheet;
        a.hidden = false;
      }
    } catch {
      items = [];
      $("updated").textContent = "Feedet kunne ikke hentes. Prøv igen om lidt.";
    }
    if (isMock) {
      const n = $("notice");
      n.textContent = "Det her er eksempler. De rigtige trends kommer efter den første opdatering.";
      n.hidden = false;
    }
    renderFilters();
    renderFeed();
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }

  init();
})();
