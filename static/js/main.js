// Life with Hunter — small enhancements
(function () {
  // Mobile menu
  var toggle = document.querySelector(".nav__toggle");
  var links = document.getElementById("nav-links");
  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close ✕" : "Menu";
      document.body.classList.toggle("menu-open", open);
    });
    links.addEventListener("click", function (e) {
      if (e.target.closest("a")) { document.body.classList.remove("menu-open"); links.classList.remove("open"); toggle.setAttribute("aria-expanded", "false"); toggle.textContent = "Menu"; }
    });
  }

  // Story filters on /stories/
  var chips = document.querySelectorAll("[data-chips] [data-filter]");
  var cards = document.querySelectorAll("[data-cards] .card");
  function applyFilter(f) {
    chips.forEach(function (c) { c.setAttribute("aria-pressed", c.dataset.filter === f ? "true" : "false"); });
    cards.forEach(function (card) {
      var cats = (card.dataset.category || "").split(" ");
      card.hidden = !(f === "all" || cats.indexOf(f) !== -1);
    });
  }
  if (chips.length) {
    chips.forEach(function (c) {
      c.addEventListener("click", function () {
        applyFilter(c.dataset.filter);
        var url = new URL(location.href);
        if (c.dataset.filter === "all") url.searchParams.delete("c"); else url.searchParams.set("c", c.dataset.filter);
        history.replaceState(null, "", url);
      });
    });
    var initial = new URLSearchParams(location.search).get("c");
    if (initial) applyFilter(initial);
  }

  // Reveal on scroll
  var els = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    els.forEach(function (el) { io.observe(el); });
  } else {
    els.forEach(function (el) { el.classList.add("in"); });
  }
})();

// Reading progress, back-to-top
(function () {
  var bar = document.querySelector(".progress span");
  var top = document.querySelector(".to-top");
  function onScroll() {
    var h = document.documentElement;
    var max = h.scrollHeight - h.clientHeight;
    var p = max > 0 ? h.scrollTop / max : 0;
    if (bar) bar.style.transform = "scaleX(" + p + ")";
    if (top) top.classList.toggle("show", h.scrollTop > 900);
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  if (top) top.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
})();

// Share buttons
(function () {
  var box = document.querySelector("[data-share]");
  if (!box) return;
  var copy = box.querySelector("[data-copy]");
  var native = box.querySelector("[data-native]");
  if (copy) copy.addEventListener("click", function () {
    (navigator.clipboard ? navigator.clipboard.writeText(box.dataset.url) : Promise.reject()).then(function () {
      copy.textContent = "Copied ✓";
      setTimeout(function () { copy.textContent = "Copy link"; }, 1800);
    }, function () { prompt("Copy this link:", box.dataset.url); });
  });
  if (native && navigator.share) {
    native.hidden = false;
    native.addEventListener("click", function () { navigator.share({ title: box.dataset.title, url: box.dataset.url }).catch(function () {}); });
  }
})();

// Search page
(function () {
  var q = document.getElementById("q");
  if (!q) return;
  var out = document.getElementById("results");
  var status = document.getElementById("search-status");
  var data = [];
  function esc(s) { return String(s || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function render() {
    var term = q.value.trim().toLowerCase();
    var words = term.split(/\s+/).filter(Boolean);
    var hits = !words.length ? data : data.filter(function (d) {
      var hay = (d.title + " " + d.excerpt + " " + d.category + " " + d.tags.join(" ") + " " + d.text).toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) !== -1; });
    });
    status.textContent = words.length ? hits.length + (hits.length === 1 ? " story" : " stories") + " for “" + q.value.trim() + "”" : "All " + data.length + " stories";
    out.innerHTML = hits.map(function (d) {
      return '<a class="card in" href="' + d.url + '"><div class="zoom"><img src="' + esc(d.image) + '" alt="" loading="lazy"></div>' +
        '<div class="meta"><span class="label">' + esc(d.category) + '</span><span class="label">·</span><span class="label">' + esc(d.read_time) + '</span></div>' +
        '<h3>' + esc(d.title) + '</h3><p>' + esc(d.excerpt) + '</p></a>';
    }).join("") || '<p class="hand" style="color:var(--muted)">No roads match that. Try “ghat” or “chai”?</p>';
    var url = new URL(location.href);
    if (term) url.searchParams.set("q", q.value.trim()); else url.searchParams.delete("q");
    history.replaceState(null, "", url);
  }
  fetch("/search.json").then(function (r) { return r.json(); }).then(function (j) {
    data = j;
    var initial = new URLSearchParams(location.search).get("q");
    if (initial) q.value = initial;
    render();
  });
  q.addEventListener("input", render);
})();

// =====================================================================
// Funky motion layer: bouncy words, scroll stickers, flip-in cards,
// confetti, bike cursor with chai sparkles, velocity-skew tapes.
// =====================================================================
(function () {
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) return;
  var root = document.documentElement;
  root.classList.add("fx");

  // 1. Headlines bounce in word by word
  function splitWords(el) {
    var i = 0;
    (function walk(node) {
      Array.prototype.slice.call(node.childNodes).forEach(function (n) {
        if (n.nodeType === 3) {
          var parts = n.textContent.split(/(\s+)/);
          var frag = document.createDocumentFragment();
          parts.forEach(function (p) {
            if (!p) return;
            if (/^\s+$/.test(p)) { frag.appendChild(document.createTextNode(p)); return; }
            var w = document.createElement("span");
            w.className = "w";
            w.style.setProperty("--i", i++);
            w.textContent = p;
            frag.appendChild(w);
          });
          n.parentNode.replaceChild(frag, n);
        } else if (n.nodeType === 1 && n.tagName.toLowerCase() !== "svg") {
          walk(n);
        }
      });
    })(el);
  }
  var heads = document.querySelectorAll(".display-xxl, .display-xl, .display-l");
  heads.forEach(function (h) { splitWords(h); h.classList.add("words"); });

  // 3. Cards flip & tilt in as you scroll
  var flips = document.querySelectorAll(".card, .tl, .hobby, .ig-post, .note, .offer, .fav, .pn, .stats > div, .story-list li");
  var phone = matchMedia("(max-width: 640px)").matches;
  flips = Array.prototype.filter.call(flips, function (el) { return !(phone && el.closest(".ig-feed, .hobbies, .timeline")); });
  flips.forEach(function (el, n) { el.classList.add("flip-in"); el.style.setProperty("--d", (n % 3) * 90 + "ms"); });

  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          var t = e.target; t.classList.add("on"); io.unobserve(t);
          setTimeout(function () { t.classList.add("done"); }, 2500); // safety net: never leave words hidden
        }
      });
    }, { rootMargin: "0px 0px -10% 0px" });
    heads.forEach(function (h) { io.observe(h); });
    flips.forEach(function (f) { io.observe(f); });
  } else {
    heads.forEach(function (h) { h.classList.add("on"); });
    flips.forEach(function (f) { f.classList.add("on"); });
  }

  // 2. Stickers drift with scroll + 6. tapes skew with scroll speed
  var floaters = Array.prototype.slice.call(document.querySelectorAll(".emoji, .sticker, .tag-sticker"));
  floaters.forEach(function (el, n) { el.dataset.speed = ((n % 4) + 1) * (n % 2 ? -0.05 : 0.07); });
  var tapes = document.querySelector(".tape");
  var lastY = scrollY, vel = 0, ticking = false;
  function frame() {
    var y = scrollY;
    vel = vel * 0.8 + (y - lastY) * 0.2;
    lastY = y;
    floaters.forEach(function (el) {
      var r = el.getBoundingClientRect();
      var off = (r.top + r.height / 2 - innerHeight / 2) * parseFloat(el.dataset.speed);
      el.style.translate = "0 " + off.toFixed(1) + "px";
    });
    if (tapes) tapes.style.setProperty("--sk", Math.max(-6, Math.min(6, vel * 0.25)).toFixed(2) + "deg");
    if (Math.abs(vel) > 0.1) requestAnimationFrame(frame); else ticking = false;
  }
  addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(frame); } }, { passive: true });
  frame();

  // 4. Confetti burst on buttons, chips and stickers
  var bits = ["✨", "☕", "🏍️", "💛", "🌸", "⚡"];
  var colors = ["#FF5FA2", "#D8F25C", "#4D6BFE", "#F2A93B", "#C9B8E0"];
  function burst(x, y) {
    for (var i = 0; i < 18; i++) {
      var p = document.createElement("span");
      p.className = "confetti";
      if (i % 3 === 0) { p.textContent = bits[i % bits.length]; p.style.fontSize = 14 + Math.random() * 10 + "px"; }
      else { p.style.background = colors[i % colors.length]; p.style.width = p.style.height = 6 + Math.random() * 6 + "px"; if (i % 2) p.style.borderRadius = "50%"; }
      p.style.left = x + "px"; p.style.top = y + "px";
      document.body.appendChild(p);
      var a = Math.random() * Math.PI * 2, d = 60 + Math.random() * 110;
      var anim = p.animate([
        { transform: "translate(-50%,-50%) rotate(0deg)", opacity: 1 },
        { transform: "translate(-50%,-50%) translate(" + Math.cos(a) * d + "px," + (Math.sin(a) * d - 40) + "px) rotate(" + (Math.random() * 540 - 270) + "deg)", opacity: 1, offset: 0.7 },
        { transform: "translate(-50%,-50%) translate(" + Math.cos(a) * d * 1.1 + "px," + (Math.sin(a) * d + 60) + "px) rotate(" + (Math.random() * 720) + "deg)", opacity: 0 }
      ], { duration: 900 + Math.random() * 500, easing: "cubic-bezier(.2,.8,.3,1)" });
      anim.onfinish = (function (el) { return function () { el.remove(); }; })(p);
    }
  }
  document.addEventListener("click", function (e) {
    var t = e.target.closest(".btn, .chip, .sticker, .pill, .skill, .to-top, .nav__search, .vibe");
    if (t) burst(e.clientX, e.clientY);
  });

  // 5. Tiny bike cursor trailing chai sparkles (mouse / trackpad only)
  if (matchMedia("(pointer: fine)").matches) {
    var bike = document.createElement("div");
    bike.className = "bike-cursor"; bike.setAttribute("aria-hidden", "true"); bike.textContent = "🏍️";
    document.body.appendChild(bike);
    var mx = innerWidth / 2, my = innerHeight / 2, bx = mx, by = my, lastSpark = 0, flip = 1;
    addEventListener("mousemove", function (e) {
      if (e.clientX < mx - 1) flip = -1; else if (e.clientX > mx + 1) flip = 1;
      mx = e.clientX; my = e.clientY;
      var now = performance.now();
      if (now - lastSpark > 70) {
        lastSpark = now;
        var s = document.createElement("span");
        s.className = "spark"; s.textContent = Math.random() < 0.3 ? "☕" : (Math.random() < 0.5 ? "✦" : "·");
        s.style.left = bx + "px"; s.style.top = by + 10 + "px";
        s.style.color = colors[Math.floor(Math.random() * colors.length)];
        document.body.appendChild(s);
        s.animate([{ opacity: 1, transform: "translate(-50%,-50%) scale(1)" }, { opacity: 0, transform: "translate(-50%," + (10 + Math.random() * 20) + "px) scale(.3) rotate(90deg)" }], { duration: 700, easing: "ease-out" }).onfinish = function () { s.remove(); };
      }
    }, { passive: true });
    document.addEventListener("mouseleave", function () { bike.style.opacity = 0; });
    document.addEventListener("mouseenter", function () { bike.style.opacity = 1; });
    (function loop() {
      bx += (mx - 26 - bx) * 0.14; by += (my + 22 - by) * 0.14;
      bike.style.transform = "translate(" + bx.toFixed(1) + "px," + by.toFixed(1) + "px) scaleX(" + -flip + ")";
      requestAnimationFrame(loop);
    })();
    document.addEventListener("mouseover", function (e) {
      bike.classList.toggle("vroom", !!e.target.closest("a, button, .card"));
    });
  }
})();

// Phones: swipe hints above horizontal carousels
(function () {
  if (!window.matchMedia("(max-width: 640px)").matches) return;
  document.querySelectorAll(".ig-feed, .hobbies, .timeline").forEach(function (el) {
    var h = document.createElement("p");
    h.className = "swipe-hint hand";
    h.setAttribute("aria-hidden", "true");
    h.textContent = "swipe →";
    el.parentNode.insertBefore(h, el);
  });
})();
