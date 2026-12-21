/* Small progressive enhancements: the page is complete without them. */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var formatNumber = function (value) {
    return Number(value).toLocaleString("en-US");
  };

  /* 1. Hero counters count up once, from zero, on load. */
  var counters = document.querySelectorAll("[data-count-to]");
  if (counters.length) {
    var animate = function (el) {
      var target = Number(el.getAttribute("data-count-to")) || 0;
      if (reduceMotion || target <= 0) {
        el.textContent = formatNumber(target);
        return;
      }
      var duration = 1100;
      var started = null;
      var step = function (now) {
        if (started === null) started = now;
        var progress = Math.min(1, (now - started) / duration);
        var eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = formatNumber(Math.round(target * eased));
        if (progress < 1) window.requestAnimationFrame(step);
      };
      window.requestAnimationFrame(step);
    };

    if (!reduceMotion) {
      Array.prototype.forEach.call(counters, function (el) {
        el.textContent = "0";
      });
      window.requestAnimationFrame(function () {
        Array.prototype.forEach.call(counters, animate);
      });
    }
  }

  /* 2. Pointer spotlight on the job cards (fine pointers only). */
  var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (finePointer) {
    Array.prototype.forEach.call(document.querySelectorAll(".job-card"), function (card) {
      card.addEventListener("pointermove", function (event) {
        var box = card.getBoundingClientRect();
        card.style.setProperty("--mx", (event.clientX - box.left).toFixed(0) + "px");
        card.style.setProperty("--my", (event.clientY - box.top).toFixed(0) + "px");
      });
    });
  }

  /* 3. Give the filter rail a backdrop once it is pinned to the top. */
  var rail = document.querySelector(".sticky-rail");
  if (rail) {
    var railTop = rail.offsetTop;
    var syncRail = function () {
      rail.classList.toggle("is-stuck", window.scrollY >= railTop - 1);
    };
    window.addEventListener("scroll", syncRail, { passive: true });
    window.addEventListener("resize", function () {
      railTop = rail.offsetTop;
      syncRail();
    });
    syncRail();
  }

  /* 4. A thin progress line while the next result set renders. */
  var filterForm = document.querySelector("[data-filter-form]");
  if (filterForm) {
    filterForm.addEventListener("submit", function () {
      document.body.classList.add("is-loading");
    });
  }
  window.addEventListener("pageshow", function () {
    document.body.classList.remove("is-loading");
  });

  /* 5. Reading progress on the job detail page. */
  var progress = document.querySelector("[data-read-progress]");
  if (progress) {
    var updateProgress = function () {
      var scrollable = document.documentElement.scrollHeight - window.innerHeight;
      var ratio = scrollable > 0 ? window.scrollY / scrollable : 0;
      ratio = Math.min(1, Math.max(0, ratio));
      progress.style.setProperty("--p", ratio.toFixed(4));
    };
    updateProgress();
    window.addEventListener("scroll", updateProgress, { passive: true });
    window.addEventListener("resize", updateProgress);
  }
})();
