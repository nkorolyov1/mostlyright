/* Checking an answer in the browser, and practice one question at a time.

   A box under a question takes the reader's answer and compares it with the
   right answer, which the page holds as numbers: the value of the answer, or
   for an expression its values at the points that the checker of the guide
   uses.  The rules follow those of the checker (answers/check.py): exact values
   are asked for; a decimal is right only when it is exactly the answer, and
   "not exact" when it is the answer up to its last digit; a way of writing
   with two common readings (log, 1/2x, and e^2x) counts if either is right; the
   values of a set may come in any order; an equation of a line may be given
   for its dependent variable; the constant of an antiderivative may be left
   out.  Nothing leaves the page.

   A text is read as the checker reads it (answers/parse.py): in the same ways,
   or not at all.  Some ways of writing that have one meaning are read here
   although the checker refuses them, such as a decimal comma (0,5), any base
   of a logarithm (log_e), any index of a root (root(2, 1)), a power of a
   function that is no whole number, and a minus directly after the name of a
   function (cos -x).

   A question of physics or chemistry asks for a number with a unit.  There the
   page holds the value and the unit of the right answer, and the rules follow
   answers/quantity.py: any unit of the same kind of quantity will do, the value
   is right within 1%, a number with fewer than three significant figures that
   is right as far as it goes is not called wrong, and a number without a unit
   is no answer.

   Under Node the file exports `check` and the table of units, for the tests of
   the guide. */
(function () {
  "use strict";

  var FUNCTIONS = {
    sqrt: Math.sqrt, cbrt: Math.cbrt, exp: Math.exp, abs: Math.abs,
    ln: Math.log, log: Math.log, log10: Math.log10, log2: Math.log2,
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
  /* The words that a text may hold.  log10 and log2 are not among them: they name a
     base only directly before a bracket, which `tokenize` looks for. */
  var WORDS = Object.keys(FUNCTIONS).concat(Object.keys(ALIASES), INFINITY, ["pi", "root"])
    .filter(function (word) { return !/\d/.test(word); })
    .sort(function (a, b) { return b.length - a.length; });
  var INTEGRATION_CONSTANTS = ["C", "c", "K", "k"];
  /* Functions that take one number or letter when they stand without brackets, as in
     sqrt 2x: the others take a number and all the letters beside it. */
  var ONE_TOKEN = ["sqrt", "cbrt"];
  /* More names of functions.  Only the page "Check an answer" reads them (verify.js),
     which computes them itself: an answer box reads the names above and no others. */
  var WIDE = ["sech", "csch", "coth", "asec", "acsc"];
  var WIDE_ALIASES = { arcsec: "asec", arccsc: "acsc" };
  var WIDE_WORDS = WORDS.concat(WIDE, Object.keys(WIDE_ALIASES))
    .sort(function (a, b) { return b.length - a.length; });
  /* The inverse functions by name.  Only that page reads sin^(-1), which may mean the
     inverse function or one divided by the sine. */
  var INVERSES = { sin: "asin", cos: "acos", tan: "atan", sec: "asec", csc: "acsc",
    sinh: "asinh", cosh: "acosh", tanh: "atanh" };
  var RANK = { equal: 0, approx: 1, undefined: 2, different: 3 };
  /* The longest answer and the largest power of ten that are read, as in the checker. */
  var LONGEST = 400;
  /* Whole numbers up to here are held exactly. */
  var WHOLE = Math.pow(2, 53);

  /* A text that cannot be read.  `reason` is "beside" when a number stands directly after
     another value, as in x2 or 2 3, which has no one meaning, and "inverse" when the
     function `name` has the power -1 and its inverse function is not known here. */
  function Unread(reason, name) {
    this.reason = reason || "";
    this.name = name || "";
  }

  /* LaTeX that a reader may paste, read into the plain form: \frac{a}{b} is
     ((a)/(b)), \sqrt{a} is sqrt(a), \ln{\left(x\right)} is ln((x)), {a} is (a). */
  var LATEX_DROP = ["left", "right", "displaystyle", "textstyle", "big", "Big", "bigg", "Bigg",
    "bigl", "bigr", "Bigl", "Bigr", "quad", "qquad", "limits", "nolimits"];
  var LATEX_UNWRAP = ["text", "textrm", "textbf", "textit", "mathrm", "mathit", "mathbf",
    "mathsf", "operatorname", "boxed"];
  var LATEX_FRACTIONS = ["frac", "dfrac", "tfrac", "cfrac"];
  var LATEX_SIGNS = { cdot: "*", times: "*", ast: "*", div: "/", infty: " oo ", pm: "\u00b1",
    approx: "=", simeq: "=", cong: "=", sim: "=", lg: " log10 ", lvert: "|", rvert: "|",
    vert: "|", mid: "|", lbrace: "(", rbrace: ")", "{": "(", "}": ")", ",": " ", ";": " ",
    ":": " ", "!": "", " ": " " };
  /* Marks a LaTeX fraction of two whole numbers directly after a whole number.
     2\frac{1}{3} has two readings: the mixed number 2 + 1/3, and 2 times 1/3. */
  var MIXED = "\u229e";
  var MIXED_LATEX = /(\d+) ?\u229e\(\((\d+)\)\/\((\d+)\)\)/g;

  function latex(text) {
    var out = "";
    var at = 0;
    function group() {
      while (text.charAt(at) === " ") { at += 1; }
      if (text.charAt(at) !== "{") {
        // One sign, or one command that stands for one.
        var one = /^(?:\\[A-Za-z]+|[^]?)/.exec(text.slice(at))[0];
        at += one.length;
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
      if (c !== "\\") {
        out += c === "{" ? "(" : c === "}" ? ")" : c;
        at += 1;
        continue;
      }
      var name = /^\\([A-Za-z]+|.?)/.exec(text.slice(at))[1];
      at += name.length + 1;
      if (LATEX_FRACTIONS.indexOf(name) >= 0) {
        var top = group();
        var bottom = group();
        if (/^\s*\d+\s*$/.test(top) && /^\s*\d+\s*$/.test(bottom) &&
            /(^|[^\w.^\/])\d+ ?$/.test(out)) {
          out += MIXED;
        }
        out += "((" + latex(top) + ")/(" + latex(bottom) + "))";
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
        out += index ? " root((" + under + "),(" + index + "))" : " sqrt(" + under + ")";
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
    return /[\\{}]/.test(text) ? latex(text) : text;
  }

  /* Fractions written as one sign; 2\u00bd is the mixed number 2 + 1/2. */
  var VULGAR = {
    "\u00bd": "1/2", "\u2153": "1/3", "\u2154": "2/3", "\u00bc": "1/4", "\u00be": "3/4",
    "\u2155": "1/5", "\u2156": "2/5", "\u2157": "3/5", "\u2158": "4/5", "\u2159": "1/6",
    "\u215a": "5/6", "\u215b": "1/8", "\u215c": "3/8", "\u215d": "5/8", "\u215e": "7/8"
  };
  var VULGAR_SIGNS = new RegExp("(\\d+)\\s*([" + Object.keys(VULGAR).join("") + "])", "g");

  function vulgar(text) {
    return text
      .replace(VULGAR_SIGNS, function (all, whole, sign, at) {
        return text.charAt(at - 1) === "." ? all : "(" + whole + "+" + VULGAR[sign] + ")";
      })
      .replace(new RegExp("[" + Object.keys(VULGAR).join("") + "]", "g"), function (sign) {
        return "(" + VULGAR[sign] + ")";
      });
  }

  function normal(text) {
    if (String(text).indexOf(MIXED) >= 0) { throw new Unread(); }
    return plainLatex(vulgar(String(text))
      // Figures above the line: x\u2074 is x^(4), and sin\u207b\u00b9 is sin^(-1).
      .replace(Q_SUPERSCRIPT_RUN, function (run) { return "^(" + lowered(run) + ")"; })
      .normalize("NFKC")
      .replace(/^\s*answer\s*:/i, "")
      .replace(/\u200b/g, "")
      .replace(/[\u2212\u2010\u2011\u2012\u2013\u2014]/g, "-")
      .replace(/[\u00d7\u22c5\u00b7\u2217\u2219]/g, "*")
      .replace(/[\u00f7\u2215\u2044]/g, "/")
      .replace(/\u2223/g, "|")
      .replace(/\u03c0/g, " pi ")
      .replace(/\u221e/g, " oo ")
      .replace(/\u221a/g, " sqrt ")
      .replace(/\u221b/g, " cbrt ")
      .replace(/[\u2248\u2243\u2245]/g, "=")
      .replace(/[$`]/g, " ")
      // Two stars around the whole text make it bold; elsewhere they are a power.
      .replace(/^\s*(?:\*\*|__)+|(?:\*\*|__)+\s*$/g, ""))
      .replace(/\*\*/g, "^")
      .replace(/\s+/g, " ")
      .replace(/[ .,;]+$/, "")
      .trim();
  }

  /* The parts of a text: numbers, names and signs, each with whether a space stands
     before it.  With `scientific`, 2e-1 is 0.2; without, it is 2e - 1.  The checker of the
     guide reads it both ways.  With `wide`, the further names of functions are read too. */
  function tokenize(text, scientific, wide) {
    var out = [];
    var at = 0;
    var space = false;
    var words = wide ? WIDE_WORDS : WORDS;
    var signs = wide ? "+-*/^()[]|_," : "+-*/^()[]|_,!";
    function put(token, length) {
      token.space = space;
      space = false;
      out.push(token);
      at += length;
    }
    while (at < text.length) {
      var rest = text.slice(at);
      var gap = /^\s+/.exec(rest);
      if (gap) { at += gap[0].length; space = true; continue; }
      var number = (scientific ? /^(\d+(?:\.\d*)?|\.\d+)(?:[eE]([-+]?\d+))?/
        : /^(\d+(?:\.\d*)?|\.\d+)/).exec(rest);
      if (number) {
        var tens = parseInt(number[2] || "0", 10);
        if (Math.abs(tens) > LONGEST) { throw new Unread(); }
        // The places after the point, once the power of ten is applied: 2.5e-1 has two.
        put({ kind: "num", text: number[1], tens: tens, value: parseFloat(number[0]),
          places: Math.max(places(number[1]) - tens, 0) }, number[0].length);
        continue;
      }
      if (/^[A-Za-z]/.test(rest)) {
        var word = null;
        for (var w = 0; w < words.length; w += 1) {
          if (rest.slice(0, words[w].length).toLowerCase() === words[w]) { word = words[w]; break; }
        }
        // log10( and log2( name the base in the name of the function; log2x is ln(2x).
        var base = word === "log" ? /^log(10|2)\s*\(/i.exec(rest) : null;
        if (base) {
          put({ kind: "name", value: "log" + base[1] }, 3 + base[1].length);
        } else {
          put({ kind: "name",
            value: word ? ALIASES[word] || WIDE_ALIASES[word] || word : rest.charAt(0) },
            word ? word.length : 1);
        }
        continue;
      }
      if (signs.indexOf(rest.charAt(0)) < 0) { throw new Unread(); }
      put({ kind: "op", value: rest.charAt(0) }, 1);
    }
    return out;
  }

  function places(text) {
    var point = text.indexOf(".");
    return point < 0 ? 0 : text.length - point - 1;
  }

  /* A reader of one reading.  It follows the parser of the checker (answers/parse.py) rule
     by rule, so that a text has the same readings here as there.  `way` says how it takes
     what can be read in more than one way; 0 is the usual reading each time:
       divisor  1: what stands directly beside a divisor goes with it, 1/2x is 1/(2x);
                2: so does all that follows up to the next sign, 1/2 x(x+1);
       power    what stands directly beside a number or a letter in an exponent goes with
                it, e^2x is e^(2x): with 1 not after a power of another letter, as in
                x^2y, which is a product of two powers; with 2 there too;
       bare     what a function without brackets takes, 0: a number and the letters beside
                it, so that sin 2x cos x is sin(2x)*cos(x); 1: one factor; 2: all that follows;
       inverse  1: tan^(-1) is the inverse function, not one divided by the tangent;
       base     1: log3 is the logarithm to base 3, not ln of 3 and what follows.
     An answer box uses the two readings of the checker, and the page "Check an answer" all
     of them.  `far` says of a reading that few would mean it. */
  function Parser(tokens, names, constants, way, wide) {
    this.tokens = tokens;
    this.at = 0;
    this.names = names;
    this.constants = constants;
    this.way = way;
    this.wide = wide;
    this.bars = 0;
    this.far = false;
    this.met = {};
  }
  Parser.prototype.peek = function () { return this.tokens[this.at]; };
  Parser.prototype.isOp = function (value) { return isOpSign(this.peek(), value); };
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
  /* Whether a token is a letter that stands for a number: a variable, pi or e. */
  Parser.prototype.isLetter = function (token) {
    return token.kind === "name" && (token.value === "pi" || token.value === "e" ||
      token.value === "E" || this.names.indexOf(token.value) >= 0 ||
      (this.constants && INTEGRATION_CONSTANTS.indexOf(token.value) >= 0));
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
    var node = this.unary();
    for (;;) {
      if (this.isOp("*") || this.isOp("/")) {
        var op = this.take().value;
        var right = this.unary();
        node = { op: op, a: node, b: op === "/" ? this.beside(right) : right };
      } else if (this.startsFactor()) {
        node = { op: "*", a: node, b: this.power() };
      } else {
        return node;
      }
    }
  };
  /* Whether a factor follows without a sign.  A number directly after another value, as
     in 2 3, x2 or (x)2, has no one meaning. */
  Parser.prototype.startsFactor = function () {
    var token = this.peek();
    if (!token) { return false; }
    if (token.kind === "num") { throw new Unread("beside"); }
    if (token.kind === "name" || token.value === "(" || token.value === "[") { return true; }
    return token.value === "|" && this.bars === 0;
  };
  /* All the factors that follow without a sign. */
  Parser.prototype.chain = function (node) {
    while (this.startsFactor()) { node = { op: "*", a: node, b: this.power() }; }
    return node;
  };
  /* A divisor with what goes with it. */
  Parser.prototype.beside = function (node) {
    if (this.way.divisor === 2) { return this.chain(node); }
    while (this.way.divisor === 1 && this.touches()) {
      var token = this.peek();
      if (!this.isLetter(token) && !isFunction(token) && !isOpSign(token, "(")) { return node; }
      node = { op: "*", a: node, b: this.power() };
    }
    return node;
  };
  /* Whether the next token stands directly after a number or a letter, without a space. */
  Parser.prototype.touches = function () {
    var token = this.peek();
    var before = this.tokens[this.at - 1];
    return Boolean(token) && !token.space && (before.kind === "num" || this.isLetter(before));
  };
  Parser.prototype.unary = function () {
    if (this.isOp("-")) { this.take(); return { op: "neg", a: this.unary() }; }
    if (this.isOp("+")) { this.take(); return this.unary(); }
    return this.power();
  };
  Parser.prototype.power = function () {
    return this.raised(this.postfix());
  };
  Parser.prototype.raised = function (node) {
    if (!this.isOp("^")) { return node; }
    this.take();
    return { op: "^", a: node, b: this.exponent(node) };
  };
  /* An exponent with what goes with it: letters only, and not e, so that x^2e^3x is x^2
     times e^(3x), and e^3x(x+1) is e^(3x) times (x+1). */
  Parser.prototype.exponent = function (base) {
    if (this.isOp("-")) { this.take(); return { op: "neg", a: this.exponent(base) }; }
    if (this.isOp("+")) { this.take(); return this.exponent(base); }
    var node = this.postfix();
    while (this.way.power && this.touches()) {
      var token = this.peek();
      if (!this.isLetter(token) || token.value === "e" || token.value === "E") { break; }
      if (base.op === "var" && base.name !== token.value) {
        if (this.way.power === 1) { break; }
        this.far = true;
      }
      node = { op: "*", a: node, b: this.power() };
    }
    return this.raised(node);
  };
  Parser.prototype.postfix = function () {
    var node = this.primary();
    while (this.isOp("!")) { this.take(); node = { op: "!", a: node }; }
    return node;
  };
  /* What stands inside brackets that are open, up to the closing one.  There a bar opens
     a new absolute value. */
  Parser.prototype.inside = function (close) {
    var bars = this.bars;
    this.bars = 0;
    var found = [this.expression()];
    while (this.isOp(",")) { this.take(); found.push(this.expression()); }
    this.expect(close);
    this.bars = bars;
    return found;
  };
  function only(found) {
    if (found.length !== 1) { throw new Unread(); }
    return found[0];
  }
  Parser.prototype.primary = function () {
    var token = this.take();
    if (token.kind === "num") {
      return { op: "num", value: token.value, text: token.text, tens: token.tens,
        places: token.places };
    }
    if (isOpSign(token, "(")) { return only(this.inside(")")); }
    if (isOpSign(token, "[")) { return only(this.inside("]")); }
    if (isOpSign(token, "|")) {
      this.bars += 1;
      var inside = this.expression();
      this.expect("|");
      this.bars -= 1;
      return { op: "fn", name: "abs", a: inside };
    }
    if (token.kind === "name") {
      if (isFunction(token)) { return this.applied(token.value); }
      if (token.value === "pi") { return { op: "num", value: Math.PI }; }
      if (INFINITY.indexOf(token.value) >= 0) { return { op: "num", value: Infinity }; }
      if (this.names.indexOf(token.value) >= 0) { return { op: "var", name: token.value }; }
      if (token.value === "e" || token.value === "E") { return { op: "num", value: Math.E }; }
      if (this.constants && INTEGRATION_CONSTANTS.indexOf(token.value) >= 0) {
        return { op: "num", value: 0 };
      }
    }
    throw new Unread();
  };
  /* A function with its base, its power and its argument, as in log_2(x) and sin^2 x. */
  Parser.prototype.applied = function (name) {
    var base = null;
    var power = null;
    if (name === "log" && this.isOp("_")) {
      this.take();
      base = this.primary();
    } else if (name === "log" && this.wide) {
      base = this.baseBeside();
      if (base && own(FUNCTIONS, "log" + base.text)) {
        name = "log" + base.text;
        base = null;
      }
    } else if (name === "log") {
      this.noBase();
    }
    if (base && base.op === "num" && (base.value <= 0 || base.value === 1)) { throw new Unread(); }
    if (this.isOp("^")) {
      this.take();
      power = this.powerOfName(name);
      if (!power) { name = INVERSES[name]; }
    }
    var node;
    if (name === "root") {
      // root(8, 3) is the cube root of 8.
      this.expect("(");
      var two = this.inside(")");
      if (two.length !== 2) { throw new Unread(); }
      node = { op: "^", a: two[0], b: { op: "/", a: numeral("1"), b: two[1] } };
    } else {
      node = { op: "fn", name: name, a: this.argument(name) };
    }
    if (base) {
      node = { op: "/", a: { op: "fn", name: "ln", a: node.a }, b: { op: "fn", name: "ln", a: base } };
    }
    return power ? { op: "^", a: node, b: power } : node;
  };
  /* The power of the name of a function, or null when -1 stands for the inverse function.
     The checker refuses a negative one, and so does an answer box: tan^(-1) x may mean
     arctan(x) or 1/tan(x). */
  Parser.prototype.powerOfName = function (name) {
    var power;
    if (isOpSign(this.tokens[this.at + (this.isOp("(") ? 1 : 0)], "-") && !this.wide) {
      throw new Unread();
    }
    if (this.isOp("-")) {
      this.take();
      if (!this.peek() || this.peek().kind !== "num") { throw new Unread(); }
      power = { op: "neg", a: this.primary() };
    } else {
      power = this.primary();
    }
    if (power.op !== "neg" || power.a.op !== "num" || power.a.value !== 1) { return power; }
    if (!own(INVERSES, name)) { throw new Unread("inverse", name); }
    this.met.inverse = this.met.inverse || name;
    return this.way.inverse ? null : power;
  };
  /* log3(9) in an answer box: it is read as log(3) times 9, as the checker reads it.  A
     reader may mean the base, so the number is kept, and the box can say how it was read. */
  Parser.prototype.noBase = function () {
    var token = this.peek();
    if (token && token.kind === "num" && /^\d{1,9}$/.test(token.text) && !token.tens &&
        token.value > 1 && isOpSign(this.tokens[this.at + 1], "(")) {
      this.met.base = this.met.base || String(token.value);
    }
  };
  /* The base in log3(9): a whole number directly after the name, where it is read as the
     base.  log2 x and log10 x name their base for certain readers, log3 x for few. */
  Parser.prototype.baseBeside = function () {
    var token = this.peek();
    if (!token || token.kind !== "num" || token.space || !/^\d+$/.test(token.text) ||
        token.tens || token.value < 2) {
      return null;
    }
    var usual = token.value === 2 || token.value === 10;
    this.met.base = this.met.base || token.text;
    if (!this.way.base) {
      this.far = this.far || usual;
      return null;
    }
    this.far = this.far || !(usual || isOpSign(this.tokens[this.at + 1], "("));
    return this.primary();
  };
  Parser.prototype.argument = function (name) {
    if (this.isOp("(")) {
      this.take();
      return only(this.inside(")"));
    }
    if (this.way.bare === 1) { return this.power(); }
    if (this.way.bare === 2) { return this.chain(this.unary()); }
    if (this.isOp("|") || this.isOp("[")) { return this.primary(); }
    if (this.isOp("-")) {
      this.take();
      return { op: "neg", a: this.argument(name) };
    }
    var one = ONE_TOKEN.indexOf(name) >= 0;
    var node = this.peek() && this.peek().kind === "num" ? this.primary() : null;
    while (this.peek() && this.isLetter(this.peek()) &&
        !(one && node && (!this.way.divisor || this.peek().space))) {
      var factor = this.raised(this.primary());
      node = node ? { op: "*", a: node, b: factor } : factor;
    }
    if (!node) { throw new Unread(); }
    return node;
  };

  function isOpSign(token, value) {
    return Boolean(token) && token.kind === "op" && token.value === value;
  }
  function isFunction(token) {
    return token.kind === "name" && (own(FUNCTIONS, token.value) !== undefined ||
      token.value === "root" || WIDE.indexOf(token.value) >= 0);
  }
  function numeral(text) {
    return { op: "num", value: parseFloat(text), text: text, tens: 0, places: places(text) };
  }

  function has(node, test) {
    if (!node) { return false; }
    return test(node) || has(node.a, test) || has(node.b, test);
  }

  /* A fraction in its lowest terms as [top, bottom], or null when it has none that the
     computer holds exactly. */
  function reduced(top, bottom) {
    if (bottom === 0 || !(Math.abs(top) <= WHOLE) || !(Math.abs(bottom) <= WHOLE)) { return null; }
    var a = Math.abs(top);
    var b = Math.abs(bottom);
    while (b) {
      var rest = a % b;
      a = b;
      b = rest;
    }
    return [(bottom < 0 ? -top : top) / a, Math.abs(bottom) / a];
  }

  /* The exact value of a formula of numbers alone, as a fraction, or null: 1/3, -2/6, 0.2. */
  function fraction(node) {
    if (node.op === "num") {
      if (node.text === undefined) { return null; }
      var tens = node.tens - places(node.text);
      var figures = parseInt(node.text.replace(".", ""), 10);
      return tens < 0 ? reduced(figures, Math.pow(10, -tens))
        : reduced(figures * Math.pow(10, tens), 1);
    }
    var a = node.a ? fraction(node.a) : null;
    if (!a) { return null; }
    if (node.op === "neg") { return [-a[0], a[1]]; }
    var b = node.b ? fraction(node.b) : null;
    if (!b) { return null; }
    switch (node.op) {
      case "+": return reduced(a[0] * b[1] + b[0] * a[1], a[1] * b[1]);
      case "-": return reduced(a[0] * b[1] - b[0] * a[1], a[1] * b[1]);
      case "*": return reduced(a[0] * b[0], a[1] * b[1]);
      case "/": return reduced(a[0] * b[1], a[1] * b[0]);
      case "^": return wholePower(a, b);
      default: return null;
    }
  }

  /* A fraction to a whole power, as a fraction, or null: 3^(-1) is 1/3. */
  function wholePower(a, b) {
    if (b[1] !== 1) { return null; }
    var top = Math.pow(a[0], Math.abs(b[0]));
    var bottom = Math.pow(a[1], Math.abs(b[0]));
    return b[0] < 0 ? reduced(bottom, top) : reduced(top, bottom);
  }

  /* A power.  As in the checker, a negative number has a real power when the exponent is a
     whole number or a fraction with an odd bottom: (-8)^(1/3) is -2, and (-8)^(2/3) is 4.
     The bottom is read from the exponent as it was written, because a number of the
     computer does not hold 1/3. */
  function power(base, exponent, node) {
    if (base < 0 && Math.floor(exponent) !== exponent) {
      var exact = fraction(node);
      if (!exact || exact[1] % 2 === 0) { return NaN; }
      var size = Math.pow(-base, exponent);
      return exact[0] % 2 === 0 ? size : -size;
    }
    return Math.pow(base, exponent);
  }

  function factorial(n) {
    if (!(n >= 0 && n <= 170 && Math.floor(n) === n)) { return NaN; }
    return n < 2 ? 1 : n * factorial(n - 1);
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
      case "^": return power(value(node.a, env, log10), value(node.b, env, log10), node.b);
      case "!": return factorial(value(node.a, env, log10));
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

  /* The figures of a number with its power of ten put into them: 2.5 and -1 are 0.25. */
  function shifted(text, tens) {
    var parts = text.split(".");
    var figures = parts[0] + (parts[1] || "") + "0".repeat(Math.max(tens, 0));
    var after = Math.max((parts[1] || "").length - tens, 0);
    figures = "0".repeat(Math.max(after + 1 - figures.length, 0)) + figures;
    return after ? figures.slice(0, -after) + "." + figures.slice(-after) : figures;
  }

  /* When the whole answer is one decimal number: its exact text and its places. */
  function pureDecimal(node) {
    var negative = false;
    while (node.op === "neg") { negative = !negative; node = node.a; }
    if (node.op !== "num" || !node.places) { return null; }
    return { text: canonical(negative, shifted(node.text, node.tens)), places: node.places };
  }

  /* 2 1/3 as the mixed number 2 + 1/3. */
  function mixedNumbers(text) {
    return text.replace(/(^|[^\w.)\/^])(\d+) (\d+)\/(\d+)(?![\w.(\/^!])/g, "$1($2+$3/$4)");
  }

  /* The ways in which a text is read: the two of the checker, or all those that the page
     "Check an answer" looks at, the usual ones first.  There a choice is null when the text
     has nothing that it is about. */
  function waysOf(text, wide) {
    var near = { divisor: 1, power: 2, bare: 0, inverse: 0, base: 0 };
    if (!wide) { return [{ divisor: 0, power: 0, bare: 0, inverse: 0, base: 0 }, near]; }
    var ways = [];
    function choices(pattern, all) { return pattern.test(text) ? all : [null]; }
    choices(/log\d/i, [1, 0]).forEach(function (base) {
      choices(/[a-z]\s*\^\s*\(?\s*-/i, [1, 0]).forEach(function (inverse) {
        choices(/\^/, [0, 1, 2]).forEach(function (power) {
          choices(/\//, [0, 2]).forEach(function (divisor) {
            choices(/[a-z]{2}/i, [0, 1, 2]).forEach(function (bare) {
              ways.push({ divisor: divisor, power: power, bare: bare, inverse: inverse, base: base });
            });
          });
        });
      });
    });
    return ways.concat([near]);
  }

  /* Every reading of a text: the ways to read what stands together without a sign, and
     what else can be read in two ways: log, 2e-1 and 2\frac{1}{3}.  A reading holds its
     tree (`node`), its value (`at`) and what the page "Check an answer" asks of it: the
     choices that lead to it, for each thing that the text leaves open (`taken`), the names
     in question (`met`), and whether few would mean it (`far`). */
  function readings(text, names, constants, wide) {
    var found = [];
    var seen = {};
    var first = null;
    var texts = [text];
    var mixed = text.replace(MIXED_LATEX, "($1+$2/$3)");
    if (mixed !== text) { texts.push(mixed); }
    texts.forEach(function (written, asMixed) {
      written = written.split(MIXED).join("");
      if (wide) { written = mixedNumbers(written); }
      (/\d[eE][-+]?\d/.test(written) ? [false, true] : [false]).forEach(function (scientific) {
        var tokens = null;
        var ways = waysOf(written, wide);
        var open = Object.keys(ways[0]).filter(function (kind) { return ways[0][kind] !== null; });
        ways.forEach(function (way) {
          var reader;
          var node;
          try {
            tokens = tokens || tokenize(written, scientific, wide);
            reader = new Parser(tokens, names, constants, way, wide);
            node = reader.whole();
          } catch (problem) {
            if (!(problem instanceof Unread)) { throw problem; }
            first = first || problem;
            return;
          }
          var key = JSON.stringify(node);
          if (seen[key]) {
            seen[key].forEach(function (reading) {
              reading.far = reading.far && reader.far;
              open.forEach(function (kind) { reading.taken[kind].push(way[kind]); });
            });
            return;
          }
          var decimal = has(node, function (n) { return n.op === "num" && n.places > 0; });
          var logs = has(node, function (n) { return n.op === "fn" && n.name === "log"; });
          seen[key] = (logs ? [false, true] : [false]).map(function (log10) {
            var taken = {};
            open.forEach(function (kind) { taken[kind] = [way[kind]]; });
            if (logs) { taken.log = [log10]; }
            if (texts.length > 1) { taken.mixed = [asMixed]; }
            return {
              decimal: decimal,
              pure: pureDecimal(node),
              node: node,
              log10: log10,
              far: reader.far,
              met: reader.met,
              taken: taken,
              at: function (env) { return value(node, env || {}, log10); }
            };
          });
          found = found.concat(seen[key]);
        });
      });
    });
    if (!found.length) { throw first; }
    // Where no usual reading is possible, the others are the usual ones.
    if (found.every(function (reading) { return reading.far; })) {
      found.forEach(function (reading) { reading.far = false; });
    }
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

  /* The number of a log3(9) that was read as log(3) times 9, or nothing. */
  function noBaseIn(found) {
    return found.reduce(function (base, reading) { return base || reading.met.base || ""; }, "");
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
    if (mixed) { text = mixedNumbers(text); }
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
    return { result: result === "undefined" ? "different" : result, noBase: noBaseIn(found) };
  }

  /* "x = 1/6 y = 7/4" cut before each name, when there are as many names as values. */
  function atNames(text, names) {
    if (names.length < 2) { return [text]; }
    var pattern = new RegExp("(^|[^A-Za-z0-9_])(?:" + names.join("|") + ")\\s*=", "g");
    var starts = [];
    var match = pattern.exec(text);
    while (match) {
      starts.push(match.index + match[1].length);
      pattern.lastIndex -= 1;  // the sign = may be what stands before the next name
      match = pattern.exec(text);
    }
    if (starts.length !== names.length || text.slice(0, starts[0]).trim()) { return [text]; }
    return starts.map(function (start, place) { return text.slice(start, starts[place + 1]).trim(); });
  }

  function itemsOf(text, data) {
    // "x = (1, 2)", "x in (1, 2)" and "(x, y) = (4, -4)": the values are on the right.
    text = trimmed(text)
      .replace(/^\s*[A-Za-z][A-Za-z0-9_']*(?:\s+in\b|\s*=)\s*(?=[(\[])/, "")
      .replace(/^\s*\([^()=]*\)\s*=\s*(?=[(\[])/, "");
    var list = text.replace(/\s+(and|or)\s+/gi, ",").replace(/,\s*,/g, ",");
    var parts = splitTop(unwrap(list), ",;");
    if (data.kind === "tuple" && parts.length === 1) { parts = atNames(parts[0], data.names || []); }
    var items = [];
    parts.forEach(function (part) {
      var named = splitTop(part, "=");
      var name = named.length > 1 ? named[0].trim() : "";
      var rest = named[named.length - 1].trim();
      // "x = 1 x = 2" is two values without a comma, not the chain "x = 14/6 = 7/3".
      named.slice(1, -1).forEach(function (middle) {
        if (middle.trim()) { readings(middle.trim(), [], false); }
      });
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
    // Several values with spaces alone between them, as in 4 -4 or 2 3.
    if (items.length === 1 && wanted.length > 1 && /[\w)]\s+([-+][\w(]|\d)/.test(text)) {
      return { result: "separate" };
    }
    if (items.some(function (item) { return item.text && forbidden(readings(item.text, [], false), data); })) {
      return { result: "forbidden" };
    }
    var noBase = items.reduce(function (base, item) {
      return base || (item.text ? noBaseIn(readings(item.text, [], false)) : "");
    }, "");
    function said(result) { return { result: result, noBase: noBase }; }
    if (data.kind === "tuple") {
      if (items.length !== wanted.length) { return { result: "count", count: wanted.length }; }
      // The values come in the order of their names when every name is there once, and
      // else in the order in which they were typed.
      var names = data.names || [];
      var typed = items.map(function (item) { return item.name; });
      if (names.length && names.slice().sort().join() === typed.slice().sort().join()) {
        items = names.map(function (name) { return items[typed.indexOf(name)]; });
      }
      var worst = "equal";
      items.forEach(function (item, index) {
        var found = compareItem(item, wanted[index], data.exact[index]);
        if (RANK[found] > RANK[worst]) { worst = found; }
      });
      return said(worst === "undefined" ? "different" : worst);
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
    if (given.length !== wanted.length) { return said("different"); }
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
      if (match < 0) { return said("different"); }
      left.splice(match, 1);
    }
    return said(close ? "approx" : "equal");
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
    var result = best(found.map(function (reading) {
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
    return { result: result, noBase: noBaseIn(found) };
  }

  function functions(text, data) {
    var name = data.kind === "expression" && data.names.length === 1 ? data.names[0] : "";
    var sides = splitTop(text, "=");
    var plain = text;
    if (sides.length > 1) {
      if (name && sides.length === 2 && sides[0].trim() !== name && mentions(sides.join(" "), name)) {
        return line(sides, data, name);
      }
    }
    plain = scalar(plain, true);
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
      })),
      noBase: noBaseIn(found)
    };
  }

  /* ------------------------------------------------------------------------
     A number with a unit: the kind "quantity".  The table of units, the reader
     and the comparison follow answers/quantity.py, pattern for pattern; a test
     of the guide holds the table and the numbers of the rule to that module.

     The unit must be of the same kind of quantity as the right answer, and any
     such unit of the table will do: 0.5 km is 500 m.  The value is right within
     1% of the right answer.  A number with fewer than three significant figures
     that is right as far as it goes is not called wrong, and a number without a
     unit is no answer.  A bare degree Celsius is a temperature level.
     ------------------------------------------------------------------------ */
  var MICRO = "\u03bc";
  var QUANTITY = {
    tolerance: 0.01,
    figures: 3,
    offset: 273.15,
    prefixes: { p: -12, n: -9, "\u03bc": -6, m: -3, c: -2, d: -1, h: 2, k: 3, M: 6, G: 9 },
    prefix_names: { pico: "p", nano: "n", micro: "\u03bc", milli: "m", centi: "c", deci: "d",
      hecto: "h", kilo: "k", mega: "M", giga: "G" },
    aliases: { l: "L", gs: "g", sec: "s", secs: "s", hr: "h", hrs: "h", mins: "min", yrs: "yr",
      mols: "mol", torr: "Torr" },
    plurals: { henries: "henry", hertz: "hertz" },
    loose: {},
    units: {}
  };
  /* Words for a speed in kilometres an hour, which are no products of symbols. */
  ["kph", "kmh", "kmph"].forEach(function (word) {
    QUANTITY.loose[word] = [10 / 36, [1, 0, -1, 0, 0, 0]];
  });
  /* A unit: its symbol, its size in SI units, the powers of metre, kilogram, second,
     ampere, kelvin and mole in it, the letters of the prefixes it takes, and its names. */
  [
    ["m", 1, [1, 0, 0, 0, 0, 0], "pn\u03bcmcdkMG", ["metre", "meter"]],
    ["g", 0.001, [0, 1, 0, 0, 0, 0], "pn\u03bcmkMG", ["gram", "gramme"]],
    ["t", 1000, [0, 1, 0, 0, 0, 0], "kMG", ["tonne"]],
    ["s", 1, [0, 0, 1, 0, 0, 0], "pn\u03bcm", ["second"]],
    ["min", 60, [0, 0, 1, 0, 0, 0], "", ["minute"]],
    ["h", 3600, [0, 0, 1, 0, 0, 0], "", ["hour"]],
    ["d", 86400, [0, 0, 1, 0, 0, 0], "", ["day"]],
    ["yr", 31557600, [0, 0, 1, 0, 0, 0], "", ["year"]],
    ["N", 1, [1, 1, -2, 0, 0, 0], "n\u03bcmkMG", ["newton"]],
    ["J", 1, [2, 1, -2, 0, 0, 0], "pn\u03bcmkMG", ["joule"]],
    ["eV", 1.602176634e-19, [2, 1, -2, 0, 0, 0], "mkMG", ["electronvolt"]],
    ["cal", 4.184, [2, 1, -2, 0, 0, 0], "k", ["calorie"]],
    ["Wh", 3600, [2, 1, -2, 0, 0, 0], "mkMG", []],
    ["W", 1, [2, 1, -3, 0, 0, 0], "pn\u03bcmkMG", ["watt"]],
    ["Pa", 1, [-1, 1, -2, 0, 0, 0], "\u03bcmhkMG", ["pascal"]],
    ["bar", 100000, [-1, 1, -2, 0, 0, 0], "\u03bcmk", ["bar"]],
    ["atm", 101325, [-1, 1, -2, 0, 0, 0], "", ["atmosphere"]],
    ["Torr", 101325 / 760, [-1, 1, -2, 0, 0, 0], "", ["torr"]],
    ["mmHg", 133.322387415, [-1, 1, -2, 0, 0, 0], "", []],
    ["L", 0.001, [3, 0, 0, 0, 0, 0], "n\u03bcmcdhk", ["litre", "liter"]],
    ["cc", 0.000001, [3, 0, 0, 0, 0, 0], "", []],
    ["mol", 1, [0, 0, 0, 0, 0, 1], "pn\u03bcmk", ["mole"]],
    ["M", 1000, [-3, 0, 0, 0, 0, 1], "pn\u03bcm", ["molar"]],
    ["A", 1, [0, 0, 0, 1, 0, 0], "pn\u03bcmk", ["ampere", "amp"]],
    ["V", 1, [2, 1, -3, -1, 0, 0], "n\u03bcmkM", ["volt"]],
    ["\u03a9", 1, [2, 1, -3, -2, 0, 0], "\u03bcmkMG", ["ohm"]],
    ["C", 1, [0, 0, 1, 1, 0, 0], "pn\u03bcmk", ["coulomb"]],
    ["F", 1, [-2, -1, 4, 2, 0, 0], "pn\u03bcm", ["farad"]],
    ["T", 1, [0, 1, -2, -1, 0, 0], "n\u03bcm", ["tesla"]],
    ["H", 1, [2, 1, -2, -2, 0, 0], "n\u03bcm", ["henry"]],
    ["Wb", 1, [2, 1, -2, -1, 0, 0], "\u03bcm", ["weber"]],
    ["Hz", 1, [0, 0, -1, 0, 0, 0], "mkMG", ["hertz"]],
    ["K", 1, [0, 0, 0, 0, 1, 0], "\u03bcm", ["kelvin"]],
    ["\u00b0C", 1, [0, 0, 0, 0, 1, 0], "", []],
    ["rad", 1, [0, 0, 0, 0, 0, 0], "\u03bcm", ["radian"]]
  ].forEach(function (row) {
    QUANTITY.units[row[0]] = { factor: row[1], dimension: row[2], prefixes: row[3],
      names: row[4], level: row[0] === "\u00b0C" };
  });

  function own(table, key) {
    return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : undefined;
  }

  /* The names of the units, singular and plural, with their symbol. */
  var UNIT_NAMES = {};
  Object.keys(QUANTITY.units).forEach(function (symbol) {
    QUANTITY.units[symbol].names.forEach(function (name) {
      UNIT_NAMES[name] = symbol;
      UNIT_NAMES[name + "s"] = symbol;
    });
  });
  Object.keys(QUANTITY.plurals).forEach(function (plural) {
    UNIT_NAMES[plural] = UNIT_NAMES[QUANTITY.plurals[plural]];
  });

  var Q_SUPERSCRIPTS = { "\u2070": "0", "\u00b9": "1", "\u00b2": "2", "\u00b3": "3",
    "\u2074": "4", "\u2075": "5", "\u2076": "6", "\u2077": "7", "\u2078": "8", "\u2079": "9",
    "\u207b": "-", "\u207a": "+" };
  var Q_SUPERSCRIPT_RUN = new RegExp("[" + Object.keys(Q_SUPERSCRIPTS).join("") + "]+", "g");
  /* Figures written above the line as figures on the line. */
  function lowered(run) {
    return run.split("").map(function (c) { return Q_SUPERSCRIPTS[c]; }).join("");
  }
  var Q_SIGNS = { "\u2212": "-", "\u2013": "-", "\u2010": "-", "\u2011": "-", "\u2014": "-",
    "\u00d7": "*", "\u2715": "*", "\u00b7": "*", "\u22c5": "*", "\u2219": "*", "\u2217": "*",
    "\u2022": "*", "\u00f7": "/", "\u2044": "/", "\u2215": "/", "\u00b5": "\u03bc",
    "\u2126": "\u03a9", "\u2103": "\u00b0C", "\u00ba": "\u00b0", "\u02da": "\u00b0",
    "\u2243": "\u2248", "\u2245": "\u2248", "\u223c": "\u2248", "[": "(", "]": ")", "~": " ",
    "$": "", "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u2006": " ", "\u2005": " ",
    "\u200a": " " };
  var Q_LATEX_UNWRAP = ["text", "textrm", "textup", "textbf", "textit", "mathrm", "mathit",
    "mathbf", "mathsf", "operatorname", "boxed", "mbox"];
  var Q_LATEX_FRACTIONS = ["frac", "dfrac", "tfrac"];
  var Q_LATEX_DROP = ["left", "right", "displaystyle", "textstyle", "big", "Big", "rm"];
  var Q_LATEX_WORDS = { times: "*", cdot: "*", cdotp: "*", ast: "*", div: "/", mu: "\u03bc",
    Omega: "\u03a9", ohm: "\u03a9", circ: "\u00b0", degree: "\u00b0", textdegree: "\u00b0",
    celsius: "\u00b0C", degreeCelsius: "\u00b0C", approx: "\u2248", simeq: "\u2248",
    sim: "\u2248", quad: " ", qquad: " " };
  var Q_LATEX_SIGNS = { ",": " ", ";": " ", ":": " ", ">": " ", " ": " ", "!": "", "(": "",
    ")": "", "[": "", "]": "", "{": "(", "}": ")", "%": "%", "$": "", "\\": " " };
  var Q_MAX_DEPTH = 20;

  /* One argument of a LaTeX command from `start`: a group in braces, or one sign. */
  function quantityGroup(text, start) {
    var index = start;
    while (index < text.length && text.charAt(index) === " ") { index += 1; }
    if (index >= text.length) { throw new Unread(); }
    if (text.charAt(index) !== "{") {
      if (text.charAt(index) === "\\") {
        var letters = /^[A-Za-z]+/.exec(text.slice(index + 1));
        var stop = letters ? index + 1 + letters[0].length : index + 2;
        return [text.slice(index, stop), stop];
      }
      return [text.charAt(index), index + 1];
    }
    var depth = 0;
    for (var end = index; end < text.length; end += 1) {
      if (text.charAt(end) === "{" && text.charAt(end - 1) !== "\\") {
        depth += 1;
      } else if (text.charAt(end) === "}" && text.charAt(end - 1) !== "\\") {
        depth -= 1;
        if (depth === 0) { return [text.slice(index + 1, end), end + 1]; }
      }
    }
    throw new Unread();
  }

  /* LaTeX as plain text: \mathrm{m} is m, \frac{a}{b} is ((a)/(b)). */
  function quantityLatex(text, depth) {
    if (depth > Q_MAX_DEPTH) { throw new Unread(); }
    var out = "";
    var index = 0;
    var found;
    while (index < text.length) {
      var c = text.charAt(index);
      if (c === "{" || c === "}") {
        out += c === "{" ? "(" : ")";
        index += 1;
        continue;
      }
      if (c !== "\\") {
        out += c;
        index += 1;
        continue;
      }
      var letters = /^[A-Za-z]+/.exec(text.slice(index + 1));
      if (!letters) {
        var sign = own(Q_LATEX_SIGNS, text.charAt(index + 1));
        if (text.charAt(index + 1) === "" || sign === undefined) { throw new Unread(); }
        out += sign;
        index += 2;
        continue;
      }
      var name = letters[0];
      index += 1 + name.length;
      if (Q_LATEX_DROP.indexOf(name) >= 0) { continue; }
      if (Q_LATEX_UNWRAP.indexOf(name) >= 0) {
        found = quantityGroup(text, index);
        index = found[1];
        out += " " + quantityLatex(found[0], depth + 1) + " ";
      } else if (Q_LATEX_FRACTIONS.indexOf(name) >= 0) {
        found = quantityGroup(text, index);
        var top = quantityLatex(found[0], depth + 1);
        found = quantityGroup(text, found[1]);
        index = found[1];
        out += "((" + top + ")/(" + quantityLatex(found[0], depth + 1) + "))";
      } else if (own(Q_LATEX_WORDS, name) !== undefined) {
        out += Q_LATEX_WORDS[name];
      } else {
        throw new Unread();
      }
    }
    return out;
  }

  function replaceAll(text, old, by) {
    return text.split(old).join(by);
  }

  /* An answer in the plain form that the reader below takes. */
  function quantityNormal(raw) {
    var text = String(raw).trim();
    if (!text || text.length > 400) { throw new Unread(); }
    text = replaceAll(text.replace(/^[\s*_`]+|[\s*_`]+$/g, ""), "{,}", ",");
    text = replaceAll(
      text.replace(/([0-9A-Za-z_)])\s*\*\*\s*(?=[-+(]?\s*[0-9])/g, "$1^"), "**", "");
    if (text.indexOf("\\") >= 0 || text.indexOf("{") >= 0) { text = quantityLatex(text, 0); }
    Object.keys(Q_SIGNS).forEach(function (sign) { text = replaceAll(text, sign, Q_SIGNS[sign]); });
    text = text.replace(Q_SUPERSCRIPT_RUN, function (run) { return "^" + lowered(run); });
    return replaceAll(text, "()", "")
      .replace(/\^\s*\(\s*\u00b0\s*(C?)\s*\)|\^\s*\u00b0/g, function (all, c) {
        return "\u00b0" + (c || "");
      })
      .replace(/\u00b0\s*(?:C|[Cc]elsius|[Cc]entigrade)(?![A-Za-z])/g, "\u00b0C")
      .replace(
        /(^|[^A-Za-z])(?:deg(?:rees?)?\.?\s*(?:C|[Cc]elsius|[Cc]entigrade)|[Cc]elsius|[Cc]entigrade)(?![A-Za-z])/g,
        "$1\u00b0C")
      .replace(/\u00b0\s*K(?![A-Za-z])/g, "K")
      .replace(/(^|[^A-Za-z])([pnu\u03bcmkMG]?)[Oo]hms?(?![A-Za-z])/g, "$1$2\u03a9")
      .replace(/(^|[^A-Za-z\u03bc\u03a9])([pn\u03bcmkMG])\s+\u03a9/g, "$1$2\u03a9")
      .replace(/\u03bc\s+(?=[A-Za-z\u03a9])/g, "\u03bc")
      .replace(/(^|[^A-Za-z])mm\s+Hg(?![A-Za-z])/g, "$1mmHg")
      .replace(/\s+/g, " ")
      .trim();
  }

  var Q_SIGNED = "[-+]?\\s*[0-9]+";
  /* A power: ^2, ^-2, ^(-2).  A closing bracket belongs to it only when it opened one. */
  var Q_POWER = "\\^\\s*(?:\\(\\s*(" + Q_SIGNED + ")\\s*\\)|(" + Q_SIGNED + "))";
  /* Groups of three digits with commas or with spaces between them, after a first group
     of one to three digits that does not begin with a zero: 12,500 and 12 500. */
  var Q_GROUPS = "[1-9][0-9]{0,2}(?:(?:,[0-9]{3})+|(?: [0-9]{3})+)";
  /* The digits of a number end where no digit follows, alone or after a point or a comma. */
  var Q_DIGITS_END = "(?![.,]?[0-9])";
  var Q_TIMES_TEN = "(?:[eE]([-+]?[0-9]+)|\\s*[*xX]\\s*10\\s*" + Q_POWER + ")?";
  var Q_NUMBER = new RegExp("^([-+]?)\\s*(?:10\\s*" + Q_POWER +
    "|((?:" + Q_GROUPS + "|[0-9]+)(?:\\.[0-9]*)?|\\.[0-9]+)" + Q_DIGITS_END + Q_TIMES_TEN + ")");
  /* A number with a decimal comma: it has one comma and no point.  The two empty groups
     keep the places of the others as in the pattern above. */
  var Q_COMMA_NUMBER = new RegExp("^([-+]?)\\s*()()" +
    "((?:[1-9][0-9]{0,2}(?: [0-9]{3})+|[0-9]+),[0-9]+)" + Q_DIGITS_END + Q_TIMES_TEN);

  function tenTo(power) {
    return parseFloat("1e" + power);
  }

  /* The number that a pattern found, with its comma as a decimal comma or not: its
     value, its significant figures and one unit of its last place. */
  function quantityWritten(match, comma) {
    var written = match[2] || match[3] || match[5] || match[6] || match[7] || "0";
    var exponent = parseInt(written.replace(/ /g, ""), 10);
    var mantissa = (match[4] || "1").replace(/ /g, "").replace(/,/g, comma ? "." : "");
    var digits = mantissa.replace(".", "");
    if (digits.length > 60 || Math.abs(exponent) > 400) { throw new Unread(); }
    var point = mantissa.indexOf(".");
    var decimals = point < 0 ? 0 : mantissa.length - point - 1;
    var value = parseFloat(digits + "e" + (exponent - decimals));
    return {
      value: match[1] === "-" ? -value : value,
      figures: digits.replace(/^0+/, "").length || 1,
      last: tenTo(exponent - decimals)
    };
  }

  /* The readings of the number at the start of a text, each with what follows it.  A
     comma stands between groups of three digits where the groups are proper: 12,500.
     A number with one comma and no point is also read with a decimal comma, so 3,18 is
     3.18, and 1,234 is 1234 and then 1.234.  The list is empty when the text does not
     begin with a number. */
  function quantityNumbers(text) {
    var found = [];
    [Q_NUMBER, Q_COMMA_NUMBER].forEach(function (pattern, place) {
      var match = pattern.exec(text);
      if (match) {
        found.push({ number: quantityWritten(match, place === 1),
          rest: text.slice(match[0].length).trim() });
      }
    });
    return found;
  }

  function unitDirect(word) {
    var symbol = own(QUANTITY.aliases, word);
    return own(QUANTITY.units, symbol === undefined ? word : symbol) || null;
  }

  function unitRead(factor, dimension, level) {
    return { factor: factor, dimension: dimension, level: level };
  }

  /* The unit that a symbol names, alone or with a prefix, or null. */
  function unitSymbol(word) {
    var unit = unitDirect(word);
    if (unit) { return unitRead(unit.factor, unit.dimension, unit.level); }
    var head = word.charAt(0) === "u" ? MICRO : word.charAt(0);
    unit = word.length > 1 ? unitDirect(word.slice(1)) : null;
    if (unit && unit.prefixes.indexOf(head) >= 0) {
      return unitRead(unit.factor * tenTo(QUANTITY.prefixes[head]), unit.dimension, false);
    }
    return null;
  }

  /* The unit that a name gives, alone or after a prefix written out, or null. */
  function unitNamed(word) {
    var lower = word.toLowerCase();
    var symbol = own(UNIT_NAMES, lower);
    var unit;
    if (symbol !== undefined) {
      unit = QUANTITY.units[symbol];
      return unitRead(unit.factor, unit.dimension, unit.level);
    }
    var prefixes = Object.keys(QUANTITY.prefix_names);
    for (var index = 0; index < prefixes.length; index += 1) {
      var letter = QUANTITY.prefix_names[prefixes[index]];
      symbol = own(UNIT_NAMES, lower.slice(prefixes[index].length));
      if (lower.slice(0, prefixes[index].length) === prefixes[index] && symbol !== undefined &&
          QUANTITY.units[symbol].prefixes.indexOf(letter) >= 0) {
        unit = QUANTITY.units[symbol];
        return unitRead(unit.factor * tenTo(QUANTITY.prefixes[letter]), unit.dimension, false);
      }
    }
    return null;
  }

  /* The ways of splitting a run of letters into symbols: at most two of them. */
  function unitSplits(word) {
    var ways = [];
    var found = [];
    function walk(start) {
      if (ways.length >= 2) { return; }
      if (start === word.length) {
        ways.push(found.slice());
        return;
      }
      for (var end = start + 1; end <= word.length; end += 1) {
        var unit = unitSymbol(word.slice(start, end));
        if (unit) {
          found.push(unit);
          walk(end);
          found.pop();
        }
      }
    }
    walk(0);
    return ways;
  }

  /* The readings of a run of letters, the standard one first.  Each is a product of
     units; a power after the run belongs to the last of them. */
  function wordReadings(word) {
    var readings = [];
    var whole = unitSymbol(word);
    var rest = word.length > 1 ? unitDirect(word.slice(1)) : null;
    if (whole) {
      readings.push([whole]);
      if (word.charAt(0) === "m" && !unitDirect(word) && rest && word !== "mm") {
        // "ms" is the millisecond; some write the metre and the second so.
        readings.push([
          unitRead(QUANTITY.units.m.factor, QUANTITY.units.m.dimension, false),
          unitRead(rest.factor, rest.dimension, false)
        ]);
      }
      return readings;
    }
    var named = unitNamed(word);
    if (named) { return [[named]]; }
    if (word.charAt(0) === "K" && rest && rest.prefixes.indexOf("k") >= 0) {
      // "Kg" and "KJ": a capital K written for the prefix kilo.
      readings.push([unitRead(rest.factor * 1000, rest.dimension, false)]);
    }
    var ways = unitSplits(word);
    if (ways.length === 1) { readings.push(ways[0]); }
    var loose = own(QUANTITY.loose, word);
    if (loose !== undefined) { readings.push([unitRead(loose[0], loose[1], false)]); }
    if (!readings.length) { throw new Unread(); }
    return readings;
  }

  var Q_TOKEN = new RegExp("^(?:(\\s+)|(\\u00b0C|[A-Za-z\\u03bc\\u03a9]+)|" + Q_POWER +
    "|([-+]?[0-9]+)|([*/().-]))");
  var Q_BEFORE = { square: 2, sq: 2, cubic: 3, cu: 3 };
  var Q_AFTER = { squared: 2, cubed: 3 };

  /* A reader of the text of a unit into factors with the signs between them.  A factor
     is a run of letters (`word` is its place among those of the unit), a group in
     brackets, or the number one. */
  function UnitParser(text) {
    this.tokens = [];
    var index = 0;
    var spaced = false;
    while (index < text.length) {
      var match = Q_TOKEN.exec(text.slice(index));
      if (!match) { throw new Unread(); }
      index += match[0].length;
      if (match[1] !== undefined) {
        spaced = true;
        continue;
      }
      var power = match[3] !== undefined ? match[3] : match[4];
      var kind = match[2] !== undefined ? "word" : power !== undefined ? "power"
        : match[5] !== undefined ? "digits" : "sign";
      var found = kind === "word" ? match[2] : kind === "power" ? power
        : kind === "digits" ? match[5] : match[6];
      this.tokens.push({ kind: kind, text: found.replace(/ /g, ""), spaced: spaced });
      spaced = false;
    }
    this.at = 0;
    this.words = [];
    // Whether a factor follows, without a sign of division, one below a line.
    this.openQuotient = false;
  }

  UnitParser.prototype.peek = function () {
    return this.at < this.tokens.length ? this.tokens[this.at] : null;
  };

  function isSign(token, sign) {
    return token !== null && token.kind === "sign" && token.text === sign;
  }

  UnitParser.prototype.sequence = function (depth) {
    if (depth > Q_MAX_DEPTH) { throw new Unread(); }
    var items = [];
    var divided = false;
    var token = this.peek();
    while (token !== null && !isSign(token, ")")) {
      var divides = false;
      if (isSign(token, "/") || (token.kind === "word" && token.text.toLowerCase() === "per" &&
          this.at + 1 < this.tokens.length)) {
        this.at += 1;
        divides = true;
      } else if (token.kind === "sign" && "*.-".indexOf(token.text) >= 0) {
        if (!items.length) { throw new Unread(); }
        this.at += 1;
      }
      items.push({ divides: divides, factor: this.factor(depth) });
      this.openQuotient = this.openQuotient || (divided && !divides);
      divided = divided || divides;
      token = this.peek();
    }
    if (!items.length) { throw new Unread(); }
    return items;
  };

  UnitParser.prototype.factor = function (depth) {
    var token = this.peek();
    if (token === null) { throw new Unread(); }
    var before = 1;
    var following = this.at + 1 < this.tokens.length ? this.tokens[this.at + 1] : null;
    if (token.kind === "word" && own(Q_BEFORE, token.text.toLowerCase()) !== undefined &&
        following !== null && following.kind === "word") {
      before = Q_BEFORE[token.text.toLowerCase()];
      this.at += 1;
      token = following;
    }
    this.at += 1;
    var found;
    if (isSign(token, "(")) {
      found = { word: null, group: this.sequence(depth + 1), power: 1 };
      if (!isSign(this.peek(), ")")) { throw new Unread(); }
      this.at += 1;
    } else if (token.kind === "word") {
      this.words.push(token.text);
      found = { word: this.words.length - 1, group: null, power: 1 };
    } else if (token.kind === "digits" && token.text === "1") {
      found = { word: null, group: null, power: 1 };
    } else {
      throw new Unread();
    }
    var after = this.peek();
    if (after !== null && (after.kind === "power" ||
        (after.kind === "digits" && !after.spaced && found.word !== null))) {
      found.power = parseInt(after.text, 10);
      this.at += 1;
    } else if (after !== null && after.kind === "word" &&
        own(Q_AFTER, after.text.toLowerCase()) !== undefined) {
      found.power = Q_AFTER[after.text.toLowerCase()];
      this.at += 1;
    }
    if (Math.abs(found.power) > 9) { throw new Unread(); }
    found.power *= before;
    return found;
  };

  /* The size and the dimension of a sequence of factors, read in one way. */
  function unitValue(items, words, allBelow) {
    var factor = 1;
    var powers = [0, 0, 0, 0, 0, 0];
    var below = false;
    items.forEach(function (entry) {
      var item = entry.factor;
      var parts = [];
      below = below || entry.divides;
      if (item.group !== null) {
        var inner = unitValue(item.group, words, allBelow);
        parts.push({ size: inner.factor, dimension: inner.dimension, power: item.power });
      } else if (item.word !== null) {
        var units = words[item.word];
        units.forEach(function (unit, place) {
          parts.push({ size: unit.factor, dimension: unit.dimension,
            power: place === units.length - 1 ? item.power : 1 });
        });
      }
      var sign = entry.divides || (allBelow && below) ? -1 : 1;
      parts.forEach(function (part) {
        factor *= Math.pow(part.size, sign * part.power);
        for (var index = 0; index < 6; index += 1) {
          powers[index] += sign * part.power * part.dimension[index];
        }
      });
    });
    return { factor: factor, dimension: powers };
  }

  function sameDimension(one, other) {
    for (var index = 0; index < 6; index += 1) {
      if (one[index] !== other[index]) { return false; }
    }
    return true;
  }

  /* The readings of the text of a unit, the standard one first: its size in SI units,
     its dimension, and whether it is a temperature level. */
  function unitReadings(text) {
    var parser = new UnitParser(text);
    var items = parser.sequence(0);
    if (parser.peek() !== null) { throw new Unread(); }
    var choices = parser.words.map(function (word) { return wordReadings(word); });
    var lone = items;
    while (lone.length === 1 && !lone[0].divides && lone[0].factor.group &&
        lone[0].factor.power === 1) {
      lone = lone[0].factor.group;  // brackets around the whole unit, as in 25.0 [degC]
    }
    var alone = lone.length === 1 && !lone[0].divides && lone[0].factor.word !== null;
    var flags = parser.openQuotient ? [false, true] : [false];
    var sizes = choices.map(function (choice) { return choice.length; }).concat([flags.length]);
    var at = sizes.map(function () { return 0; });
    var found = [];
    for (var count = 0; count < 64; count += 1) {
      var words = choices.map(function (choice, place) { return choice[at[place]]; });
      var value = unitValue(items, words, flags[at[at.length - 1]]);
      // The degree Celsius, standing alone.
      var level = alone && lone[0].factor.power === 1 && words[0].length === 1 &&
        words[0][0].level;
      var reading = unitRead(value.factor, value.dimension, Boolean(level));
      var seen = found.some(function (other) {
        return other.factor === reading.factor && other.level === reading.level &&
          sameDimension(other.dimension, reading.dimension);
      });
      if (!seen) { found.push(reading); }
      // The next way: the last choice turns fastest.
      var place = at.length - 1;
      while (place >= 0) {
        at[place] += 1;
        if (at[place] < sizes[place]) { break; }
        at[place] = 0;
        place -= 1;
      }
      if (place < 0) { break; }
    }
    return found;
  }

  var Q_LEADING_WORDS = /^(?:.*[^0-9A-Za-z_])?(?:is|are|equals)(?![0-9A-Za-z_])\s*:?\s*/i;
  var Q_LEADING_QUALIFIER =
    /^\s*(?:approximately|approx\.?|about|roughly|around|exactly|precisely)\s+/i;
  var Q_SEVERAL = /=[^=]*[;,]\s*[A-Za-z_][0-9A-Za-z_']*\s*=/;
  /* A remark in words after the quantity: "12.5 m/s, directed downward". */
  var Q_CLAUSE = /\s*[;,]\s+(?=[^0-9])/;

  function tidy(text) {
    return text.trim().replace(/\.+$/, "").trim();
  }

  /* The text without a closing remark in brackets, or null when it has none. */
  function withoutLastBracket(text) {
    if (text.charAt(text.length - 1) !== ")") { return null; }
    var depth = 0;
    for (var index = text.length - 1; index >= 0; index -= 1) {
      if (text.charAt(index) === ")") {
        depth += 1;
      } else if (text.charAt(index) === "(") {
        depth -= 1;
        if (depth === 0) { return text.slice(0, index).trim() || null; }
      }
    }
    return null;
  }

  /* The texts to try for one quantity, the most literal first. */
  function quantityAttempts(text) {
    var found = [];
    function add(candidate) {
      candidate = tidy(candidate || "");
      if (candidate && found.indexOf(candidate) < 0) { found.push(candidate); }
    }
    function afterLastEquals(piece) {
      return piece.slice(piece.lastIndexOf("=") + 1);
    }
    var pieces = text.split("\u2248");
    var sides = [afterLastEquals(pieces[0])];
    if (pieces.length > 1) { sides.push(afterLastEquals(pieces[pieces.length - 1])); }
    sides.forEach(function (side) {
      var starts = [
        side,
        side.replace(Q_LEADING_WORDS, ""),
        side.replace(Q_LEADING_QUALIFIER, ""),
        side.replace(Q_LEADING_WORDS, "").replace(Q_LEADING_QUALIFIER, "")
      ];
      starts.forEach(function (start, place) {
        if (starts.indexOf(start) !== place) { return; }
        add(start);
        add(withoutLastBracket(tidy(start)));
        var clause = Q_CLAUSE.exec(start);
        add(clause ? start.slice(0, clause.index) : start);
      });
    });
    return found;
  }

  /* A text as a number with a unit or alone, in every way of reading its number. */
  function quantityOne(attempt) {
    var found = [];
    quantityNumbers(attempt).forEach(function (one) {
      try {
        found.push({ number: one.number, unit: one.rest,
          readings: one.rest ? unitReadings(one.rest) : [] });
      } catch (problem) {
        if (!(problem instanceof Unread)) { throw problem; }
      }
    });
    if (!found.length) { throw new Unread(); }
    return found;
  }

  /* An answer as a number and a unit, in every way of reading its number: for each the
     number, the text of the unit (empty when there is none) and the readings of the
     unit.  The usual reading of the number comes first, and the one with a decimal
     comma after it. */
  function readQuantity(raw) {
    var text = quantityNormal(raw);
    if (Q_SEVERAL.test(text)) { throw new Unread(); }
    var attempts = quantityAttempts(text);
    var bare = null;
    function hasUnit(one) {
      return Boolean(one.unit);
    }
    for (var index = 0; index < attempts.length; index += 1) {
      var found;
      try {
        found = quantityOne(attempts[index]);
      } catch (problem) {
        if (problem instanceof Unread) { continue; }
        throw problem;
      }
      var withUnit = found.filter(hasUnit);
      if (withUnit.length) { return withUnit; }
      bare = bare || found;
    }
    if (bare) { return bare; }
    throw new Unread();
  }

  /* Whether a number that is not within the tolerance is right as far as its figures go.
     It shows fewer figures than were asked for, and the right answer is less than one
     unit of its last place away.  A temperature on the other scale, such as 298 K for
     25.3 degrees Celsius, is in that position even with three figures.  A number whose
     last place is larger than the right answer itself tells nothing about its figures:
     it must be the right answer rounded to that place.  `size` is the right answer as
     a number on the scale of the answer, and `grain` is explained below. */
  function asFarAsItGoes(number, reading, wanted, size, gap, grain) {
    if (number.figures >= QUANTITY.figures && reading.level === wanted.level) { return false; }
    var last = number.last * reading.factor;
    return gap < last - grain && (last <= size + grain || 2 * gap <= last + grain);
  }

  var Q_RANK = { equal: 0, too_few_figures: 1, different: 2, wrong_unit: 3, no_unit: 4 };

  /* One reading of an answer against the right answer: equal, too_few_figures (right
     as far as its figures go), different, wrong_unit or no_unit.  `wanted` is the unit
     of the right answer, and `right` its value in SI units, without the offset of a
     temperature level. */
  function quantityRelation(read, wanted, right) {
    if (!read.unit) { return "no_unit"; }
    var fitting = read.readings.filter(function (reading) {
      return sameDimension(reading.dimension, wanted.dimension);
    });
    if (!fitting.length && read.unit === "C" &&
        sameDimension(wanted.dimension, QUANTITY.units["\u00b0C"].dimension)) {
      // A bare C where a temperature is asked for: the degree Celsius without its sign.
      fitting = [unitRead(1, wanted.dimension, true)];
    }
    if (!fitting.length) { return "wrong_unit"; }
    var allowed = QUANTITY.tolerance * Math.abs(right);
    var best = "different";
    fitting.forEach(function (reading) {
      var given = read.number.value * reading.factor;
      if (!isFinite(given)) { return; }
      // By how much the zero of the answer's scale lies below that of the right answer's:
      // kelvins against degrees Celsius.
      var shift = (reading.level ? QUANTITY.offset : 0) - (wanted.level ? QUANTITY.offset : 0);
      // The checker of the guide computes exactly, and the page in floating point.  So
      // that a value exactly on a limit falls on the same side here as there, a limit is
      // taken with the grain of the numbers that are compared.
      var grain = 1e-13 * (Math.abs(given) + Math.abs(right) + Math.abs(shift));
      var gap = Math.abs(given - right + shift);
      var relation = gap <= allowed + grain ? "equal"
        : asFarAsItGoes(read.number, reading, wanted, Math.abs(right - shift), gap, grain)
          ? "too_few_figures" : "different";
      if (Q_RANK[relation] < Q_RANK[best]) { best = relation; }
    });
    return best;
  }

  /* The outcome of an answer to a question that asks for a number with a unit: equal,
     too_few_figures, different, wrong_unit, no_unit or empty.  `data` holds the right
     answer: its value, and its unit in the plain form.  Where the number has two
     readings, such as 1,234, the better outcome of the two counts. */
  function quantity(text, data) {
    var typed = String(text).replace(/^\s*answer\s*:/i, "").trim();
    if (!typed) { return { result: "empty" }; }
    var wanted = unitReadings(quantityNormal(data.unit))[0];
    var right = data.value * wanted.factor;
    var best = null;
    readQuantity(typed).forEach(function (read) {
      var relation = quantityRelation(read, wanted, right);
      if (best === null || Q_RANK[relation] < Q_RANK[best]) { best = relation; }
    });
    return { result: best };
  }

  /* Return the outcome of an answer: equal, approx, undefined, different, count
     (with the number of values asked for), separate, unread or empty; and for a
     number with a unit also too_few_figures, wrong_unit and no_unit.  `noBase` is the
     number of a log3(9) that was read as log(3) times 9. */
  function check(text, data) {
    try {
      if (data.kind === "quantity") { return quantity(text, data); }
      if (String(text).trim().length > LONGEST) { throw new Unread(); }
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

  /* What the page "Check an answer" takes from this script: its script (verify.js) reads
     formulas and units with these, and computes with its own code. */
  var PARTS = { Unread: Unread, normal: normal, tokenize: tokenize, readings: readings,
    fraction: fraction, mixed: MIXED, splitTop: splitTop, readQuantity: readQuantity,
    sameDimension: sameDimension, quantity: QUANTITY };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { check: check, quantity: QUANTITY, parts: PARTS };
  }
  if (typeof document === "undefined") { return; }

  var SAID = {
    equal: "Right.",
    approx: "Close, but not exact. Give the exact value: a fraction, or with sqrt, pi or ln.",
    undefined: "Not quite: your answer has no value at some points where the right answer has one.",
    different: "Not right. Try again, or open the answers below.",
    too_few_figures: "Right as far as it goes: give three significant figures.",
    wrong_unit: "That unit does not fit what is asked for.",
    no_unit: "Give your number with its unit, for example 12.5 m/s.",
    separate: "Separate the values with commas.",
    forbidden: "Give the value itself, not an expression with sin, cos or another such function.",
    unread: "This could not be read. Write it in the form described under the box.",
    empty: "Write your answer first."
  };

  /* What is added to "Not right." when the answer has a logarithm written as log3(9): the
     checker, and so the box, reads that as log(3)*(9), also in 2^log3(9). */
  function aboutBase(base) {
    return " Your log" + base + "(\u2026) was read as log(" + base + ")*(\u2026). " +
      "Write log_" + base + "(\u2026) for a logarithm to base " + base + ".";
  }

  /* A box under a question: the answer is judged when the button is pressed, or the Enter
     key in the field.  The box is no form of HTML: Chrome looks through every form of a page
     when it opens it, and a practice page with 200 of them stood still for up to half a
     second, or for two to three seconds with the processor slowed four times.  Whatever
     goes wrong, the message of an earlier try does not stay. */
  function attach(box) {
    var data;
    try { data = JSON.parse(box.getAttribute("data-check")); } catch (problem) { return; }
    var input = box.querySelector("input");
    var said = box.querySelector(".try-result");
    function judge() {
      var found;
      try { found = check(input.value, data); } catch (problem) { found = { result: "unread" }; }
      said.textContent = found.result === "count"
        ? "Give " + found.count + (found.count === 1 ? " value." : " values, in the order asked for.")
        : SAID[found.result] +
          (found.result === "different" && found.noBase ? aboutBase(found.noBase) : "");
      said.className = "try-result" + (found.result === "equal" ? " try-right"
        : found.result === "different" || found.result === "wrong_unit" ? " try-wrong" : "");
    }
    box.querySelector("button").addEventListener("click", judge);
    input.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" || event.isComposing) { return; }
      event.preventDefault();
      judge();
    });
    box.hidden = false;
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

  Array.prototype.forEach.call(document.querySelectorAll(".try[data-check]"), attach);
  Array.prototype.forEach.call(document.querySelectorAll("[data-practice]"), practise);
  if (typeof MOSTLYRIGHT_VERIFY === "function") {
    var calculator = MOSTLYRIGHT_VERIFY(PARTS);
    if (typeof MOSTLYRIGHT_PREPARE === "function") { MOSTLYRIGHT_PREPARE(calculator); }
  }
})();
