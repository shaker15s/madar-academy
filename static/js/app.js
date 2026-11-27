/**
 * Madar · مدار — progressive enhancement.
 *
 * Every page works without JavaScript. This file adds motion and a few
 * conveniences, one small named function per feature, and each respects
 * `prefers-reduced-motion`. No framework and no build step.
 */
(() => {
  "use strict";

  const root = document.documentElement;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];

  /** Mobile menu: toggle, aria-expanded, and Escape to close. */
  function initMenu() {
    const header = $("[data-header]");
    const toggle = header && $("[data-nav-toggle]", header);
    if (!toggle) return;
    /** Open or close the mobile menu and keep aria-expanded in sync. */
    const setOpen = (open) => {
      header.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", String(open));
    };
    toggle.addEventListener("click", () => setOpen(!header.classList.contains("is-open")));
    document.addEventListener("keydown", (e) => e.key === "Escape" && setOpen(false));
  }

  /** Parts marked [data-rise] rise into place once, staggered by --i, as they enter view. */
  function initEntrances() {
    const items = $$("[data-rise]");
    if (reducedMotion || !("IntersectionObserver" in window)) {
      items.forEach((el) => el.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-in");
        io.unobserve(entry.target);
      }),
      { rootMargin: "0px 0px -10% 0px" }
    );
    items.forEach((el) => io.observe(el));
  }

  /** Signature move: hero photographs crossfade slowly, like light shifting in a room. */
  function initCrossfade() {
    const frame = $("[data-crossfade]");
    if (!frame) return;
    const slides = $$("img", frame);
    if (slides.length < 2 || reducedMotion) return;
    let index = 0;
    setInterval(() => {
      if (document.hidden) return; // pause while the tab is in the background
      slides[index].classList.remove("is-on");
      index = (index + 1) % slides.length;
      slides[index].classList.add("is-on");
    }, 5600);
  }

  /**
   * The live editor: pick a track, type your name, press Run.
   * Each track's snippet and its printed output come from <template> tags in
   * the page, so the copy stays in Django templates (and in both languages).
   */
  function initPlate() {
    const plate = $("[data-plate]");
    if (!plate) return;
    const tabs = $$("[role=tab]", plate);
    const nameInput = $("[data-plate-name]", plate);
    const code = $("[data-plate-code]", plate);
    const output = $("[data-plate-output]", plate);
    const file = $("[data-plate-file]", plate);
    const courseLink = $("[data-plate-course]", plate);
    let track = tabs[0]?.dataset.track;

    const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
    // Escape before inserting into innerHTML: the visitor's name must never be parsed as markup.
    const escape = (text) => text.replace(/[&<>"]/g, (c) => entities[c]);
    const currentName = () => nameInput.value.trim() || nameInput.placeholder;
    const fill = (template) =>
      escape(template).replaceAll("{name}", `<span class="s">${escape(currentName())}</span>`);

    /** Draw the active track's snippet (one <span> per line), file name and course link. */
    function render() {
      const source = $(`template[data-track="${track}"]`, plate).content;
      const isComment = (line) => /^\s*(#|&lt;!--)/.test(line); // Python or HTML comment
      code.innerHTML = fill($("[data-code]", source).textContent.trim())
        .split("\n")
        .map((line) => `<span class="ln${isComment(line) ? " c" : ""}">${line || " "}</span>`)
        .join("");
      file.textContent = $("[data-file]", source).textContent;
      courseLink.href = $("[data-href]", source).textContent;
    }

    /** "Run" the snippet: print the track's canned output with the visitor's name. */
    function run() {
      const source = $(`template[data-track="${track}"]`, plate).content;
      output.textContent = $("[data-output]", source).textContent.trim().replaceAll("{name}", currentName());
      output.classList.remove("is-fresh");
      void output.offsetWidth; // restart the typing animation
      output.classList.add("is-fresh");
    }

    tabs.forEach((tab) => tab.addEventListener("click", () => {
      tabs.forEach((t) => t.setAttribute("aria-selected", String(t === tab)));
      track = tab.dataset.track;
      render();
      output.textContent = "";
    }));
    nameInput.addEventListener("input", render);
    $("[data-plate-run]", plate).addEventListener("click", run);
    plate.addEventListener("submit", (e) => { e.preventDefault(); run(); });
    render();
  }

  /** Journey row: back/forward buttons and a progress bar that follows the scroll. */
  function initJourney() {
    const row = $("[data-journey]");
    if (!row) return;
    const bar = $("[data-journey-bar]");
    const rtl = root.dir === "rtl";
    /** Resize the progress bar to the row's scroll position (never fully empty). */
    const update = () => {
      // In RTL, scrollLeft is negative in modern browsers, hence Math.abs.
      const max = row.scrollWidth - row.clientWidth;
      const progress = max > 0 ? Math.abs(row.scrollLeft) / max : 1;
      bar.style.inlineSize = `${Math.max(progress, 0.08) * 100}%`;
    };
    $$("[data-journey-step]").forEach((button) => button.addEventListener("click", () => {
      // One step = one card plus the gap between cards, read from the layout itself.
      const cardStep = row.firstElementChild.offsetWidth + parseFloat(getComputedStyle(row).columnGap || 0);
      const step = Number(button.dataset.journeyStep) * cardStep * (rtl ? -1 : 1);
      row.scrollBy({ left: step, behavior: reducedMotion ? "auto" : "smooth" });
    }));
    row.addEventListener("scroll", update, { passive: true });
    update();
  }

  /**
   * Journal deck: while the section is pinned, scrolling opens one note at a
   * time; every other note folds into a narrow spine, like books on a shelf,
   * so the deck always fits inside the page. Desktop + motion only; otherwise
   * the notes simply wrap onto rows.
   */
  function initDeck() {
    const section = $("[data-deck-section]");
    if (!section || reducedMotion || !window.matchMedia("(min-width: 761px)").matches) return;
    const notes = $$(".note", section);
    if (notes.length < 3) return;
    section.classList.add("is-pinned");

    /** Keep note `active` open and fold all the others into spines. */
    const fold = (active) => notes.forEach((note, i) => note.classList.toggle("is-spine", i !== active));
    /** Map how far the pinned section has scrolled (0..1) onto the note that should be open. */
    const onScroll = () => {
      const rect = section.getBoundingClientRect();
      const travel = section.offsetHeight - window.innerHeight;
      const progress = Math.min(Math.max(-rect.top / travel, 0), 0.999);
      fold(Math.floor(progress * (notes.length - 1)));
    };
    notes.forEach((note, i) => note.addEventListener("click", (event) => {
      if (!note.classList.contains("is-spine")) return; // open cards follow their link
      event.preventDefault();
      fold(i);
    }));
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /** "Reply" reveals the inline form; Ctrl/Cmd+Enter posts any comment box. */
  function initReplies() {
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-reply-toggle]");
      if (!button) return;
      const form = document.getElementById(button.getAttribute("aria-controls"));
      const open = form.hidden;
      form.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
      if (open) $("textarea", form).focus();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && event.target.matches("textarea")) {
        event.target.form?.requestSubmit();
      }
    });
  }

  /** Never submit a form twice (a double-click on "Buy" must not open two checkouts). */
  function initSubmitGuard() {
    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (form.hasAttribute("data-plate")) return;
      if (form.dataset.submitting) return event.preventDefault();
      form.dataset.submitting = "true";
      $$("[type=submit]", form).forEach((btn) => btn.setAttribute("aria-busy", "true"));
    });
    window.addEventListener("pageshow", () =>
      $$("form[data-submitting]").forEach((form) => delete form.dataset.submitting)
    );
  }

  /** Flash messages close on click and leave by themselves after a while. */
  function initMessages() {
    $$("[data-message]").forEach((message) => {
      const close = () => message.remove();
      $("button", message)?.addEventListener("click", close);
      setTimeout(close, 7000);
    });
  }

  /** Looping clips stay still for people who asked for reduced motion. */
  function initLoops() {
    if (!reducedMotion) return;
    $$("video[data-loop]").forEach((video) => { video.removeAttribute("autoplay"); video.pause(); });
  }

  /** After the unlock moment plays, remove its overlay so it can never block the page. */
  function initUnlock() {
    const overlay = $("[data-unlock]");
    if (!overlay) return;
    document.body.classList.add("is-unlocking");
    setTimeout(() => overlay.remove(), reducedMotion ? 2100 : 2900);
  }

  initMenu();
  initEntrances();
  initCrossfade();
  initPlate();
  initJourney();
  initDeck();
  initReplies();
  initSubmitGuard();
  initMessages();
  initLoops();
  initUnlock();
})();
