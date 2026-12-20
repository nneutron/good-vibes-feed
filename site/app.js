(() => {
  "use strict";

  // Category labels and color classes. Colors live in styles.css (--cat-*).
  const CATEGORIES = {
    satire:      { label: "Satire" },
    mode:        { label: "Dansk mode" },
    spisesteder: { label: "Spisesteder" },
    videos:      { label: "Virale videoer" },
  };
  const PLATFORMS = { youtube: "YouTube", instagram: "Instagram" };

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
  let visible = [];          // items in the order they are shown, for "Næste video"
  let current = null;

  // ---------- small helpers

  const catOf = (item) => (CATEGORIES[item.section] ? item.section : "videos");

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
    btn.setAttribute("aria-label", on ? `Fjern ${item.title} fra gemte` : `Gem ${item.title}`);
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
    if (item.thumbnail) {
      img.referrerPolicy = "no-referrer";
      img.addEventListener("error", () => img.remove());
      img.src = item.thumbnail;
    } else img.remove();

    fillMeta(node.querySelector(".card-meta"), item, view === "saved");
    const open = node.querySelector(".card-open");
    open.textContent = item.title;
    open.addEventListener("click", () => openViewer(item));

    const note = node.querySelector(".card-note");
    if (item.note) note.textContent = item.note; else note.remove();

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
        : emptyState("Intet gemt endnu", "Tryk på Gem ved en video, så ligger den her, også når ugen er gået."));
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
      $("end-text").textContent = "Nye videoer kommer mandag morgen.";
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

  function embedUrl(item) {
    const id = encodeURIComponent(item.video_id);
    if (item.platform === "youtube") return `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
    return `https://www.instagram.com/reel/${id}/embed/`;
  }

  function openViewer(item) {
    current = item;
    fillMeta($("viewer-meta"), item, true);
    $("viewer-title").textContent = item.title;
    $("viewer-note").textContent = item.note || "";
    const frame = $("viewer-frame");
    frame.replaceChildren();
    frame.className = "viewer-frame" + (item.platform === "youtube" ? " youtube" : "");
    const link = $("viewer-link");
    if (item.video_id) {
      const iframe = document.createElement("iframe");
      iframe.src = embedUrl(item);
      iframe.title = item.title;
      iframe.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
      iframe.allowFullscreen = true;
      frame.append(iframe);
    } else {
      frame.classList.add("empty");
    }
    if (item.url) {
      link.href = item.url;
      link.textContent = `Åbn på ${PLATFORMS[item.platform] || "nettet"}`;
      link.hidden = false;
    } else link.hidden = true;
    setSaveButton($("viewer-save"), item);
    const idx = visible.findIndex((i) => i.id === item.id);
    $("viewer-next").hidden = idx < 0 || idx >= visible.length - 1;
    if (!viewer.open) viewer.showModal();
    $("viewer-title").focus({ preventScroll: true });
    viewer.scrollTop = 0;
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
