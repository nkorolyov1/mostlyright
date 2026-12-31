"""A page as the script of its copy buttons sees it, and what a click on each button does.

There is no browser here.  The page is read into a tree of elements, and the real script of
the page runs on that tree with Node, as far as the script asks for anything of a browser.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from mostlyright.page import COPY_SCRIPT

NODE = shutil.which("node")

_VOID = {"br", "hr", "input", "meta", "link", "wbr"}

_BROWSER = r"""
const given = JSON.parse(require("fs").readFileSync(0, "utf8"));

class Words {
  constructor(text) { this.nodeType = 3; this.nodeValue = text; }
  get textContent() { return this.nodeValue; }
}

class Element {
  constructor(tag, marks = {}) {
    Object.assign(this, { nodeType: 1, tag, marks, childNodes: [], parent: null, on: {} });
  }
  get id() { return this.marks.id || ""; }
  get className() { return this.marks.class || ""; }
  set className(value) { this.marks.class = value; }
  get hidden() { return "hidden" in this.marks; }
  set hidden(value) { if (value) { this.marks.hidden = ""; } else { delete this.marks.hidden; } }
  get textContent() { return this.childNodes.map((child) => child.textContent).join(""); }
  set textContent(value) { this.childNodes = [new Words(value)]; }
  hasAttribute(name) { return name in this.marks; }
  setAttribute(name, value) { this.marks[name] = value; }
  getAttribute(name) { return name in this.marks ? this.marks[name] : null; }
  addEventListener(type, heard) { this.on[type] = heard; }
  appendChild(node) { node.parent = this; this.childNodes.push(node); }
  insertAdjacentElement(where, node) {
    if (where !== "afterend") { throw new Error(where); }
    const all = this.parent.childNodes;
    all.splice(all.indexOf(this) + 1, 0, node);
    node.parent = this.parent;
  }
  * walk() {
    for (const child of this.childNodes) {
      if (child.nodeType === 1) { yield child; yield* child.walk(); }
    }
  }
  is(one) {
    const [, tag, rest] = /^([a-z]*)((?:\.[\w-]+|\[[\w-]+\])*)$/.exec(one);
    return (!tag || tag === this.tag) && (rest.match(/\.[\w-]+|\[[\w-]+\]/g) || []).every(
      (mark) => (mark[0] === "." ? this.className.split(" ").includes(mark.slice(1))
        : this.hasAttribute(mark.slice(1, -1))));
  }
  querySelectorAll(selector) {
    const steps = selector.split(" ");
    const last = steps.pop();
    return [...this.walk()].filter((node) => {
      let left = steps.length;
      for (let above = node.parent; above && left; above = above.parent) {
        if (above.is(steps[left - 1])) { left -= 1; }
      }
      return node.is(last) && !left;
    });
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}

function grown(part, parent) {
  if (typeof part === "string") { return new Words(part); }
  const node = new Element(part[0], part[1]);
  node.parent = parent;
  node.childNodes = part[2].map((child) => grown(child, node));
  return node;
}

const page = grown(["", {}, given.page], null);
const document = {
  body: page,
  createElement: (tag) => new Element(tag),
  getElementById: (name) => [...page.walk()].find((node) => node.id === name) || null,
  querySelector: (selector) => page.querySelector(selector),
  querySelectorAll: (selector) => page.querySelectorAll(selector),
};
let copied = null;
let selected = null;
const window = {
  getSelection: () => ({ selectAllChildren: (node) => { selected = node; } }),
  setTimeout: (act) => { act(); },
};
const clipboards = {
  works: { writeText: (text) => { copied = text; return Promise.resolve(); } },
  refuses: { writeText: () => Promise.reject(new Error("no leave")) },
};
new Function("document", "window", "navigator", given.script)(
  document, window, { clipboard: clipboards[given.clipboard] });

(async () => {
  const seen = [];
  for (const button of page.querySelectorAll("button")) {
    if (!button.on.click) { continue; }
    const before = button.textContent;
    copied = selected = null;
    for (let click = 0; click < given.times; click += 1) {
      button.on.click();
      await new Promise((wait) => { setImmediate(wait); });
    }
    let about = button;
    while (about && !about.hasAttribute("data-question")) { about = about.parent; }
    const line = button.parent.parent && button.parent.parent.childNodes;
    seen.push({
      question: about ? about.getAttribute("data-question") : "",
      name: before, after: button.textContent, hidden: button.hidden, kind: button.type || "",
      line: button.parent.className, copied, selected: selected && selected.textContent,
      shown: line ? line.filter((node) => node.tag === "pre").length : 0,
      // The script hangs the element that a reader hears onto the body.
      said: page.childNodes.filter((node) => node.nodeType === 1 && node.getAttribute("role"))
        .map((node) => node.textContent).join(),
    });
  }
  process.stdout.write(JSON.stringify(seen));
})();
"""


@dataclass(frozen=True)
class Click:
    """What a click on one copy button does."""

    #: The question that the button is about, or an empty text for another text.
    question: str
    #: The words on the button before and after.
    name: str
    after: str
    hidden: bool
    kind: str
    #: The class of the line in which the button stands.
    line: str
    #: The text that went to the clipboard, or None.
    copied: str | None
    #: The text that is selected on the page instead, or None.
    selected: str | None
    #: How many boxes with a text to select stand beside the line of the button.
    shown: int
    #: What the page tells a reader who hears it.
    said: str


class _Tree(HTMLParser):
    """A page as nested lists: the name of an element, its attributes, and what is in it."""

    def __init__(self, page: str) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[Any] = []
        self._open: list[tuple[str, list[Any]]] = [("", self.parts)]
        self.feed(page)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        inside: list[Any] = []
        self._open[-1][1].append([tag, {name: value or "" for name, value in attrs}, inside])
        if tag not in _VOID:
            self._open.append((tag, inside))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open[-1][1].append([tag, {name: value or "" for name, value in attrs}, []])

    def handle_endtag(self, tag: str) -> None:
        if tag not in _VOID:
            assert self._open.pop()[0] == tag

    def handle_data(self, data: str) -> None:
        self._open[-1][1].append(data)


def clicks(page: str, clipboard: str = "works", times: int = 1) -> list[Click]:
    """Return what a click on each copy button of a page does, in the order of the buttons.

    `clipboard` is "works", "refuses" or "none", and `times` how often each is clicked.
    """
    given = {
        "page": _Tree(page).parts,
        "script": COPY_SCRIPT,
        "clipboard": clipboard,
        "times": times,
    }
    done = subprocess.run(
        [str(NODE), "-e", _BROWSER],
        input=json.dumps(given),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return [Click(**found) for found in json.loads(done.stdout)]
