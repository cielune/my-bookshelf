// Run with: node --test tests/js/shelf.test.js
// Same vectors as tests/test_shelf_vectors.py (Requirements 9.7-9.11).
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const shelf = require(path.join(__dirname, "..", "..", "app", "web", "static", "js", "shelf.js"));
const vectors = require(path.join(__dirname, "..", "shelf_vectors.json"));

for (const v of vectors.arrow_state) {
  test(`arrowState: ${v.name}`, () => {
    assert.deepEqual(shelf.arrowState(v.scroll_left, v.client_w, v.scroll_w), v.expected);
  });
}

for (const v of vectors.next_scroll) {
  test(`nextScroll: ${v.name}`, () => {
    assert.equal(
      shelf.nextScroll(v.scroll_left, v.client_w, v.scroll_w, v.step, v.direction),
      v.expected
    );
  });
}
