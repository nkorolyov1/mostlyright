/* Checking an answer in the browser, and practice one question at a time.

   A box under a question takes the reader's answer and compares it with the
   right answer, which the page holds as numbers: the value of the answer, or
   for an expression its values at the points that the checker of the guide
   uses.  The rules follow those of the checker (answers/check.py): exact values
   are asked for; a decimal is right only when it is exactly the answer, and
   "not exact" when it is the answer up to its last digit; a way of writing
   with two common readings (log, and 1/2x) counts if either is right; the
   values of a set may come in any order; an equation of a line may be given
   for its dependent variable; the constant of an antiderivative may be left
   out.  Nothing leaves the page.

   Under Node the file exports `check`, for the tests of the guide. */
(function () {
  "use strict";

  var FUNCTIONS = {
    sqrt: Math.sqrt, cbrt: Math.cbrt, exp: Math.exp, abs: Math.abs,
    ln: Math.log, log: Math.log,
    sin: Math.sin, cos: Math.cos, tan: Math.tan,
    sec: function (v) { return 1 / Math.cos(v); },
    csc: function (v) { return 1 / Math.sin(v); },
    cot: function (v) { return 1 / Math.tan(v); },
    asin: Math.asin, acos: Math.acos, atan: Math.atan,
    sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh,
    asinh: Math.asinh, acosh: Math.acosh, atanh: Math.atanh
  };
  var ALIASES = {
    cosec: "csc", arcsin: "asin", arccos: "acos", arctan: "atan",
    arcsinh: "asinh", arccosh: "acosh", arctanh: "atanh"
  };
  var INFINITY = ["infinity", "infty", "inf", "oo"];
  var WORDS = Object.keys(FUNCTIONS).concat(Object.keys(ALIASES), INFINITY, ["pi"])
    .sort(function (a, b) { return b.length - a.length; });
  var INTEGRATION_CONSTANTS = ["C", "c", "K", "k"];
  var RANK = { equal: 0, approx: 1, undefined: 2, different: 3 };

  function Unread() {}

  /* LaTeX that a reader may paste, read into the plain form: \frac{a}{b} is
     ((a)/(b)), \sqrt{a} is sqrt(a), \ln{\left(x\right)} is ln((x)), {a} is (a). */
  var LATEX_DROP = ["left", "right", "displaystyle", "textstyle", "big", "Big", "bigl", "bigr",
    "Bigl", "Bigr", "quad", "qquad", "limits", "nolimits"];
  var LATEX_UNWRAP = ["text", "textrm", "mathrm", "mathit", "mathbf", "operatorname", "boxed"];
  var LATEX_SIGNS = { cdot: "*", times: "*", ast: "*", div: "/", infty: " oo ", pm: "\u00b1",
    approx: "=", simeq: "=", sim: "=", "{": "(", "}": ")", ",": " ", ";": " ", ":": " ", "!": "",
    " ": " " };

  function latex(text) {
    var out = "";
    var at = 0;
    function group() {
      while (text.charAt(at) === " ") { at += 1; }
      if (text.charAt(at) !== "{") {
        var one = text.charAt(at);
        at += 1;
        return one;
      }
      var depth = 0;
      for (var end = at; end < text.length; end += 1) {
        if (text.charAt(end) === "{") { depth += 1; }
        if (text.charAt(end) === "}") {
          depth -= 1;
          if (depth === 0) {
            var inner = text.slice(at + 1, end);
            at = end + 1;
            return inner;
          }
        }
      }
      throw new Unread();
    }
    while (at < text.length) {
      var c = text.charAt(at);
      if (c === "{") {
        out += "(" + latex(group()) + ")";
        continue;
      }
      if (c !== "\\") {
        out += c;
        at += 1;
        continue;
      }
      var name = /^\\([A-Za-z]+|.?)/.exec(text.slice(at))[1];
      at += name.length + 1;
      if (name === "frac" || name === "dfrac" || name === "tfrac") {
        var top = latex(group());
        out += "((" + top + ")/(" + latex(group()) + "))";
      } else if (name === "sqrt") {
        var index = "";
        while (text.charAt(at) === " ") { at += 1; }
        if (text.charAt(at) === "[") {
          var close = text.indexOf("]", at);
          if (close < 0) { throw new Unread(); }
          index = latex(text.slice(at + 1, close));
          at = close + 1;
        }
        var under = latex(group());
        out += index ? "((" + under + ")^(1/(" + index + ")))" : " sqrt(" + under + ")";
      } else if (LATEX_UNWRAP.indexOf(name) >= 0) {
        out += " " + latex(group()) + " ";
      } else if (Object.prototype.hasOwnProperty.call(LATEX_SIGNS, name)) {
        out += LATEX_SIGNS[name];
      } else if (LATEX_DROP.indexOf(name) < 0) {
        out += " " + name + " ";
      }
    }
    return out;
  }

  function plainLatex(text) {
    return text.indexOf("\\") < 0 && text.indexOf("{") < 0 ? text : latex(text);
  }

  /* Fractions written as one sign; 2\u00bd is the mixed number 2 + 1/2. */
  var VULGAR = {
    "\u00bd": "1/2", "\u2153": "1/3", "\u2154": "2/3", "\u00bc": "1/4", "\u00be": "3/4",
    "\u2155": "1/5", "\u2156": "2/5", "\u2157": "3/5", "\u2158": "4/5", "\u2159": "1/6",
    "\u215a": "5/6", "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8"
  };
  var VULGAR_SIGNS = new RegExp("(^|[^\\d.])(\\d+)\\s*([" + Object.keys(VULGAR).join("") + "])", "g");

  function vulgar(text) {
    return text
      .replace(VULGAR_SIGNS, function (all, before, whole, sign) {
        return before + "(" + whole + "+" + VULGAR[sign] + ")";
      })
      .replace(new RegExp("[" + Object.keys(VULGAR).join("") + "]", "g"), function (sign) {
        return "(" + VULGAR[sign] + ")";
      });
  }

  function normal(text) {
    return plainLatex(vulgar(String(text))
      .replace(/^\s*answer\s*:/i, "")
      .replace(/[\u2212\u2012\u2013\u2014]/g, "-")
      .replace(/[\u00d7\u22c5\u00b7\u2217]/g, "*")
      .replace(/[\u00f7\u2215]/g, "/")
      .replace(/\u03c0/g, " pi ")
      .replace(/\u221e/g, " oo ")
      .replace(/\u221a/g, " sqrt ")
      .replace(/\u221b/g, " cbrt ")
      .replace(/\u212f/g, "e")
      .replace(/[\u2248\u2243\u2245]/g, "=")
      .replace(/\u00b2/g, "^2")
      .replace(/\u00b3/g, "^3")
      .replace(/\*\*/g, "^")
      .replace(/\$/g, ""))
      .replace(/\s+/g, " ")
      .trim()
      .replace(/\.$/, "")
      .trim();
  }

  /* With `scientific`, 2e-1 is 0.2; without, it is 2e - 1.  The checker of the guide
     reads it both ways. */
  function tokenize(text, scientific) {
    var out = [];
    var at = 0;
    while (at < text.length) {
      var rest = text.slice(at);
      var space = /^\s+/.exec(rest);
      if (space) { at += space[0].length; continue; }
      var number = (scientific ? /^(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?/ : /^(\d+(\.\d*)?|\.\d+)/)
        .exec(rest);
      if (number) {
        out.push({ kind: "num", text: number[1], value: parseFloat(number[0]) });
        at += number[0].length;
        continue;
      }
      if (/^[A-Za-z]/.test(rest)) {
        var word = null;
        for (var w = 0; w < WORDS.length; w += 1) {
          if (rest.slice(0, WORDS[w].length).toLowerCase() === WORDS[w]) { word = WORDS[w]; break; }
        }
        out.push({ kind: "name", value: word ? ALIASES[word] || word : rest.charAt(0) });
        at += word ? word.length : 1;
        continue;
      }
      if ("+-*/^()|_".indexOf(rest.charAt(0)) >= 0) {
        out.push({ kind: "op", value: rest.charAt(0) });
        at += 1;
        continue;
      }
      throw new Unread();
    }
    return out;
  }

  function places(text) {
    var point = text.indexOf(".");
    return point < 0 ? 0 : text.length - point - 1;
  }

  /* A reader of one reading: `tight` makes juxtaposed factors bind before * and /,
     so that 1/2x is 1/(2x) and sin 2x is sin(2x). */
  function Parser(tokens, names, constants, tight) {
    this.tokens = tokens;
    this.at = 0;
    this.names = names;
    this.constants = constants;
    this.tight = tight;
    this.bars = 0;
  }
  Parser.prototype.peek = function () { return this.tokens[this.at]; };
  Parser.prototype.isOp = function (value) {
    var token = this.peek();
    return Boolean(token) && token.kind === "op" && token.value === value;
  };
  Parser.prototype.take = function () {
    var token = this.tokens[this.at];
    if (!token) { throw new Unread(); }
    this.at += 1;
    return token;
  };
  Parser.prototype.expect = function (value) {
    if (!this.isOp(value)) { throw new Unread(); }
    this.at += 1;
  };
  Parser.prototype.whole = function () {
    var node = this.expression();
    if (this.at !== this.tokens.length) { throw new Unread(); }
    return node;
  };
  Parser.prototype.expression = function () {
    var node = this.term();
    while (this.isOp("+") || this.isOp("-")) {
      var op = this.take().value;
      node = { op: op, a: node, b: this.term() };
    }
    return node;
  };
  Parser.prototype.term = function () {
    var node = this.tight ? this.chain() : this.unary();
    for (;;) {
      if (this.isOp("*") || this.isOp("/")) {
        var op = this.take().value;
        node = { op: op, a: node, b: this.tight ? this.chain() : this.unary() };
      } else if (!this.tight && this.startsFactor()) {
        node = { op: "*", a: node, b: this.power() };
      } else {
        return node;
      }
    }
  };
  Parser.prototype.chain = function () {
    var node = this.unary();
    while (this.startsFactor()) {
      node = { op: "*", a: node, b: this.power() };
    }
    return node;
  };
  Parser.prototype.startsFactor = function () {
    var token = this.peek();
    if (!token) { return false; }
    if (token.kind === "num" || token.kind === "name") { return true; }
    if (token.kind === "op" && token.value === "(") { return true; }
    return token.kind === "op" && token.value === "|" && this.bars === 0;
  };
  Parser.prototype.unary = function () {
    if (this.isOp("-")) { this.take(); return { op: "neg", a: this.unary() }; }
    if (this.isOp("+")) { this.take(); return this.unary(); }
    return this.power();
  };
  Parser.prototype.power = function () {
    var base = this.primary();
    if (this.isOp("^")) {
      this.take();
      return { op: "^", a: base, b: this.unary() };
    }
    return base;
  };
  Parser.prototype.primary = function () {
    var token = this.take();
    if (token.kind === "num") {
      return { op: "num", value: token.value, text: token.text };
    }
    if (token.kind === "op" && token.value === "(") {
      var inner = this.expression();
      this.expect(")");
      return inner;
    }
    if (token.kind === "op" && token.value === "|" && this.bars === 0) {
      this.bars += 1;
      var inside = this.expression();
      this.expect("|");
      this.bars -= 1;
      return { op: "fn", name: "abs", a: inside };
    }
    if (token.kind === "name") {
      if (token.value === "pi") { return { op: "num", value: Math.PI }; }
      if (INFINITY.indexOf(token.value) >= 0) { return { op: "num", value: Infinity }; }
      if (Object.prototype.hasOwnProperty.call(FUNCTIONS, token.value)) {
        return this.applied(token.value);
      }
      if (this.names.indexOf(token.value) >= 0) { return { op: "var", name: token.value }; }
      if (token.value === "e" || token.value === "E") { return { op: "num", value: Math.E }; }
      if (this.constants && INTEGRATION_CONSTANTS.indexOf(token.value) >= 0) {
        return { op: "num", value: 0 };
      }
    }
    throw new Unread();
  };
  Parser.prototype.applied = function (name) {
    var base = null;
    var exponent = null;
    if (name === "log" && this.isOp("_")) {
      this.take();
      base = this.primary();
    }
    if (this.isOp("^")) {
      this.take();
      exponent = this.primary();
    }
    var argument;
    if (this.isOp("(")) {
      this.take();
      argument = this.expression();
      this.expect(")");
    } else {
      argument = this.tight ? this.chain() : this.power();
    }
    var node = { op: "fn", name: name, a: argument };
    if (base) {
      node = { op: "/", a: { op: "fn", name: "ln", a: argument }, b: { op: "fn", name: "ln", a: base } };
    }
    return exponent ? { op: "^", a: node, b: exponent } : node;
  };

  function has(node, test) {
    if (!node) { return false; }
    return test(node) || has(node.a, test) || has(node.b, test);
  }

  function value(node, env, log10) {
    switch (node.op) {
      case "num": return node.value;
      case "var": return env[node.name];
      case "neg": return -value(node.a, env, log10);
      case "+": return value(node.a, env, log10) + value(node.b, env, log10);
      case "-": return value(node.a, env, log10) - value(node.b, env, log10);
      case "*": return value(node.a, env, log10) * value(node.b, env, log10);
      case "/": return value(node.a, env, log10) / value(node.b, env, log10);
      case "^": return Math.pow(value(node.a, env, log10), value(node.b, env, log10));
      default:
        if (node.name === "log" && log10) { return Math.log(value(node.a, env, log10)) / Math.LN10; }
        return FUNCTIONS[node.name](value(node.a, env, log10));
    }
  }

  /* A decimal without trailing zeros, as the page gives the exact answers. */
  function canonical(negative, text) {
    var parts = text.split(".");
    var whole = parts[0].replace(/^0+/, "") || "0";
    var part = (parts[1] || "").replace(/0+$/, "");
    var plain = part ? whole + "." + part : whole;
    return negative && plain !== "0" ? "-" + plain : plain;
  }

  /* When the whole answer is one decimal number: its exact text and its places. */
  function pureDecimal(node) {
    var negative = false;
    while (node.op === "neg") { negative = !negative; node = node.a; }
    if (node.op !== "num" || !node.text || places(node.text) === 0) { return null; }
    return { text: canonical(negative, node.text), places: places(node.text) };
  }

  /* Every reading of a text: two ways to read juxtaposition, and two for log. */
  function readings(text, names, constants) {
    var found = [];
    var seen = {};
    var ways = [];
    (/\d[eE][-+]?\d/.test(text) ? [false, true] : [false]).forEach(function (scientific) {
      var tokens = tokenize(text, scientific);
      ways.push({ tokens: tokens, tight: false }, { tokens: tokens, tight: true });
    });
    ways.forEach(function (way) {
      var node;
      try {
        node = new Parser(way.tokens, names, constants, way.tight).whole();
      } catch (problem) {
        if (problem instanceof Unread) { return; }
        throw problem;
      }
      var key = JSON.stringify(node);
      if (seen[key]) { return; }
      seen[key] = true;
      var decimal = has(node, function (n) { return n.op === "num" && n.text && places(n.text) > 0; });
      var logs = has(node, function (n) { return n.op === "fn" && n.name === "log"; });
      (logs ? [false, true] : [false]).forEach(function (log10) {
        found.push({
          decimal: decimal,
          pure: pureDecimal(node),
          node: node,
          at: function (env) { return value(node, env || {}, log10); }
        });
      });
    });
    if (!found.length) { throw new Unread(); }
    return found;
  }

  /* Compare one value with the right one.  `exact` is the right answer as a
     decimal, null when it has none, or undefined when it is not known (the
     values of an expression). */
  function relation(got, wanted, reading, exact) {
    if (typeof got !== "number" || isNaN(got)) { return "undefined"; }
    if (!isFinite(got) || !isFinite(wanted)) { return got === wanted ? "equal" : "different"; }
    var gap = Math.abs(got - wanted);
    var relative = gap / Math.max(Math.abs(got), Math.abs(wanted), 1e-30);
    if (reading.pure && exact !== undefined) {
      if (exact !== null && reading.pure.text === exact) { return "equal"; }
      var unit = Math.pow(10, -reading.pure.places);
      return gap < unit || relative <= 1e-12 ? "approx" : "different";
    }
    if (reading.decimal) {
      if (relative <= 1e-13 || gap <= 1e-13) { return "equal"; }
      return relative <= 0.005 ? "approx" : "different";
    }
    return relative <= 1e-10 || gap <= 1e-12 ? "equal" : "different";
  }

  function best(found) {
    return found.reduce(function (a, b) { return RANK[a] <= RANK[b] ? a : b; }, "different");
  }

  function splitTop(text, separators) {
    var parts = [];
    var depth = 0;
    var start = 0;
    for (var at = 0; at < text.length; at += 1) {
      var c = text.charAt(at);
      if ("([{".indexOf(c) >= 0) { depth += 1; }
      else if (")]}".indexOf(c) >= 0) { depth -= 1; }
      else if (depth === 0 && separators.indexOf(c) >= 0) {
        parts.push(text.slice(start, at));
        start = at + 1;
      }
    }
    parts.push(text.slice(start));
    return parts;
  }

  /* The text inside brackets that hold all of it: (4, -4) or [4, -4]. */
  function unwrap(text) {
    var pairs = { "(": ")", "[": "]" };
    var close = pairs[text.charAt(0)];
    if (!close || text.charAt(text.length - 1) !== close) { return text; }
    var depth = 0;
    for (var at = 0; at < text.length; at += 1) {
      if ("([".indexOf(text.charAt(at)) >= 0) { depth += 1; }
      if (")]".indexOf(text.charAt(at)) >= 0) {
        depth -= 1;
        if (depth === 0 && at < text.length - 1) { return text; }
      }
    }
    return text.slice(1, -1).trim();
  }

  /* Remarks after a value: "(exact)", "(approximately 2.33)", "square units". */
  function trimmed(text) {
    return text
      .replace(/\s*\(\s*(approximately|approx\.?|about|roughly|or about|~)[^()]*\)\s*$/i, "")
      .replace(/\s*\(\s*(exact(ly)?|exact (value|form|answer)|simplified|(in )?(simplest|lowest) (form|terms))\s*\)\s*$/i, "")
      .replace(/\s*(square\s+units?|sq\.?\s*units?|units?\s*(\^\s*2|squared)?)\s*$/i, "")
      .trim();
  }

  function isPureDecimal(text) {
    return /^[-+]?(\d+\.\d+|\.\d+)$/.test(text.replace(/\s+/g, ""));
  }

  /* The text of one value: what follows the last equals sign, without leading
     words, unless it only repeats the value before it as a decimal ("7/3 = 2.333"). */
  function scalar(text, mixed) {
    text = trimmed(text);
    if (mixed) {
      text = text.replace(/(^|[^\w.)\/^])(\d+) (\d+)\/(\d+)(?![\w.(\/^!])/g, "$1($2+$3/$4)");
    }
    var sides = splitTop(text, "=");
    var last = sides[sides.length - 1].trim();
    if (sides.length > 1 && isPureDecimal(last)) {
      var before = sides[sides.length - 2].trim();
      if (before && !isPureDecimal(before)) {
        try {
          var shown = parseFloat(last.replace(/\s+/g, ""));
          var said = readings(before, [], false).some(function (reading) {
            var got = reading.at();
            return isFinite(got) && Math.abs(got - shown) <= 0.005 * Math.max(Math.abs(got), 1e-30) +
              Math.pow(10, -places(last.replace(/\s+/g, "")));
          });
          if (said) { return before; }
        } catch (problem) {
          if (!(problem instanceof Unread)) { throw problem; }
        }
      }
    }
    return last
      .replace(/^.*\b(is|are|equals)\b\s*:?\s*/i, "")
      .replace(/^\s*(approximately|approx\.?|about|roughly|around|exactly|precisely)\s+/i, "")
      .trim();
  }

  /* Refuse a value written with a function that the question wants evaluated,
     such as sin(pi/6) for the value of a sine. */
  function forbidden(found, data) {
    var refused = data.forbid || [];
    return refused.length > 0 && found.every(function (reading) {
      return has(reading.node, function (n) { return n.op === "fn" && refused.indexOf(n.name) >= 0; });
    });
  }

  function number(text, data) {
    var plain = trimmed(text);
    if (/^\s*-?\d{1,3}(,\d{3})+(\.\d+)?\s*$/.test(plain)) { plain = plain.replace(/,/g, ""); }
    if (/^[-+]?\d+,\d+$/.test(plain)) { plain = plain.replace(",", "."); }
    if (splitTop(plain, ",;").length > 1) { return { result: "count", count: 1 }; }
    var found = readings(scalar(plain, true), [], false);
    if (forbidden(found, data)) { return { result: "forbidden" }; }
    var result = best(found.map(function (reading) {
      return relation(reading.at(), data.values[0], reading, data.exact[0]);
    }));
    return { result: result === "undefined" ? "different" : result };
  }

  function itemsOf(text, data) {
    // "x = (1, 2)", "x in (1, 2)" and "(x, y) = (4, -4)": the values are on the right.
    text = trimmed(text)
      .replace(/^\s*[A-Za-z][A-Za-z0-9_']*\s*(in|=)\s*(?=[(\[])/, "")
      .replace(/^\s*\([^()=]*\)\s*=\s*(?=[(\[])/, "");
    var parts = splitTop(unwrap(text.replace(/\s+(and|or)\s+/gi, ",")), ",;");
    var items = [];
    parts.forEach(function (part) {
      var named = splitTop(part, "=");
      var name = named.length > 1 ? named[0].trim() : "";
      var rest = named[named.length - 1].trim();
      var both = data.kind === "set" ? /^\s*\u00b1\s*(.+)$/.exec(rest) : null;
      if (both) {
        items.push({ name: name, text: both[1] }, { name: name, text: "-(" + both[1] + ")" });
      } else {
        items.push({ name: name, text: parts.length > 1 ? scalar(part, true) : scalar(part, false) });
      }
    });
    return items;
  }

  function compareItem(item, wanted, exact) {
    if (!item.text) { throw new Unread(); }
    return best(readings(item.text, [], false).map(function (reading) {
      return relation(reading.at(), wanted, reading, exact);
    }));
  }

  function several(text, data) {
    var wanted = data.values;
    var items = itemsOf(text, data);
    if (items.length === 1 && wanted.length > 1 && /[\w)]\s+[-+(\d]/.test(text)) {
      return { result: "separate" };
    }
    if (items.some(function (item) { return item.text && forbidden(readings(item.text, [], false), data); })) {
      return { result: "forbidden" };
    }
    if (data.kind === "tuple") {
      if (items.length !== wanted.length) { return { result: "count", count: wanted.length }; }
      var names = data.names || [];
      var named = names.length === items.length &&
        items.every(function (item) { return names.indexOf(item.name) >= 0; });
      if (named) {
        items = names.map(function (name) {
          return items.filter(function (item) { return item.name === name; })[0];
        });
      }
      var worst = "equal";
      items.forEach(function (item, index) {
        var found = compareItem(item, wanted[index], data.exact[index]);
        if (RANK[found] > RANK[worst]) { worst = found; }
      });
      return { result: worst === "undefined" ? "different" : worst };
    }
    // A set: each right value is matched once, in any order; a value given twice counts once.
    var given = [];
    items.forEach(function (item) {
      if (!item.text) { throw new Unread(); }
      var got = readings(item.text, [], false)[0].at();
      var twice = given.some(function (other) {
        return Math.abs(other.got - got) <= 1e-10 * Math.max(1, Math.abs(got));
      });
      if (!twice) { given.push({ item: item, got: got }); }
    });
    if (given.length !== wanted.length) { return { result: "different" }; }
    var left = given.slice();
    var close = false;
    for (var index = 0; index < wanted.length; index += 1) {
      var match = -1;
      for (var pass = 0; pass < 2 && match < 0; pass += 1) {
        for (var at = 0; at < left.length; at += 1) {
          var found = compareItem(left[at].item, wanted[index], data.exact[index]);
          if (found === "equal" || (pass === 1 && found === "approx")) {
            match = at;
            close = close || found === "approx";
            break;
          }
        }
      }
      if (match < 0) { return { result: "different" }; }
      left.splice(match, 1);
    }
    return { result: close ? "approx" : "equal" };
  }

  function environment(data, point) {
    var env = {};
    data.variables.forEach(function (name, index) { env[name] = point[index]; });
    return env;
  }

  /* Compare a function with the right one at every point, as the checker does:
     a point that differs makes it wrong; points where the answer has no value
     are let pass when at least four others agree. */
  function compareAt(data, got, reading, wanted) {
    var worst = "equal";
    var missing = 0;
    for (var index = 0; index < data.points.length; index += 1) {
      var found = relation(got(index), wanted(index), reading, undefined);
      if (found === "undefined") { missing += 1; continue; }
      if (found === "different") { return "different"; }
      if (found === "approx") { worst = "approx"; }
    }
    if (missing) { return data.points.length - missing >= 4 ? "undefined" : "different"; }
    return worst;
  }

  function mentions(text, name) {
    try {
      return tokenize(text, false).some(function (token) {
        return token.kind === "name" && token.value === name;
      });
    } catch (problem) {
      if (problem instanceof Unread) { return false; }
      throw problem;
    }
  }

  /* An equation of a line, such as 2x - y = 4: solve it for its dependent variable. */
  function line(sides, data, name) {
    var found = readings("(" + sides[0] + ")-(" + sides[1] + ")", data.variables.concat([name]), false);
    return best(found.map(function (reading) {
      return compareAt(data, function (index) {
        var env = environment(data, data.points[index]);
        var at = [0, 1, 2].map(function (k) { env[name] = k; return reading.at(env); });
        var slope = at[1] - at[0];
        if (Math.abs(slope) < 1e-12 ||
            Math.abs(at[2] - at[1] - slope) > 1e-9 * Math.max(1, Math.abs(slope))) {
          throw new Unread();
        }
        return -at[0] / slope;
      }, reading, function (index) { return data.values[index]; });
    }));
  }

  function functions(text, data) {
    var name = data.kind === "expression" && data.names.length === 1 ? data.names[0] : "";
    var sides = splitTop(text, "=");
    var plain = text;
    if (sides.length > 1) {
      if (name && sides.length === 2 && sides[0].trim() !== name && mentions(sides.join(" "), name)) {
        return { result: line(sides, data, name) };
      }
    }
    plain = scalar(plain, false);
    var antiderivative = data.kind === "antiderivative";
    var found = readings(plain, data.variables, antiderivative);
    if (forbidden(found, data)) { return { result: "forbidden" }; }
    return {
      result: best(found.map(function (reading) {
        var got = function (index) { return reading.at(environment(data, data.points[index])); };
        if (!antiderivative) {
          return compareAt(data, got, reading, function (index) { return data.values[index]; });
        }
        // An antiderivative is right up to a constant: compare its differences from a
        // point where it has a value.
        var base = -1;
        for (var index = 0; index < data.points.length && base < 0; index += 1) {
          if (isFinite(got(index))) { base = index; }
        }
        if (base < 0) { return "different"; }
        var start = got(base);
        return compareAt(data, function (index) { return got(index) - start; }, reading,
          function (index) { return data.values[index] - data.values[base]; });
      }))
    };
  }

  /* Return the outcome of an answer: equal, approx, undefined, different, count
     (with the number of values asked for), separate, unread or empty. */
  function check(text, data) {
    try {
      var plain = normal(text);
      if (!plain) { return { result: "empty" }; }
      if (data.kind === "number") { return number(plain, data); }
      if (data.kind === "tuple" || data.kind === "set") { return several(plain, data); }
      return functions(plain, data);
    } catch (problem) {
      if (problem instanceof Unread) { return { result: "unread" }; }
      throw problem;
    }
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = { check: check }; }
  if (typeof document === "undefined") { return; }

  var SAID = {
    equal: "Right.",
    approx: "Close, but not exact. Give the exact value: a fraction, or with sqrt, pi or ln.",
    undefined: "Not quite: your answer has no value at some points where the right answer has one.",
    different: "Not right. Try again, or open the answers below.",
    separate: "Separate the values with commas.",
    forbidden: "Give the value itself, not an expression with sin, cos or another such function.",
    unread: "This could not be read. Write it in the form described under the box.",
    empty: "Write your answer first."
  };

  function attach(form) {
    var data;
    try { data = JSON.parse(form.getAttribute("data-check")); } catch (problem) { return; }
    var input = form.querySelector("input");
    var said = form.querySelector(".try-result");
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var found = check(input.value, data);
      said.textContent = found.result === "count"
        ? "Give " + found.count + (found.count === 1 ? " value." : " values, in the order asked for.")
        : SAID[found.result];
      said.className = "try-result" + (found.result === "equal" ? " try-right"
        : found.result === "different" ? " try-wrong" : "");
    });
  }

  function practise(box) {
    var items = Array.prototype.slice.call(box.querySelectorAll(".practice-item"));
    var bar = box.querySelector(".practice-bar");
    var position = box.querySelector(".practice-position");
    var only = box.querySelector(".practice-only input");
    var steps = box.querySelector(".practice-steps");
    if (!items.length || !bar || !steps) { return; }
    var current = null;
    // A browser that finds the name of a question in the address while it loads the page
    // scrolls down to that question, past the title of the page.  So the question that the
    // page chooses is named in the address only once the page has loaded.  A question that
    // the reader asks for is named at once.
    var loaded = document.readyState === "complete";
    function name(asked) {
      if (!current || !(loaded || asked) || window.location.hash === "#" + current.id) { return; }
      try { window.history.replaceState(null, "", "#" + current.id); } catch (problem) { /* a file */ }
    }
    function pool() {
      var wanted = items.filter(function (item) {
        return !(only && only.checked) || item.hasAttribute("data-wrong");
      });
      return wanted.length ? wanted : items;
    }
    function show(item, focus) {
      var list = pool();
      current = item;
      items.forEach(function (other) { other.hidden = other !== item; });
      position.textContent = "Question " + (list.indexOf(item) + 1) + " of " + list.length;
      name(focus);
      if (focus) {
        var head = item.querySelector("h2");
        if (head) { head.focus(); }
      }
    }
    function step(by) {
      var list = pool();
      var at = list.indexOf(current);
      show(list[(at + by + list.length) % list.length], true);
    }
    bar.hidden = false;
    steps.hidden = false;
    box.classList.add("practising");
    var wanted = window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    show(items.indexOf(wanted) >= 0 ? wanted : items[Math.floor(Math.random() * items.length)], false);
    if (!loaded) {
      window.addEventListener("load", function () {
        // In its own turn: a browser may look at the address once more right after the event.
        window.setTimeout(function () { loaded = true; name(false); }, 0);
      });
    }
    steps.querySelector(".practice-next").addEventListener("click", function () { step(1); });
    steps.querySelector(".practice-back").addEventListener("click", function () { step(-1); });
    if (only) {
      only.addEventListener("change", function () {
        var list = pool();
        show(list.indexOf(current) >= 0 ? current : list[0], false);
      });
    }
  }

  function copying(button) {
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) { return; }
    button.hidden = false;
    button.addEventListener("click", function () {
      function done() { button.textContent = "Copied"; }
      function select() { window.getSelection().selectAllChildren(source); }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(source.textContent).then(done, select);
      } else {
        select();
      }
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll("form.try[data-check]"), attach);
  Array.prototype.forEach.call(document.querySelectorAll("[data-practice]"), practise);
  Array.prototype.forEach.call(document.querySelectorAll("button[data-copy]"), copying);
})();
