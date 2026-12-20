// Life with Hunter — small enhancements
(function () {
  // Mobile menu
  var toggle = document.querySelector(".nav__toggle");
  var links = document.getElementById("nav-links");
  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close" : "Menu";
    });
    links.addEventListener("click", function (e) {
      if (e.target.tagName === "A") { links.classList.remove("open"); toggle.setAttribute("aria-expanded", "false"); toggle.textContent = "Menu"; }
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
