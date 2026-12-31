/* Dialogs: #book-dialog (details, from /books/<id>) and #form-dialog (form, from
 * /books/new or /books/<id>/edit). Fragments are fetched and injected.
 * Hooks: #add-book-button[data-url], .book-cover-button[data-url],
 * .button-edit[data-url], [data-delete-open], [data-delete-confirmation],
 * [data-delete-cancel], [data-close]. */
(function () {
  "use strict";
  if (typeof document === "undefined") return;

  function dialogs() {
    return {
      book: document.getElementById("book-dialog"),
      form: document.getElementById("form-dialog")
    };
  }

  function openIn(dialog, url) {
    if (!dialog) return;
    fetch(url, { headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.text();
      })
      .then(function (html) { dialog.innerHTML = html; })
      .catch(function () { dialog.textContent = "Could not load the content."; })
      .then(function () { if (!dialog.open) dialog.showModal(); });
  }

  function close(dialog) {
    if (dialog && dialog.open) dialog.close();
  }

  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!(t instanceof Element)) return;
    var d = dialogs();

    // Backdrop click: the click lands on the <dialog> element, outside its box.
    if (t === d.book || t === d.form) {
      var r = t.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right ||
          e.clientY < r.top || e.clientY > r.bottom) close(t);
      return;
    }

    var add = t.closest("#add-book-button");
    if (add) {
      e.preventDefault();
      openIn(d.form, add.getAttribute("data-url") || "/books/new");
      return;
    }

    var cover = t.closest(".book-cover-button");
    if (cover) {
      e.preventDefault();
      openIn(d.book, cover.getAttribute("data-url"));
      return;
    }

    var edit = t.closest(".button-edit");
    if (edit) {
      e.preventDefault();
      close(d.book);
      openIn(d.form, edit.getAttribute("data-url"));
      return;
    }

    var del = t.closest("[data-delete-open]");
    if (del) {
      e.preventDefault();
      var root = del.closest(".book-modal");
      var box = root && root.querySelector("[data-delete-confirmation]");
      var actions = root && root.querySelector(".book-modal-actions");
      if (box) box.hidden = false;
      if (actions) actions.hidden = true;
      return;
    }

    var cancel = t.closest("[data-delete-cancel]");
    if (cancel) {
      e.preventDefault();
      var root2 = cancel.closest(".book-modal");
      var box2 = root2 && root2.querySelector("[data-delete-confirmation]");
      var actions2 = root2 && root2.querySelector(".book-modal-actions");
      if (box2) box2.hidden = true;
      if (actions2) actions2.hidden = false;
      return;
    }

    var closer = t.closest("[data-close]");
    if (closer) {
      e.preventDefault();
      close(closer.closest("dialog"));
    }
  });
})();
