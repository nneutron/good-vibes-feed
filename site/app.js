(() => {
  "use strict";

  // Category labels and color classes. Colors live in styles.css (--cat-*).
  const CATEGORIES = {
    satire:      { label: "Satire" },
    mode:        { label: "Dansk mode" },
    opskrifter:  { label: "Opskrifter" },
    spisesteder: { label: "Spisesteder" },
    videos:      { label: "Virale videoer" },
  };
  const KINDS = { video: "Video", image: "Billede", carousel: "Billeder" };

  // Saved videos live only in this browser. A copy of each is kept, so they survive the weekly update.
  const STORE_KEY = "goodvibes.saved.v2";
  let saved = readSaved();
  function readSaved() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY)) || {}; } catch { return {}; }
  }
  function writeSaved() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(saved)); } catch { /* private mode */ }
  }
  try { localStorage.removeItem("goodvibes.v1"); } catch { /* old likes and hides are no longer used */ }

  const $ = (id) => document.getElementById(id);
  const feedEl = $("feed");
  const catsEl = $("categories");
  const template = $("card-template");
  const viewer = $("viewer");

  let feed = { sections: [] };
  let view = "all";          // "all", a category id, or "saved"
  let visible = [];          // items in the order they are shown, for "Næste"
  let current = null;

  // ---------- small helpers

  const catOf = (item) => (CATEGORIES[item.section] ? item.section : "videos");

  // The post's own text. Older saved items used title/thumbnail.
  const textOf = (item) => (item.text ?? item.title ?? "").trim();
  const coverOf = (item) => item.cover || (item.images || [])[0] || item.thumbnail || "";
  const kindOf = (item) => item.kind || "video";
  const shortText = (item) => {
    const t = textOf(item).replace(/\s+/g, " ");
    return t ? (t.length > 60 ? `${t.slice(0, 60)}…` : t) : `${KINDS[kindOf(item)].toLowerCase()} fra ${item.creator}`;
  };

  const ICONS = {
    video: '<svg viewBox="0 0 24 24"><path class="fill" d="M9 7l8 5-8 5z"/></svg>',
    carousel: '<svg viewBox="0 0 24 24"><rect x="8" y="4" width="12" height="12" rx="2.5"/><path d="M16 19.5H6.5a2.5 2.5 0 0 1-2.5-2.5V8"/></svg>',
  };

  function isoWeek(date) {
    const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
    const day = d.getUTCDay() || 7;
    d.setUTCDate(d.getUTCDate() + 4 - day);
    const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
    return Math.ceil(((d - yearStart) / 86400000 + 1) / 7);
  }

  function greeting() {
    const now = new Date();
    const h = now.getHours();
    if (h < 5) return "God nat";
    if (h < 10) return "Godmorgen";
    if (h >= 18) return "Godaften";
    return `God ${now.toLocaleDateString("da-DK", { weekday: "long" })}`;
  }

  function daysAgo(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return "";
    const days = Math.floor((Date.now() - d) / 86400000);
    if (days <= 0) return "I dag";
    if (days === 1) return "I går";
    return d.toLocaleDateString("da-DK", { weekday: "long" }).replace(/^./, (c) => c.toUpperCase());
  }

  function metaParts(item) {
    return [item.creator, daysAgo(item.published_at)].filter(Boolean);
  }

  function fillMeta(el, item, withCategory) {
    const cat = catOf(item);
    el.className = el.className.replace(/\bc-\w+/g, "").trim() + ` c-${cat}`;
    const dot = document.createElement("span");
    dot.className = "dot";
    const text = document.createElement("span");
    text.textContent = (withCategory ? [CATEGORIES[cat].label, ...metaParts(item)] : metaParts(item)).join(" · ");
    el.replaceChildren(dot, text);
  }

  function setSaveButton(btn, item) {
    const on = !!saved[item.id];
    btn.setAttribute("aria-pressed", String(on));
    btn.querySelector("span").textContent = on ? "Gemt" : "Gem";
    btn.setAttribute("aria-label", on ? `Fjern fra gemte: ${shortText(item)}` : `Gem: ${shortText(item)}`);
  }

  function toggleSave(item) {
    if (saved[item.id]) delete saved[item.id];
    else saved[item.id] = { ...item, saved_at: Date.now() };
    writeSaved();
    document.querySelectorAll(`[data-save-id="${CSS.escape(item.id)}"]`).forEach((b) => setSaveButton(b, item));
    if (current && current.id === item.id) setSaveButton($("viewer-save"), item);
    updateSavedToggle();
  }

  // ---------- rendering

  function allItems() {
    return feed.sections.flatMap((s) => (s.items || []).map((i) => ({ ...i, section: i.section || s.id })));
  }

  function sectionsWithItems() {
    return feed.sections.filter((s) => (s.items || []).length);
  }

  function renderCategories() {
    const options = [["all", "Alle"], ...sectionsWithItems().map((s) => [s.id, CATEGORIES[s.id]?.label || s.label])];
    catsEl.replaceChildren(...options.map(([id, label]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pill pill-quiet";
      b.textContent = label;
      b.setAttribute("aria-pressed", String(view === id));
      b.addEventListener("click", () => setView(id));
      return b;
    }));
  }

  function updateSavedToggle() {
    const t = $("saved-toggle");
    t.setAttribute("aria-pressed", String(view === "saved"));
  }

  function makeCard(item) {
    const node = template.content.firstElementChild.cloneNode(true);
    const cat = catOf(item);
    node.classList.add(`c-${cat}`);

    const img = node.querySelector("img");
    const cover = coverOf(item);
    if (cover) {
      img.addEventListener("error", () => img.remove());
      img.src = cover;
    } else img.remove();

    const badge = node.querySelector(".card-badge");
    const kind = kindOf(item);
    if (ICONS[kind]) badge.innerHTML = ICONS[kind]; else badge.remove();

    fillMeta(node.querySelector(".card-meta"), item, view === "saved");
    const open = node.querySelector(".card-open");
    const text = textOf(item);
    open.textContent = text;
    if (!text) node.querySelector(".card-title").classList.add("visually-hidden");
    open.setAttribute("aria-label", `${KINDS[kind]} fra ${item.creator}${text ? `: ${shortText(item)}` : ""}`);
    open.addEventListener("click", () => openViewer(item));

    const save = node.querySelector(".save");
    save.dataset.saveId = item.id;
    setSaveButton(save, item);
    save.addEventListener("click", () => toggleSave(item));
    return node;
  }

  function grid(items) {
    const g = document.createElement("div");
    g.className = "grid";
    g.append(...items.map(makeCard));
    return g;
  }

  function emptyState(title, text) {
    const box = document.createElement("div");
    box.className = "empty";
    const h = document.createElement("h2");
    h.className = "heading-1";
    h.textContent = title;
    const p = document.createElement("p");
    p.className = "intro";
    p.textContent = text;
    box.append(h, p);
    return box;
  }

  function render() {
    const blocks = [];
    if (view === "saved") {
      visible = Object.values(saved).sort((a, b) => b.saved_at - a.saved_at);
      blocks.push(visible.length
        ? grid(visible)
        : emptyState("Intet gemt endnu", "Tryk på Gem ved et opslag, så ligger det her i din browser."));
    } else if (view === "all") {
      const secs = sectionsWithItems();
      visible = [];
      for (const s of secs) {
        const items = s.items.map((i) => ({ ...i, section: i.section || s.id }));
        visible.push(...items);
        const wrap = document.createElement("section");
        const title = document.createElement("h2");
        title.className = `heading-1 section-title c-${s.id}`;
        const dot = document.createElement("span");
        dot.className = "dot";
        title.append(dot, document.createTextNode(CATEGORIES[s.id]?.label || s.label));
        wrap.append(title, grid(items));
        blocks.push(wrap);
      }
      if (!secs.length) blocks.push(emptyState("Her er stille lige nu", "Kig forbi igen på mandag, så er der en ny udgave."));
    } else {
      visible = allItems().filter((i) => i.section === view);
      blocks.push(grid(visible));
    }
    feedEl.replaceChildren(...blocks);
    $("end").hidden = view === "saved" || !visible.length;
    if (view !== "saved" && visible.length) {
      $("end-title").textContent = view === "all" ? "Det var alt for denne uge" : `Det var ugens ${CATEGORIES[view]?.label.toLowerCase() || "udvalg"}`;
      $("end-text").textContent = "En ny udgave kommer mandag morgen.";
    }
  }

  function setView(id) {
    view = id;
    renderCategories();
    updateSavedToggle();
    render();
    const bar = $("catbar");
    if (bar.getBoundingClientRect().top <= 0) window.scrollTo({ top: bar.offsetTop - 1, behavior: "instant" });
  }

  // ---------- viewer

  function mediaGone(frame) {
    frame.replaceChildren();
    frame.className = "viewer-frame gone";
    const p = document.createElement("p");
    p.textContent = "Billeder og video ligger kun på siden den uge, opslaget er med. Teksten er gemt.";
    frame.append(p);
  }

  function showVideo(frame, item) {
    const video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.preload = "auto";
    if (coverOf(item)) video.poster = coverOf(item);
    video.src = item.video;
    video.addEventListener("error", () => mediaGone(frame));
    frame.append(video);
    video.play().catch(() => { /* the browser wants a tap first; the controls are there */ });
  }

  function showYouTube(frame, item) {
    frame.classList.add("youtube");
    const iframe = document.createElement("iframe");
    iframe.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(item.video_id)}?autoplay=1&rel=0`;
    iframe.title = shortText(item);
    iframe.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    iframe.allowFullscreen = true;
    frame.append(iframe);
  }

  function showImages(frame, item) {
    const urls = (item.images && item.images.length ? item.images : [coverOf(item)]).filter(Boolean);
    if (!urls.length) return mediaGone(frame);
    const track = document.createElement("div");
    track.className = "gallery";
    track.tabIndex = 0;
    track.setAttribute("aria-label", urls.length > 1 ? `${urls.length} billeder. Swipe for at se dem alle.` : "Billede");
    let failed = 0;
    for (const [i, url] of urls.entries()) {
      const img = document.createElement("img");
      img.src = url;
      img.alt = urls.length > 1 ? `Billede ${i + 1} af ${urls.length}` : "";
      img.decoding = "async";
      if (i > 1) img.loading = "lazy";
      img.addEventListener("error", () => { img.remove(); if (++failed === urls.length) mediaGone(frame); });
      track.append(img);
    }
    frame.append(track);
    if (urls.length < 2) return;

    const count = document.createElement("span");
    count.className = "gallery-count";
    const step = (dir) => track.scrollBy({ left: dir * track.clientWidth, behavior: "smooth" });
    const prev = document.createElement("button");
    const next = document.createElement("button");
    prev.type = next.type = "button";
    prev.className = "gallery-btn prev";
    next.className = "gallery-btn next-img";
    prev.setAttribute("aria-label", "Forrige billede");
    next.setAttribute("aria-label", "Næste billede");
    prev.innerHTML = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>';
    next.innerHTML = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
    prev.addEventListener("click", () => step(-1));
    next.addEventListener("click", () => step(1));
    const update = () => {
      const n = track.children.length;
      const i = Math.min(n - 1, Math.round(track.scrollLeft / Math.max(track.clientWidth, 1)));
      count.textContent = `${i + 1} / ${n}`;
      prev.disabled = i <= 0;
      next.disabled = i >= n - 1;
    };
    track.addEventListener("scroll", update, { passive: true });
    track.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
    });
    frame.append(prev, next, count);
    requestAnimationFrame(update);
  }

  function openViewer(item) {
    current = item;
    fillMeta($("viewer-meta"), item, true);
    const text = $("viewer-text");
    text.textContent = textOf(item);
    text.hidden = !textOf(item);
    const frame = $("viewer-frame");
    frame.replaceChildren();
    frame.className = `viewer-frame kind-${kindOf(item)}`;
    if (item.platform === "youtube" && item.video_id) showYouTube(frame, item);
    else if (kindOf(item) === "video") item.video ? showVideo(frame, item) : mediaGone(frame);
    else showImages(frame, item);
    setSaveButton($("viewer-save"), item);
    const idx = visible.findIndex((i) => i.id === item.id);
    $("viewer-next").hidden = idx < 0 || idx >= visible.length - 1;
    if (!viewer.open) viewer.showModal();
    viewer.scrollTop = 0;
    $("viewer-close").focus({ preventScroll: true });
  }

  viewer.addEventListener("close", () => { $("viewer-frame").replaceChildren(); current = null; });
  viewer.addEventListener("click", (e) => { if (e.target === viewer) viewer.close(); });
  $("viewer-close").addEventListener("click", () => viewer.close());
  $("viewer-save").addEventListener("click", () => current && toggleSave(current));
  $("viewer-next").addEventListener("click", () => {
    const idx = visible.findIndex((i) => i.id === current?.id);
    if (idx >= 0 && idx < visible.length - 1) openViewer(visible[idx + 1]);
  });

  $("saved-toggle").addEventListener("click", () => setView(view === "saved" ? "all" : "saved"));

  // Thin line under the category bar once it sticks to the top.
  const sentinel = document.createElement("div");
  $("catbar").before(sentinel);
  new IntersectionObserver(([e]) => $("catbar").classList.toggle("stuck", !e.isIntersecting)).observe(sentinel);

  // ---------- start

  async function init() {
    $("greeting").textContent = greeting();
    try {
      const res = await fetch("feed.json", { cache: "no-cache" });
      feed = await res.json();
      feed.sections = feed.sections || [];
      const made = new Date(feed.generated_at);
      if (!isNaN(made)) {
        $("edition").textContent = `Uge ${isoWeek(made)}`;
        $("updated").textContent = `Udvalgt ${made.toLocaleDateString("da-DK", { weekday: "long", day: "numeric", month: "long" })}`;
      }
      if (feed.sheet) {
        const a = $("sheet-link");
        a.href = feed.sheet;
        a.hidden = false;
      }
      if (feed.mock) $("intro").textContent = "Det her er eksempler. Den første rigtige udgave kommer snart.";
    } catch {
      feed = { sections: [] };
      $("intro").textContent = "Udgaven kunne ikke hentes lige nu. Prøv igen om lidt.";
    }
    renderCategories();
    render();
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }

  init();
})();
