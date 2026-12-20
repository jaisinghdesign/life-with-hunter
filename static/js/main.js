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
