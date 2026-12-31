/* The page "Prepare your exercises": from typed exercises to a question file.

   A teacher types each exercise with its right answer.  The script says at once how the
   guide reads the answer, or what keeps it from being read, and writes the file that the
   guide takes in.  It asks no AI model, and nothing that is typed leaves the page.

   The program of the guide decides what is taken in (question_file.py).  So the parts here
   that read an answer (answers/parse.py), write it (`plain_text`, `latex_text`), draw a
   formula (mathml.py) and hold an exercise to the rules follow that program rule by rule,
   and the tests run both on the same exercises.  An exercise is "ready" only when the
   program takes it.  Where the page cannot compute enough to tell, it says so.

   Values come from verify.js, where each has a bound of its error; whole numbers and
   fractions are exact here, as in the program.

   Under Node the file exports a function that takes the calculator of verify.js and
   returns the parts, for the tests of the guide. */
var MOSTLYRIGHT_PREPARE = (function () {
  "use strict";

  /* ------------------------------------------------------------------------
     1. Reading an answer, as answers/parse.py reads a right answer.
     ------------------------------------------------------------------------ */
  var MAX_CHARS = 400;
  var MAX_TOKENS = 240;
  var MAX_DEPTH = 40;
  var MAX_DIGITS = 60;
  var MAX_TENS = 400;

  /* A text that is not read: the reason in one word, and what was met. */
  function Unread(reason, detail, name) {
    this.reason = reason;
    this.detail = detail || "";
    this.name = name || "";
  }

  /* What Python takes for a space, which is not quite what a browser does. */
  var SPACES =
    "\\t-\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
  var EDGES = new RegExp("^[" + SPACES + "]+|[" + SPACES + "]+$", "g");
  var GAPS = new RegExp("[" + SPACES + "]+", "g");
  var IS_SPACE = new RegExp("^[" + SPACES + "]+$");
  function strip(text) { return text.replace(EDGES, ""); }
  function isSpace(text) { return IS_SPACE.test(text); }
  /* The number of characters, as Python counts them. */
  function size(text) { return Array.from(text).length; }
  function has(table, key) { return Object.prototype.hasOwnProperty.call(table, key); }

  var SUPERSCRIPTS = { "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3",
    "\u2074": "4", "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
    "\u207b": "-", "\u207a": "+" };
  var SUPERSCRIPT_RUN = new RegExp("[" + Object.keys(SUPERSCRIPTS).join("") + "]+", "g");
  var VULGAR = { "\u00bd": "1/2", "\u2153": "1/3", "\u2154": "2/3", "\u00bc": "1/4",
    "\u00be": "3/4", "\u2155": "1/5", "\u2156": "2/5", "\u2157": "3/5", "\u2158": "4/5",
    "\u2159": "1/6", "\u215a": "5/6", "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8",
    "\u215e": "7/8" };
  var MIXED_VULGAR = new RegExp("(\\d+)[" + SPACES + "]*([" + Object.keys(VULGAR).join("") + "])",
    "g");
  /* The sign that the program sets at a whole number before a LaTeX fraction. */
  var MIXED = "\u229e";
  var SYMBOLS = [["\u2212", "-"], ["\u2013", "-"], ["\u2010", "-"], ["\u2011", "-"],
    ["\u00d7", "*"], ["\u00b7", "*"], ["\u22c5", "*"], ["\u2219", "*"], ["\u2217", "*"],
    ["\u00f7", "/"], ["\u2044", "/"], ["\u2215", "/"], ["\u03c0", " pi "], ["\u221e", " oo "],
    ["\u221a", " sqrt "], ["\u221b", " cbrt "], ["\u2243", "\u2248"], ["\u2245", "\u2248"],
    ["\u2208", " in "], ["\u27e8", "("], ["\u27e9", ")"], ["\u3008", "("], ["\u3009", ")"],
    ["\u2032", "'"], ["\u2019", "'"], ["\u2223", "|"], ["\u212f", "e"], ["\u00a0", " "],
    ["\u2009", " "], ["\u202f", " "], ["\u200b", ""]];
  var LATEX_DROP = ["left", "right", "displaystyle", "textstyle", "limits", "nolimits", "big",
    "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "quad", "qquad", "medspace",
    "thinspace", "enspace", "mathstrut", "phantom"];
  var LATEX_UNWRAP = ["boxed", "text", "textbf", "textit", "textrm", "mathrm", "mathbf",
    "mathit", "mathsf", "operatorname", "boldsymbol", "bm"];
  var LATEX_FRACTIONS = ["frac", "dfrac", "tfrac", "cfrac"];
  var LATEX_WORDS = { pi: " pi ", infty: " oo ", cdot: "*", times: "*", ast: "*", div: "/",
    pm: "\u00b1", approx: "\u2248", simeq: "\u2248", cong: "\u2248", sim: "\u2248",
    "in": " in ", lbrace: "\u2983", rbrace: "\u2984", langle: "(", rangle: ")", lvert: "|",
    rvert: "|", vert: "|", mid: "|", ldots: "...", dots: "...", cdots: "...", lor: " or ",
    land: " and ", ln: " ln ", log: " log ", lg: " log10 ", exp: " exp ", sin: " sin ",
    cos: " cos ", tan: " tan ", cot: " cot ", sec: " sec ", csc: " csc ", arcsin: " arcsin ",
    arccos: " arccos ", arctan: " arctan ", sinh: " sinh ", cosh: " cosh ", tanh: " tanh ",
    lambda: " lambda ", alpha: " alpha ", beta: " beta ", theta: " theta " };
  var LATEX_SIGNS = { "{": "\u2983", "}": "\u2984", ",": " ", ";": " ", ":": " ", "!": "",
    " ": " ", "\\": " ", "%": "%", "|": "|", "$": "" };

  /* One argument of a LaTeX command from `start` on: a group in braces or one part. */
  function group(text, start) {
    var at = start;
    while (at < text.length && text.charAt(at) === " ") { at += 1; }
    if (at >= text.length) { throw new Unread("syntax", "argument"); }
    if (text.charAt(at) === "{") {
      var depth = 0;
      for (var end = at; end < text.length; end += 1) {
        var sign = text.charAt(end);
        var free = end === 0 || text.charAt(end - 1) !== "\\";
        if (sign === "{" && free) {
          depth += 1;
        } else if (sign === "}" && free) {
          depth -= 1;
          if (depth === 0) { return [text.slice(at + 1, end), end + 1]; }
        }
      }
      throw new Unread("syntax", "brace");
    }
    if (text.charAt(at) === "\\") {
      var name = /^[A-Za-z]+/.exec(text.slice(at + 1));
      var stop = at + 1 + (name ? name[0].length : 1);
      return [text.slice(at, stop), stop];
    }
    return [text.charAt(at), at + 1];
  }

  function latexToPlain(text, depth) {
    if (depth > MAX_DEPTH) { throw new Unread("too_complex"); }
    var out = "";
    var at = 0;
    while (at < text.length) {
      var sign = text.charAt(at);
      if (sign === "{" || sign === "}") {
        out += sign === "{" ? "(" : ")";
        at += 1;
        continue;
      }
      if (sign !== "\\") { out += sign; at += 1; continue; }
      var letters = /^[A-Za-z]+/.exec(text.slice(at + 1));
      if (!letters) {
        var symbol = text.charAt(at + 1);
        if (!symbol || !has(LATEX_SIGNS, symbol)) {
          throw new Unread("syntax", "command", "\\" + symbol);
        }
        out += LATEX_SIGNS[symbol];
        at += 2;
        continue;
      }
      var name = letters[0];
      at += 1 + name.length;
      var first;
      var second;
      if (LATEX_DROP.indexOf(name) >= 0) { continue; }
      if (LATEX_UNWRAP.indexOf(name) >= 0) {
        first = group(text, at);
        at = first[1];
        out += " " + latexToPlain(first[0], depth + 1) + " ";
      } else if (LATEX_FRACTIONS.indexOf(name) >= 0) {
        first = group(text, at);
        second = group(text, first[1]);
        at = second[1];
        if (/^\s*[0-9]+\s*$/.test(first[0]) && /^\s*[0-9]+\s*$/.test(second[0]) &&
            /(^|[^\p{L}\p{N}_.^/])\d+ ?\n?$/u.test(out)) {
          out += MIXED;
        }
        out += "((" + latexToPlain(first[0], depth + 1) + ")/(" +
          latexToPlain(second[0], depth + 1) + "))";
      } else if (name === "sqrt") {
        var index = null;
        var probe = at;
        while (text.charAt(probe) === " ") { probe += 1; }
        if (text.charAt(probe) === "[") {
          var close = text.indexOf("]", probe);
          if (close < 0) { throw new Unread("syntax", "brace"); }
          index = text.slice(probe + 1, close);
          at = close + 1;
        }
        first = group(text, at);
        at = first[1];
        var under = latexToPlain(first[0], depth + 1);
        out += index === null ? " sqrt(" + under + ")"
          : " root((" + under + "),(" + latexToPlain(index, depth + 1) + "))";
      } else if (has(LATEX_WORDS, name)) {
        out += LATEX_WORDS[name];
      } else {
        throw new Unread("unknown_command", "", "\\" + name);
      }
    }
    return out;
  }

  /* An answer as it was typed, in the plain form that the reader takes. */
  function normalize(raw) {
    var text = strip(raw);
    if (!text) { throw new Unread("empty"); }
    if (size(text) > MAX_CHARS) { throw new Unread("too_long"); }
    if (text.indexOf(MIXED) >= 0) { throw new Unread("syntax", "character", MIXED); }
    // 2\u00bd is the mixed number 2 + 1/2.
    text = text.replace(MIXED_VULGAR, function (all, whole, sign, at, from) {
      return from.charAt(at - 1) === "." ? all : "(" + whole + "+" + VULGAR[sign] + ")";
    });
    text = text.replace(SUPERSCRIPT_RUN, function (run) {
      return "^(" + run.replace(/./g, function (sign) { return SUPERSCRIPTS[sign]; }) + ")";
    });
    Object.keys(VULGAR).forEach(function (sign) {
      text = text.split(sign).join("(" + VULGAR[sign] + ")");
    });
    function symbols() {
      SYMBOLS.forEach(function (pair) { text = text.split(pair[0]).join(pair[1]); });
    }
    symbols();
    text = text.normalize("NFKC");
    symbols();
    ["\\(", "\\)", "\\[", "\\]", "$", "`"].forEach(function (mark) {
      text = text.split(mark).join(" ");
    });
    text = strip(strip(text).replace(/^(?:\*\*|__)+|(?:\*\*|__)+$/g, ""));
    if (text.length > 2 && text.charAt(0) === "*" && text.slice(-1) === "*") {
      text = text.slice(1, -1);
    }
    text = latexToPlain(text, 0).split("\u2983").join("{").split("\u2984").join("}");
    text = strip(text.replace(GAPS, " "));
    var before = null;
    while (before !== text) {
      before = text;
      text = text.replace(/[ .,;]+$/, "");
      if (text.slice(-3) === "...") { text = text.slice(0, -3); }
      text = strip(text);
    }
    if (!text) { throw new Unread("empty"); }
    return text;
  }

  var FUNCTIONS = { sqrt: "sqrt", cbrt: "cbrt", root: "root", ln: "ln", log: "log", exp: "exp",
    sin: "sin", cos: "cos", tan: "tan", cot: "cot", sec: "sec", csc: "csc", cosec: "csc",
    arcsin: "asin", asin: "asin", arccos: "acos", acos: "acos", arctan: "atan", atan: "atan",
    sinh: "sinh", cosh: "cosh", tanh: "tanh", arcsinh: "asinh", asinh: "asinh",
    arccosh: "acosh", acosh: "acosh", arctanh: "atanh", atanh: "atanh", abs: "abs" };
  var INFINITY = ["oo", "inf", "infinity", "infty"];
  var WORDS = Object.keys(FUNCTIONS).concat(INFINITY, ["pi"]).sort(function (a, b) {
    return b.length - a.length;
  });
  var OPERATORS = "+-*/^(),!|_[]{}";

  /* The word that a run of letters starts with, or an empty text. */
  function wordAt(run) {
    var low = run.toLowerCase();
    for (var k = 0; k < WORDS.length; k += 1) {
      if (low.slice(0, WORDS[k].length) === WORDS[k]) { return WORDS[k]; }
    }
    return "";
  }

  function tokenize(text, letters, constants, scientific) {
    var tokens = [];
    var at = 0;
    var space = false;
    function put(token) {
      token.space = space;
      space = false;
      tokens.push(token);
    }
    while (at < text.length) {
      var rest = text.slice(at);
      if (isSpace(rest.charAt(0))) { space = true; at += 1; continue; }
      if (tokens.length >= MAX_TOKENS) { throw new Unread("too_complex"); }
      var number = /^(?:\d+(?:\.\d+)?|\.\d+)/.exec(rest);
      if (number) {
        var literal = number[0];
        if (literal.length > MAX_DIGITS) { throw new Unread("too_complex"); }
        var value = decimal(literal);
        var places = literal.indexOf(".") < 0 ? null : literal.split(".")[1].length;
        at += literal.length;
        var suffix = scientific ? /^[eE]([+-]?\d+)/.exec(text.slice(at)) : null;
        if (suffix) {
          var tens = parseInt(suffix[1], 10);
          if (Math.abs(tens) > MAX_TENS) { throw new Unread("too_complex"); }
          value = times(value, tens < 0 ? fraction(1n, 10n ** BigInt(-tens))
            : fraction(10n ** BigInt(tens), 1n));
          places = Math.max((places || 0) - tens, 0);
          at += suffix[0].length;
        }
        put({ kind: "num", text: literal, value: value, places: places });
        continue;
      }
      var run = /^[A-Za-z]+/.exec(rest);
      if (run) {
        var name = run[0];
        var position = 0;
        var end = at + name.length;
        while (position < name.length) {
          var left = name.slice(position);
          var word = wordAt(left);
          if (word) {
            if (word === "log" && position + 3 === name.length) {
              // log10( and log2( name the base in the name of the function.
              var base = /^(10|2)(?=\s*\()/.exec(text.slice(end));
              if (base) {
                put({ kind: "func", text: "log" + base[1] });
                position = name.length;
                end += base[1].length;
                continue;
              }
            }
            if (INFINITY.indexOf(word) >= 0) {
              put({ kind: "inf", text: word });
            } else if (word === "pi") {
              put({ kind: "const", text: "pi" });
            } else {
              put({ kind: "func", text: FUNCTIONS[word] });
            }
            position += word.length;
          } else {
            var letter = left.charAt(0);
            if (letters.indexOf(letter) >= 0 || constants.indexOf(letter) >= 0) {
              put({ kind: "var", text: letter });
            } else if (letter === "e" || letter === "E") {
              put({ kind: "const", text: "e" });
            } else {
              throw new Unread("unknown_name", "", name);
            }
            position += 1;
          }
        }
        at = end;
        continue;
      }
      if (rest.slice(0, 2) === "**") {
        put({ kind: "op", text: "^" });
        at += 2;
      } else if (OPERATORS.indexOf(rest.charAt(0)) >= 0) {
        put({ kind: "op", text: rest.charAt(0) });
        at += 1;
      } else {
        throw new Unread("syntax", "character", Array.from(rest)[0]);
      }
    }
    if (!tokens.length) { throw new Unread("empty"); }
    return tokens;
  }

  /* The parts of a formula: { t: num, sym, const, inf, neg, bin, call or fact }. */
  function num(value, places) {
    return { t: "num", n: value.n, d: value.d, places: places === undefined ? null : places };
  }
  function sym(name) { return { t: "sym", name: name }; }
  function neg(a) { return { t: "neg", a: a }; }
  function bin(op, a, b) { return { t: "bin", op: op, a: a, b: b }; }
  function call(name, args) { return { t: "call", name: name, args: args }; }

  var CLOSERS = { "(": ")", "[": "]" };

  /* A reader of one reading.  `tight`: 1/2x is 1/(2x) and e^2x is e^(2x); `log10`: log is the
     logarithm to base 10.  A right answer is read without either. */
  function Parser(tokens, tight, log10) {
    this.tokens = tokens;
    this.at = 0;
    this.tight = tight;
    this.log10 = log10;
    this.bareLog = false;
    this.depth = 0;
    this.bars = 0;
  }
  Parser.prototype = {
    peek: function () { return this.tokens[this.at] || null; },
    take: function () {
      var token = this.tokens[this.at];
      if (!token) { throw new Unread("syntax", "end"); }
      this.at += 1;
      return token;
    },
    is: function (text) {
      var token = this.peek();
      return token !== null && token.kind === "op" && token.text === text;
    },
    expect: function (text) {
      if (!this.is(text)) { throw new Unread("syntax", "expected", text); }
      this.at += 1;
    },
    enter: function () {
      this.depth += 1;
      if (this.depth > MAX_DEPTH) { throw new Unread("too_complex"); }
    },
    parse: function () {
      var node = this.expression();
      if (this.at !== this.tokens.length) {
        throw new Unread("syntax", "unexpected", this.tokens[this.at].text);
      }
      return node;
    },
    expression: function () {
      this.enter();
      var node = this.term();
      while (this.is("+") || this.is("-")) {
        var op = this.take().text;
        node = bin(op, node, this.term());
      }
      this.depth -= 1;
      return node;
    },
    /* Whether a part begins a factor that is multiplied without a sign. */
    startsFactor: function (token) {
      if (token.kind === "num") { throw new Unread("ambiguous", "number", token.text); }
      if (token.kind !== "op") { return true; }
      if (token.text === "(" || token.text === "[") { return true; }
      return token.text === "|" && this.bars === 0;
    },
    term: function () {
      var node = this.unary();
      for (;;) {
        var token = this.peek();
        if (token === null) { return node; }
        if (token.kind === "op" && (token.text === "*" || token.text === "/")) {
          this.at += 1;
          var right = this.unary();
          if (token.text === "/" && this.tight) { right = this.absorb(right, false); }
          node = bin(token.text, node, right);
        } else if (token.kind === "op" && ("+-)],}!".indexOf(token.text) >= 0 ||
            (token.text === "|" && this.bars > 0))) {
          return node;
        } else if (this.startsFactor(token)) {
          node = bin("*", node, this.power());
        } else {
          return node;
        }
      }
    },
    unary: function () {
      if (this.is("-")) {
        this.at += 1;
        this.enter();
        var node = neg(this.unary());
        this.depth -= 1;
        return node;
      }
      if (this.is("+")) {
        this.at += 1;
        return this.unary();
      }
      return this.power();
    },
    power: function () {
      var base = this.postfix();
      if (!this.is("^")) { return base; }
      this.at += 1;
      return bin("^", base, this.exponent());
    },
    exponent: function () {
      this.enter();
      var node;
      if (this.is("-")) {
        this.at += 1;
        node = neg(this.exponent());
      } else if (this.is("+")) {
        this.at += 1;
        node = this.exponent();
      } else {
        node = this.postfix();
        if (this.tight) { node = this.absorb(node, true); }
        if (this.is("^")) {
          this.at += 1;
          node = bin("^", node, this.exponent());
        }
      }
      this.depth -= 1;
      return node;
    },
    absorb: function (node, inExponent) {
      for (;;) {
        var token = this.peek();
        if (token === null || token.space) { return node; }
        var before = this.tokens[this.at - 1].kind;
        if (before !== "num" && before !== "var" && before !== "const") { return node; }
        var letter = token.kind === "var" || token.kind === "const";
        if (inExponent && (!letter || token.text === "e")) { return node; }
        if (!letter && token.kind !== "func" && !(token.kind === "op" && token.text === "(")) {
          return node;
        }
        node = bin("*", node, this.power());
      }
    },
    postfix: function () {
      var node = this.primary();
      while (this.is("!")) {
        this.at += 1;
        node = { t: "fact", a: node };
      }
      return node;
    },
    primary: function () {
      var token = this.take();
      if (token.kind === "num") { return num(token.value, token.places); }
      if (token.kind === "var") { return sym(token.text); }
      if (token.kind === "const") { return { t: "const", name: token.text }; }
      if (token.kind === "inf") { return { t: "inf" }; }
      if (token.kind === "func") { return this.func(token.text); }
      var bars;
      var node;
      if (has(CLOSERS, token.text)) {
        // Inside brackets a bar opens a new absolute value.
        bars = this.bars;
        this.bars = 0;
        node = this.expression();
        this.expect(CLOSERS[token.text]);
        this.bars = bars;
        return node;
      }
      if (token.text === "|") {
        this.bars += 1;
        node = this.expression();
        this.expect("|");
        this.bars -= 1;
        return call("abs", [node]);
      }
      throw new Unread("syntax", "unexpected", token.text);
    },
    whole: function () {
      var token = this.take();
      if (token.kind !== "num" || token.places !== null || token.value.d !== 1n) {
        throw new Unread("syntax", "whole");
      }
      return num(token.value);
    },
    bracketedWhole: function () {
      if (!this.is("(")) { return this.whole(); }
      this.at += 1;
      var number = this.whole();
      this.expect(")");
      return number;
    },
    func: function (name) {
      var base = null;
      var power = null;
      if (name === "log" && this.is("_")) {
        this.at += 1;
        base = this.bracketedWhole();
        if (base.n < 2n) { throw new Unread("syntax", "base"); }
      }
      if (this.is("^")) {
        // sin^2 x is (sin x)^2; sin^-1 x has two meanings and is not read.
        this.at += 1;
        var next = this.tokens[this.at + 1];
        if (this.is("-") || (this.is("(") && next && next.kind === "op" && next.text === "-")) {
          throw new Unread("ambiguous", "inverse", name);
        }
        power = this.bracketedWhole();
      }
      var args = this.args(name);
      var node;
      if (name === "log") {
        if (args.length !== 1) { throw new Unread("ambiguous", "log"); }
        if (base) {
          node = call("logb", [base, args[0]]);
        } else {
          this.bareLog = true;
          node = call(this.log10 ? "log10" : "ln", args);
        }
      } else if (args.length !== (name === "root" ? 2 : 1)) {
        throw new Unread("syntax", "arguments", name);
      } else {
        node = call(name, args);
      }
      return power ? bin("^", node, power) : node;
    },
    args: function (name) {
      if (this.is("(")) {
        this.at += 1;
        this.enter();
        var bars = this.bars;
        this.bars = 0;
        var args = [this.expression()];
        while (this.is(",")) {
          this.at += 1;
          args.push(this.expression());
        }
        this.expect(")");
        this.bars = bars;
        this.depth -= 1;
        return args;
      }
      if (this.is("|") || this.is("[")) { return [this.primary()]; }
      return [this.bare(name)];
    },
    /* The argument of sin 2x or ln 2, written without brackets. */
    bare: function (name) {
      var one = name === "sqrt" || name === "cbrt";
      var factors = [];
      var token = this.peek();
      if (token !== null && token.kind === "num") { factors.push(this.primary()); }
      while (!(one && !this.tight && factors.length)) {
        token = this.peek();
        if (token === null || (token.kind !== "var" && token.kind !== "const")) { break; }
        if (factors.length && one && token.space) { break; }
        var factor = this.primary();
        if (this.is("^")) {
          this.at += 1;
          factor = bin("^", factor, this.exponent());
        }
        factors.push(factor);
      }
      if (!factors.length) { throw new Unread("syntax", "argument", name); }
      return factors.reduce(function (a, b) { return bin("*", a, b); });
    }
  };

  /* The one reading of a right answer.  `text` is normalized. */
  function read(text, letters, constants) {
    return new Parser(tokenize(text.split(MIXED).join(""), letters, constants, false),
      false, false).parse();
  }

  /* The other readings that the program would take from a model: a mixed number, a power of
     ten, tight multiplication, and log to base 10. */
  function otherReadings(text, letters, constants) {
    var texts = [text];
    if (text.indexOf(MIXED) >= 0) {
      texts.push(text.replace(/(\d+) ?\u229e\(\((\d+)\)\/\((\d+)\)\)/g, "($1+$2/$3)"));
    }
    var found = [];
    var seen = [key(read(text, letters, constants))];
    texts.forEach(function (one, mixed) {
      one = one.split(MIXED).join("");
      (/\d[eE][+-]?\d/.test(one) ? [false, true] : [false]).forEach(function (scientific) {
        [false, true].forEach(function (tight) {
          [false, true].forEach(function (log10) {
            var parser;
            var node;
            try {
              parser = new Parser(tokenize(one, letters, constants, scientific), tight, log10);
              node = parser.parse();
            } catch (problem) {
              if (!(problem instanceof Unread)) { throw problem; }
              return;
            }
            if ((log10 && !parser.bareLog) || seen.indexOf(key(node)) >= 0) { return; }
            seen.push(key(node));
            found.push({ node: node, log10: log10, tight: tight, scientific: scientific,
              mixed: mixed === 1 });
          });
        });
      });
    });
    return found;
  }

  /* A list of values cut at its commas, without one pair of brackets around all of it. */
  function splitItems(text) {
    var pairs = { "(": ")", "[": "]", "{": "}" };
    function isOpen(sign) { return has(pairs, sign); }
    function isClosed(sign) { return sign === ")" || sign === "]" || sign === "}"; }
    text = strip(text);
    if (text && isOpen(text.charAt(0)) && text.slice(-1) === pairs[text.charAt(0)]) {
      var depth = 0;
      var wraps = true;
      for (var k = 0; k < text.length; k += 1) {
        if (isOpen(text.charAt(k))) {
          depth += 1;
        } else if (isClosed(text.charAt(k))) {
          depth -= 1;
          if (depth === 0 && k !== text.length - 1) { wraps = false; break; }
        }
      }
      if (wraps && cut(text.slice(1, -1)).length > 1) { text = text.slice(1, -1); }
    }
    return cut(text);

    function cut(list) {
      var level = 0;
      var items = [""];
      Array.from(list).forEach(function (sign) {
        if (isOpen(sign)) { level += 1; } else if (isClosed(sign)) { level -= 1; }
        if ((sign === "," || sign === ";") && level === 0) {
          items.push("");
        } else {
          items[items.length - 1] += sign;
        }
      });
      return items.map(strip);
    }
  }

  /* ------------------------------------------------------------------------
     2. Exact numbers: fractions of whole numbers of any size.
     ------------------------------------------------------------------------ */
  function gcd(a, b) {
    a = a < 0n ? -a : a;
    b = b < 0n ? -b : b;
    while (b) { var rest = a % b; a = b; b = rest; }
    return a;
  }
  function fraction(n, d) {
    if (d < 0n) { n = -n; d = -d; }
    var common = gcd(n, d);
    return common > 1n ? { n: n / common, d: d / common } : { n: n, d: d };
  }
  function decimal(text) {
    var point = text.indexOf(".");
    if (point < 0) { return { n: BigInt(text), d: 1n }; }
    return fraction(BigInt(text.slice(0, point) + text.slice(point + 1)),
      10n ** BigInt(text.length - point - 1));
  }
  function times(a, b) { return fraction(a.n * b.n, a.d * b.d); }
  function same(a, b) { return a.n === b.n && a.d === b.d; }
  function bits(n) { return (n < 0n ? -n : n).toString(2).length; }
  function bound(a) {
    if (bits(a.n) > 40000 || bits(a.d) > 40000) { throw new NoValue("large"); }
    return a;
  }
  function toNumber(a) {
    var n = a.n < 0n ? -a.n : a.n;
    // Both are cut down alike, so that neither is too large for the computer.
    var shift = BigInt(Math.max(0, bits(n) - 1000, bits(a.d) - 1000));
    var bottom = a.d >> shift;
    if (!bottom) { return a.n < 0n ? -Infinity : Infinity; }
    return (a.n < 0n ? -1 : 1) * divided(n >> shift, bottom);
  }
  /* The quotient of two whole numbers, rounded once. */
  function divided(n, d) {
    if (n === 0n) { return 0; }
    var up = 64 - (bits(n) - bits(d));
    var scaled = up > 0 ? (n << BigInt(up)) / d : n / (d << BigInt(-up));
    return Number(scaled) * Math.pow(2, -up);
  }
  /* The whole root of a whole number, or null when it has none. */
  function wholeRoot(value, index) {
    if (value < 2n) { return value; }
    var n = BigInt(index);
    var guess = 1n << BigInt(Math.floor((bits(value) + index - 1) / index));
    for (;;) {
      var better = ((n - 1n) * guess + value / guess ** (n - 1n)) / n;
      if (better >= guess) { break; }
      guess = better;
    }
    return guess ** n === value ? guess : null;
  }

  /* A formula has no real value, or one that is too large to look at. */
  function NoValue(reason) { this.reason = reason; }

  function exactPower(a, b) {
    if (b.n === 0n) { return { n: 1n, d: 1n }; }
    var up = b.n < 0n ? -b.n : b.n;
    if (a.n === 0n) {
      if (b.n > 0n) { return a; }
      throw new NoValue("zero");
    }
    if (a.n < 0n && b.d % 2n === 0n) { throw new NoValue("root"); }
    if (b.d === 1n) {
      if (up > 4096n || Math.max(bits(a.n), bits(a.d)) * Number(up) > 40000) { return null; }
    } else {
      if (b.d > 64n || up > 64n || Math.max(bits(a.n), bits(a.d)) > 4000) { return null; }
      var index = Number(b.d);
      var top = wholeRoot(a.n < 0n ? -a.n : a.n, index);
      var bottom = wholeRoot(a.d, index);
      if (top === null || bottom === null) { return null; }
      a = { n: a.n < 0n ? -top : top, d: bottom };
    }
    return bound(b.n > 0n ? fraction(a.n ** up, a.d ** up) : fraction(a.d ** up, a.n ** up));
  }

  /* The value of a formula when it is a fraction, or null when it is not known to be one.
     Throws NoValue where the program finds none, whatever the letters stand for. */
  function exactOf(node) {
    var a;
    var b;
    switch (node.t) {
      case "num": return { n: node.n, d: node.d };
      case "neg":
        a = exactOf(node.a);
        return a && { n: -a.n, d: a.d };
      case "bin":
        a = exactOf(node.a);
        b = exactOf(node.b);
        if (node.op === "/" && b && b.n === 0n) { throw new NoValue("zero"); }
        if (!a || !b) { return null; }
        if (node.op === "^") { return exactPower(a, b); }
        if (node.op === "*") { return bound(times(a, b)); }
        if (node.op === "/") { return bound(fraction(a.n * b.d, a.d * b.n)); }
        return bound(fraction(node.op === "+" ? a.n * b.d + b.n * a.d : a.n * b.d - b.n * a.d,
          a.d * b.d));
      case "call": return exactCall(node);
      case "fact":
        a = exactOf(node.a);
        if (!a) {
          if (lettersOf(node.a).length) { return null; }
          throw new NoValue("factorial");
        }
        if (a.d !== 1n || a.n < 0n) { throw new NoValue("factorial"); }
        if (a.n > 170n) { throw new NoValue("large"); }
        for (var k = 2n, out = 1n; k <= a.n; k += 1n) { out *= k; }
        return { n: out, d: 1n };
      default: return null;
    }
  }

  function exactCall(node) {
    var args = node.args.map(exactOf);
    var a = args[0];
    var name = node.name;
    if (name === "root") {
      var index = args[1];
      if (!index && lettersOf(node.args[1]).length) { return null; }
      if (!index || index.d !== 1n || index.n < 2n || index.n > 64n) { throw new NoValue("index"); }
      return a && exactPower(a, { n: 1n, d: index.n });
    }
    if (name === "logb") { a = args[1]; }
    if (!a) { return null; }
    var small = (a.n < 0n ? -a.n : a.n) - a.d;
    switch (name) {
      case "sqrt": return exactPower(a, { n: 1n, d: 2n });
      case "cbrt": return exactPower(a, { n: 1n, d: 3n });
      case "abs": return { n: a.n < 0n ? -a.n : a.n, d: a.d };
      case "exp": return a.n === 0n ? { n: 1n, d: 1n } : null;
      case "ln": case "log10": case "log2": case "logb":
        if (a.n <= 0n) { throw new NoValue("logarithm"); }
        return name !== "logb" && same(a, { n: 1n, d: 1n }) ? { n: 0n, d: 1n } : null;
      case "asin": case "acos":
        if (small > 0n) { throw new NoValue("range"); }
        return null;
      case "acosh":
        if (a.n < a.d) { throw new NoValue("range"); }
        return null;
      case "atanh":
        if (small >= 0n) { throw new NoValue("range"); }
        return null;
      default: return null;
    }
  }

  /* ------------------------------------------------------------------------
     3. What a formula holds, and how it is written (question_file.py).
     ------------------------------------------------------------------------ */
  function children(node) {
    if (node.t === "neg" || node.t === "fact") { return [node.a]; }
    if (node.t === "bin") { return [node.a, node.b]; }
    return node.t === "call" ? node.args : [];
  }
  function any(node, test) {
    return test(node) || children(node).some(function (c) { return any(c, test); });
  }
  function lettersOf(node) {
    var out = [];
    any(node, function (part) {
      if (part.t === "sym" && out.indexOf(part.name) < 0) { out.push(part.name); }
      return false;
    });
    return out;
  }
  function functionsOf(node) {
    var out = [];
    any(node, function (part) {
      if (part.t === "call" && out.indexOf(part.name) < 0) { out.push(part.name); }
      return false;
    });
    return out;
  }
  function hasDecimal(node) {
    return any(node, function (part) {
      return part.t === "num" && part.places !== null && part.places > 0;
    });
  }
  function isInfinite(node) { return any(node, function (part) { return part.t === "inf"; }); }
  /* Two formulas are the same when their keys are. */
  function key(node) {
    switch (node.t) {
      case "num": return node.n + "/" + node.d + ":" + node.places;
      case "sym": case "const": return node.t + node.name;
      case "inf": return "oo";
      default:
        return (node.op || node.name || node.t) + "(" + children(node).map(key).join(",") + ")";
    }
  }

  var SUM = 1;
  var PRODUCT = 2;
  var NEGATION = 3;
  var POWER = 4;
  var ATOM = 5;
  var LEVEL = { "+": SUM, "-": SUM, "*": PRODUCT, "/": PRODUCT, "^": POWER };

  /* A formula as text, which the reader reads back as the same formula. */
  function plain(node) { return shown(node)[0]; }
  function wrapped(node, needed) {
    var text = shown(node);
    return text[1] < needed ? "(" + text[0] + ")" : text[0];
  }
  function shown(node) {
    switch (node.t) {
      case "num": return node.d === 1n ? [String(node.n), ATOM] : [node.n + "/" + node.d, PRODUCT];
      case "sym": case "const": return [node.name, ATOM];
      case "neg": return ["-" + wrapped(node.a, ATOM), NEGATION];
      case "fact": return [wrapped(node.a, ATOM) + "!", POWER];
      case "call":
        if (node.name === "logb") {
          return ["ln(" + plain(node.args[1]) + ")/ln(" + plain(node.args[0]) + ")", PRODUCT];
        }
        return [node.name + "(" + node.args.map(plain).join(", ") + ")", ATOM];
      default:
        if (node.op === "^") {
          return [wrapped(node.a, ATOM) + "^" + wrapped(node.b, ATOM), POWER];
        }
        var level = LEVEL[node.op];
        var gap = level === SUM ? " " : "";
        return [wrapped(node.a, level) + gap + node.op + gap +
          wrapped(node.b, node.b.t === "neg" ? ATOM : level + 1), level];
    }
  }

  var LATEX_NAMES = { log10: "\\log_{10}", log2: "\\log_{2}", asin: "\\arcsin",
    acos: "\\arccos", atan: "\\arctan", asinh: "\\operatorname{arcsinh}",
    acosh: "\\operatorname{arccosh}", atanh: "\\operatorname{arctanh}" };
  var LATEX_BY_SIGN = ["sqrt", "cbrt", "root", "abs", "exp"];

  /* A formula in LaTeX, with its parts in the order in which they were typed. */
  function latex(node) { return drawn(node)[0]; }
  function bracketed(node, needed) {
    var text = drawn(node);
    return text[1] < needed ? "\\left(" + text[0] + "\\right)" : text[0];
  }
  function drawn(node) {
    switch (node.t) {
      case "num":
        return node.d === 1n ? [String(node.n), ATOM]
          : ["\\frac{" + node.n + "}{" + node.d + "}", NEGATION];
      case "sym": return [node.name, ATOM];
      case "const": return [node.name === "pi" ? "\\pi" : node.name, ATOM];
      case "neg":
        if (node.a.t === "num" && node.a.d === 1n) { return ["-" + node.a.n, SUM]; }
        return ["- " + bracketed(node.a, PRODUCT), SUM];
      case "fact": return [bracketed(node.a, ATOM) + "!", POWER];
      case "call": return drawnCall(node);
      default: return drawnOperation(node);
    }
  }
  function drawnCall(node) {
    var args = node.args.map(latex);
    switch (node.name) {
      case "sqrt": return ["\\sqrt{" + args[0] + "}", ATOM];
      case "cbrt": return ["\\sqrt[3]{" + args[0] + "}", ATOM];
      case "root": return ["\\sqrt[" + args[1] + "]{" + args[0] + "}", ATOM];
      case "abs": return ["\\left|{" + args[0] + "}\\right|", ATOM];
      case "exp": return ["e^{" + args[0] + "}", POWER];
      default: return [namedCall(node, ""), POWER];
    }
  }
  function namedCall(node, power) {
    var args = node.args.map(latex);
    var name = node.name === "logb" ? "\\log_{" + args[0] + "}"
      : LATEX_NAMES[node.name] || "\\" + node.name;
    return name + power + "{\\left(" + args[args.length - 1] + " \\right)}";
  }
  function drawnOperation(node) {
    if (node.op === "^") {
      var power = "^{" + latex(node.b) + "}";
      if (node.a.t === "call" && LATEX_BY_SIGN.indexOf(node.a.name) < 0 && node.b.t === "num") {
        return [namedCall(node.a, power), POWER];
      }
      return [bracketed(node.a, ATOM) + power, POWER];
    }
    if (node.op === "+" || node.op === "-") {
      return [latex(node.a) + " " + node.op + " " + bracketed(node.b, PRODUCT), SUM];
    }
    var rest = withoutMinus(node);
    if (rest) { return ["- " + bracketed(rest, PRODUCT), SUM]; }
    if (node.op === "/") {
      return ["\\frac{" + latex(node.a) + "}{" + latex(node.b) + "}", NEGATION];
    }
    var factor = bracketed(node.b, NEGATION);
    var dot = /^\d/.test(factor) || factor.slice(0, 5) === "\\frac" ? "\\cdot " : "";
    return [bracketed(node.a, PRODUCT) + " " + dot + factor, PRODUCT];
  }
  function withoutMinus(node) {
    if (node.t === "neg") { return node.a; }
    if (node.t === "bin" && (node.op === "*" || node.op === "/")) {
      var left = withoutMinus(node.a);
      return left && bin(node.op, left, node.b);
    }
    return null;
  }

  /* The derivative of a formula for a letter, as the program writes it (answers/expr.py):
     the rule for a logarithm has a value where the logarithm itself has none. */
  var NONE = num({ n: 0n, d: 1n });
  var ONE = num({ n: 1n, d: 1n });
  var TWO = num({ n: 2n, d: 1n });
  function square(node) { return bin("^", node, TWO); }
  function depends(node, letter) {
    return any(node, function (part) { return part.t === "sym" && part.name === letter; });
  }
  function derivative(node, x) {
    if (!depends(node, x)) { return NONE; }
    if (node.t === "sym") { return ONE; }
    if (node.t === "neg") { return neg(derivative(node.a, x)); }
    if (node.t === "fact") { throw new NoValue("factorial"); }
    if (node.t === "call") { return callDerivative(node, x); }
    var a = node.a;
    var b = node.b;
    if (node.op === "+" || node.op === "-") {
      return bin(node.op, derivative(a, x), derivative(b, x));
    }
    var still = [!depends(a, x), !depends(b, x)];
    if (node.op === "*") {
      if (still[0]) { return bin("*", a, derivative(b, x)); }
      if (still[1]) { return bin("*", derivative(a, x), b); }
      return bin("+", bin("*", derivative(a, x), b), bin("*", a, derivative(b, x)));
    }
    if (node.op === "/") {
      if (still[1]) { return bin("/", derivative(a, x), b); }
      if (still[0]) { return neg(bin("/", bin("*", a, derivative(b, x)), square(b))); }
      return bin("/", bin("-", bin("*", derivative(a, x), b), bin("*", a, derivative(b, x))),
        square(b));
    }
    if (still[1]) { return bin("*", bin("*", b, bin("^", a, bin("-", b, ONE))), derivative(a, x)); }
    if (still[0]) { return bin("*", bin("*", node, call("ln", [a])), derivative(b, x)); }
    return bin("*", node, bin("+", bin("*", derivative(b, x), call("ln", [a])),
      bin("/", bin("*", b, derivative(a, x)), a)));
  }
  function callDerivative(node, x) {
    var name = node.name;
    var u = node.args[name === "logb" ? 1 : 0];
    var du = derivative(u, x);
    function whole(n) { return num({ n: BigInt(n), d: 1n }); }
    function over(bottom) { return bin("/", du, bottom); }
    if (name === "root") {
      if (depends(node.args[1], x)) { throw new NoValue("index"); }
      var power = bin("/", ONE, node.args[1]);
      return bin("*", bin("*", power, bin("^", u, bin("-", power, ONE))), du);
    }
    switch (name) {
      case "sqrt": return over(bin("*", TWO, node));
      case "cbrt": return over(bin("*", whole(3), square(node)));
      case "abs": return bin("*", bin("/", u, node), du);
      case "ln": return over(u);
      case "log10": return over(bin("*", u, call("ln", [whole(10)])));
      case "log2": return over(bin("*", u, call("ln", [TWO])));
      case "logb": return over(bin("*", u, call("ln", [node.args[0]])));
      case "exp": return bin("*", node, du);
      case "sin": return bin("*", call("cos", [u]), du);
      case "cos": return neg(bin("*", call("sin", [u]), du));
      case "tan": return over(square(call("cos", [u])));
      case "cot": return neg(over(square(call("sin", [u]))));
      case "sec": return bin("*", bin("*", node, call("tan", [u])), du);
      case "csc": return neg(bin("*", bin("*", node, call("cot", [u])), du));
      case "asin": return over(call("sqrt", [bin("-", ONE, square(u))]));
      case "acos": return neg(over(call("sqrt", [bin("-", ONE, square(u))])));
      case "atan": return over(bin("+", ONE, square(u)));
      case "sinh": return bin("*", call("cosh", [u]), du);
      case "cosh": return bin("*", call("sinh", [u]), du);
      case "tanh": return over(square(call("cosh", [u])));
      case "asinh": return over(call("sqrt", [bin("+", square(u), ONE)]));
      case "acosh": return over(call("sqrt", [bin("-", square(u), ONE)]));
      default: return over(bin("-", ONE, square(u)));
    }
  }

  /* A formula as the calculator of verify.js takes it. */
  function forCalculator(node) {
    var exact;
    function whole(value) {
      return { op: "num", value: Number(value), text: String(value), tens: 0 };
    }
    switch (node.t) {
      case "num":
        if (node.d !== 1n) {
          return { op: "/", a: forCalculator(num({ n: node.n, d: 1n })),
            b: forCalculator(num({ n: node.d, d: 1n })) };
        }
        return whole(node.n);
      case "sym": return { op: "var", name: node.name };
      case "const": return { op: "num", value: node.name === "pi" ? Math.PI : Math.E };
      case "neg": return { op: "neg", a: forCalculator(node.a) };
      case "bin": return { op: node.op, a: forCalculator(node.a), b: forCalculator(node.b) };
      case "fact":
        exact = exactOf(node);
        if (!exact) { throw new NoValue("factorial"); }
        return forCalculator(num(exact));
      default:
        if (node.name === "root") {
          return { op: "^", a: forCalculator(node.args[0]),
            b: { op: "/", a: whole(1), b: forCalculator(node.args[1]) } };
        }
        if (node.name === "logb") {
          return { op: "/", a: { op: "fn", name: "ln", a: forCalculator(node.args[1]) },
            b: { op: "fn", name: "ln", a: forCalculator(node.args[0]) } };
        }
        return { op: "fn", name: node.name, a: forCalculator(node.args[0]) };
    }
  }

  /* ------------------------------------------------------------------------
     4. Drawing a text with its formulas (mathml.py).
     ------------------------------------------------------------------------ */
  function Unknown() {}
  function el(name, inside, attributes) {
    return { name: name, inside: inside, attributes: attributes || null };
  }
  var SIGNS = "$%&#_{}";
  var TEX = /\\text\s*\{(?:[^{}$\\~^]|\\[$%&#_{} ])*\}|\\[A-Za-z]+|\\.|[0-9]+(?:\.[0-9]+)?|\s+|./gs;
  var MATH =
    /\$\$(?<block>(?:\\.|[^\\])+?)\$\$|\$(?<line>(?:\\.|[^\\$])+)\$|\\\[(?<square>(?:\\[^\]]|[^\\])+?)\\\]|\\\((?<round>(?:\\[^)]|[^\\])+?)\\\)|\\(?<name>[A-Za-z]+|.)/gs;
  var INTERVAL =
    /[[\]](?!\s*[,;:])(?=[^[\]]*[,;])(?:(?:\\[A-Za-z]+|[A-Za-z])(?![A-Za-z])|\\[^A-Za-z]|[^\\[\]A-Za-z])+[[\]]/g;
  var NAMED = ["sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh",
    "cosh", "tanh", "ln", "log", "exp", "det"];
  var IDENTIFIERS = { infty: "\u221e", partial: "\u2202", alpha: "\u03b1", beta: "\u03b2",
    gamma: "\u03b3", delta: "\u03b4", epsilon: "\u03f5", varepsilon: "\u03b5", theta: "\u03b8",
    lambda: "\u03bb", mu: "\u03bc", pi: "\u03c0", rho: "\u03c1", sigma: "\u03c3", tau: "\u03c4",
    phi: "\u03d5", varphi: "\u03c6", omega: "\u03c9", dots: "\u2026", ldots: "\u2026",
    cdots: "\u22ef", "$": "$", "%": "%", "&": "&", "#": "#", "_": "_" };
  var NUMBER_SETS = { N: "\u2115", Z: "\u2124", Q: "\u211a", R: "\u211d", C: "\u2102" };
  var OPERATIONS = { to: "\u2192", rightarrow: "\u2192", cdot: "\u22c5", times: "\u00d7",
    pm: "\u00b1", le: "\u2264", leq: "\u2264", ge: "\u2265", geq: "\u2265", ne: "\u2260",
    neq: "\u2260", "in": "\u2208", langle: "\u27e8", rangle: "\u27e9", "{": "{", "}": "}" };
  var LARGE = { "int": ["\u222b", "beside"], iint: ["\u222c", "beside"],
    iiint: ["\u222d", "beside"], oint: ["\u222e", "beside"], sum: ["\u2211", "under"],
    prod: ["\u220f", "under"], lim: ["lim", "under"] };
  var ACCENTS = { bar: "\u203e", hat: "\u02c6" };
  var WIDTHS = { ",": "0.1667em", ":": "0.2222em", ";": "0.2778em", " ": "0.25em", quad: "1em" };
  var CHARACTERS = { "+": "+", "-": "\u2212", "=": "=", "<": "<", ">": ">", ",": ",", ";": ";",
    ":": ":", "!": "!", "/": "/", "(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "'": "\u2032",
    ".": "." };
  var EXPECTING = "+-=<>,;:/([";
  var EXPECTING_COMMANDS = ["to", "rightarrow", "cdot", "times", "pm", "le", "leq", "ge", "geq",
    "ne", "neq", "in", "langle", "{"];
  var TALL = ["mfrac", "mtable", "munder", "munderover", "mover", "msubsup", "msqrt", "mroot"];
  var FENCES = { "(": "(", ")": ")", "[": "[", "]": "]", "\\{": "{", "\\}": "}", "|": "|",
    "\\|": "\u2016", "\\langle": "\u27e8", "\\rangle": "\u27e9", ".": "" };
  var ENVIRONMENTS = { matrix: ["", ""], pmatrix: ["(", ")"], bmatrix: ["[", "]"],
    vmatrix: ["|", "|"], cases: ["{", ""] };
  var DIGIT = /^[0-9\u00b2\u00b3\u00b9\u2070\u2074-\u2079\u2080-\u2089]/;

  /* A part that draws nothing: a negative space, or a fence that is left out. */
  function nothing() { return { name: "", inside: [], attributes: null }; }
  function rowOf(items) { return items.length === 1 ? items[0] : el("mrow", items); }
  function mo(text) { return text ? el("mo", [text]) : nothing(); }
  function flat(text) { return text ? el("mo", [text], { stretchy: "false" }) : nothing(); }
  function plainMo(text) {
    return "()[]{}|\u27e8\u27e9".indexOf(text) >= 0 ? flat(text) : mo(text);
  }
  function thin() { return el("mspace", [], { width: "0.1667em" }); }
  function isTall(item) {
    return typeof item !== "string" &&
      (TALL.indexOf(item.name) >= 0 || item.inside.some(isTall));
  }

  /* Reads one formula, part by part. */
  function Drawer(tex) {
    this.tokens = (tex.match(TEX) || []).filter(function (token) { return !isSpace(token); });
    this.at = 0;
    this.depth = 0;
  }
  Drawer.prototype = {
    enter: function () {
      this.depth += 1;
      if (this.depth > MAX_DEPTH) { throw new Unknown(); }
    },
    peek: function () { return this.at < this.tokens.length ? this.tokens[this.at] : null; },
    take: function () {
      var token = this.peek();
      if (token === null) { throw new Unknown(); }
      this.at += 1;
      return token;
    },
    expect: function (wanted) { if (this.take() !== wanted) { throw new Unknown(); } },
    formula: function () {
      var items = this.row([]);
      if (this.peek() !== null) { throw new Unknown(); }
      return items.length ? rowOf(items) : el("mrow", []);
    },
    row: function (stops) {
      this.enter();
      var items = [];
      var expecting = true;
      for (;;) {
        var token = this.peek();
        if (token === null || stops.indexOf(token) >= 0) { break; }
        var part;
        if ((token === "-" || token === "+") && expecting) {
          this.take();
          var sign = mo(CHARACTERS[token]);
          if (this.peek() === null || stops.indexOf(this.peek()) >= 0) {
            items.push(sign);
            continue;
          }
          part = this.scripted();
          items.push(el("mrow", [sign].concat(part[0])));
          expecting = part[1] === "operator";
          continue;
        }
        part = this.scripted();
        if (part[1] === "function" && !expecting) { items.push(thin()); }
        // What a function name or a limit draws beside itself belongs to one item.
        items.push(part[0].length === 1 ? part[0][0]
          : { name: "", inside: part[0], attributes: null });
        if (part[1] !== "space") { expecting = part[1] === "operator"; }
      }
      this.depth -= 1;
      return items;
    },
    /* A part with its scripts, as a list of what is drawn, and its kind. */
    scripted: function () {
      var atom = this.atom();
      var base = atom[0];
      var kind = atom[1];
      var below = null;
      var above = null;
      while (this.peek() === "^" || this.peek() === "_") {
        var mark = this.take();
        var argument = this.argument();
        if (mark === "^") {
          if (above !== null) { throw new Unknown(); }
          above = argument;
        } else {
          if (below !== null) { throw new Unknown(); }
          below = argument;
        }
      }
      var out = base;
      var names = kind === "under" ? ["munderover", "munder", "mover"]
        : ["msubsup", "msub", "msup"];
      if (below !== null && above !== null) {
        out = el(names[0], [base, below, above]);
      } else if (below !== null) {
        out = el(names[1], [base, below]);
      } else if (above !== null) {
        out = el(names[2], [base, above]);
      }
      if (kind === "function") { return [[out, el("mo", ["\u2061"])], kind]; }
      if (kind === "under" && base.name === "mi") { return [[out, thin()], "operator"]; }
      return [[out], kind === "under" || kind === "beside" ? "operator" : kind];
    },
    argument: function () {
      var token = this.peek();
      if (token === "{") { return this.group(); }
      if (token !== null && DIGIT.test(token) && token.length > 1) {
        // Without braces, x^23 is x squared, followed by 3.
        this.tokens[this.at] = token.slice(1);
        return el("mn", [token.charAt(0)]);
      }
      this.enter();
      var atom = this.atom();
      this.depth -= 1;
      if (["function", "under", "beside"].indexOf(atom[1]) >= 0) { throw new Unknown(); }
      return atom[0];
    },
    group: function () {
      this.expect("{");
      var items = this.row(["}"]);
      this.expect("}");
      return items.length ? rowOf(items) : el("mrow", []);
    },
    word: function () {
      this.expect("{");
      var out = "";
      for (;;) {
        var token = this.take();
        if (token === "}") { return out; }
        out += token;
      }
    },
    atom: function () {
      var token = this.take();
      if (token === "{") {
        this.at -= 1;
        return [this.group(), "plain"];
      }
      if (DIGIT.test(token)) { return [el("mn", [token]), "plain"]; }
      if (/^[A-Za-z]$/.test(token)) { return [el("mi", [token]), "plain"]; }
      if (has(CHARACTERS, token)) {
        return [plainMo(CHARACTERS[token]), EXPECTING.indexOf(token) >= 0 ? "operator" : "plain"];
      }
      if (token.charAt(0) === "\\") { return this.command(token.slice(1)); }
      throw new Unknown();
    },
    command: function (name) {
      if (name === "frac" || name === "dfrac" || name === "tfrac") {
        var top = this.argument();
        return [el("mfrac", [top, this.argument()]), "plain"];
      }
      if (name === "sqrt") {
        if (this.peek() === "[") {
          this.take();
          var index = this.row(["]"]);
          this.expect("]");
          return [el("mroot", [this.argument(), rowOf(index)]), "plain"];
        }
        return [el("msqrt", [this.argument()]), "plain"];
      }
      if (has(ACCENTS, name)) {
        return [el("mover", [this.argument(), flat(ACCENTS[name])], { accent: "true" }), "plain"];
      }
      if (name === "left") { return [this.fenced(), "plain"]; }
      if (name === "begin") { return [this.environment(), "plain"]; }
      if (NAMED.indexOf(name) >= 0) { return [el("mi", [name]), "function"]; }
      if (has(LARGE, name)) {
        return [name === "lim" ? el("mi", ["lim"]) : mo(LARGE[name][0]), LARGE[name][1]];
      }
      if (has(IDENTIFIERS, name)) { return [el("mi", [IDENTIFIERS[name]]), "plain"]; }
      if (name === "mathbb") {
        var letter = this.peek() === "{" ? this.word() : this.take();
        if (!has(NUMBER_SETS, letter)) { throw new Unknown(); }
        return [el("mi", [NUMBER_SETS[letter]]), "plain"];
      }
      if (name.slice(0, 4) === "text" && name.slice(-1) === "}") {
        // A plain space at an end of the words would not be drawn.
        var words = name.slice(name.indexOf("{") + 1, -1).replace(/\\(.)/g, "$1")
          .replace(GAPS, "\u00a0");
        return [el("mtext", words ? [words] : []), "plain"];
      }
      if (has(OPERATIONS, name)) {
        return [plainMo(OPERATIONS[name]),
          EXPECTING_COMMANDS.indexOf(name) >= 0 ? "operator" : "plain"];
      }
      if (has(WIDTHS, name)) { return [el("mspace", [], { width: WIDTHS[name] }), "space"]; }
      if (name === "!") { return [nothing(), "space"]; }
      throw new Unknown();
    },
    fence: function () {
      var token = this.take();
      if (!has(FENCES, token)) { throw new Unknown(); }
      return FENCES[token];
    },
    fenced: function () {
      var opening = this.fence();
      var inner = this.row(["\\right"]);
      this.expect("\\right");
      var closing = this.fence();
      var draw = inner.some(isTall) ? mo : flat;
      return el("mrow", [draw(opening)].concat(inner, [draw(closing)]));
    },
    environment: function () {
      var name = this.word();
      if (!has(ENVIRONMENTS, name)) { throw new Unknown(); }
      var rows = [];
      var cells = [];
      for (;;) {
        var items = this.row(["&", "\\\\", "\\end"]);
        cells.push(items.length ? rowOf(items) : nothing());
        var token = this.take();
        if (token === "&") { continue; }
        if (cells.some(function (cell) { return markup([cell]) !== ""; })) {
          rows.push(el("mtr", cells.map(function (cell) { return el("mtd", [cell]); })));
        }
        cells = [];
        if (token === "\\end") { break; }
      }
      if (this.word() !== name) { throw new Unknown(); }
      var fences = ENVIRONMENTS[name];
      return el("mrow", [mo(fences[0]),
        el("mtable", rows, name === "cases" ? { "class": "cases" } : null), mo(fences[1])]);
    }
  };

  function formula(tex, block) {
    return el("math", [new Drawer(tex).formula()], block ? { display: "block" } : null);
  }

  /* The formulas and the signs after a backslash in a text, in their order: the program cuts
     a text at the same places. */
  function marks(text) {
    var out = [];
    var found;
    MATH.lastIndex = 0;
    while ((found = MATH.exec(text)) !== null) {
      var parts = found.groups;
      var own = parts.block !== undefined ? parts.block : parts.square;
      out.push({ all: found[0], start: found.index, end: found.index + found[0].length,
        name: parts.name,
        line: parts.line, own: own !== undefined,
        tex: own !== undefined ? own : parts.line !== undefined ? parts.line : parts.round });
    }
    return out;
  }

  /* A text with its formulas drawn, as a list of what stands on the page. */
  function draw(text) {
    var out = [];
    var at = 0;
    function words(part) {
      part.split("\n").forEach(function (line, k) {
        if (k) { out.push(el("br", [])); }
        if (line) { out.push(line); }
      });
    }
    marks(text).forEach(function (mark) {
      words(text.slice(at, mark.start));
      at = mark.end;
      if (mark.name !== undefined) {
        words(SIGNS.indexOf(mark.name) >= 0 ? mark.name : mark.all);
        return;
      }
      try {
        out.push(formula(mark.tex, mark.own));
      } catch (problem) {
        if (!(problem instanceof Unknown)) { throw problem; }
        out.push(el("code", [mark.all]));
        return;
      }
      // A formula that is drawn on a line of its own ends that line itself.
      if (mark.own) {
        var end = /^[ \t]*\n/.exec(text.slice(at));
        if (end) { at += end[0].length; }
      }
    });
    words(text.slice(at));
    return out;
  }

  /* What is drawn, as the text of a page: the tests compare it with that of the program. */
  function markup(items) {
    return items.map(function (item) {
      if (typeof item === "string") {
        return item.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
      }
      if (!item.name) { return markup(item.inside); }
      if (item.name === "br") { return "<br>"; }
      var attributes = Object.keys(item.attributes || {}).map(function (name) {
        return " " + name + '="' + item.attributes[name] + '"';
      }).join("");
      return "<" + item.name + attributes + ">" + markup(item.inside) + "</" + item.name + ">";
    }).join("");
  }

  /* What a page shows as it is typed, because it cannot be drawn. */
  function undrawn(text) {
    return marks(text).filter(function (mark) {
      if (mark.name !== undefined) { return SIGNS.indexOf(mark.name) < 0; }
      try {
        formula(mark.tex, false);
        return false;
      } catch (problem) {
        if (!(problem instanceof Unknown)) { throw problem; }
        return true;
      }
    }).map(function (mark) { return mark.all; });
  }

  function currency(text) {
    var found = /(^|[^A-Za-z\\])([A-Z]{1,3})$/.exec(text.slice(-4));
    return found ? found[2] : "";
  }
  function cutOff(text, mark) {
    var line = mark.line.replace(INTERVAL, "0");
    if (line.length === 1) { return false; }
    if (/^[)\]},;:/]/.test(line) || /(^|[^\\])[(\[{/]$/.test(line)) { return true; }
    var before = text.slice(0, mark.start);
    var letters = currency(before);
    if (letters && letters === currency(line)) { return true; }
    var last = before.slice(-1);
    if (line.charAt(0) === "=" && last && !isSpace(last) && "([\"'".indexOf(last) < 0) {
      return true;
    }
    return /(^|[^\\])[,;:=]$|(^|[^\\^_])[+\-\u2013\u2014]$/.test(line) &&
      !/^[.,;:?!)\]'"\u2019\u201d_]*(?:\s|$)/.test(text.slice(mark.end));
  }
  /* The place of a dollar sign that belongs to no formula, or an empty text. */
  function strayDollar(text) {
    var at = 0;
    var found = marks(text);
    for (var k = 0; k < found.length; k += 1) {
      var mark = found[k];
      if (text.slice(at, mark.start).indexOf("$") >= 0) { break; }
      at = mark.end;
      if (mark.name !== undefined) { continue; }
      if (mark.line === undefined) {
        if (mark.tex.replace(/\\./gs, "").indexOf("$") >= 0) { return mark.all; }
        continue;
      }
      var digits = /^[0-9]+/.exec(text.slice(at));
      if (digits) { return mark.all + digits[0]; }
      if (mark.line !== strip(mark.line) || cutOff(text, mark)) { return mark.all; }
    }
    var lone = text.indexOf("$", at);
    return lone < 0 ? "" : text.slice(lone);
  }
  function inFormula(text, at) {
    return marks(text).some(function (mark) {
      return mark.name === undefined && mark.start < at && at < mark.end;
    });
  }
  /* ------------------------------------------------------------------------
     5. Values.  Whole numbers and fractions are exact.  For all else the calculator of
     verify.js gives a value with a bound of its error, "none" or "vague".
     ------------------------------------------------------------------------ */
  var BOTTOMS = [7, 11, 13, 17, 19, 23];
  /* The program looks for its points in 400 tries and needs four of them, so a formula
     with a value at this part of the places has enough. */
  var ENOUGH = 0.05;
  /* Where nearly every place tells two formulas apart, the eight points of the program do. */
  var NEARLY = 0.9;
  var MANY = 400;

  function stream(seed) {
    var state = seed >>> 0;
    return function () {
      state = (state + 0x6D2B79F5) >>> 0;
      var t = Math.imul(state ^ (state >>> 15), 1 | state);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* The places at which formulas are compared: fractions between -3 and 3 with the bottoms
     that the program uses, never whole.  For one letter these are all that the program can
     choose from; for more letters they are some of them. */
  var PLACES = {};
  function places(count) {
    if (PLACES[count]) { return PLACES[count]; }
    var all = [];
    BOTTOMS.forEach(function (bottom) {
      for (var top = 1 - 3 * bottom; top < 3 * bottom; top += 1) {
        if (top % bottom !== 0) { all.push([top, bottom]); }
      }
    });
    if (count === 1) {
      PLACES[1] = all.map(function (one) { return [one]; });
    } else {
      var next = stream(1031 + count);
      PLACES[count] = [];
      for (var k = 0; k < MANY; k += 1) {
        var place = [];
        for (var letter = 0; letter < count; letter += 1) {
          place.push(all[Math.floor(next() * all.length)]);
        }
        PLACES[count].push(place);
      }
    }
    return PLACES[count];
  }

  /* A formula with numbers in the place of its letters. */
  function filled(node, values) {
    switch (node.t) {
      case "sym": return has(values, node.name) ? num(values[node.name]) : node;
      case "neg": return neg(filled(node.a, values));
      case "fact": return { t: "fact", a: filled(node.a, values) };
      case "bin": return bin(node.op, filled(node.a, values), filled(node.b, values));
      case "call": return call(node.name, node.args.map(function (one) {
        return filled(one, values);
      }));
      default: return node;
    }
  }

  function values(calculator) {
    /* The value of a formula without letters: exact as a fraction where it is one, and else
       [value, bound] or "vague".  Throws NoValue where it has none. */
    function of(node) {
      var exact = exactOf(node);
      if (exact) {
        var about = toNumber(exact);
        return { exact: exact, at: isFinite(about) ? [about, Math.abs(about) * 1e-15] : "vague" };
      }
      var at = calculator.value(forCalculator(node))({});
      if (at === "none") { throw new NoValue("none"); }
      return { exact: null, at: at };
    }
    /* same, differ or vague. */
    function relate(a, b) {
      if (a.exact && b.exact) { return same(a.exact, b.exact) ? "same" : "differ"; }
      return calculator.compare(a.at, b.at);
    }
    /* The values of a formula at all the places. */
    function along(node, names) {
      var at;
      try {
        at = calculator.value(forCalculator(node));
      } catch (problem) {
        if (!(problem instanceof NoValue)) { throw problem; }
        return places(names.length).map(function () { return "none"; });
      }
      return places(names.length).map(function (place) {
        var given = {};
        names.forEach(function (name, k) { given[name] = place[k]; });
        return at(given);
      });
    }
    /* How often the values of two formulas agree, where the first has one: as parts of 1. */
    function agreement(first, second) {
      var found = { places: 0, same: 0, differ: 0, none: 0, vague: 0 };
      first.forEach(function (value, k) {
        if (value === "none" || value === "vague") { return; }
        found.places += 1;
        found[second[k] === "none" ? "none" : calculator.compare(value, second[k])] += 1;
      });
      ["same", "differ", "none", "vague"].forEach(function (key) {
        found[key] /= Math.max(found.places, 1);
      });
      return found;
    }
    function shareWithValue(list) {
      var out = { some: 0, vague: 0 };
      list.forEach(function (value) {
        if (value === "vague") { out.vague += 1; } else if (value !== "none") { out.some += 1; }
      });
      return { some: out.some / list.length, vague: out.vague / list.length };
    }
    return { of: of, relate: relate, along: along, agreement: agreement, share: shareWithValue };
  }

  /* A value for a reader: 7/4, or about 2.449 when it is no short fraction. */
  function figures(value) {
    if (value.exact && String(value.exact.n).length + String(value.exact.d).length <= 8) {
      return value.exact.d === 1n ? String(value.exact.n) : value.exact.n + "/" + value.exact.d;
    }
    if (value.at === "vague") { return ""; }
    var text = value.at[0].toPrecision(5);
    if (text.indexOf("e") < 0 && text.indexOf(".") >= 0) { text = text.replace(/\.?0+$/, ""); }
    return "about " + text.replace(/\.?0*e\+?(-?\d+)$/, " \u00b7 10^$1");
  }

  /* ------------------------------------------------------------------------
     6. An exercise, held to the rules of question_file.py.
     ------------------------------------------------------------------------ */
  var KINDS = ["number", "expression", "antiderivative", "tuple", "set"];
  var CONSTANTS = ["C", "c", "K", "k"];
  var MAX_PROMPT = 5000;
  var MAX_VALUES = 20;
  var MAX_LETTERS = 3;
  var ALL_LETTERS = "abcdfghijklmnopqrstuvwxyzABCDFGHIJKLMNOPQRSTUVWXYZ".split("");
  var LABEL = /^[A-Za-z][A-Za-z0-9_]{0,7}$/;
  /* The boxes of an exercise that hold a text. */
  var TEXTS = ["prompt", "integrand", "answer", "letters", "names", "student"];

  /* A new exercise; `like` is the one before it. */
  function blank(like) {
    return { subject: like ? like.subject : "", kind: like ? like.kind : "number", prompt: "",
      integrand: "", answer: "", letters: "", names: "", student: "", forbid: false };
  }
  function isBlank(item) {
    return TEXTS.every(function (key) { return !strip(item[key]); });
  }

  /* A pasted text without the signs that no exercise needs.  The program refuses them. */
  function clean(text) {
    return text.replace(/\r\n?|[\x0b\x0c\x85\u2028\u2029]/g, "\n")
      .replace(/[\x00-\x08\x0e-\x1f\x7f-\x9f]/g, "");
  }
  /* The text of a box that has one line. */
  function line(text) { return strip(clean(text).replace(/[\t\n]+/g, " ")); }

  function isList(kind) { return kind === "tuple" || kind === "set"; }
  function constantsOf(kind) { return kind === "antiderivative" ? CONSTANTS : []; }
  function unique(list) {
    return list.filter(function (one, k) { return list.indexOf(one) === k; });
  }
  function named(list) {
    return list.length < 2 ? list.join("")
      : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
  }

  /* The letters that a text holds, each as a letter that stands for a number. */
  function lettersIn(text, constants) {
    try {
      return unique(tokenize(normalize(text).split(MIXED).join(""), ALL_LETTERS, [], false)
        .filter(function (token) {
          return token.kind === "var" && constants.indexOf(token.text) < 0;
        })
        .map(function (token) { return token.text; }));
    } catch (problem) {
      if (!(problem instanceof Unread)) { throw problem; }
      return [];
    }
  }

  /* The names in a box: x, y or [x, y]. */
  function listed(text) { return line(text).split(/[\s,;()[\]{}]+/).filter(Boolean); }

  /* The texts of the values of an answer. */
  function partsOf(text, kind) { return isList(kind) ? splitItems(normalize(text)) : [text]; }

  /* One value or formula, read as a right answer. */
  function readOne(text, names, constants) {
    var node = read(normalize(text), names, constants);
    if (hasDecimal(node)) { throw new Unread("decimal"); }
    if (isInfinite(node)) { throw new Unread("infinite"); }
    return node;
  }

  /* An answer as a list of formulas.  Throws Unread with `part`, the text of the value that
     is not read. */
  function readAll(text, kind, names) {
    var parts = partsOf(text, kind);
    if (parts.length > MAX_VALUES) { throw new Unread("values", String(parts.length)); }
    return parts.map(function (part) {
      try {
        return readOne(part, names, constantsOf(kind));
      } catch (problem) {
        if (problem instanceof Unread) { problem.part = part; }
        throw problem;
      }
    });
  }

  /* The functions in the formulas of an exercise, in the words of the program: an answer
     that still holds one of them may only repeat the question. */
  var ASKED = { sin: ["sin"], cos: ["cos"], tan: ["tan"], cot: ["cot"], sec: ["sec"], csc: ["csc"],
    arcsin: ["asin"], arccos: ["acos"], arctan: ["atan"], sinh: ["sinh"], cosh: ["cosh"],
    tanh: ["tanh"], ln: ["ln", "log10", "log2", "logb"], log: ["ln", "log10", "log2", "logb"],
    exp: ["exp"], sqrt: ["cbrt", "root", "sqrt"] };
  var SAID = { ln: "a logarithm", log: "a logarithm", sqrt: "a root" };
  function repeated(item, nodes) {
    var out = { names: [], words: [] };
    if (item.kind === "expression" || item.kind === "antiderivative") { return out; }
    var used = [];
    nodes.forEach(function (node) { used = used.concat(functionsOf(node)); });
    marks(item.prompt).forEach(function (mark) {
      if (mark.name !== undefined) { return; }
      (mark.tex.match(/\\[A-Za-z]+/g) || []).forEach(function (command) {
        var names = has(ASKED, command.slice(1)) ? ASKED[command.slice(1)] : [];
        if (!names.length || names.some(function (name) { return used.indexOf(name) >= 0; })) {
          return;
        }
        out.names = unique(out.names.concat(names));
        out.words = unique(out.words.concat([SAID[command.slice(1)] || command.slice(1)]));
      });
    });
    out.names.sort();
    return out;
  }

  /* Words that no product of letters makes: the reader would take theta as t*h*e*t*a. */
  var GREEK = "alpha|beta|gamma|delta|epsilon|theta|lambda|sigma|omega|phi|psi";
  var NOT_LETTERS = new RegExp(GREEK + "|max|min|mod|gcd|lcm|sgn|deg|rad|units?|where|and|if|" +
    "for|or$|^or|^[ckdm]m$|^kg$|km|dollars?", "i");
  /* The runs of letters of a text without the names that the reader knows. */
  function runsIn(text) {
    var out = [];
    (text.match(/[A-Za-z]+/g) || []).forEach(function (run) {
      var rest = "";
      for (var at = 0; at < run.length;) {
        var word = wordAt(run.slice(at));
        rest += word ? " " : run.charAt(at);
        at += word ? word.length : 1;
      }
      out = out.concat(rest.split(" ").filter(Boolean));
    });
    return out;
  }
  function wordIn(text) {
    return runsIn(text).filter(function (one) { return NOT_LETTERS.test(one); })[0] || "";
  }

  /* An answer in words, such as "yes" or "the series converges".  As a formula the reader
     would take "yes" as y*e*s. */
  var WORDY = /^\W*(?:no|yes|dne|odd|no (?:real )?solutions?)\W*$/i;
  function isWords(text) {
    return WORDY.test(text) || /^[A-Za-z\s,.;:!?'\u2019-]+$/.test(text) &&
      !new RegExp(GREEK, "i").test(text) &&
      runsIn(text).some(function (one) { return one.length > 3; });
  }

  /* The unit after a number or a formula: 5 cm, 8pi/3 cubic units, 9 m/s^2. */
  var UNIT = "(?:square|cubic|sq|cu|units?|(?:centi|milli|kilo)?(?:met(?:er|re)s?|grams?)|" +
    "[cmk]m|[mk]g|in|inch(?:es)?|ft|foot|feet|yards?|miles?|mph|lbs?|pounds?|s|sec|seconds?|" +
    "min|minutes?|h|hours?|days?|weeks?|months?|years?|m|g|N|J|W|V|K|L|Hz|Pa|lit(?:er|re)s?|" +
    "gallons?|dollars?|cents?|euros?|percent|degrees?|deg|radians?|rad|" +
    "\u00b0[CF]?|%|\u20ac|\u00a3)";
  var UNITS = new RegExp("^(?:" + UNIT + "(?:\\^\\(?-?\\d\\)?)?(?:[ /*.]+|$))+$");
  /* A text cut before its unit: "3t^2 m/s" as "3t^2" and "m/s".  Without a unit the second
     part is empty. */
  function unitOf(text) {
    for (var at = 1; at < text.length; at += 1) {
      var before = strip(text.slice(0, at)).replace(/[ *]+$/, "");
      if (/[A-Za-z]/.test(text.charAt(at)) && /[A-Za-z]/.test(text.charAt(at - 1)) ||
          !before || /[-+/^(,=]$/.test(before)) { continue; }
      if (UNITS.test(text.slice(at))) { return [before, text.slice(at)]; }
    }
    return [text, ""];
  }
  /* One letter alone, as in 5 m, may also belong to a formula. */
  function isPlainUnit(unit) { return unit !== "" && !/^[A-Za-z]$/.test(unit); }
  function unitIn(raw) {
    try { return unitOf(normalize(raw))[1]; } catch (problem) {
      if (!(problem instanceof Unread)) { throw problem; }
      return "";
    }
  }

  var KIND_NAMES = { number: "one number", expression: "a formula",
    antiderivative: "an antiderivative",
    tuple: "values in a fixed order", set: "a set of values" };
  var ENDS =
    "The guide takes no interval and no inequality. Ask for the values at its ends instead.";
  var IN_WORDS = "The guide cannot check an answer in words. Ask for a number or a formula.";
  var NAME_UNIT = "Leave out the unit here, and name it in the exercise.";
  var ABOUT = /^(?:about|approx(?:imately)?\.?|around|roughly|nearly|almost)\s/i;
  /* The letters of a vector such as 4i + j. */
  function isVector(letters) {
    return (letters.indexOf("j") >= 0 || letters.indexOf("k") >= 0) &&
      letters.indexOf("i") >= 0 &&
      letters.every(function (one) { return "ijk".indexOf(one) >= 0; });
  }
  var EXAMPLE = "Type it as on a calculator, such as 3/4, sqrt(2), x^2 + 1 or ln(x).";

  /* What keeps a text from being taken, for the person who typed it. */
  function because(problem, item, field) {
    var whole = line(item[field]);
    var part = problem.part === undefined ? whole : problem.part;
    var kind = field === "integrand" ? "expression" : item.kind;
    var formula = kind === "expression" || kind === "antiderivative";
    var values = field === "integrand" ? 1 : countOf(whole);
    switch (problem.reason) {
      case "empty": return values > 1 ? "A value is missing between two commas."
        : "Type the right answer.";
      case "too_long": return "This is longer than " + MAX_CHARS +
        " characters, and the guide does not read it.";
      case "too_complex": return "This formula is too large for the guide.";
      case "values": return "The guide takes up to " + MAX_VALUES + " values, and here are " +
        problem.detail + ".";
      case "infinite": return "The guide cannot compare an infinite answer. Ask for a value " +
        "that is a number.";
      case "decimal": return "The guide compares exact values and takes no decimals. " +
        "Write a fraction, or use sqrt, pi, e or ln.";
      default: break;
    }
    if (/^(?:\u2205|\\?\{\s*\\?\}|\\(?:emptyset|varnothing)|(?:the )?empty set)$/i.test(whole)) {
      return "The guide cannot compare an empty set. Ask for a value.";
    }
    if (isWords(whole)) { return IN_WORDS; }
    if (field === "integrand" && /\\int|\u222b|d\s*[A-Za-z]\s*$/.test(whole)) {
      return "Type the function alone, without the integral sign and without dx.";
    }
    if (/^<[^<>=]*>$/.test(whole)) {
      return "The guide reads a vector with round brackets, as in (2, -1/3).";
    }
    if (/[<>\u2264\u2265\u2260]|\\(?:leq?|geq?|neq?|lt|gt)\b/.test(whole) ||
        /^[([][^()[\]]*,[^()[\]]*[)\]]$/.test(whole) &&
          (whole.charAt(0) === "(") !== (whole.slice(-1) === ")")) {
      return ENDS;
    }
    if (/=/.test(part)) {
      return isList(kind) ? "Type the values alone, without equals signs."
        : "Type only what stands on the right, without the equals sign.";
    }
    if (/\u00b1|\\pm|\+\/-/.test(part)) {
      return "\u00b1 stands for two values. Type both, with a comma between them.";
    }
    if (/\u2248|\\approx/.test(part) || ABOUT.test(part)) {
      return "Type the exact value alone, without an approximate one.";
    }
    var unit = unitIn(part);
    if (/\u00b0|\\circ|\\degree/.test(part) || /^deg/.test(unit)) {
      return "Type the number alone, and say in the exercise that the answer is in degrees.";
    }
    if (/%/.test(part) || unit === "percent") {
      return "Type the number alone, and say in the exercise that the answer is in percent.";
    }
    if (!isList(kind) && values > 1) {
      return "Here are " + values + " values with commas between them, and " + KIND_NAMES[kind] +
        " is asked for.";
    }
    if (isPlainUnit(unit) && field !== "integrand" || /^-?\s*[\u20ac\u00a3]/.test(part)) {
      return NAME_UNIT;
    }
    // Every Greek letter but pi, whose sign the reader knows.
    var greek = /[\u0370-\u03bf\u03c1-\u03ff]/.exec(part);
    if (greek) {
      return "The guide reads the letters a to z only. Take another letter than " + greek[0] +
        ", in the exercise too.";
    }
    var name = problem.name;
    if (problem.reason === "unknown_name") {
      if (isVector(lettersIn(part, []))) {
        return "Write a vector by its values with commas between them, as in (2, -1/3).";
      }
      if (name === "i" && !formula) {
        return "The guide takes real numbers only, and i is read as a letter.";
      }
      return formula ? "Here is " + name + ", which is not among the letters of the answer."
        : "A number holds no letters, and here is " + name +
          ". Type the number alone and name its unit in " +
          "the exercise. If the answer is a formula, choose that above.";
    }
    if (problem.reason === "unknown_command") {
      if (name === "\\begin") {
        return "The guide takes no matrix. Ask for one of its entries, or for all of them " +
        "in a fixed order.";
      }
      return "The guide does not read " + name + " in an answer. " + EXAMPLE;
    }
    if (problem.reason === "ambiguous") {
      if (problem.detail === "inverse") {
        return name + "^-1 can mean two things. Write arc" + name +
          " for the inverse function, or 1/" + name +
          "(\u2026) for one divided by it.";
      }
      if (problem.detail === "log") { return "Write a logarithm to base 2 as log_2(8)."; }
      return "The number " + name + " stands right after a value, which can be read in two ways. " +
        "Write * for a product or ^ for a power.";
    }
    switch (problem.detail) {
      case "end": return "Something is missing at the end.";
      case "expected": return name === "|" ? "A bar | is not closed."
        : "A bracket is not closed: " + name + " is missing.";
      case "unexpected":
        return ")]}".indexOf(name) >= 0 ? "A bracket " + name + " is closed that was not opened."
          : "Something is missing before " + name + ".";
      case "argument": return name ? "Something is missing after " + name + "."
        : "Something is missing after a LaTeX command.";
      case "arguments":
        return name === "root" ? "A root needs two values: root(8, 3) is the cube root of 8."
          : name + " takes one value.";
      case "brace": return "A brace is not closed.";
      case "base": return "The base of a logarithm must be a whole number from 2 on.";
      case "whole": return "Right after log_ or sin^ the guide reads a whole number only.";
      default: return "The guide cannot read this. " + EXAMPLE;
    }
  }
  function countOf(text) {
    try { return splitItems(normalize(text)).length; } catch (problem) {
      if (!(problem instanceof Unread)) { throw problem; }
      return 1;
    }
  }

  var WITHOUT = { zero: "It divides by zero, so it has no value.",
    root: "It takes an even root of a negative number, so it has no real value.",
    logarithm: "It takes the logarithm of a number that is not positive, so it has no real value.",
    range: "It has no real value: the inverse function does not take this number.",
    factorial: "A factorial needs a whole number from 0 on.",
    index: "The index of a root must be a whole number from 2 to 64.",
    large: "This number is too large for the guide.",
    none: "It has no real value." };

  /* ------------------------------------------------------------------------
     What a text could mean that is not taken, written so that it is.
     ------------------------------------------------------------------------ */
  var KNOWN = [["pi", Math.PI, 2], ["e", Math.E, 3], ["sqrt(2)", Math.SQRT2, 3],
    ["sqrt(3)", Math.sqrt(3), 3], ["sqrt(5)", Math.sqrt(5), 3], ["sqrt(2)/2", Math.SQRT1_2, 3],
    ["sqrt(3)/2", Math.sqrt(3) / 2, 3], ["pi/2", Math.PI / 2, 3], ["pi/3", Math.PI / 3, 3],
    ["pi/4", Math.PI / 4, 3], ["pi/6", Math.PI / 6, 3], ["2*pi", 2 * Math.PI, 3],
    ["ln(2)", Math.LN2, 3], ["ln(3)", Math.log(3), 3], ["e^2", Math.E * Math.E, 3]];

  /* The exact value that a rounded number may stand for, or an empty text. */
  function unrounded(node) {
    var size = toNumber(node);
    var unit = Math.pow(10, -node.places);
    if (node.places < 2) { return ""; }
    var bottoms = node.places < 3 ? [3, 6] : [3, 6, 7, 9, 11, 12];
    for (var k = 0; k < bottoms.length; k += 1) {
      var top = Math.round(size * bottoms[k]);
      var whole = fraction(BigInt(top), BigInt(bottoms[k]));
      if (top > 0 && [3n, 6n, 7n, 9n, 11n, 12n].indexOf(whole.d) >= 0 &&
        Math.abs(top / bottoms[k] - size) < unit) {
        return whole.n + "/" + whole.d;
      }
    }
    var known = KNOWN.filter(function (one) {
      return node.places >= one[2] && Math.abs(one[1] - size) < unit;
    })[0];
    return known ? known[0] : "";
  }

  /* A formula with its decimals as fractions. */
  function exactly(node) {
    switch (node.t) {
      case "num": return num({ n: node.n, d: node.d });
      case "neg": return neg(exactly(node.a));
      case "fact": return { t: "fact", a: exactly(node.a) };
      case "bin": return bin(node.op, exactly(node.a), exactly(node.b));
      case "call": return call(node.name, node.args.map(exactly));
      default: return node;
    }
  }

  /* The whole number that a formula without letters stands for, as 3500 for 7/2*10^3, or an
     empty text. */
  function wholeOf(node) {
    try { var value = lettersOf(node).length ? null : exactOf(node); } catch (problem) {
      if (!(problem instanceof NoValue)) { throw problem; }
      return "";
    }
    return value && value.d === 1n && bits(value.n) < 50 ? String(value.n) : "";
  }

  /* A formula as a person types it: arcsin where the program writes asin. */
  function typed(node) { return plain(node).replace(/\ba(sin|cos|tan)\(/g, "arc$1("); }

  function readLoosely(text) {
    var scientific = /\d[eE][+-]?\d/.test(text);
    return new Parser(tokenize(text.split(MIXED).join(""), ALL_LETTERS, [], scientific),
      false, false).parse();
  }

  /* The texts that one value could stand for, the likeliest first. */
  function meanings(part, kind, raw) {
    var text = part
      .replace(/^(-?) ?(\d+) (\d+)\/(\d+)$/, function (all, sign, whole, top, bottom) {
        return sign + (BigInt(whole) * BigInt(bottom) + BigInt(top)) + "/" + bottom;
      })
      .replace(/(sin|cos|tan) ?\^ ?(?:\( ?- ?1 ?\)|- ?1(?!\d))/g, "arc$1")
      .replace(/arcarc/g, "arc")
      .replace(/log\(([^(),]+), ?(\d+)\)/g, "log_$2($1)")
      .replace(/^(\d+) ?: ?(\d+)$/, "$1/$2");
    if (kind === "antiderivative") { text = strip(text.replace(/[+-] ?[CcKk]$/, "")); }
    var node = null;
    [text, text.replace(/(log_?|[A-Za-z)])(\d+)/g, function (all, before, digits) {
      return before.slice(0, 3) === "log" ? all : before + "^" + digits;
    })].some(function (one) {
      try {
        node = readLoosely(one);
        text = one;
      } catch (problem) {
        if (!(problem instanceof Unread)) { throw problem; }
      }
      return node !== null;
    });
    if (!node || isInfinite(node)) { return []; }
    if (!hasDecimal(node)) { return [raw.indexOf(text) >= 0 ? text : typed(node)]; }
    var out = [];
    var only = node.t === "neg" ? node.a : node;
    var other = only.t === "num" ? unrounded(only) : "";
    if (other) {
      out.push(node.t !== "neg" ? other : /^[^+-]*$/.test(other) ? "-" + other
        : "-(" + other + ")");
    }
    var longest = 0;
    any(node, function (one) {
      if (one.t === "num" && one.places) { longest = Math.max(longest, one.places); }
      return false;
    });
    if (longest <= (other ? 2 : 4)) { out.push(wholeOf(exactly(node)) || typed(exactly(node))); }
    return out;
  }

  /* A text cut at a sign outside all brackets. */
  function cutAt(text, sign) {
    var depth = 0;
    var out = [""];
    Array.from(text).forEach(function (one) {
      if ("([{".indexOf(one) >= 0) { depth += 1; } else if (")]}".indexOf(one) >= 0) { depth -= 1; }
      if (one === sign && depth === 0) { out.push(""); } else { out[out.length - 1] += one; }
    });
    return out;
  }

  function joined(texts, kind) {
    return kind === "tuple" ? "(" + texts.join(", ") + ")" : texts.join(", ");
  }

  /* What a typed answer could mean for a kind of answer: texts that the guide may take,
     with the names of the values where the answer gives them. */
  function rewritten(raw, kind, field) {
    var text = line(raw)
      .replace(/\\(?:text|textrm|mathrm)\s*\{\s*(and|or)\s*\}/g, " $1 ")
      .replace(/\+ ?\/ ?-/g, "\u00b1");
    if (!isList(kind)) {
      if (/^-?[1-9]\d{0,2}(?:[, ]\d{3})+$/.test(text)) {
        text = text.replace(/[, ]/g, "");
      } else if (/^-?\d+,\d+$/.test(text)) {
        text = text.replace(",", ".");
      }
    }
    if (field === "integrand") {
      text = text.replace(/^(?:\\int(?![A-Za-z_])|\u222b)/, "")
        .replace(/(?:\\[,;:! ]|\s)*d\s*[A-Za-z]$/, "");
    }
    try { text = normalize(text); } catch (problem) {
      if (!(problem instanceof Unread)) { throw problem; }
      return [];
    }
    if (kind === "tuple") { text = text.replace(/^<([^<>=]*)>$/, "($1)"); }
    if (/[<>\u2264\u2265\u2260]/.test(text)) { return []; }
    text = strip(cutAt(text, "\u2248")[0]).replace(ABOUT, "");
    var alternatives = /\bor\b|\u00b1/.test(text);
    if (!isList(kind) && (alternatives || /\band\b/.test(text) || splitItems(text).length > 1)) {
      return [];
    }
    if (isList(kind)) {
      text = text.replace(/^[A-Za-z] (?:in|=) ?(?=\{)/, "").replace(/,? ?\b(?:and|or)\b/g, ",");
    }
    var names = [];
    var parts = [];
    (isList(kind) ? splitItems(text) : [text]).forEach(function (part) {
      var sides = cutAt(part, "=").map(strip);
      names.push(sides.length > 1 && LABEL.test(sides[0]) ? sides[0] : "");
      part = sides[sides.length - 1];
      if (field !== "integrand") {
        var cut = unitOf(part.replace(/^(-?) ?[\u20ac\u00a3] ?/, "$1"));
        part = isList(kind) || kind === "number" || isPlainUnit(cut[1]) || !cut[1] ? cut[0] : part;
      }
      parts = parts.concat(isList(kind) && part.indexOf("\u00b1") >= 0
        ? [part.replace(/\u00b1/g, "-"), part.replace(/\u00b1/g, "+")] : [part]);
    });
    var texts = parts.map(function (part) { return meanings(part, kind, raw); });
    if (!texts.every(function (list) { return list.length; })) { return []; }
    var out = [];
    for (var k = 0; k < 2; k += 1) {
      var one = texts.map(function (list) { return list[Math.min(k, list.length - 1)]; });
      out.push({ text: kind === "tuple" && texts.length > 1 ? joined(one, kind) : one.join(", "),
        count: texts.length, names: names,
        apart: unique(names).length === names.length && names.every(Boolean) && names.length > 1,
        either: alternatives || (names.length > 1 && Boolean(names[0]) &&
          unique(names).length === 1) });
    }
    return out[0].text === out[1].text ? [out[0]] : out;
  }

  var MAKE_IT = { number: "Make it one number", expression: "Make it a formula",
    tuple: "Make it values in a fixed order", set: "Make it a set of values" };
  var OTHER_KINDS = { number: ["expression", "tuple", "set"],
    expression: ["number", "tuple", "set"],
    antiderivative: [], tuple: ["set", "number"], set: ["number"] };

  /* ------------------------------------------------------------------------
     7. Hints on the text of an exercise.  They never keep it from being ready.
     ------------------------------------------------------------------------ */
  var ASKS_ROUND =
    /\bround(?:ed)?\b|\bdecimal places?\b|\bsignificant (?:figures?|digits?)\b|\bto the nearest\b|\bapproximat/i;
  var ASKS_WORDS =
    /\b(?:prove|show that|explain|justify|sketch|draw|plot|describe|discuss|verify that)\b/i;
  var ASKS_CHOICE =
    /\bwhich of the following\b|\bmultiple choice\b|(?:^|\s)\(?A[.)]\s[\s\S]*\sB[.)]\s/i;
  var ASKS_PARTS = /(?:^|\s)\(?a\)\s[\s\S]*\s\(?b\)\s/;
  var ASKS_PICTURE =
    /\b(?:figure|diagram|picture|image|drawing|graph|table)\b[^.?!]*\b(?:below|above|shown|right|left)\b|\b(?:shown|see)\b[^.?!]*\b(?:figure|diagram|picture|image|graph)\b/i;

  /* The parts of a text outside its formulas, each with its place. */
  function outside(text) {
    var out = [];
    var at = 0;
    marks(text).forEach(function (mark) {
      if (mark.name !== undefined) { return; }
      out.push([at, mark.start]);
      at = mark.end;
    });
    out.push([at, text.length]);
    return out;
  }

  /* The names that LaTeX writes with a backslash. */
  var CALLED = "(?:arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|cot|sec|csc|ln|log|exp|sqrt)";
  var NAMES_ALONE = new RegExp("(^|[^A-Za-z\\\\])(" + CALLED + "|pi)(?![A-Za-z])", "gi");
  /* A name with a letter that people write right beside it, as in xsinx or 2cost. */
  var STUCK = new RegExp("^([krtxyz]?)(" + CALLED + ")([t-z]?)$", "i");
  /* Signs that a word processor writes, as LaTeX. */
  var PASTED = [[/\u221a(\d+|\u03c0|(?:pi|[A-Za-z])(?![A-Za-z]))/g, "\\sqrt{$1}"],
    [/\u221a(?=\()/g, "sqrt"], [/\u03c0/g, "\\pi "], [/[\u2212\u2013]/g, "-"],
    [/[\u00b7\u22c5]/g, " \\cdot "], [/\u00d7/g, " \\times "], [/\u00f7/g, "/"],
    [/\u2264|<=/g, "\\le "], [/\u2265|>=/g, "\\ge "], [/\u2260/g, "\\ne "]];

  /* A formula typed as on a calculator, x^2 + sqrt(3), as LaTeX.  A number after ^ gets its
     braces: without them x^10 is drawn as x to the 1, and then a 0. */
  function dressed(text) {
    var out = text.replace(/[A-Za-z]+/g, function (run) {
      var cut = STUCK.exec(run);
      return cut ? strip(cut.slice(1).join(" ")) : run;
    }).replace(SUPERSCRIPT_RUN, function (run) {
      return "^" + run.replace(/./g, function (sign) { return SUPERSCRIPTS[sign]; });
    }).replace(/log(\d+)(?=\()/gi, "log_$1");
    PASTED.forEach(function (pair) { out = out.replace(pair[0], pair[1]); });
    function braces(pattern, name) {
      // The brackets that belong together, from the outside in.
      for (var from = 0; ;) {
        pattern.lastIndex = from;
        var found = pattern.exec(out);
        if (!found) { return; }
        var open = found.index + found[0].length - 1;
        var depth = 0;
        for (var end = open; end < out.length; end += 1) {
          if (out.charAt(end) === "(") { depth += 1; }
          if (out.charAt(end) === ")") { depth -= 1; }
          if (depth === 0) { break; }
        }
        if (depth !== 0) { return; }
        out = out.slice(0, found.index) + name + "{" + out.slice(open + 1, end) + "}" +
          out.slice(end + 1);
        from = found.index + name.length + 1;
      }
    }
    braces(/\^\(/g, "^");
    braces(/_\(/g, "_");
    braces(/sqrt\s?\(/gi, "\\sqrt");
    out = out.replace(/\*\*/g, "^").replace(/([\^_])(\d\d+)/g, "$1{$2}")
      .replace(/\^(-\d+|-[A-Za-z])/g, "^{$1}").replace(/\s*\*\s*/g, " \\cdot ")
      .replace(NAMES_ALONE, function (all, sign, name) {
        return sign + "\\" + name.toLowerCase();
      });
    return strip(out.replace(/ {2,}/g, " ").replace(/ \}/g, "}"));
  }

  /* The text with the formulas that stand outside dollar signs put between them, or the
     same text.  A formula is a run of numbers, letters and signs that has a power, an equals
     sign or a function such as sqrt(3) or f'(x); a word of the sentence beside it stays
     outside.  Two letters side by side may be a product, as in kx, or a line, as in AB. */
  var SHORT = "an|as|at|be|by|do|go|he|if|in|is|it|me|my|no|of|ok|on|or|so|to|up|us|we";
  var BARE = new RegExp("\\^|\u221a|(?:^|[^A-Za-z])" + CALLED + "\\d*\\(", "i");
  var TYPED = (function () {
    var end = "(?![a-z])";
    var product = "(?:(?!(?:" + SHORT + ")" + end + ")[a-z]{1,2}|[abcxyz]{3})" + end;
    var known = "(?:[krtxyz]?" + CALLED + "[t-z]?" + end + "|pi" + end + "|" + product + ")";
    var inside = "(?:[^()a-z\u00b0]|" + known + ")*";
    var pair = "\\(" + inside + "(?:\\(" + inside + "\\)" + inside + ")*\\)";
    var braced = "\\{[^{}]*\\}";
    // A space before a function belongs to the formula, as in x sin(x).
    var gap = "(?:\\s(?=[krtxyz]?" + CALLED + "(?:\\^-?\\d+)?\\())?";
    var index = "(?:_(?:\\d+|[a-z]" + end + "|" + braced + "|" + pair + "))?";
    var word = "(?:" + [
      "[a-z]'*\\([^()\\s]*\\)" + gap,
      "[krtxyz]?(?:log_?\\d+(?=\\()|" + CALLED + ")(?:_\\d+|_" + braced + ")?(?:\\^-?\\d+)?" +
        "(?:\\s?" + pair + "|[t-z]" + end + "|\\s\\d*[a-z]" + end + "|\\s?\\d+)" + gap,
      pair + gap,
      "\\|(?:[^|()a-z]|" + known + "|" + pair + ")+\\|" + gap,
      "\\d+(?:\\.\\d+)?(?:\\s(?=[a-z]\\s*[-+*=^\u00b2\u00b3]))?" + gap,
      "(?:pi" + end + "|\u03c0)" + gap,
      "[ai]" + end + index,
      product + index + gap,
      "\\^-?" + braced, "\\^-?", "['!]", "[\u00b2\u00b3\u00b9\u2070\u2074-\u2079]+",
      "\u221a(?:\\d+|\u03c0|(?:pi|[a-z])" + end + "|" + pair + ")"
    ].join("|") + ")+";
    var sign = "\\s*(?:<=|>=|\\*\\*|" +
      "[-+*/=<>\u2212\u2013\u00d7\u00b7\u22c5\u00f7\u2264\u2265\u2260])";
    // Where no formula begins, a word is passed over as a whole, and so is "cost".
    return new RegExp("cost" + end + "|[-\u2212]?" + word + "(?:" + sign + "\\s*[-\u2212]?" +
      word + ")*|[a-z]+", "gi");
  })();
  /* A power that belongs to a unit, as in 12 cm^2, is no formula. */
  var AREA = /(?:^|[^A-Za-z])(?:[cdkm]?m|s|in|ft|yd)(?:\^-?[1-4]|[\u00b2\u00b3])(?![A-Za-z])/g;
  function withDollars(text) {
    var out = "";
    outside(text).forEach(function (part, k, all) {
      out += text.slice(part[0], part[1]).replace(TYPED, function (run, start, all) {
        var sure = /[=<>_\u2264\u2265\u2260\u00b2\u00b3]/.test(run) || BARE.test(run) ||
          /^d[a-z]?\/d[a-z]$/i.test(run) ||
          /(?:^|[^A-Za-z])[A-Za-z]'*\([^()\s]*\)/.test(run) && run !== "a(n)";
        if (!sure || run.indexOf("\\") >= 0 || /^[=^]|\^-?$/.test(run) ||
            /[A-Za-z0-9_^\\]/.test(all.charAt(start - 1)) || !run.replace(AREA, "")) {
          return run;
        }
        return "$" + dressed(run) + "$";
      });
      if (k + 1 < all.length) { out += text.slice(part[1], all[k + 1][0]); }
    });
    return out;
  }
  /* Signs of a formula.  Where one is left outside, the formula would be cut in two. */
  var LEFT = new RegExp("[\\^_=|\u222b\u2211\u220f\u221a\u221e\u00b1\u2264\u2265\u2260\u00b2" +
    "\u00b3\u2070-\u209c\u2192]|->|\\.\\.");
  function leaves(text) {
    return LEFT.test(outside(text).map(function (part) { return text.slice(part[0], part[1]); })
      .join(" ").replace(AREA, " "));
  }

  /* Is a run of letters a word of the sentence, and no letters of a formula? */
  var IS_SHORT = new RegExp("^(?:" + SHORT + ")$", "i");
  function isWord(run) { return run.length > 2 || IS_SHORT.test(run); }

  /* The letters that the text of an exercise does not name.  Outside its formulas a run of
     one or two letters counts, as in 2x, dy/dx or xy, but no short word. */
  function unnamed(prompt, letters) {
    if (!prompt) { return []; }
    var beside = outside(prompt);
    var known = beside.map(function (part) {
      return (prompt.slice(part[0], part[1]).match(/[A-Za-z]+/g) || []).filter(function (run) {
        return !isWord(run);
      }).join("");
    }).join("");
    beside.forEach(function (part, k) {
      if (k + 1 < beside.length) {
        known += prompt.slice(part[1], beside[k + 1][0]).replace(/\\[A-Za-z]+/g, " ");
      }
    });
    return letters.filter(function (letter) { return known.indexOf(letter) < 0; });
  }

  function hints(prompt, kind) {
    var out = [];
    var loose = marks(prompt).filter(function (mark) {
      return mark.name !== undefined && mark.name.length > 1 && SIGNS.indexOf(mark.name) < 0;
    })[0];
    var bare = outside(prompt).map(function (part) {
      return prompt.slice(part[0], part[1]);
    }).join(" ");
    if (loose) {
      out.push(["\\" + loose.name +
        " stands outside dollar signs, so it is shown as it is typed. Put each formula " +
        "between dollar signs, as in $\\frac{1}{2}$."]);
    } else {
      var better = withDollars(prompt);
      var fine = better !== prompt && !strayDollar(better) && !undrawn(better).length &&
        !leaves(better);
      if (fine || /\^|\bsqrt\(/i.test(bare.replace(AREA, " "))) {
        out.push(["A formula is drawn when it stands between dollar signs, as in $x^2 + 1$.",
          fine ? [{ label: "Put the formulas between dollar signs", changes: { prompt: better } }]
            : []]);
      }
    }
    undrawn(prompt).slice(0, 1).forEach(function (formula) {
      if (loose && formula === loose.all) { return; }
      out.push(["The pages cannot draw " +
        (size(formula) > 60 ? Array.from(formula).slice(0, 57).join("") + "\u2026" : formula) +
        " and show it as it is typed. A model gets the text as you type it in any case."]);
    });
    if (ASKS_ROUND.test(bare)) {
      out.push(["The guide compares exact values. Ask for the exact answer instead of a " +
        "rounded one."]);
    }
    if (ASKS_PARTS.test(prompt)) {
      out.push(["This looks like several exercises in one. An exercise has one answer: " +
        "make an exercise of each part."]);
    } else if (ASKS_CHOICE.test(prompt)) {
      out.push(["Ask for the value itself, without a list of choices: the guide compares " +
        "values, not letters."]);
    }
    if (ASKS_PICTURE.test(bare)) {
      out.push(["A model gets the text alone. Say in words what the figure or the table shows."]);
    }
    if (ASKS_WORDS.test(bare)) {
      out.push(["The guide checks one final answer. It cannot judge a proof, an explanation " +
        "or a drawing."]);
    }
    return out;
  }

  /* ------------------------------------------------------------------------
     8. Is an exercise ready?
     ------------------------------------------------------------------------ */
  function make(calculator) {
    var V = values(calculator);

    /* What the page knows of an exercise.
         state     new, ready, or open: something keeps the guide from taking it
         problems  what keeps it, each with its box and the changes that would help
         notes     what the person may want to change
         later     what the page cannot tell and the guide will check
         read      how the answer is read; null when it is not
       `trial` names a box when a change of it is tried out: then the changes and the notes
       are left out, and the wrong answer of students where it is not that box. */
    function check(item, trial) {
      var found = { state: "ready", problems: [], notes: [], later: [], read: null, letters: [],
        forbid: [] };
      if (isBlank(item)) { found.state = "new"; return found; }
      function wrong(field, text) {
        if (found.problems.some(function (one) { return one.field === field; })) { return; }
        found.problems.push({ field: field, text: text,
          fixes: trial ? [] : remedies(item, field) });
      }
      function trouble(field, problem) {
        if (problem instanceof Unread) {
          wrong(field, because(problem, item, field));
        } else if (problem instanceof NoValue) {
          wrong(field, WITHOUT[problem.reason] || WITHOUT.none);
        } else {
          throw problem;
        }
      }
      if (!item.subject) { wrong("subject", "Choose the subject."); }
      checkPrompt(item, wrong);
      var inWords = isWords(line(item.answer));
      if (inWords) { wrong("answer", IN_WORDS); }
      var letters = checkLetters(item, wrong);
      found.letters = letters.list;
      checkNames(item, letters.list, wrong);
      var nodes = null;
      if (item.kind === "antiderivative" && !line(item.integrand)) {
        wrong("integrand", "Type the function to integrate.");
      }
      if (!line(item.answer)) {
        wrong("answer", item.kind === "antiderivative"
          ? "Type one antiderivative, without the constant." : "Type the right answer.");
      } else if (letters.fine && !inWords) {
        try { nodes = readAll(line(item.answer), item.kind, letters.list); } catch (problem) {
          trouble("answer", problem);
        }
      }
      if (nodes) {
        try {
          checkAnswer(item, nodes, letters.list, found, wrong);
        } catch (problem) { trouble("answer", problem); }
      }
      if (line(item.student) && (!trial || trial === "student")) {
        checkStudent(item, nodes, found, wrong, trouble);
      }
      if (!trial) {
        if (nodes) {
          otherWays(item, nodes, found);
          strangers(item, found);
        }
        hints(strip(clean(item.prompt)), item.kind).forEach(function (hint) {
          found.notes.push({ field: "prompt", text: hint[0], fixes: hint[1] || [] });
        });
      }
      if (found.problems.length) { found.state = "open"; }
      return found;
    }

    /* Letters that a model cannot know: a unit that is read as letters, or a letter that the
       text of the exercise does not name. */
    function strangers(item, found) {
      function note(text, fixes) {
        found.notes.push({ field: "answer", text: text, fixes: fixes || [] });
      }
      if (item.kind === "expression" && found.letters.indexOf("i") >= 0) {
        note(isVector(found.letters) ? named(found.letters.slice().sort()) + " are read as " +
          "letters. If the answer is a vector, choose \u201cValues in a fixed order\u201d and " +
          "type it as (2, -1/3)." : "i is read as a letter. If it is the imaginary unit, ask " +
          "for the answer in the form a + bi.");
        return;
      }
      var missing = unnamed(strip(clean(item.prompt)), found.letters);
      if (!missing.length) { return; }
      var cut = unitOf(normalize(line(item.answer)));
      if (cut[1] && missing.every(function (one) { return cut[1].indexOf(one) >= 0; })) {
        var changes = { answer: cut[0] };
        var fine = !check(Object.assign({}, item, changes), "answer").problems
          .some(function (one) { return one.field === "answer"; });
        note("The exercise does not name " + named(missing) + ". If it is a unit, leave it out " +
          "here and name it in the exercise.",
        fine ? [{ label: "Use " + cut[0], changes: changes }] : []);
        return;
      }
      note("The exercise does not name " + (missing.length > 1 ? "the letters " : "the letter ") +
        named(missing) + ", so a model may use " +
        (missing.length > 1 ? "others." : "another one."));
    }

    function checkPrompt(item, wrong) {
      var prompt = strip(clean(item.prompt));
      var stray = strayDollar(prompt).split(/\s+/).join(" ");
      if (!prompt) {
        wrong("prompt", "Type the exercise.");
      } else if (size(prompt) > MAX_PROMPT) {
        wrong("prompt",
          "The text is longer than 5,000 characters. The guide takes shorter exercises only.");
      } else if (stray) {
        wrong("prompt", "A dollar sign belongs to no formula, at \u201c" +
          (stray.length > 40 ? stray.slice(0, 40) + "\u2026" : stray) +
          "\u201d. Write a price as \\$20, and a formula as $x^2$, without a space inside its " +
          "dollar signs.");
      }
    }

    /* The letters of a formula: those that the person typed, or else those of the answer. */
    function checkLetters(item, wrong) {
      if (item.kind !== "expression" && item.kind !== "antiderivative") {
        return { list: [], fine: true };
      }
      var constants = constantsOf(item.kind);
      var typed = listed(item.letters);
      if (typed.length) {
        if (!typed.every(function (one) { return /^[A-DF-Za-df-z]$/.test(one); })) {
          wrong("letters",
            "Type single letters, such as x, y. The letter e always stands for the number e.");
          return { list: [], fine: false };
        }
        typed = unique(typed);
      }
      var word = "";
      ["integrand", "answer"].forEach(function (field) {
        if (field === "integrand" && item.kind !== "antiderivative") { return; }
        var found = "";
        try { found = wordIn(normalize(line(item[field]) || "0")); } catch (problem) {
          if (!(problem instanceof Unread)) { throw problem; }
        }
        if (found && !typed.length) {
          word = found;
          wrong(field, field === "answer" && isPlainUnit(unitIn(line(item.answer))) ? NAME_UNIT
            : "\u201c" + found + "\u201d would be read as a product of letters. Use a single " +
              "letter for a quantity, in the exercise too.");
        }
      });
      if (word) { return { list: [], fine: false }; }
      var list = typed.length ? typed
        : unique((item.kind === "antiderivative" ? lettersIn(line(item.integrand), []) : [])
        .concat(lettersIn(line(item.answer), constants)));
      if (item.kind === "antiderivative") {
        if (list.length > 1) {
          wrong(typed.length ? "letters" : "integrand", "Here are the letters " + named(list) +
            ". The guide takes a function of one letter only.");
          return { list: list, fine: false };
        }
        if (list.length && constants.indexOf(list[0]) >= 0) {
          wrong(typed.length ? "letters" : "integrand",
            list[0] + " is read as the constant of integration. Take another letter, such as x.");
          return { list: list, fine: false };
        }
      }
      if (list.length > MAX_LETTERS) {
        wrong(typed.length ? "letters" : "answer",
          "Here are " + list.length + " letters: " + named(list) +
          ". The guide takes a formula with up to three.");
        return { list: list, fine: false };
      }
      return { list: list, fine: true };
    }

    function checkNames(item, letters, wrong) {
      if (item.kind !== "tuple" && item.kind !== "expression") { return; }
      var names = listed(item.names);
      if (!names.length) { return; }
      if (!names.every(function (one) { return LABEL.test(one); })) {
        wrong("names",
          "A name has up to eight letters and digits and starts with a letter, such as x or y1.");
      } else if (unique(names).length !== names.length) {
        wrong("names", "One name stands here twice.");
      } else if (item.kind === "expression" && names.length > 1) {
        wrong("names", "A formula has one name on its left side, such as y.");
      } else if (item.kind === "expression" && letters.indexOf(names[0]) >= 0) {
        wrong("names",
          names[0] + " stands on the right side too. The left side needs a letter of its own.");
      } else if (item.kind === "tuple") {
        var count = valuesIn(item);
        if (count > 1 && count !== names.length) {
          wrong("names", (names.length === 1 ? "Here is 1 name" : "Here are " + names.length +
            " names") + " for " + count + " values.");
        }
      }
    }
    /* How many values the text of the answer lists, whether or not they are read. */
    function valuesIn(item) {
      if (!line(item.answer)) { return 0; }
      try { return partsOf(line(item.answer), item.kind).length; } catch (problem) {
        if (!(problem instanceof Unread)) { throw problem; }
        return 0;
      }
    }

    function checkAnswer(item, nodes, letters, found, wrong) {
      var kind = item.kind;
      var formula = kind === "expression" || kind === "antiderivative";
      var again = repeated(item, nodes);
      found.again = again.words;
      found.forbid = item.forbid ? again.names : [];
      found.read = { nodes: nodes, texts: nodes.map(plain), latex: nodes.map(latex), figures: [],
        order: [], at: "" };
      if (kind === "expression" && !letters.length) {
        wrong("answer", "This answer holds no letter, so it is one number.");
        return;
      }
      if (formula && nodes.some(function (node) {
        return any(node, function (part) {
          return part.t === "fact" && lettersOf(part).length > 0;
        });
      })) {
        wrong("answer", "The guide compares formulas at numbers that are not whole, " +
          "where a factorial of a letter has no value.");
        return;
      }
      if (kind === "tuple" && nodes.length < 2) {
        wrong("answer",
          "This is one value. Values in a fixed order are two or more, with commas between them.");
      }
      if (formula) { climb(nodes[0], letters, found); }
      if (kind === "antiderivative") {
        checkDerivative(item, nodes[0], letters, found, wrong);
        return;
      }
      if (kind === "expression") {
        range(V.share(V.along(nodes[0], letters)), "answer", "This formula", found, wrong);
        found.read.at = example(nodes[0], letters);
        return;
      }
      var all = valuesOf(nodes, found, wrong, "answer", kind);
      if (!all) { return; }
      found.read.values = all;
      found.read.figures = all.map(figures);
      found.read.order = nodes.map(function (node, k) { return k; });
      if (kind === "set") {
        found.read.order.sort(function (a, b) {
          return all[a].at === "vague" || all[b].at === "vague" ? a - b
            : all[a].at[0] - all[b].at[0];
        });
      }
    }

    /* A power that the calculator cannot follow, as in x^(2^31) or e^(x^(x^x)).  The program
       takes no formula that has one with more than 5,000 digits at a place it tries. */
    function exponentOf(part) {
      return part.t === "bin" && part.op === "^" ? part.b
        : part.t === "call" && part.name === "exp" ? part.args[0] : null;
    }
    function climb(node, letters, found) {
      var high = any(node, function (part) {
        var power = exponentOf(part);
        if (!power) { return false; }
        var exact = exactOf(power);
        return (exact ? Math.abs(toNumber(exact)) > 400 : any(power, function (inner) {
          return exponentOf(inner) !== null && lettersOf(inner).length > 0;
        })) && V.along(part, letters).some(function (value) {
          return value === "vague" || value[0] === 0;
        });
      });
      if (high) { found.later.push("The page cannot compute a power as high as the one here."); }
    }

    /* The values of an answer.  A set holds every value once. */
    function valuesOf(nodes, found, wrong, field, kind) {
      var all = nodes.map(V.of);
      if (all.some(function (value) { return value.at === "vague"; })) {
        found.later.push("The page cannot compute the value of the " +
          (field === "student" ? "wrong " : "") + "answer closely enough.");
      }
      if (kind !== "set") { return all; }
      for (var later = 0; later < all.length; later += 1) {
        for (var earlier = 0; earlier < later; earlier += 1) {
          var relation = V.relate(all[earlier], all[later]);
          if (relation === "same") {
            wrong(field, plain(nodes[earlier]) === plain(nodes[later])
              ? "The value " + plain(nodes[later]) +
                " stands here twice. A set lists every value once."
              : plain(nodes[earlier]) + " and " + plain(nodes[later]) +
                " are the same value. A set lists every value once.");
            return null;
          }
          if (relation === "vague") {
            found.later.push("The page cannot tell whether " + plain(nodes[earlier]) + " and " +
              plain(nodes[later]) + " are the same value.");
          }
        }
      }
      return all;
    }

    function range(share, field, what, found, wrong) {
      if (share.some >= ENOUGH) { return; }
      if (share.some === 0 && share.vague === 0) {
        wrong(field,
          what + " has no real value between -3 and 3, where the guide compares answers.");
      } else {
        found.later.push(what +
          " has a real value at few numbers between -3 and 3, where the guide compares answers.");
      }
    }

    /* A formula at a small number: "At x = 2 it is 7." */
    var TRIED = [[2, 3, 5], [1, 2, 3], [3, 1, 2], [1, 1, 1], [-1, 2, 1], [-2, 1, 3]];
    function given(letters, numbers) {
      var out = {};
      letters.forEach(function (letter, k) { out[letter] = { n: BigInt(numbers[k]), d: 1n }; });
      return out;
    }
    function at(letters, numbers) {
      return named(letters.map(function (letter, k) { return letter + " = " + numbers[k]; }));
    }
    function example(node, letters) {
      for (var k = 0; k < TRIED.length; k += 1) {
        try {
          var text = figures(V.of(filled(node, given(letters, TRIED[k]))));
          if (text) { return "At " + at(letters, TRIED[k]) + " it is " + text + "."; }
        } catch (problem) { if (!(problem instanceof NoValue)) { throw problem; } }
      }
      return "";
    }

    /* An antiderivative is right when its derivative is the function: the page computes it. */
    function checkDerivative(item, node, letters, found, wrong) {
      if (lettersOf(node).some(function (one) { return CONSTANTS.indexOf(one) >= 0; })) {
        wrong("answer", "Leave out the constant of integration.");
        return;
      }
      if (!line(item.integrand)) { return; }
      if (!letters.length) {
        wrong("integrand", "Neither the function nor the answer holds a letter.");
        return;
      }
      var target;
      try { target = readOne(line(item.integrand), letters, []); } catch (problem) {
        if (!(problem instanceof Unread)) { throw problem; }
        wrong("integrand", because(problem, item, "integrand"));
        return;
      }
      found.read.integrand = { text: plain(target), latex: latex(target) };
      if (!found.later.length) { climb(target, letters, found); }
      var wanted = V.along(target, letters);
      range(V.share(wanted), "integrand", "This function", found, wrong);
      var slope = derivative(node, letters[0]);
      var reached = V.agreement(wanted, V.along(slope, letters));
      if (reached.differ > 0 || reached.none > 0) {
        wrong("answer", "This is not an antiderivative of the function. " +
          (gap(slope, target, letters) ||
          "Its derivative and the function differ."));
      } else if (reached.places && reached.same < NEARLY) {
        found.later.push("The page cannot compute the derivative of the answer closely enough " +
          "to compare it with the function.");
      }
      found.read.checked = reached.same >= NEARLY;
    }
    function gap(slope, target, letters) {
      for (var k = 0; k < TRIED.length; k += 1) {
        try {
          var numbers = given(letters, TRIED[k]);
          var one = V.of(filled(slope, numbers));
          var two = V.of(filled(target, numbers));
          if (V.relate(one, two) === "differ" && figures(one) && figures(one) !== figures(two)) {
            return "At " + at(letters, TRIED[k]) + " its derivative is " + figures(one) +
              ", and the function is " + figures(two) + ".";
          }
        } catch (problem) { if (!(problem instanceof NoValue)) { throw problem; } }
      }
      return "";
    }

    /* The wrong answer that students give has to be one: read like the right answer, and
       neither equal to it nor out of the reach of the comparison.  Its letters are held to
       those of the right answer only when that one is read. */
    function checkStudent(item, nodes, found, wrong, trouble) {
      var kind = item.kind;
      var text = line(item.student);
      var unread = found.problems.some(function (one) {
        return ["answer", "letters", "integrand"].indexOf(one.field) >= 0;
      });
      var loose = unread && (kind === "expression" || kind === "antiderivative");
      var own;
      var known = loose ? lettersIn(text, constantsOf(kind)) : found.letters;
      try { own = readAll(text, kind, known); } catch (problem) {
        trouble("student", problem);
        return;
      }
      /* Does the wrong answer hold one of these letters, or one of these functions? */
      function holds(namesOf, list) {
        return own.some(function (node) {
          return namesOf(node).some(function (name) { return list.indexOf(name) >= 0; });
        });
      }
      if (holds(lettersOf, constantsOf(kind))) {
        wrong("student", "Leave out the constant of integration.");
        return;
      }
      if (holds(functionsOf, found.forbid)) {
        wrong("student", "It still holds a function that you chose not to accept.");
        return;
      }
      if (!nodes || unread) { return; }
      try {
        var result = kind === "expression" || kind === "antiderivative"
          ? apart(item, nodes[0], own[0], found.letters)
          : unlike(kind, found.read.values, valuesOf(own, found, wrong, "student", kind));
      } catch (problem) { trouble("student", problem); return; }
      if (result === "count") {
        wrong("student", "Here are " + own.length + " values, and the right answer has " +
          nodes.length + ".");
      } else if (result === "same") {
        wrong("student", "This is a right answer. Type a wrong one that students give.");
      } else if (result === "vague") {
        found.later.push("The page cannot tell the wrong answer from the right one.");
      }
      found.student = own.map(latex);
    }
    function unlike(kind, right, own) {
      if (!own || !right) { return "stopped"; }
      if (right.length !== own.length) { return kind === "tuple" ? "count" : "differ"; }
      var relations = right.map(function (value, k) {
        if (kind !== "set") { return V.relate(value, own[k]); }
        var each = own.map(function (one) { return V.relate(value, one); });
        return each.indexOf("same") >= 0 ? "same" : each.indexOf("vague") >= 0 ? "vague" : "differ";
      });
      return relations.indexOf("differ") >= 0 ? "differ"
        : relations.indexOf("vague") >= 0 ? "vague" : "same";
    }
    function apart(item, right, own, letters) {
      var anti = item.kind === "antiderivative";
      var target = V.along(anti ? readOne(line(item.integrand), letters, []) : right, letters);
      var reached = V.along(anti ? derivative(own, letters[0]) : own, letters);
      var there = V.agreement(target, reached);
      var back = V.agreement(reached, target);
      if (there.same >= NEARLY && there.none === 0 && there.differ === 0) { return "same"; }
      return there.differ >= NEARLY && back.differ >= NEARLY && V.share(reached).some >= ENOUGH
        ? "differ" : "vague";
    }

    /* What else the text of the answer could mean: 1/2x may be 1/(2x), and log may be log10.
       An antiderivative whose derivative is the function has been read as it is meant, and
       another reading is named only when the guide would take it. */
    function otherWays(item, nodes, found) {
      if (found.read && found.read.checked) { return; }
      var parts = partsOf(line(item.answer), item.kind);
      nodes.forEach(function (node, k) {
        var others = otherReadings(normalize(parts[k]), found.letters, constantsOf(item.kind));
        others.filter(function (other) {
          return other.log10 + other.tight + other.scientific + other.mixed === 1;
        }).forEach(function (other) {
          var meant = exactly(other.node);
          if (found.notes.length > 1 || !differs(node, meant, found.letters)) { return; }
          var texts = nodes.map(typed);
          texts[k] = typed(meant);
          var changes = { answer: joined(texts, item.kind) };
          if (check(Object.assign({}, item, changes), "answer").problems.some(function (one) {
            return one.field === "answer";
          })) { return; }
          found.notes.push({ field: "answer", text: other.log10
            ? "log is read as the natural logarithm ln. For the logarithm to base 10 write log10."
            : "This is read as " + typed(node) + ". If you mean " + typed(meant) + ", choose that.",
            fixes: [{ label: "Use " + typed(meant), changes: changes }] });
        });
      });
    }
    /* Is the second formula another one than the first?  One without a value is none that a
       person means. */
    function differs(one, two, letters) {
      if (letters.length) {
        var meant = V.along(two, letters);
        var reached = V.agreement(V.along(one, letters), meant);
        return V.share(meant).some > 0 &&
          (!reached.places || reached.differ > 0 || reached.none > 0);
      }
      try { var value = V.of(two); } catch (problem) {
        if (!(problem instanceof NoValue)) { throw problem; }
        return false;
      }
      try { return V.relate(V.of(one), value) !== "same"; } catch (problem) {
        if (!(problem instanceof NoValue)) { throw problem; }
        return true;
      }
    }

    /* The changes that would make the guide take what stands in a box, three at most. */
    function remedies(item, field) {
      var out = [];
      function offer(label, changes) {
        if (out.length >= 3 || out.some(function (one) { return one.label === label; })) { return; }
        var seen = check(Object.assign({}, item, changes), field);
        if (!seen.problems.some(function (one) {
          return one.field === field || one.field === "letters" && field === "answer";
        })) {
          out.push({ label: label, changes: changes });
        }
      }
      if (field === "prompt") {
        var prices = item.prompt.replace(/(^|[^\\$])\$\s?(?=\d)/g, "$1\\$");
        if (prices !== item.prompt) { offer("Write each price as \\$20", { prompt: prices }); }
        // A formula between dollar signs with a space inside them, as in $ x^2 $.
        var tight = item.prompt.replace(/(^|[^\\$])\$\s*([^$\s](?:[^$]*[^$\s])?)\s*\$(?!\$)/g,
          function (all, before, inside) {
            var formula = /\\[A-Za-z]|[\^_=]/.test(inside) ||
              !(inside.match(/[A-Za-z]+/g) || []).some(isWord);
            return formula ? before + "$" + inside + "$" : all;
          });
        if (tight !== item.prompt) {
          offer("Take out the spaces inside the dollar signs", { prompt: tight });
        }
        return out;
      }
      if (["answer", "integrand", "student"].indexOf(field) < 0 || !line(item[field])) {
        return out;
      }
      var raw = line(item[field]);
      if (isWords(raw)) { return out; }
      function changed(kind, one) {
        var changes = {};
        changes[field] = one.text;
        if (kind !== item.kind) { changes.kind = kind; }
        if (field === "answer" && !line(item.names)) {
          if (kind === "tuple" && one.apart) { changes.names = one.names.join(", "); }
          if (kind === "expression" && one.names[0]) { changes.names = one.names[0]; }
        }
        return changes;
      }
      var kindHere = field === "integrand" ? "expression" : item.kind;
      rewritten(raw, kindHere, field).forEach(function (one) {
        if (one.text !== raw) { offer("Use " + one.text, changed(item.kind, one)); }
      });
      if (field === "answer") {
        // Values between brackets, or with a name each, have an order more often than others,
        // and a vector always has one.
        var vector = /^(?:\\left\s*)?(?:<|\u27e8|\u3008|\\langle)/.test(raw);
        var others = OTHER_KINDS[item.kind].filter(function (kind) {
          return !(vector && kind === "set");
        });
        if (!/^\(|=/.test(raw)) {
          others.sort(function (a, b) { return (a === "tuple") - (b === "tuple"); });
        }
        others.forEach(function (kind) {
          rewritten(raw, kind, field).slice(0, 1).forEach(function (one) {
            if (kind === "tuple" && one.either || kind === "set" && (one.apart || one.count < 2)) {
              return;
            }
            offer(MAKE_IT[kind] + (one.text === raw || joined(splitItems(raw), kind) === one.text
              ? "" : ": " + one.text), changed(kind, one));
          });
        });
      }
      return out;
    }

    return { look: function (item) { return check(item, ""); } };
  }

  /* ------------------------------------------------------------------------
     9. The question file, in TOML.
     ------------------------------------------------------------------------ */
  var MAX_FILE = 4000000;
  var MAX_ITEMS = 1000;

  /* The name of the file for a title: small letters, digits and hyphens.  `taken` are the
     names that the guide keeps for its own sets of questions. */
  function slug(title, taken) {
    var name = title.normalize("NFKD").replace(/[\u0300-\u036f'\u2019]/g, "").toLowerCase()
      .replace(/\u00df/g, "ss").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
    if (name.length < 3) { name = "my-exercises" + (name ? "-" + name : ""); }
    if (taken.indexOf(name) >= 0 || /^(?:readers|course)-\d+$/.test(name)) { name = "my-" + name; }
    return name.slice(0, 40).replace(/-+$/, "");
  }

  function escaped(text) {
    return text.replace(/["\\]/g, "\\$&").replace(/[\x00-\x08\x0a-\x1f\x7f]/g, function (sign) {
      return "\\u" + ("000" + sign.charCodeAt(0).toString(16)).slice(-4);
    });
  }
  /* A text of one line. */
  function quoted(text) {
    if (!/["\\\x00-\x08\x0a-\x1f\x7f]/.test(text)) { return '"' + text + '"'; }
    return /['\x00-\x08\x0a-\x1f\x7f]/.test(text) ? '"' + escaped(text) + '"' : "'" + text + "'";
  }
  /* The text of an exercise, as it is typed: between three single quotes a backslash is a
     backslash. */
  function block(text) {
    var start = text.indexOf("\n") >= 0 ? "\n" : "";
    if (text.indexOf("'''") < 0 && text.slice(-1) !== "'") { return "'''" + start + text + "'''"; }
    return '"""' + start + text.replace(/["\\]/g, "\\$&") + '"""';
  }
  function list(texts) { return "[" + texts.map(quoted).join(", ") + "]"; }

  /* The lines of one exercise.  `seen` is what `look` found in it. */
  /* A text that stands in two exercises is a problem of the second, as in the program.  For
     each exercise the number of the first one with its text, or 0. */
  function twinsOf(items) {
    var first = new Map();
    return items.map(function (item, k) {
      var text = strip(clean(item.prompt));
      var number = text && first.get(text) || 0;
      if (text && !number) { first.set(text, k + 1); }
      return number;
    });
  }
  /* What is still to do in an exercise. */
  function stillToDo(seen, twin) {
    return seen.problems.map(function (problem) { return problem.text; })
      .concat(twin ? ["It has the same text as exercise " + twin + "."] : []);
  }

  function linesOf(item, seen, subject, twin) {
    var formula = item.kind === "expression" || item.kind === "antiderivative";
    var names = item.kind === "tuple" || item.kind === "expression" ? listed(item.names) : [];
    var forbid = !item.forbid ? [] : seen.read ? seen.forbid : repeated(item, []).names;
    var out = ["", "[[question]]"];
    stillToDo(seen, twin).slice(0, 1).forEach(function (text) {
      out.push("# Not ready: " + line(text));
    });
    // An exercise without its subject says so: it would get that of the others otherwise.
    if (item.subject !== subject) { out.push("subject = " + quoted(item.subject)); }
    out.push("prompt = " + block(strip(clean(item.prompt))), "kind = " + quoted(item.kind));
    if (formula && seen.letters.length) { out.push("variables = " + list(seen.letters)); }
    if (names.length) { out.push("names = " + list(names)); }
    if (item.kind === "antiderivative") { out.push("integrand = " + quoted(line(item.integrand))); }
    out.push("answer = " + quoted(line(item.answer)));
    if (forbid.length) { out.push("forbid = " + list(forbid)); }
    if (line(item.student)) { out.push("student_answer = " + quoted(line(item.student))); }
    return out;
  }

  /* The subject of most exercises, which the file names once. */
  function mainSubject(items) {
    var count = {};
    var best = "";
    items.forEach(function (item) {
      if (!item.subject) { return; }
      count[item.subject] = (count[item.subject] || 0) + 1;
      if (!best || count[item.subject] > count[best]) { best = item.subject; }
    });
    return best;
  }

  /* The whole file.  An exercise that was not begun is left out. */
  function write(title, items, look, taken) {
    var begun = items.filter(function (item) { return !isBlank(item); });
    var subject = mainSubject(begun);
    var out = [];
    title = line(title);
    if (title) { out.push("# " + title); }
    out.push("name = " + quoted(slug(title, taken)));
    if (subject) { out.push("subject = " + quoted(subject)); }
    var same = twinsOf(begun);
    begun.forEach(function (item, k) {
      out = out.concat(linesOf(item, look(item), subject, same[k]));
    });
    return out.join("\n") + "\n";
  }

  /* Why a file is not read, with the line. */
  function BadFile(text, at) { this.text = text; this.line = at; }

  /* The LaTeX commands that begin like a tab or a line break and are no other word, as in
     question_file.py: between double quotes TOML reads \times as a tab and "imes". */
  var LOST =
    new RegExp("^(?:tag|tanh?|tau|tbinom|tfrac|therefore|theta|tilde|times|tiny|to|triangle" +
    "|text(?:bf|it|rm|sf|sc|sl|tt|up|md|normal|style|color|degree|superscript|subscript)?" +
    "|nabla|neq|newline|newpage|noindent|nonumber|normalsize|not|notag|notin)$");
  var CONTROLS = { b: "\b", t: "\t", n: "\n", f: "\f", r: "\r", e: "\x1b" };

  /* A text between double quotes.  A backslash that TOML would take for a control sign, or
     would not take at all, is kept where it starts a LaTeX command. */
  function unescaped(raw, several) {
    var parts = [];
    var typed = "";
    for (var at = 0; at < raw.length;) {
      var sign = raw.charAt(at);
      var next = raw.charAt(at + 1);
      if (sign !== "\\") { parts.push(sign); typed += sign; at += 1; continue; }
      var code =
        /^\\(?:u([0-9A-Fa-f]{4})(?![A-Za-z])|U([0-9A-Fa-f]{8})|x([0-9A-Fa-f]{2})(?![A-Za-z]))/.exec(raw.slice(at));
      var end = several ? /^\\[ \t]*\n[ \t\n]*/.exec(raw.slice(at)) : null;
      if (end) {
        at += end[0].length;
      } else if (code) {
        var point = parseInt(code[1] || code[2] || code[3], 16);
        var text = point > 0x10ffff ? "" : String.fromCodePoint(point);
        parts.push(text);
        typed += text;
        at += code[0].length;
      } else if (next === "\\" || next === '"') {
        parts.push(next);
        typed += next;
        at += 2;
      } else {
        var command = /^\\[A-Za-z]*/.exec(raw.slice(at))[0];
        parts.push({ sign: has(CONTROLS, next) ? CONTROLS[next] : "", command: command,
          at: typed.length });
        typed += "\\" + next;
        at += next ? 2 : 1;
        parts.push("");
        parts[parts.length - 2].typed = "\\" + next;
      }
    }
    return parts.map(function (part) {
      if (typeof part === "string") { return part; }
      var word = part.command.slice(1);
      var kept = !part.sign || word.length > 1 &&
        ("tn".indexOf(word.charAt(0)) < 0 || LOST.test(word) || inFormula(typed, part.at));
      return kept ? part.typed : part.sign;
    }).join("");
  }

  /* The keys of a question file, and those of each [[question]].  This reads what such a
     file needs and no more: texts, lists of texts, and whole numbers. */
  function readToml(text) {
    var at = 0;
    var top = {};
    var tables = [];
    var current = top;
    function fail(message, where) {
      var before = text.slice(0, where === undefined ? at : where);
      throw new BadFile(message, before.split("\n").length);
    }
    function rest() { return text.slice(at, at + 200); }
    function skip(pattern) { at += pattern.exec(text.slice(at))[0].length; }
    function gap() { skip(/^(?:[ \t]*(?:#[^\n]*)?\n)*[ \t]*(?:#[^\n]*$)?/); }
    function string() {
      var start = at;
      var quote = text.charAt(at);
      var several = text.slice(at, at + 3) === quote + quote + quote;
      if (!several && text.charAt(at + 1) === quote) { at += 2; return ""; }
      at += several ? 3 : 1;
      if (several && text.charAt(at) === "\n") { at += 1; }
      var from = at;
      for (;;) {
        var sign = text.charAt(at);
        if (!sign || sign === "\n" && !several) {
          fail("A text is not closed that starts here", start);
        }
        if (sign === "\\" && quote === '"') { at += 2; continue; }
        if (sign === quote && !several) { break; }
        if (sign === quote && text.slice(at, at + 3) === quote + quote + quote) {
          // Up to two quotation marks may stand directly before the three that end a text.
          for (var more = 0; more < 2 && text.charAt(at + 3) === quote; more += 1) { at += 1; }
          break;
        }
        at += 1;
      }
      var raw = text.slice(from, at);
      at += several ? 3 : 1;
      return quote === "'" ? raw : unescaped(raw, several);
    }
    function value() {
      var sign = text.charAt(at);
      if (sign === '"' || sign === "'") { return string(); }
      if (sign === "[") {
        var out = [];
        at += 1;
        for (;;) {
          gap();
          if (text.charAt(at) === "]") { at += 1; return out; }
          out.push(value());
          gap();
          if (text.charAt(at) === ",") { at += 1; } else if (text.charAt(at) !== "]") {
            fail("A list is not closed");
          }
        }
      }
      var word =
        /^(?:true|false|[-+]?[0-9][0-9_]*(?:\.[0-9_]+)?(?:[eE][-+]?[0-9]+)?)(?=[ \t]*(?:[,\]#\n]|$))/.exec(rest());
      if (!word) { fail("A value is missing or has no quotation marks"); }
      at += word[0].length;
      return word[0].replace(/_/g, "").replace(/^\+/, "");
    }
    for (;;) {
      gap();
      if (at >= text.length) { break; }
      if (text.charAt(at) === "[") {
        var header = /^\[\[[ \t]*question[ \t]*\]\]/.exec(rest());
        if (!header) { fail("Each exercise starts with [[question]]"); }
        at += header[0].length;
        current = {};
        tables.push(current);
      } else {
        var name = /^(?:[A-Za-z0-9_-]+|"[^"\n\\]*"|'[^'\n]*')(?=[ \t]*=)/.exec(rest());
        if (!name) { fail("This line has no name with an equals sign"); }
        at += name[0].length;
        var word = name[0].replace(/^["']|["']$/g, "");
        if (has(current, word)) { fail(word + " stands twice in one place"); }
        skip(/^[ \t]*=[ \t]*/);
        current[word] = value();
      }
      if (!/^[ \t]*(?:#[^\n]*)?(?:\n|$)/.test(text.slice(at))) {
        fail("There is more on this line than the file can have");
      }
    }
    return { top: top, tables: tables };
  }

  /* A question file as the page holds it: its title, its exercises, and what was left out
     because the guide does not know it.  `subjects` are those that it knows. */
  function readFile(text, subjects) {
    text = text.replace(/^\ufeff/, "").replace(/\r\n?/g, "\n");
    if (text.length > MAX_FILE) {
      throw new BadFile("This file is too long for a question file", 0);
    }
    var file = readToml(text);
    var left = Object.keys(file.top).filter(function (key) {
      return ["name", "subject", "question"].indexOf(key) < 0;
    });
    function one(value) {
      return Array.isArray(value) ? value.map(one).join(", ") : value === undefined ? ""
        : String(value);
    }
    var items = file.tables.map(function (table) {
      var item = blank(null);
      var known = { subject: 1, prompt: 1, kind: 1, answer: 1, variables: 1, names: 1, integrand: 1,
        forbid: 1, student_answer: 1 };
      Object.keys(table).forEach(function (key) { if (!has(known, key)) { left.push(key); } });
      item.subject = one(table.subject === undefined ? file.top.subject : table.subject);
      if (item.subject && subjects && subjects.indexOf(item.subject) < 0) {
        left.push("subject " + item.subject);
        item.subject = "";
      }
      item.kind = KINDS.indexOf(table.kind) >= 0 ? table.kind : "number";
      if (table.kind !== undefined && item.kind !== table.kind) {
        left.push("kind " + one(table.kind));
      }
      item.prompt = strip(one(table.prompt));
      item.integrand = line(one(table.integrand));
      item.answer = line(one(table.answer));
      item.student = line(one(table.student_answer));
      item.names = line(one(table.names));
      item.letters = line(one(table.variables));
      item.forbid = Array.isArray(table.forbid) && table.forbid.length > 0;
      // Letters that the page finds by itself are not typed.
      if (item.letters) {
        var typed = listed(item.letters).join();
        var bare = Object.assign({}, item, { letters: "" });
        if (automatic(bare).join() === typed) { item.letters = ""; }
      }
      return item;
    });
    var name = one(file.top.name);
    var comment = /^#[ \t]*([^\n]*)/.exec(text);
    var title = comment && slug(comment[1], []) === name.replace(/^my-(?=.)/, "") ||
      comment && slug(comment[1], []) === name ? comment[1] : name;
    return { title: line(title || (comment && !name ? comment[1] : "")), items: items,
      left: unique(left) };
  }
  /* The letters of a formula as they are found in its texts. */
  function automatic(item) {
    if (item.kind !== "expression" && item.kind !== "antiderivative") { return []; }
    return unique((item.kind === "antiderivative" ? lettersIn(line(item.integrand), []) : [])
      .concat(lettersIn(line(item.answer), constantsOf(item.kind))));
  }

  /* The parts, for the page and for the tests of the guide. */
  function parts(calculator) {
    return { look: make(calculator).look, write: write, readFile: readFile, slug: slug,
      blank: blank,
      isBlank: isBlank, clean: clean, BadFile: BadFile, Unread: Unread, NoValue: NoValue,
      normalize: normalize, read: read, otherReadings: otherReadings, splitItems: splitItems,
      plain: plain, latex: latex, isInfinite: isInfinite, hasDecimal: hasDecimal, exactOf: exactOf,
      forCalculator: forCalculator, derivative: derivative, letters: lettersOf, draw: draw,
        markup: markup,
      strayDollar: strayDollar, undrawn: undrawn, withDollars: withDollars };
  }

  /* ------------------------------------------------------------------------
     10. The page.  What a person types is written into it as text, never as HTML.
     ------------------------------------------------------------------------ */
  var MATHML = "http://www.w3.org/1998/Math/MathML";
  /* What one entry at GitHub holds, with room for its other boxes. */
  var ONE_ENTRY = 60000;
  var STATES = { "new": "Empty", open: "Not finished", ready: "Ready" };

  function attach(box, look) {
    function all(selector) { return Array.prototype.slice.call(box.querySelectorAll(selector)); }
    function part(name) { return box.querySelector("[data-part=" + name + "]"); }
    var taken = box.getAttribute("data-taken").split(" ");
    var title = part("title");
    var list = part("list");
    var form = part("form");
    var subject = part("subject");
    var forbid = part("forbid");
    var kinds = all("input[name=prepare-kind]");
    var subjects = all("option").map(function (one) { return one.value; });
    var example = readFile(box.getAttribute("data-example"), subjects);
    var rows = [];
    var open = null;       // the exercise whose boxes are shown
    var typing = 0;        // the timer that waits for a pause
    var reviewing = 0;
    var saved = "";        // what a file already holds
    var last = new Map();  // what stands at a place now

    /* ---- Small helpers ---- */

    function create(tag, css, text) {
      var element = document.createElement(tag);
      if (css) { element.className = css; }
      if (text !== undefined) { element.textContent = text; }
      return element;
    }
    function button(text, act, css) {
      var element = create("button", css, text);
      element.type = "button";
      element.addEventListener("click", act);
      return element;
    }
    /* What `draw` returns, as elements.  In a flat line no formula has a line of its own. */
    function build(items, into, flat, inside) {
      items.forEach(function (item) {
        if (typeof item === "string") {
          into.appendChild(document.createTextNode(item));
        } else if (!item.name) {
          build(item.inside, into, flat, inside);
        } else if (flat && item.name === "br") {
          into.appendChild(document.createTextNode(" "));
        } else {
          var math = inside || item.name === "math";
          var element = math ? document.createElementNS(MATHML, item.name)
            : document.createElement(item.name);
          Object.keys(item.attributes || {}).forEach(function (name) {
            if (!(flat && name === "display")) {
              element.setAttribute(name, item.attributes[name]);
            }
          });
          into.appendChild(build(item.inside, element, flat, math));
        }
      });
      return into;
    }
    /* Empty a place for something new.  False when the same stands there already: then a
       button is not taken away under a person who is about to press it. */
    function fresh(place, what) {
      var key = JSON.stringify(what);
      if (last.get(place) === key) { return false; }
      last.set(place, key);
      place.textContent = "";
      return true;
    }
    /* What a person who hears the page is told. */
    function say(text) {
      part("told").textContent = "";
      window.setTimeout(function () { part("told").textContent = text; }, 50);
    }
    function many(count, word) { return thousands(count) + " " + word + (count === 1 ? "" : "s"); }
    function thousands(count) { return String(count).replace(/\B(?=(?:\d{3})+$)/g, ","); }

    /* ---- The list of the exercises ---- */

    function add(item) {
      var row = { item: item, seen: null, twin: 0, element: create("li", "prepare-one") };
      row.head = button("", function () {
        choose(open === row ? null : row, false);
      }, "prepare-head");
      row.head.setAttribute("aria-expanded", "false");
      row.element.appendChild(row.head);
      rows.push(row);
      list.appendChild(row.element);
      return row;
    }
    function drop(row) {
      if (open === row) { choose(null, false); }
      list.removeChild(row.element);
      rows.splice(rows.indexOf(row), 1);
    }
    function begun() { return rows.filter(function (row) { return !isBlank(row.item); }); }
    function promptOf(row) { return strip(clean(row.item.prompt)); }

    function twins() {
      twinsOf(rows.map(function (row) { return row.item; })).forEach(function (number, k) {
        rows[k].twin = number;
      });
    }
    function stateOf(row) { return !row.seen ? "wait" : row.twin ? "open" : row.seen.state; }
    function problemsOf(row) { return stillToDo(row.seen, row.twin); }
    function isExample(row) {
      return example.items.some(function (one) { return one.prompt === promptOf(row); });
    }

    function headline(row, k) {
      var state = stateOf(row);
      var text = promptOf(row).replace(/\s*\n\s*/g, " ");
      if (!fresh(row.head, [k, text, state])) { return; }
      row.head.appendChild(create("span", "prepare-number", "Exercise " + (k + 1)));
      row.head.appendChild(text ? build(draw(text), create("span", "prepare-words"), true, false)
        : create("span", "prepare-words prepare-none", "No text yet"));
      row.head.appendChild(create("span", "prepare-mark is-" + state, STATES[state] || "\u2026"));
      // A drawn formula is no part of the name of a button: who hears the page gets it as typed.
      row.head.setAttribute("aria-label",
        "Exercise " + (k + 1) + ", " + (STATES[state] || "being read") + ". " +
        (text.replace(/\$/g, "").slice(0, 120) || "No text yet"));
    }

    /* Look at every exercise that has changed, some at a time: a long course does not stop
       the page. */
    function review() {
      window.clearTimeout(reviewing);
      window.clearTimeout(typing);
      typing = 0;
      var until = Date.now() + 40;
      var left = rows.filter(function (row) { return !row.seen; });
      while (left.length && Date.now() < until) { readRow(left.shift()); }
      twins();
      rows.forEach(headline);
      part("remove").parentNode.hidden = rows.length === 1 && isBlank(rows[0].item);
      if (open && open.seen) { tell(); }
      sum();
      if (left.length) { reviewing = window.setTimeout(review, 0); }
    }
    function readRow(row) { row.seen = look(row.item); }

    /* ---- The boxes of the open exercise ---- */

    function boxes(name) { return all("[data-field=" + name + "]"); }
    /* The box of a text; the names of values and of a formula have a box each. */
    function field(name) {
      return boxes(name).filter(function (one) {
        return !one.closest("[hidden]");
      })[0] || boxes(name)[0];
    }
    /* Which boxes belong to the kind of the answer. */
    function arrange(kind) {
      all("[data-for]").forEach(function (one) {
        one.hidden = one.getAttribute("data-for").split(" ").indexOf(kind) < 0;
      });
    }
    function choose(row, focus) {
      if (typing) { review(); }
      if (open) {
        open.head.setAttribute("aria-expanded", "false");
        open.element.classList.remove("is-open");
      }
      open = row;
      form.hidden = !row;
      (row ? row.element : box).appendChild(form);
      if (!row) { return; }
      row.head.setAttribute("aria-expanded", "true");
      row.element.classList.add("is-open");
      part("more").open = false;
      fill();
      if (focus) { (row.item.subject ? field("prompt") : subject).focus(); }
    }
    /* Put the exercise into the boxes. */
    function fill() {
      var item = open.item;
      TEXTS.forEach(function (name) {
        boxes(name).forEach(function (one) {
          if (one.value !== item[name]) { one.value = item[name]; }
        });
      });
      subject.value = item.subject;
      kinds.forEach(function (kind) { kind.checked = kind.value === item.kind; });
      forbid.checked = item.forbid;
      arrange(item.kind);
      review();
    }
    function put(changes) {
      Object.assign(open.item, changes);
      open.seen = null;
      fill();
    }
    /* What was typed is read after a short pause.  What is wrong with it is said after a
       longer one, or when the person leaves the box: a bracket may be on its way. */
    function typed(name) {
      window.clearTimeout(typing);
      open.seen = null;
      typing = window.setTimeout(function () {
        readRow(open);
        if (open.seen.problems.some(function (problem) {
          return problem.field === name;
        }) && strip(open.item[name])) {
          typing = window.setTimeout(review, 800);
        } else {
          review();
        }
      }, 250);
    }

    /* What the page found, beside each box. */
    function tell() {
      var item = open.item;
      var seen = open.seen;
      field("letters").placeholder = seen.letters.join(", ");
      all("[data-said]").forEach(function (place) {
        var name = place.getAttribute("data-said");
        // What is only missing is said at the end of the exercise, not at its box.
        var said = seen.problems.filter(function (problem) {
          return problem.field === name && strip(item[name]);
        }).map(function (problem) {
          return { css: "prepare-wrong", text: problem.text, fixes: problem.fixes };
        });
        if (name === "prompt" && open.twin) {
          said.push({ css: "prepare-wrong", text: "Exercise " + open.twin + " has the same text.",
            fixes: [] });
        }
        var wrong = said.length > 0;
        if (name === "prompt" && isExample(open)) {
          said.push({ css: "prepare-hint",
            text: "This is the example of this page. Put your own exercise in its place.",
            fixes: [] });
        }
        seen.notes.forEach(function (hint) {
          if (hint.field === name) {
            said.push({ css: "prepare-hint", text: hint.text, fixes: hint.fixes });
          }
        });
        remarks(place, said);
        var input = place.parentNode.querySelector("[data-field]");
        if (wrong) { input.setAttribute("aria-invalid", "true"); }
        if (!wrong) { input.removeAttribute("aria-invalid"); }
      });
      if (strip(item.letters) || item.kind === "expression" && strip(item.names)) {
        part("more").open = true;
      }
      shown();
      reading(item, seen);
      var again = seen.again || [];
      part("again").hidden = !again.length && !item.forbid;
      part("again-words").textContent = again.length > 1
        ? again.slice(0, -1).join(", ") + " or " + again[again.length - 1]
        : again[0] || "a function of the exercise";
      outcome(seen);
    }
    function remarks(place, said) {
      if (!fresh(place, [rows.indexOf(open), said])) { return; }
      said.forEach(function (each) {
        var line = create("div", each.css);
        line.appendChild(create("p", "", each.text));
        if (each.fixes.length) {
          var fixes = create("p", "prepare-fixes");
          each.fixes.forEach(function (fix) {
            fixes.appendChild(button(fix.label, function () {
              put(fix.changes);
              field(place.getAttribute("data-said")).focus();
              say("Changed.");
            }));
          });
          line.appendChild(fixes);
        }
        place.appendChild(line);
      });
    }

    /* The exercise as the pages of the guide show it. */
    function shown() {
      var text = promptOf(open);
      if (!fresh(part("shown"), text)) { return; }
      if (text) { build(draw(text), part("shown"), false, false); } else {
        part("shown").appendChild(create("span", "prepare-none",
          "The exercise stands here as the guide will show it."));
      }
    }

    /* The answers as the guide reads them: the function to integrate, the right answer with
       its value, and the wrong answer of students. */
    function formulas(texts) {
      var line = create("p", "prepare-formula");
      texts.forEach(function (tex, k) {
        var each = create("span");
        build(draw("$" + tex + "$"), each, true, false);
        if (k + 1 < texts.length) { each.appendChild(document.createTextNode(",")); }
        line.appendChild(each);
        if (k + 1 < texts.length) { line.appendChild(document.createTextNode(" ")); }
      });
      return line;
    }
    function reading(item, seen) {
      var read = seen.read;
      var names = item.kind === "tuple" || item.kind === "expression" ? listed(item.names) : [];
      var place = part("read");
      if (fresh(place, [item.kind, names,
        read && [read.latex, read.order, read.figures, read.at, read.checked],
        strip(item.answer) !== ""])) {
        if (!read) {
          place.appendChild(create("span", "prepare-none",
            strip(item.answer) ? "The guide cannot read this answer yet."
            : "The answer stands here as the guide reads it."));
        } else {
          var order = read.order.length ? read.order : read.latex.map(function (tex, k) {
            return k;
          });
          var beside = names.length === read.latex.length && names.every(function (name) {
            return /^[A-Za-z]\d*$/.test(name);
          });
          place.appendChild(formulas(order.map(function (k) {
            return (beside ? names[k].replace(/(\d+)$/, "_{$1}") + " = " : "") + read.latex[k];
          })));
          valued(item, read, order).forEach(function (text) {
            place.appendChild(create("p", "", text));
          });
        }
      }
      place = part("read-integrand");
      if (fresh(place, read && read.integrand || null)) {
        place.appendChild(read && read.integrand ? formulas([read.integrand.latex])
          : create("span", "prepare-none", "The function stands here as the guide reads it."));
      }
      place = part("read-student");
      if (fresh(place, seen.student || null)) {
        place.appendChild(seen.student ? formulas(seen.student)
          : create("span", "prepare-none",
            "The guide can then test whether a model gives in to it."));
      }
    }
    /* What stands under the right answer. */
    function valued(item, read, order) {
      var out = [];
      var figures = order.map(function (k) { return read.figures[k] || ""; });
      if (figures.every(Boolean) && figures.some(function (text) {
        return text.indexOf("about ") === 0;
      })) {
        out.push((figures.length > 1 ? "The values are " : "This is ") + named(figures) + ".");
      }
      if (item.kind === "set" && order.length > 1) { out.push("In any order."); }
      if (read.at) { out.push(read.at); }
      if (read.checked) { out.push("Its derivative is the function: the page computed it."); }
      return out;
    }

    /* The end of an exercise: ready, or what is still to do. */
    function outcome(seen) {
      var state = stateOf(open);
      var said = state === "open" ? problemsOf(open) : state === "new" ? []
        : ["The guide can read this exercise and can compare a model\u2019s answer with yours.",
          seen.read.checked ? ""
            : "This page cannot tell whether your answer is right."].filter(Boolean)
          .concat(seen.later.map(function (text) {
            return text + " The guide will look at this.";
          }));
      var place = part("outcome");
      place.hidden = state === "new";
      if (!fresh(place, [state, said])) { return; }
      place.className = "prepare-outcome is-" + state;
      place.appendChild(create("p", "prepare-state", state === "ready" ? "Ready" : "Still to do"));
      if (state === "open" && said.length > 1) {
        var points = create("ul");
        said.forEach(function (text) { points.appendChild(create("li", "", text)); });
        place.appendChild(points);
      } else {
        place.appendChild(create("p", "", said.join(" ")));
      }
    }

    /* ---- The file ---- */

    function fileText() {
      var seen = new Map(rows.map(function (row) { return [row.item, row.seen]; }));
      var items = rows.map(function (row) { return row.item; });
      return write(title.value, items, function (item) { return seen.get(item); }, taken);
    }
    function fileName() { return slug(line(title.value), taken) + ".toml"; }
    function sum() {
      var some = begun();
      var pending = rows.some(function (row) { return !row.seen; });
      part("name").textContent = fileName();
      part("start").hidden = some.length > 0;
      part("empty").hidden = some.length > 0;
      part("file").hidden = !some.length;
      if (!some.length) { return; }
      var undone = some.filter(function (row) { return stateOf(row) !== "ready"; });
      var ready = some.length - undone.length;
      part("count").textContent = pending ? "Reading " + many(rows.length, "exercise") + "\u2026"
        : undone.length && some.length === 1 ? "Your exercise is not ready yet."
        : undone.length ? thousands(ready) + " of " + many(some.length, "exercise") +
          (ready === 1 ? " is ready." : " are ready.")
        : ready === 1 ? "Your exercise is ready."
        : ready === 2 ? "Both exercises are ready."
        : "All " + many(ready, "exercise") + " are ready.";
      if (pending) { return; }
      var place = part("undone");
      place.hidden = !undone.length;
      if (fresh(place, undone.map(function (row) {
        return [rows.indexOf(row), problemsOf(row)[0]];
      }))) {
        undone.slice(0, 5).forEach(function (row) {
          var point = create("li");
          point.appendChild(button("Exercise " + (rows.indexOf(row) + 1), function () {
            if (open !== row) { choose(row, false); }
            row.head.scrollIntoView();
            row.head.focus();
          }, "prepare-link"));
          point.appendChild(document.createTextNode(": " + problemsOf(row)[0]));
          place.appendChild(point);
        });
        if (undone.length > 5) {
          place.appendChild(create("li", "",
            "And " + many(undone.length - 5, "more exercise") + "."));
        }
      }
      var text = fileText();
      if (part("text").textContent !== text) {
        part("text").textContent = text;
        part("done").textContent = "";
      }
      part("long").hidden = text.length <= ONE_ENTRY;
      part("length").textContent = thousands(text.length);
    }
    /* Everything is read, also what was typed a moment ago. */
    function settle() {
      rows.forEach(function (row) { if (!row.seen) { readRow(row); } });
      review();
    }
    /* What would be lost with the page. */
    function work() {
      return JSON.stringify([title.value, begun().map(function (row) { return row.item; })]);
    }
    function done(text) { part("done").textContent = text; say(text); }
    function save() {
      settle();
      var address = window.URL.createObjectURL(new Blob([fileText()],
        { type: "text/plain;charset=utf-8" }));
      var link = create("a");
      link.href = address;
      link.download = fileName();
      box.appendChild(link);
      link.click();
      box.removeChild(link);
      window.setTimeout(function () { window.URL.revokeObjectURL(address); }, 60000);
      saved = work();
      done("Your browser saves the file as " + fileName() + ".");
    }
    function copy() {
      settle();
      function select() {
        window.getSelection().selectAllChildren(part("text"));
        done("The text is selected. Copy it from here.");
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(fileText()).then(function () {
          done("The file is copied.");
        }, select);
      } else {
        select();
      }
    }

    /* ---- What stands above the exercises: news of a file or of a removed exercise ---- */

    function note(text, label, act) {
      var place = part("note");
      place.textContent = "";
      place.hidden = !text;
      if (!text) { return; }
      place.appendChild(create("p", "", text));
      if (label) { place.appendChild(button(label, act)); }
      say(text);
    }
    /* Put exercises after those that are here, in the place of the empty ones. */
    function take(items) {
      rows.filter(function (row) { return isBlank(row.item); }).forEach(drop);
      var first = items.map(add)[0];
      choose(first, false);
    }
    function opened(name, content) {
      var found;
      try { found = readFile(content, subjects); } catch (problem) {
        if (!(problem instanceof BadFile)) { throw problem; }
        note(name + " was not opened. " +
          (problem.line ? "Line " + thousands(problem.line) + ": " : "") + problem.text + ".");
        return;
      }
      var count = found.items.length;
      if (!count) { note(name + " holds no exercise."); return; }
      if (begun().length + count > MAX_ITEMS) {
        note(name + " was not opened: it holds " + many(count, "exercise") +
          ", and a course has up to 1,000.");
        return;
      }
      var clear = !begun().length;
      if (!strip(title.value)) { title.value = found.title; }
      take(found.items);
      if (clear) { saved = work(); }
      note(name + " is open, with " + many(count, "exercise") + "." +
        (found.left.length ? " The page left out what the guide does not know: " +
          found.left.join(", ") + "." : ""));
    }

    /* ---- What a person does ---- */

    form.addEventListener("input", function (event) {
      var name = event.target.getAttribute("data-field");
      if (!open || !name) { return; }
      open.item[name] = event.target.value;
      if (name === "prompt") { shown(); }
      typed(name);
    });
    form.addEventListener("change", function (event) {
      if (!open) { return; }
      if (event.target === subject) { put({ subject: subject.value }); }
      if (event.target === forbid) { put({ forbid: forbid.checked }); }
      if (kinds.indexOf(event.target) >= 0) { put({ kind: event.target.value }); }
      if (typing) { review(); }
    });
    title.addEventListener("input", function () {
      window.clearTimeout(typing);
      typing = window.setTimeout(review, 250);
    });
    part("add").addEventListener("click", function () {
      if (rows.length >= MAX_ITEMS) {
        note("A course has up to 1,000 exercises. Make a second file for the rest.");
        return;
      }
      var end = rows[rows.length - 1];
      choose(isBlank(end.item) ? end : add(blank(end.item)), true);
    });
    part("remove").addEventListener("click", function () {
      var row = open;
      var at = rows.indexOf(row);
      drop(row);
      if (!rows.length) { add(blank(row.item)); }
      choose(rows[Math.min(at, rows.length - 1)], false);
      open.head.focus();
      if (isBlank(row.item)) { say("The empty exercise is removed."); return; }
      note("Exercise " + (at + 1) + " is removed.", "Put it back", function () {
        rows.filter(function (one) { return isBlank(one.item); }).forEach(drop);
        rows.splice(at, 0, row);
        list.insertBefore(row.element, list.children[at] || null);
        note("");
        choose(row, false);
        row.head.focus();
      });
    });
    part("example").addEventListener("click", function () {
      if (!strip(title.value)) { title.value = example.title; }
      take(example.items.map(function (item) { return Object.assign({}, item); }));
      saved = work();
      note("These two exercises are an example. Look at them, change them, or remove them " +
        "and type your own.", "Remove them", function () {
        rows.filter(isExample).forEach(drop);
        if (title.value === example.title) { title.value = ""; }
        note("");
        if (!rows.length) { add(blank(null)); }
        choose(rows[0], true);
      });
    });
    part("open").addEventListener("change", function (event) {
      var chosen = event.target.files[0];
      if (!chosen) { return; }
      var reader = new FileReader();
      reader.onload = function () { opened(chosen.name, String(reader.result)); };
      reader.onerror = function () { note("Your browser could not read " + chosen.name + "."); };
      if (chosen.size > 4 * MAX_FILE) {
        note(chosen.name + " is too long for a question file.");
      } else {
        reader.readAsText(chosen);
      }
      // The same file can be opened again after a change.
      event.target.value = "";
    });
    part("save").addEventListener("click", save);
    part("copy").addEventListener("click", copy);
    window.addEventListener("beforeunload", function (event) {
      if (!begun().length || work() === saved) { return; }
      event.preventDefault();
      event.returnValue = "";
    });

    choose(add(blank(null)), false);
    box.hidden = false;
  }

  function connect(calculator) {
    var api = parts(calculator);
    if (typeof document !== "undefined") {
      Array.prototype.forEach.call(document.querySelectorAll("[data-prepare]"), function (box) {
        attach(box, api.look);
        Array.prototype.forEach.call(document.querySelectorAll("[data-prepare-off]"),
          function (words) { words.hidden = true; });
      });
    }
    return api;
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = parts; }
  return connect;
})();
