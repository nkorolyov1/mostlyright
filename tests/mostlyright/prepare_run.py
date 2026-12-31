"""The script of the page "Prepare your exercises", run with Node.js for the tests.

`ask` puts questions to the parts of the script.  `visit` runs the page itself: there is no
browser here, so the page is read into a tree of elements, and the script works on that tree
as far as it asks for anything of a browser.  The clock of that browser moves only when a
step says so.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from mostlyright.page import CHECK_SCRIPT, PREPARE_SCRIPT, VERIFY_SCRIPT

from .copy_page import _Tree

NODE = shutil.which("node")

#: The scripts as modules, and then what is asked of them.
_LOAD = """
const given = JSON.parse(require("fs").readFileSync(0, "utf8"));
function load(text) {
  const module = { exports: {} };
  new Function("module", "exports", text)(module, module.exports);
  return module.exports;
}
const calculator = load(given.verify)(load(given.check).parts);
const api = load(given.prepare)(calculator);
"""

_PARTS = """
const refused = (problem) => {
  if (problem instanceof api.Unread) { return ["unread", problem.reason]; }
  if (problem instanceof api.BadFile) { return ["bad", problem.text, problem.line]; }
  throw problem;
};
const answers = {
  // How a text is read as a right answer: made plain, and as text and LaTeX.
  read([text, letters, constants]) {
    let plain;
    try { plain = api.normalize(text); } catch (problem) { return refused(problem); }
    try {
      const node = api.read(plain, letters, constants);
      if (api.isInfinite(node)) { return ["read", plain, "infinite"]; }
      return ["read", plain, api.plain(node), api.latex(node)];
    } catch (problem) { return [...refused(problem), plain]; }
  },
  split: (text) => api.splitItems(text),
  draw: (text) => [api.markup(api.draw(text)), api.strayDollar(text), api.undrawn(text)],
  // What the page says of an exercise, and the file that it writes for it.
  look(typed) {
    const item = Object.assign(api.blank(null), typed);
    const seen = api.look(item);
    const said = [...seen.problems, ...seen.notes];
    // What stands in the boxes after each change that a button offers.
    const after = said.map((one) => one.fixes.map((fix) => {
      const next = api.look(Object.assign({}, item, fix.changes));
      return [next.problems, next.notes].map((all) => all.map((other) => [other.field, other.text]));
    }));
    return { state: seen.state, problems: seen.problems, notes: seen.notes, later: seen.later,
      texts: seen.read && seen.read.texts, at: seen.read && seen.read.at, after,
      file: api.write("A test", [item], api.look, []) };
  },
  write([title, items, taken]) {
    return api.write(title, items.map((one) => Object.assign(api.blank(null), one)), api.look, taken);
  },
  open([text, subjects]) {
    try { return api.readFile(text, subjects); } catch (problem) { return refused(problem); }
  },
  slug: ([title, taken]) => api.slug(title, taken),
  dollars: (text) => api.withDollars(text),
};
process.stdout.write(JSON.stringify(given.asked.map(([what, about]) => answers[what](about))));
"""

_BROWSER = r"""
{
class Words {
  constructor(text) { this.nodeType = 3; this.words = text; }
  get textContent() { return this.words; }
}
class Element {
  constructor(tag, marks = {}) {
    Object.assign(this, { nodeType: 1, tag, marks, childNodes: [], parentNode: null, on: {} });
    this.typed = tag === "select" ? "" : marks.value || "";
    this.checked = "checked" in marks;
    this.open = "open" in marks;
    this.files = [];
  }
  get children() { return this.childNodes.filter((child) => child.nodeType === 1); }
  get className() { return this.marks.class || ""; }
  set className(value) { this.marks.class = value; }
  get classList() {
    const words = () => this.className.split(" ").filter(Boolean);
    return { add: (one) => { this.className = [...words(), one].join(" "); },
      remove: (one) => { this.className = words().filter((word) => word !== one).join(" "); } };
  }
  get hidden() { return "hidden" in this.marks; }
  set hidden(value) { if (value) { this.marks.hidden = ""; } else { delete this.marks.hidden; } }
  get value() { return this.typed; }
  set value(text) { this.typed = String(text); }
  get textContent() { return this.childNodes.map((child) => child.textContent).join(""); }
  set textContent(value) {
    this.childNodes.forEach((child) => { child.parentNode = null; });
    this.childNodes = value === "" ? [] : [new Words(String(value))];
  }
  setAttribute(name, value) { this.marks[name] = String(value); }
  getAttribute(name) { return name in this.marks ? this.marks[name] : null; }
  removeAttribute(name) { delete this.marks[name]; }
  appendChild(node) { return this.insertBefore(node, null); }
  insertBefore(node, before) {
    if (node.parentNode) { node.parentNode.removeChild(node); }
    const at = before ? this.childNodes.indexOf(before) : this.childNodes.length;
    if (at < 0) { throw new Error("no such place"); }
    this.childNodes.splice(at, 0, node);
    node.parentNode = this;
    return node;
  }
  removeChild(node) {
    const at = this.childNodes.indexOf(node);
    if (at < 0) { throw new Error("no such child"); }
    this.childNodes.splice(at, 1);
    node.parentNode = null;
    return node;
  }
  addEventListener(type, heard) { (this.on[type] = this.on[type] || []).push(heard); }
  fire(type) {
    const event = { target: this, preventDefault() {} };
    for (let node = this; node; node = node.parentNode) {
      ((node.on || {})[type] || []).forEach((heard) => heard(event));
    }
  }
  click() { if (this.download) { saved = [this.download, blobs[this.href]]; } this.fire("click"); }
  focus() { document.activeElement = this; }
  scrollIntoView() {}
  * walk() { for (const child of this.children) { yield child; yield* child.walk(); } }
  is(selector) {
    const [, tag, rest] = /^([a-z]*)((?:\[[\w-]+(?:=[\w-]+)?\])*)$/.exec(selector);
    return (!tag || tag === this.tag) && (rest.match(/[\w-]+(?:=[\w-]+)?/g) || []).every((mark) => {
      const [name, value] = mark.split("=");
      return name in this.marks && (value === undefined || this.marks[name] === value);
    });
  }
  closest(selector) { return this.is(selector) ? this : this.parentNode && this.parentNode.closest
    ? this.parentNode.closest(selector) : null; }
  querySelectorAll(selector) { return [...this.walk()].filter((node) => node.is(selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}
function grown(part) {
  if (typeof part === "string") { return new Words(part); }
  const node = new Element(part[0], part[1]);
  part[2].forEach((child) => { const one = grown(child); one.parentNode = node; node.childNodes.push(one); });
  return node;
}
const page = grown(["", {}, given.page]);
let saved = null;
let copied = null;
const blobs = {};
const document = {
  activeElement: null,
  createElement: (tag) => new Element(tag),
  createElementNS: (space, tag) => new Element(tag),
  createTextNode: (text) => new Words(text),
  querySelectorAll: (selector) => page.querySelectorAll(selector),
};
// A clock that moves only when a step waits.
let now = 0;
let waiting = [];
let last = 0;
const window = Object.assign(new Element("window"), {
  setTimeout(act, after) { last += 1; waiting.push({ id: last, at: now + after, act }); return last; },
  clearTimeout(id) { waiting = waiting.filter((one) => one.id !== id); },
  URL: { createObjectURL(blob) { blobs["blob:1"] = blob.text; return "blob:1"; }, revokeObjectURL() {} },
});
function wait(time) {
  const until = now + time;
  for (;;) {
    const next = waiting.filter((one) => one.at <= until).sort((a, b) => a.at - b.at || a.id - b.id)[0];
    if (!next) { break; }
    waiting = waiting.filter((one) => one !== next);
    now = Math.max(now, next.at);
    next.act();
  }
  now = until;
}
class Blob { constructor(parts) { this.text = parts.join(""); } }
class FileReader { readAsText(file) { this.result = file.text; this.onload(); } }
const navigator = { clipboard: { writeText(text) { copied = text; return { then(done) { done(); } }; } } };
new Function("document", "window", "navigator", "Blob", "FileReader", "calculator",
  given.prepare.replace("module.exports = parts;", "") + "; MOSTLYRIGHT_PREPARE(calculator);")(
  document, window, navigator, Blob, FileReader, calculator);

const box = page.querySelector("[data-prepare]");
const part = (name) => box.querySelector("[data-part=" + name + "]");
const shown = (node) => node && !node.closest("[hidden]");
const field = (name) => box.querySelectorAll("[data-field=" + name + "]").filter(shown)[0];
const buttons = () => [...box.walk()].filter((node) => node.tag === "button" && shown(node));
const steps = {
  type(name, text) { const at = name === "title" ? part("title") : field(name); at.focus(); at.value = text; at.fire("input"); },
  leave(name) { field(name).fire("change"); },
  subject(key) { part("subject").value = key; part("subject").fire("change"); },
  kind(value) {
    box.querySelectorAll("input[name=prepare-kind]").forEach((one) => { one.checked = one.getAttribute("value") === value; });
    box.querySelectorAll("input[name=prepare-kind]").find((one) => one.checked).fire("change");
  },
  forbid(value) { part("forbid").checked = value; part("forbid").fire("change"); },
  press(words) {
    const found = buttons().filter((node) => node.textContent === words);
    if (found.length !== 1) { throw new Error(found.length + " buttons with " + words + ": " + buttons().map((node) => node.textContent).join(" | ")); }
    found[0].click();
  },
  exercise(number) { part("list").children[number - 1].children[0].click(); },
  open(name, text) { const at = part("open"); at.files = [{ name, size: text.length, text }]; at.fire("change"); },
  wait,
};
// What a person sees now.
function seen() {
  const text = (name) => (shown(part(name)) ? part(name).textContent : null);
  const said = {};
  box.querySelectorAll("[data-said]").filter(shown).forEach((place) => {
    if (place.textContent) { said[place.getAttribute("data-said")] = place.children.map((one) => one.children[0].textContent); }
  });
  return {
    hidden: box.hidden, off: page.querySelectorAll("[data-prepare-off]").map((one) => one.hidden),
    list: part("list").children.map((row) => row.children[0].childNodes.map((one) => one.textContent)),
    names: part("list").children.map((row) => row.children[0].getAttribute("aria-label")),
    open: part("list").children.map((row) => row.children[0].getAttribute("aria-expanded")).indexOf("true") + 1,
    typed: Object.fromEntries(["prompt", "integrand", "answer", "names", "letters", "student"].map((name) => [name, field(name) ? field(name).value : null])),
    title: part("title").value, subject: part("subject").value,
    kind: box.querySelectorAll("input[name=prepare-kind]").filter((one) => one.checked).map((one) => one.getAttribute("value")).join(),
    said, note: text("note"), shown: text("shown"), read: text("read"), student: text("read-student"),
    outcome: text("outcome"), again: text("again"), remove: Boolean(shown(part("remove"))),
    count: text("count"), undone: text("undone"), file: text("text"), name: text("name"), done: text("done"),
    long: text("long"), told: part("told").textContent,
    invalid: box.querySelectorAll("[aria-invalid]").map((one) => one.getAttribute("data-field")),
    focus: document.activeElement && (document.activeElement.getAttribute("data-field") || document.activeElement.className),
    saved, copied,
  };
}
// Does the page ask before it is left?
function asks() {
  let asked = false;
  (window.on.beforeunload || []).forEach((heard) => heard({ preventDefault() { asked = true; } }));
  return asked;
}
const out = [];
given.steps.forEach(([what, ...rest]) => {
  if (what === "look") { out.push(Object.assign(seen(), { asks: asks() })); } else { steps[what](...rest); }
});
process.stdout.write(JSON.stringify(out));
}
"""


def _run(program: str, given: dict[str, Any]) -> Any:
    scripts = {"check": CHECK_SCRIPT, "verify": VERIFY_SCRIPT, "prepare": PREPARE_SCRIPT}
    done = subprocess.run(
        [str(NODE), "-e", _LOAD + program],
        input=json.dumps(scripts | given),
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout)


def ask(*asked: tuple[str, Any]) -> list[Any]:
    """Return what the parts of the script answer.  A question that throws fails the test."""
    return _run(_PARTS, {"asked": asked})


def visit(page: str, *steps: tuple[Any, ...]) -> list[dict[str, Any]]:
    """Return what the page shows at each step ("look",) of a visit."""
    return _run(_BROWSER, {"page": _Tree(page).parts, "steps": steps})
