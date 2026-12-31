/* Book form: Open Library search, prefill, cover options.
 * Hooks (event delegation, the form is loaded into the modal dynamically):
 *   #openlibrary-query, #openlibrary-search, #openlibrary-message,
 *   #openlibrary-results (<ul>), #cover-options (<ul>),
 *   input[name="title"], #authors-list with input[name="authors"], #add-author,
 *   hidden input[name="cover_id"]. */
(function () {
  "use strict";
  if (typeof document === "undefined") return;

  var ERROR_MSG = "Could not reach Open Library. You can fill in the form manually.";
  var NO_RESULTS_MSG = "No results";

  function $(id) { return document.getElementById(id); }

  function setMessage(text) {
    var m = $("openlibrary-message");
    if (m) m.textContent = text || "";
  }

  function clear(el) {
    while (el && el.firstChild) el.removeChild(el.firstChild);
  }

  function getJson(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function addAuthorField(value) {
    var list = $("authors-list");
    if (!list) return null;
    var input = document.createElement("input");
    input.type = "text";
    input.name = "authors";
    input.className = "author-input";
    input.value = value || "";
    list.appendChild(input);
    return input;
  }

  function prefill(result) {
    var title = document.querySelector('input[name="title"]');
    if (title) title.value = result.title || "";
    var list = $("authors-list");
    if (list) {
      clear(list);
      var authors = result.authors && result.authors.length ? result.authors : [""];
      authors.forEach(addAuthorField);
    }
  }

  function renderCovers(covers) {
    // The selected cover is about to disappear, so drop the selection too.
    var hidden = document.querySelector('input[name="cover_id"]');
    if (hidden) hidden.value = "";
    var box = $("cover-options");
    if (!box) return;
    clear(box);
    covers.forEach(function (c) {
      var li = document.createElement("li");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cover-option";
      btn.setAttribute("data-cover-id", String(c.cover_id));
      var img = document.createElement("img");
      img.src = c.url ||
        "https://covers.openlibrary.org/b/id/" + encodeURIComponent(c.cover_id) + "-M.jpg";
      img.alt = "Cover option";
      btn.appendChild(img);
      li.appendChild(btn);
      box.appendChild(li);
    });
  }

  function loadCovers(workKey) {
    renderCovers([]);
    if (!workKey) return;
    getJson("/api/openlibrary/covers?work=" + encodeURIComponent(workKey))
      .then(function (data) { renderCovers(data.covers || []); })
      .catch(function () { setMessage(ERROR_MSG); });
  }

  function renderResults(results) {
    var list = $("openlibrary-results");
    clear(list);
    results.forEach(function (r) {
      var li = document.createElement("li");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ol-result";
      btn.textContent = (r.title || "") +
        (r.authors && r.authors.length ? " \u2014 " + r.authors.join(", ") : "");
      btn.addEventListener("click", function () {
        prefill(r);
        loadCovers(r.work_key);
      });
      li.appendChild(btn);
      list.appendChild(li);
    });
  }

  function search() {
    var q = $("openlibrary-query");
    var query = q ? q.value.trim() : "";
    setMessage("");
    renderResults([]);
    renderCovers([]);
    if (!query) return;
    getJson("/api/openlibrary/search?q=" + encodeURIComponent(query))
      .then(function (data) {
        var results = data.results || [];
        if (!results.length) { setMessage(NO_RESULTS_MSG); return; }
        renderResults(results);
      })
      .catch(function () { setMessage(ERROR_MSG); });
  }

  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!(t instanceof Element)) return;
    if (t.closest("#openlibrary-search")) { e.preventDefault(); search(); return; }
    if (t.closest("#add-author")) { e.preventDefault(); addAuthorField(""); return; }
    var opt = t.closest(".cover-option");
    if (opt) {
      var hidden = document.querySelector('input[name="cover_id"]');
      if (hidden) hidden.value = opt.getAttribute("data-cover-id");
      document.querySelectorAll(".cover-option").forEach(function (b) {
        b.classList.toggle("is-selected", b === opt);
      });
    }
  });

  // Enter in the search box searches instead of submitting the book form.
  document.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target && e.target.id === "openlibrary-query") {
      e.preventDefault();
      search();
    }
  });
})();
