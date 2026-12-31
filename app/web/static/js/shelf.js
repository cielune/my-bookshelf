/* Shelf scrolling. Pure functions mirror app/services/shelf_layout.py. */
(function (root) {
  "use strict";

  // (leftActive, rightActive); both false when nothing overflows (9.8-9.10).
  function arrowState(scrollLeft, clientW, scrollW) {
    if (scrollW <= clientW) return [false, false];
    return [scrollLeft > 0, scrollLeft < scrollW - clientW];
  }

  // New position after one step, clamped to [0, max(0, scrollW - clientW)] (9.7, 9.11).
  function nextScroll(scrollLeft, clientW, scrollW, step, direction) {
    var maxScroll = Math.max(0, scrollW - clientW);
    return Math.min(Math.max(scrollLeft + direction * step, 0), maxScroll);
  }

  // Step = one cover width + gap (9.7).
  function scrollStep(coverW, gap) {
    return coverW + gap;
  }

  function isOverflowing(clientW, scrollW) {
    return scrollW > clientW;
  }

  var api = {
    arrowState: arrowState,
    nextScroll: nextScroll,
    scrollStep: scrollStep,
    isOverflowing: isOverflowing
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.ShelfLogic = api;

  // ---- DOM wiring (browser only) ----
  if (typeof document === "undefined") return;

  function stepFor(win) {
    var cover = win.querySelector(".shelf-item");
    var coverW = cover ? cover.getBoundingClientRect().width : 0;
    var style = window.getComputedStyle(win);
    var gap = parseFloat(style.columnGap || style.gap) || 0;
    return scrollStep(coverW, gap);
  }

  function update(shelf) {
    var win = shelf.querySelector(".shelf-window");
    if (!win) return;
    var state = arrowState(win.scrollLeft, win.clientWidth, win.scrollWidth);
    var left = shelf.querySelector(".shelf-arrow-left");
    var right = shelf.querySelector(".shelf-arrow-right");
    if (left) left.disabled = !state[0];
    if (right) right.disabled = !state[1];
    win.classList.toggle("is-overflowing", isOverflowing(win.clientWidth, win.scrollWidth));
  }

  function init(shelf) {
    var win = shelf.querySelector(".shelf-window");
    if (!win) return;
    shelf.querySelectorAll(".shelf-arrow").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.disabled) return;
        var attr = btn.getAttribute("data-dir");
        var dir = attr !== null ? parseInt(attr, 10)
                                : (btn.classList.contains("shelf-arrow-left") ? -1 : 1);
        var target = nextScroll(win.scrollLeft, win.clientWidth, win.scrollWidth,
                                stepFor(win), dir);
        win.scrollBy({ left: target - win.scrollLeft, behavior: "auto" });
        update(shelf);
      });
    });
    win.addEventListener("scroll", function () { update(shelf); });
    update(shelf);
  }

  function initAll() {
    var shelves = document.querySelectorAll(".shelf");
    shelves.forEach(init);
    window.addEventListener("resize", function () { shelves.forEach(update); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAll);
  } else {
    initAll();
  }
})(typeof window !== "undefined" ? window : globalThis);
