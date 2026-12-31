/* The page "Check an answer": does an answer agree with what it answers?

   The reader chooses what to check and types two things: a function and a derivative
   that someone gave for it, a function and an antiderivative, an equation and a value,
   two expressions, or two numbers with their units.  The script compares them by
   computation.  It asks no AI model, and nothing leaves the page.

   The texts are read by the reader of check.js, which hands its parts to this script.
   A formula is then computed at many points.  Every computed value carries a bound of
   its own error, which grows with each step of the computation, so the script knows how
   far a value can be trusted.  A derivative is not approximated: it is computed with
   the rules of differentiation, at the same points.

   There are three results.  "differs": at one point the two values lie further apart
   than their errors can explain; the point and the values are shown.  "none": no
   difference was found at any point, which is strong evidence and no proof.  "cannot":
   the script could not compute enough points to say either.  It never guesses: a formula
   that can be read in two ways, such as 1/2x, e^2x, log x, tan^(-1) x or log3(x), is
   compared in both, and where the results differ the page says so and gives no verdict.
   A reading that few would mean, such as x^(2y) for x^2y or 2e - 1 for 2e-1, is looked at
   only where no other brings the two together, and then the page says the same.

   Under Node the file exports a function that takes the parts of check.js and returns
   `verify` and `say`, for the tests of the guide. */
var MOSTLYRIGHT_VERIFY = (function () {
  "use strict";

  /* The rounding of one step of arithmetic, as a part of its result. */
  var U = Math.pow(2, -53);
  var TINY = Number.MIN_VALUE;
  /* Whole numbers up to here are computed exactly. */
  var WHOLE = Math.pow(2, 53);
  /* A function of the browser is taken to be right within this many times U of its value. */
  var FN = 16;
  /* Two values differ when they lie further apart than this many times their bounds. */
  var SAFE = 16;
  /* Two values agree when their bounds are this small: as a part of the values, or alone.
     The values of an equation can agree in a third way (`relate`). */
  var FINE = 1e-12;
  var SMALL = 1e-12;
  /* A bound that is smaller still, and not 0, belongs to a value that is too small for the
     computer.  It holds e^(-1000) as 0, so nothing is known of such a value. */
  var LEAST = 1e-290;
  /* Two numbers of up to this many figures that differ are told apart for certain; of
     longer ones the page says that it cannot compare them. */
  var LONG = 13;
  /* The longest text and the largest formula that are read. */
  var LIMIT = 300;
  var NODES = 400;
  /* "none" needs this many points that agree, and this many of them away from the
     round numbers, where formulas that differ may happen to meet. */
  var ENOUGH = 8;
  var ODD = 3;
  var LETTERS = 6;
  var VALUES = 6;
  /* A text that can be read in more ways than this is refused, and an equation whose two
     sides together can be read in more than twice as many. */
  var WAYS = 32;

  /* ------------------------------------------------------------------------
     A value with the bound of its error: the true value lies within e of v.
     NONE is "no value here" (a root of a negative number, a division by zero);
     VAGUE is "cannot tell here" (the bound is too wide to say which holds).
     ------------------------------------------------------------------------ */
  function T(v, e) { return { v: v, e: e }; }
  var NONE = T(NaN, 0);
  var VAGUE = T(NaN, Infinity);
  var ZERO = T(0, 0);
  var ONE = T(1, 0);

  function isNone(a) { return a.v !== a.v && a.e === 0; }
  function isVague(a) { return a.e === Infinity; }
  function ok(a) { return a.v === a.v && a.e !== Infinity; }
  /* What two parts make of a whole when one of them is not a value, or null. */
  function worst(a, b) {
    if (isNone(a) || (b && isNone(b))) { return NONE; }
    if (isVague(a) || (b && isVague(b))) { return VAGUE; }
    return null;
  }
  function made(v, e) { return isFinite(v) && isFinite(e) ? T(v, e) : VAGUE; }
  function exact(v) { return T(v, 0); }
  function near(v) { return T(v, U * Math.abs(v)); }
  function whole(a) { return a.e === 0 && Math.floor(a.v) === a.v && Math.abs(a.v) <= WHOLE; }
  function nothing(a) { return a.v === 0 && a.e === 0; }

  function neg(a) { return ok(a) ? T(-a.v, a.e) : a; }
  function add(a, b) {
    var w = worst(a, b);
    if (w) { return w; }
    var v = a.v + b.v;
    if (whole(a) && whole(b) && Math.abs(v) <= WHOLE) { return exact(v); }
    return made(v, a.e + b.e + U * Math.abs(v));
  }
  function sub(a, b) { return add(a, neg(b)); }
  function mul(a, b) {
    var w = worst(a, b);
    if (w) { return w; }
    if (nothing(a) || nothing(b)) { return ZERO; }
    var v = a.v * b.v;
    if (whole(a) && whole(b) && Math.abs(v) <= WHOLE) { return exact(v); }
    return made(v, Math.abs(a.v) * b.e + Math.abs(b.v) * a.e + a.e * b.e + U * Math.abs(v) + TINY);
  }
  function div(a, b) {
    var w = worst(a, b);
    if (w) { return w; }
    if (nothing(b)) { return NONE; }
    if (Math.abs(b.v) <= b.e) { return VAGUE; }
    if (nothing(a)) { return ZERO; }
    var v = a.v / b.v;
    if (whole(a) && whole(b) && Math.floor(v) === v && v * b.v === a.v) { return exact(v); }
    return made(v, (a.e + Math.abs(v) * b.e) / (Math.abs(b.v) - b.e) + U * Math.abs(v) + TINY);
  }

  /* A function that rises or falls all the way over the interval of `a`: the bound is
     the larger of what its slope gives and of how far it moves to the ends. */
  function mono(f, slope, a) {
    var v = f(a.v);
    var moved = 0;
    if (a.e !== 0) {
      moved = Math.max(slope * a.e, Math.abs(f(a.v - a.e) - v), Math.abs(f(a.v + a.e) - v));
    }
    return made(v, moved * 1.0625 + FN * U * Math.abs(v) + TINY);
  }

  var F = {
    sqrt: function (a) {
      if (!ok(a)) { return a; }
      if (a.v + a.e < 0) { return NONE; }
      if (nothing(a)) { return ZERO; }
      if (a.v - a.e < 0) { return VAGUE; }
      var root = Math.sqrt(a.v);
      if (whole(a) && Math.floor(root) === root && root * root === a.v) { return exact(root); }
      return mono(Math.sqrt, 0.5 / root, a);
    },
    cbrt: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      var v = Math.cbrt(a.v);
      var round = Math.round(v);
      if (whole(a) && round * round * round === a.v) { return exact(round); }
      if (Math.abs(a.v) <= a.e) {
        return made(v, Math.cbrt(Math.abs(a.v) + a.e) + Math.abs(v) + TINY);
      }
      return mono(Math.cbrt, 1 / (3 * v * v), a);
    },
    exp: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ONE; }
      return mono(Math.exp, Math.exp(a.v), a);
    },
    ln: function (a) {
      if (!ok(a)) { return a; }
      if (a.v + a.e <= 0) { return NONE; }
      if (a.v - a.e <= 0) { return VAGUE; }
      if (a.v === 1 && a.e === 0) { return ZERO; }
      return mono(Math.log, 1 / a.v, a);
    },
    /* A sine or a cosine moves no further than its argument does. */
    sin: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      var v = Math.sin(a.v);
      return made(v, a.e + 2 * U * Math.abs(a.v) + FN * U * Math.abs(v) + TINY);
    },
    cos: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ONE; }
      var v = Math.cos(a.v);
      return made(v, a.e + 2 * U * Math.abs(a.v) + FN * U * Math.abs(v) + TINY);
    },
    asin: function (a) {
      if (!ok(a)) { return a; }
      if (Math.abs(a.v) - a.e > 1) { return NONE; }
      if (Math.abs(a.v) + a.e > 1) { return VAGUE; }
      if (nothing(a)) { return ZERO; }
      return mono(Math.asin, 1 / Math.sqrt(1 - a.v * a.v), a);
    },
    acos: function (a) {
      if (!ok(a)) { return a; }
      if (Math.abs(a.v) - a.e > 1) { return NONE; }
      if (Math.abs(a.v) + a.e > 1) { return VAGUE; }
      if (a.v === 1 && a.e === 0) { return ZERO; }
      return mono(Math.acos, 1 / Math.sqrt(1 - a.v * a.v), a);
    },
    atan: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      return mono(Math.atan, 1 / (1 + a.v * a.v), a);
    },
    sinh: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      return mono(Math.sinh, Math.cosh(a.v), a);
    },
    cosh: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ONE; }
      var v = Math.cosh(a.v);
      return made(v, Math.sinh(Math.abs(a.v) + a.e) * a.e * 1.0625 + FN * U * Math.abs(v) + TINY);
    },
    tanh: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      var c = Math.cosh(a.v);
      return mono(Math.tanh, 1 / (c * c), a);
    },
    asinh: function (a) {
      if (!ok(a)) { return a; }
      if (nothing(a)) { return ZERO; }
      return mono(Math.asinh, 1 / Math.sqrt(a.v * a.v + 1), a);
    },
    acosh: function (a) {
      if (!ok(a)) { return a; }
      if (a.v + a.e < 1) { return NONE; }
      if (a.v === 1 && a.e === 0) { return ZERO; }
      if (a.v - a.e < 1) { return VAGUE; }
      return mono(Math.acosh, 1 / Math.sqrt(a.v * a.v - 1), a);
    },
    atanh: function (a) {
      if (!ok(a)) { return a; }
      if (Math.abs(a.v) - a.e >= 1) { return NONE; }
      if (Math.abs(a.v) + a.e >= 1) { return VAGUE; }
      if (nothing(a)) { return ZERO; }
      return mono(Math.atanh, 1 / (1 - a.v * a.v), a);
    },
    abs: function (a) { return ok(a) ? T(Math.abs(a.v), a.e) : a; }
  };

  /* v to a whole power n >= 0, by squaring: exact for whole numbers while they are small. */
  function times(v, n) {
    var out = 1;
    var base = v;
    while (n > 0) {
      if (n % 2 === 1) { out *= base; }
      n = Math.floor(n / 2);
      if (n > 0) { base *= base; }
    }
    return out;
  }

  function wholePower(a, n) {
    if (n === 0) { return ONE; }
    if (nothing(a)) { return n > 0 ? ZERO : NONE; }
    var size = Math.abs(a.v);
    var up = Math.abs(n);
    if (size <= a.e) {
      if (n < 0) { return VAGUE; }
      return made(times(a.v, n), 2 * times(size + a.e, n) * (1 + 64 * U) + TINY);
    }
    var v = times(a.v, up);
    if (whole(a) && n > 0 && Math.abs(v) <= WHOLE) { return exact(v); }
    if (n < 0) { v = 1 / v; }
    var rate = a.e / (size - a.e);
    return made(v, Math.abs(v) * (Math.expm1(up * Math.log1p(rate)) + 2 * FN * U) + TINY);
  }

  /* A power.  A negative number has one when the exponent is a whole number or a fraction
     with an odd bottom, as in the checker of the guide: (-8)^(1/3) is -2, and (-8)^(1/2)
     has no value.  `odd` tells it of the exponent as it was written: null when it is no
     such fraction, and else whether its top is odd, so that the power is negative. */
  function power(a, b, odd) {
    var w = worst(a, b);
    if (w) { return w; }
    if (b.e === 0 && Math.floor(b.v) === b.v && Math.abs(b.v) <= 1024) {
      return wholePower(a, b.v);
    }
    if (a.v - a.e > 0) {
      var turn = mul(b, F.ln(a));
      if (!ok(turn)) { return turn; }
      var v = Math.pow(a.v, b.v);
      return made(v, Math.abs(v) * (Math.expm1(turn.e) + 2 * FN * U) + TINY);
    }
    if (nothing(a)) {
      if (b.v - b.e > 0) { return ZERO; }
      return b.v + b.e <= 0 ? NONE : VAGUE;
    }
    if (a.v + a.e < 0) {
      if (odd !== null) {
        var size = power(neg(a), b, null);
        return odd ? neg(size) : size;
      }
      return Math.ceil(b.v - b.e) <= Math.floor(b.v + b.e) ? VAGUE : NONE;
    }
    return VAGUE;
  }

  /* ------------------------------------------------------------------------
     A value x with its derivative d, both with their bounds.  The rules of
     differentiation are applied at the point, step by step with the value.
     ------------------------------------------------------------------------ */
  function D(x, d) { return { x: x, d: d }; }
  var D_ONE = D(ONE, ZERO);
  var TWO = exact(2);
  var THREE = exact(3);

  function dadd(a, b) { return D(add(a.x, b.x), add(a.d, b.d)); }
  function dsub(a, b) { return D(sub(a.x, b.x), sub(a.d, b.d)); }
  function dmul(a, b) { return D(mul(a.x, b.x), add(mul(a.d, b.x), mul(a.x, b.d))); }
  function ddiv(a, b) {
    var x = div(a.x, b.x);
    return D(x, div(sub(a.d, mul(x, b.d)), b.x));
  }
  function square(a) { return mul(a, a); }

  var DF = {
    sqrt: function (a) {
      var x = F.sqrt(a.x);
      return D(x, div(a.d, mul(TWO, x)));
    },
    cbrt: function (a) {
      var x = F.cbrt(a.x);
      return D(x, div(a.d, mul(THREE, square(x))));
    },
    exp: function (a) {
      var x = F.exp(a.x);
      return D(x, mul(x, a.d));
    },
    ln: function (a) { return D(F.ln(a.x), div(a.d, a.x)); },
    sin: function (a) { return D(F.sin(a.x), mul(F.cos(a.x), a.d)); },
    cos: function (a) { return D(F.cos(a.x), neg(mul(F.sin(a.x), a.d))); },
    tan: function (a) { return ddiv(DF.sin(a), DF.cos(a)); },
    sec: function (a) { return ddiv(D_ONE, DF.cos(a)); },
    csc: function (a) { return ddiv(D_ONE, DF.sin(a)); },
    cot: function (a) { return ddiv(DF.cos(a), DF.sin(a)); },
    asin: function (a) {
      return D(F.asin(a.x), div(a.d, F.sqrt(sub(ONE, square(a.x)))));
    },
    acos: function (a) {
      return D(F.acos(a.x), neg(div(a.d, F.sqrt(sub(ONE, square(a.x))))));
    },
    atan: function (a) { return D(F.atan(a.x), div(a.d, add(ONE, square(a.x)))); },
    sinh: function (a) { return D(F.sinh(a.x), mul(F.cosh(a.x), a.d)); },
    cosh: function (a) { return D(F.cosh(a.x), mul(F.sinh(a.x), a.d)); },
    tanh: function (a) { return D(F.tanh(a.x), div(a.d, square(F.cosh(a.x)))); },
    sech: function (a) { return ddiv(D_ONE, DF.cosh(a)); },
    csch: function (a) { return ddiv(D_ONE, DF.sinh(a)); },
    coth: function (a) { return ddiv(DF.cosh(a), DF.sinh(a)); },
    asinh: function (a) {
      return D(F.asinh(a.x), div(a.d, F.sqrt(add(square(a.x), ONE))));
    },
    acosh: function (a) {
      return D(F.acosh(a.x), div(a.d, F.sqrt(sub(square(a.x), ONE))));
    },
    atanh: function (a) { return D(F.atanh(a.x), div(a.d, sub(ONE, square(a.x)))); },
    asec: function (a) { return DF.acos(ddiv(D_ONE, a)); },
    acsc: function (a) { return DF.asin(ddiv(D_ONE, a)); },
    abs: function (a) {
      var x = F.abs(a.x);
      if (!ok(a.x)) { return D(x, x); }
      if (Math.abs(a.x.v) > a.x.e) { return D(x, a.x.v > 0 ? a.d : neg(a.d)); }
      return D(x, nothing(a.x) ? NONE : VAGUE);
    },
    log10: function (a) { return ddiv(DF.ln(a), D(near(Math.LN10), ZERO)); },
    log2: function (a) { return ddiv(DF.ln(a), D(near(Math.LN2), ZERO)); }
  };

  /* A power.  `moves` says whether the exponent depends on the variable.  When it does not,
     the derivative has an exponent that is one less: its top is odd when this one is even. */
  function dpower(a, b, moves, odd) {
    var x = power(a.x, b.x, odd);
    if (!moves) {
      if (nothing(b.x)) { return D(x, ZERO); }
      return D(x, mul(mul(b.x, power(a.x, sub(b.x, ONE), odd === null ? null : !odd)), a.d));
    }
    if (ok(a.x) && a.x.v - a.x.e > 0) {
      return D(x, mul(x, add(mul(b.d, F.ln(a.x)), div(mul(b.x, a.d), a.x))));
    }
    return D(x, ok(a.x) && a.x.v + a.x.e < 0 ? NONE : VAGUE);
  }

  /* Whether a decimal number as it is written is the number that the computer holds. */
  function isExactDecimal(text, v) {
    var digits = text.replace(".", "").replace(/^0+/, "");
    if (digits.length > 15 || parseFloat(text) !== v) { return false; }
    var point = text.indexOf(".");
    var places = point < 0 ? 0 : text.length - point - 1;
    if (places === 0) { return true; }
    // m / 10^places is a fraction of a power of two when 5^places divides m.
    return parseInt(digits || "0", 10) % Math.pow(5, places) === 0;
  }

  function literal(node) {
    var v = node.value;
    if (v === Math.PI || v === Math.E) { return near(v); }
    if (node.text === undefined) { return exact(v); }
    if (isExactDecimal(node.text, v)) { return exact(v); }
    // A power of ten was applied, as in 2e3.
    var digits = node.text.replace(".", "").replace(/^0+/, "");
    if (digits.length <= 15 && Math.floor(v) === v && Math.abs(v) <= WHOLE) { return exact(v); }
    return near(v);
  }

  /* Say of every part of a formula whether it depends on the variable. */
  function mark(node, name) {
    var moves;
    if (node.op === "var") {
      moves = node.name === name;
    } else if (node.op === "num") {
      moves = false;
    } else {
      moves = mark(node.a, name);
      if (node.b) { moves = mark(node.b, name) || moves; }
    }
    node.moves = moves;
    return moves;
  }

  /* Write at every power what `power` must know of its exponent. */
  function exponents(node, parts) {
    if (!node) { return; }
    if (node.op === "^") {
      var exact = parts.fraction(node.b);
      node.odd = exact && exact[1] % 2 === 1 ? exact[0] % 2 !== 0 : null;
    }
    exponents(node.a, parts);
    exponents(node.b, parts);
  }

  function run(node, env, log10) {
    var out;
    switch (node.op) {
      case "num": return D(literal(node), ZERO);
      case "var": return env[node.name];
      case "neg":
        out = run(node.a, env, log10);
        out = D(neg(out.x), neg(out.d));
        break;
      case "+": out = dadd(run(node.a, env, log10), run(node.b, env, log10)); break;
      case "-": out = dsub(run(node.a, env, log10), run(node.b, env, log10)); break;
      case "*": out = dmul(run(node.a, env, log10), run(node.b, env, log10)); break;
      case "/": out = ddiv(run(node.a, env, log10), run(node.b, env, log10)); break;
      case "^":
        out = dpower(run(node.a, env, log10), run(node.b, env, log10), node.b.moves, node.odd);
        break;
      default:
        out = DF[node.name === "log" ? (log10 ? "log10" : "ln") : node.name](
          run(node.a, env, log10));
    }
    if (!ok(out.x)) { return D(out.x, out.x); }
    return node.moves ? out : D(out.x, ZERO);
  }

  /* ------------------------------------------------------------------------
     Two values at one point.  When the terms of a side cancel, as in e^(2x) - 5e^x + 6 = 0
     at ln(2), the side is far smaller than what it is made of, and its bound is never a small
     part of it.  Such sides agree when they are no further apart than their bounds, and a
     change of the unknown by one part in 10^12 would move them further than that: `moved`
     gives how far.  A value that fits in this way is right to about 12 figures.
     ------------------------------------------------------------------------ */
  function relate(a, b, moved) {
    if (isVague(a) || isVague(b)) { return "vague"; }
    if (isNone(a) && isNone(b)) { return "neither"; }
    if (isNone(a)) { return "second"; }
    if (isNone(b)) { return "first"; }
    var gap = Math.abs(a.v - b.v);
    var apart = a.e + b.e;
    var bound = SAFE * apart;
    if (gap > bound) { return "differ"; }
    var size = Math.max(Math.abs(a.v), Math.abs(b.v));
    if (bound <= FINE * size || (bound <= SMALL && bound >= LEAST)) { return "same"; }
    return moved && gap <= apart && apart <= moved() ? "same" : "vague";
  }

  /* ------------------------------------------------------------------------
     The points.  The variable takes round numbers first, so that a difference is
     shown at a point that is easy to check by hand, and then numbers that are not
     round.  Every point is a short decimal: what is shown is what was computed.
     ------------------------------------------------------------------------ */
  var NICE = [2, 3, 0.5, -1, -2, 5, 0.25, 1.5, -0.5, 4, 0.75, -3, 10, 0.1, 7, -0.25, 1, 0,
    -5, 6, 0.2, -1.5, 8, 2.5, -4, 0.3, 9, -0.75, 20, -10, 100, 0.01, -0.1, 50, 0.9, -0.9,
    1.1, 30, 0.05, -20];
  /* The first values of the other letters: at no point do two letters share a value. */
  var BESIDE = [[3, 5, 2, 4, 7, 1.5, 6, 0.5], [5, 2, 3, 0.5, 1.5, 7, 4, 6]];

  function stream(seed) {
    var state = seed >>> 0;
    return function () {
      state = (state + 0x6D2B79F5) >>> 0;
      var t = Math.imul(state ^ (state >>> 15), 1 | state);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function rounded(value, places) {
    var ten = Math.pow(10, places);
    return Math.round(value * ten) / ten;
  }
  var ODDS = (function () {
    var next = stream(977);
    var out = [];
    function some(count, low, high, places) {
      while (count > 0) {
        var v = rounded(low + (high - low) * next(), places);
        if (v !== 0 && NICE.indexOf(v) < 0 && out.indexOf(v) < 0) {
          out.push(v);
          count -= 1;
        }
      }
    }
    some(10, -1, 1, 2);
    some(12, -10, 10, 2);
    some(6, 1, 100, 1);
    some(8, -3, 3, 7);
    some(6, -50, 50, 5);
    return out;
  })();

  function pointValue(v) {
    return isExactDecimal(String(Math.abs(v)), Math.abs(v)) ? exact(v) : near(v);
  }

  /* The points for some letters, the first of which is the variable when there is one.
     Each point: the values of the letters as numbers, whether it is away from the round
     numbers, and the values as the computation takes them. */
  function places(letters, variable) {
    if (!letters.length) { return [{ values: [], odd: true, env: {} }]; }
    var streams = letters.map(function (letter, k) { return stream(1000 + k); });
    var out = [];
    for (var i = 0; i < NICE.length + ODDS.length; i += 1) {
      var point = { values: [], odd: i >= NICE.length, env: {} };
      for (var k = 0; k < letters.length; k += 1) {
        var v;
        if (k === 0) {
          v = i < NICE.length ? NICE[i] : ODDS[i - NICE.length];
        } else if (i < 8 && k <= 2) {
          v = BESIDE[k - 1][i];
        } else {
          v = rounded(0.3 + 5.7 * streams[k](), 2);
          if (i % 4 === 3) { v = -v; }
        }
        point.values.push(v);
        point.env[letters[k]] = D(pointValue(v), letters[k] === variable ? ONE : ZERO);
      }
      out.push(point);
    }
    return out;
  }

  /* ------------------------------------------------------------------------
     Reading.
     ------------------------------------------------------------------------ */
  function Problem(reason, detail) {
    this.reason = reason;
    this.detail = detail || {};
  }

  /* y = ..., f(x) = ..., f'(x) = ..., dy/dx = ...: what stands before the formula. */
  var LABEL = /^\s*\$?\s*(?:[A-Za-z]\s*(?:'|\u2032)*\s*(?:\(\s*[A-Za-z]\s*\))?|d\s*[A-Za-z]?\s*\/\s*d\s*[A-Za-z])\s*$/;

  function unlabelled(text, parts) {
    var sides = parts.splitTop(text, "=");
    return sides.length === 2 && LABEL.test(sides[0]) ? sides[1] : text;
  }

  function count(node) {
    return node ? 1 + count(node.a) + count(node.b) : 0;
  }
  function endless(node) {
    if (!node) { return false; }
    return (node.op === "num" && !isFinite(node.value)) || endless(node.a) || endless(node.b);
  }

  /* Why a text was not read: the first thing in it that the reader does not take.
     `unread` is what the reader itself said of it. */
  function diagnose(plain, names, constants, parts, unread) {
    if (plain.indexOf("=") >= 0) { return new Problem("equals"); }
    // Without the marks that the reader itself sets: at a mixed number, and in a root.
    var sign = /[^0-9A-Za-z+\-*\/^()[\]|_.\s]/.exec(
      plain.split(parts.mixed).join("").split("),(").join(")("));
    if (sign) { return new Problem("sign", { sign: sign[0] }); }
    var tokens;
    try {
      tokens = parts.tokenize(plain, false, true);
    } catch (problem) {
      return new Problem("form");
    }
    function strange(token) {
      var c = token.value;
      if (token.kind !== "name" || c.length !== 1) { return false; }
      if (names.indexOf(c) >= 0 || c === "e" || c === "E") { return false; }
      return !(constants && "CcKk".indexOf(c) >= 0);
    }
    // A run of letters with several that are not named is a word that the page does not
    // know, such as arccot or max.
    var words = plain.match(/[A-Za-z]{3,}/g) || [];
    for (var index = 0; index < words.length; index += 1) {
      var inside;
      try {
        inside = parts.tokenize(words[index], false, true).filter(strange);
      } catch (problem) {
        continue;
      }
      if (inside.length > 1) { return new Problem("word", { word: words[index].slice(0, 20) }); }
    }
    var unknown = [];
    tokens.filter(strange).forEach(function (token) {
      if (unknown.indexOf(token.value) < 0) { unknown.push(token.value); }
    });
    return unknown.length ? new Problem("letter", { letters: unknown })
      : new Problem(unread.reason || "form", { name: unread.name });
  }

  /* The readings of a formula: for each its tree, how it reads log, and how it takes what
     can be read in more than one way (check.js, `readings`). */
  function formula(raw, names, constants, parts, labelled) {
    var text = String(raw === undefined || raw === null ? "" : raw);
    if (text.length > LIMIT) { throw new Problem("long"); }
    var plain;
    var found;
    try {
      plain = parts.normal(labelled ? unlabelled(text, parts) : text);
      if (!plain) { throw new Problem("empty"); }
      found = parts.readings(plain, names, constants, true);
    } catch (problem) {
      if (problem instanceof parts.Unread) {
        throw plain === undefined ? new Problem("form")
          : diagnose(plain, names, constants, parts, problem);
      }
      if (problem instanceof RangeError) { throw new Problem("long"); }
      throw problem;
    }
    if (found.some(function (reading) { return count(reading.node) > NODES; })) {
      throw new Problem("long");
    }
    found = found.filter(function (reading) { return !endless(reading.node); });
    if (!found.length) { throw new Problem("infinity"); }
    if (found.length > WAYS) { throw new Problem("ways"); }
    // A number written with a power of ten, as 2e-1, is taken as that before it is taken as
    // 2 times e minus 1.
    var powered = found.filter(function (reading) { return hasPowerOfTen(reading.node); });
    var others = found.filter(function (reading) { return !hasPowerOfTen(reading.node); });
    // Where such a number is the whole text, few would mean the other.
    var alone = found.some(function (reading) { return isNumber(reading.node); });
    return powered.concat(others).map(function (reading) {
      exponents(reading.node, parts);
      return { node: reading.node, log10: reading.log10,
        far: reading.far || (alone && !isNumber(reading.node)),
        taken: reading.taken, met: reading.met };
    });
  }

  /* Whether a formula is one number, with a minus or without. */
  function isNumber(node) {
    return node.op === "num" || (node.op === "neg" && isNumber(node.a));
  }

  function hasPowerOfTen(node) {
    if (!node) { return false; }
    // The reader keeps the figures as they were typed and the value with its power of ten.
    if (node.op === "num" && node.text !== undefined && parseFloat(node.text) !== node.value) {
      return true;
    }
    return hasPowerOfTen(node.a) || hasPowerOfTen(node.b);
  }

  /* The letters that a box names: single letters, and not e, which is a number. */
  function lettersOf(raw) {
    var out = [];
    String(raw === undefined || raw === null ? "" : raw).split(/[\s,;]+/).forEach(function (piece) {
      if (!piece) { return; }
      if (piece === "e" || piece === "E") { throw new Problem("letter_e"); }
      if (!/^[A-Za-z]$/.test(piece)) { throw new Problem("letters", { text: piece.slice(0, 20) }); }
      if (out.indexOf(piece) < 0) { out.push(piece); }
    });
    return out;
  }

  function named(fields) {
    var variable = lettersOf(fields.variable);
    if (variable.length !== 1) { throw new Problem("variable"); }
    var others = lettersOf(fields.letters).filter(function (c) { return c !== variable[0]; });
    if (others.length + 1 > LETTERS) { throw new Problem("many"); }
    return { variable: variable[0], others: others, all: variable.concat(others) };
  }

  /* ------------------------------------------------------------------------
     A formula as text, in a form that the reader takes back: with every sign of
     multiplication and every bracket that the reading put there.
     ------------------------------------------------------------------------ */
  var SHOWN = { asin: "arcsin", acos: "arccos", atan: "arctan", asec: "arcsec", acsc: "arccsc" };
  /* The name of the inverse of a function, as the page writes it: arctan for tan. */
  function inverseOf(name) { return SHOWN["a" + name] || "a" + name; }

  /* A number as it was typed.  One with a power of ten is written as a product when it is
     very small or large, as 2*10^(-7): 2e-7 could be read as 2 times e minus 7. */
  function numeral(node) {
    if (parseFloat(node.text) === node.value) { return node.text; }
    return String(node.value).replace(/e\+?(-?\d+)$/, function (all, tens) {
      return "\u00b710^" + (tens.charAt(0) === "-" ? "(" + tens + ")" : tens);
    });
  }
  function isProduct(node) {
    return node.op === "*" || (node.op === "num" && node.text !== undefined &&
      numeral(node).indexOf("\u00b7") >= 0);
  }

  function show(node, log10) {
    function rank(n) {
      if (n.op === "+" || n.op === "-") { return 1; }
      if (isProduct(n) || n.op === "/") { return 2; }
      if (n.op === "neg") { return 3; }
      return n.op === "^" ? 4 : 5;
    }
    function inner(n, least) {
      var text = show(n, log10);
      return rank(n) < least ? "(" + text + ")" : text;
    }
    /* On the right of a sign, a minus keeps its brackets: a·(-b). */
    function right(n, least) {
      return n.op === "neg" ? "(" + show(n, log10) + ")" : inner(n, least);
    }
    switch (node.op) {
      case "num":
        if (node.value === Math.PI) { return "pi"; }
        if (node.value === Math.E) { return "e"; }
        return node.text === undefined ? "C" : numeral(node);
      case "var": return node.name;
      case "neg": return "-" + inner(node.a, 4);
      case "+": return inner(node.a, 1) + " + " + right(node.b, 1);
      case "-": return inner(node.a, 1) + " - " + right(node.b, 2);
      case "*":
        return (node.a.op === "/" ? "(" + show(node.a, log10) + ")" : inner(node.a, 2)) +
          "\u00b7" + right(node.b, 3);
      case "/": return inner(node.a, 2) + "/" + right(node.b, 3);
      case "^": return inner(node.a, 5) + "^" + inner(node.b, 5);
      default:
        return (node.name === "log" ? (log10 ? "log10" : "ln") : SHOWN[node.name] || node.name) +
          "(" + show(node.a, log10) + ")";
    }
  }

  /* ------------------------------------------------------------------------
     Numbers as text.
     ------------------------------------------------------------------------ */
  function written(v, figures) {
    if (v === 0) { return "0"; }
    var text = Math.abs(v).toPrecision(figures);
    var at = text.indexOf("e");
    var mantissa = at < 0 ? text : text.slice(0, at);
    var tens = at < 0 ? "" : text.slice(at + 1).replace("+", "").replace("-", "\u2212");
    if (mantissa.indexOf(".") >= 0) { mantissa = mantissa.replace(/0+$/, "").replace(/\.$/, ""); }
    return (v < 0 ? "\u2212" : "") + mantissa + (tens ? " \u00d7 10^" + tens : "");
  }

  /* How many figures of a value its bound leaves certain. */
  function sure(a) {
    if (a.e === 0) { return 15; }
    if (a.v === 0) { return 1; }
    return Math.max(1, Math.min(15, Math.floor(-Math.log10(a.e / Math.abs(a.v)))));
  }

  /* A value with as many figures as wanted and as are certain; "about" unless that is all of it. */
  function valueText(a, wanted) {
    // A value that its bound does not tell from zero is shown as zero.
    if (a.e > 0 && Math.abs(a.v) <= a.e) { return "about 0"; }
    var text = written(a.v, Math.max(1, Math.min(wanted, sure(a))));
    var plain = a.e <= 2 * U * Math.abs(a.v) + TINY && written(a.v, 15) === text;
    return plain ? text : "about " + text;
  }

  /* The figures that show a difference between two values. */
  function figuresFor(a, b) {
    var size = Math.max(Math.abs(a.v), Math.abs(b.v));
    var gap = Math.abs(a.v - b.v);
    if (!(size > 0) || !(gap > 0)) { return 6; }
    return Math.max(6, Math.ceil(-Math.log10(gap / size)) + 2);
  }

  function pointText(letters, values) {
    return letters.map(function (letter, k) {
      return letter + " = " + written(values[k], 15);
    }).join(", ");
  }

  /* ------------------------------------------------------------------------
     Comparing two formulas over the points, in every reading of each.
     ------------------------------------------------------------------------ */
  var RANK = { none: 0, differs: 1, cannot: 2 };

  function outcome(points, both) {
    var out = { same: 0, odd: 0, tried: points.length, differ: null, first: null, second: null };
    points.forEach(function (point) {
      var pair = both(point);
      var how = relate(pair[0], pair[1], pair[2]);
      if (how === "same") {
        out.same += 1;
        if (point.odd) { out.odd += 1; }
        if (!out.agreed) { out.agreed = { point: point, a: pair[0], b: pair[1] }; }
      } else if (how === "differ") {
        if (!out.differ) { out.differ = { point: point, a: pair[0], b: pair[1] }; }
      } else if (how === "first" || how === "second") {
        if (!out[how]) { out[how] = { point: point, value: how === "first" ? pair[0] : pair[1] }; }
      }
    });
    var single = points.length === 1;
    if (out.differ) {
      out.result = "differs";
    } else if (single ? out.same === 1 : out.same >= ENOUGH && out.odd >= ODD) {
      out.result = "none";
    } else {
      out.result = "cannot";
    }
    return out;
  }

  /* Whether two readings take one thing alike that a text leaves open, such as how log is
     meant; so they do when one of the texts has nothing of the kind. */
  function alikeIn(kind, a, b) {
    return !a.taken[kind] || !b.taken[kind] ||
      a.taken[kind].some(function (choice) { return b.taken[kind].indexOf(choice) >= 0; });
  }
  function together(a, b) {
    return Object.keys(a.taken).every(function (kind) { return alikeIn(kind, a, b); });
  }

  /* The outcomes over the readings of two texts, each computed when it is first asked for.
     Two kinds of pairs are far: one with a reading that few would mean, such as x^(2y) for
     x^2y, and one that takes the same thing in two ways, such as e^2x as e^(2x) in one text
     and as e^2*x in the other.  `valueA` and `valueB` compute a reading at a point, and
     `moved`, when it is given, what `relate` may ask of the two. */
  function outcomes(listA, listB, points, valueA, valueB, moved) {
    var usual = [];
    var far = [];
    listA.forEach(function (ra) {
      listB.forEach(function (rb) {
        var found = null;
        var strange = ra.far || rb.far || !together(ra, rb);
        (strange ? far : usual).push({ first: ra, get: function () {
          if (!found) {
            found = outcome(points, function (point) {
              return [valueA(ra, point, rb), valueB(rb, point, ra),
                moved && function () { return moved(ra, point, rb); }];
            });
            found.readings = [ra, rb];
            found.far = strange;
          }
          return found;
        } });
      });
    });
    return { usual: usual, far: far };
  }

  /* The best of these outcomes with one reading of the first text.  A far pair is looked at
     only when no other brings the two texts together. */
  function bestWith(first, all) {
    function having(pairs) {
      return pairs.filter(function (pair) { return pair.first === first; })
        .map(function (pair) { return pair.get(); });
    }
    function least(a, b) { return RANK[b.result] < RANK[a.result] ? b : a; }
    var usual = having(all.usual);
    var chosen = usual.length ? usual.reduce(least) : null;
    if (chosen && chosen.result === "none") { return chosen; }
    var strange = having(all.far);
    var other = strange.length ? strange.reduce(least) : null;
    return !chosen || (other && other.result === "none") ? other : chosen;
  }

  /* The best outcome of a first text with each of some others, all in one reading of the
     first: that in which most of them agree with it.  Of several such readings the first is
     taken, and one that needs no far pair before one that does.  `tables` holds the
     outcomes with each of the others.  Every outcome says whether another reading gives
     another result (`other`), and what makes the difference (`cause`). */
  function best(firsts, tables) {
    function score(row) {
      function part(test) { return row.filter(test).length; }
      return [part(function (one) { return one.result === "none"; }),
        part(function (one) { return !one.far; }),
        part(function (one) { return one.result === "differs"; })];
    }
    function above(a, b) { return a[0] - b[0] || a[1] - b[1] || a[2] - b[2]; }
    var chosen = null;
    var highest = null;
    firsts.some(function (first) {
      var row = tables.map(function (all) { return bestWith(first, all); });
      var reached = score(row);
      if (!chosen || above(reached, highest) > 0) {
        chosen = row;
        highest = reached;
      }
      return highest[0] === tables.length && highest[1] === tables.length;
    });
    chosen.forEach(function (one, k) {
      var usual = tables[k].usual.length ? tables[k].usual : tables[k].far;
      var others = usual.map(function (pair) { return pair.get(); })
        .filter(function (found) { return found.result !== one.result; });
      one.other = others.length > 0;
      one.cause = cause(one, others);
    });
    return chosen;
  }

  /* What makes the difference between an outcome and the others: { kind, name } when it is
     how log, tan^(-1) or log3 is read, and that alone, and else null. */
  function cause(chosen, others) {
    var found = null;
    others.forEach(function (other) {
      var kinds = [];
      chosen.readings.forEach(function (reading, k) {
        Object.keys(reading.taken).forEach(function (kind) {
          if (kinds.indexOf(kind) < 0 && !alikeIn(kind, reading, other.readings[k])) {
            kinds.push(kind);
          }
        });
      });
      if (kinds.length === 1 && ["log", "inverse", "base"].indexOf(kinds[0]) >= 0) {
        found = found || { kind: kinds[0], name: chosen.readings[0].met[kinds[0]] ||
          chosen.readings[1].met[kinds[0]] || "" };
      }
    });
    return found;
  }

  /* Two sides of an equation, each in one reading, as one. */
  function sides(left, right) {
    var taken = {};
    [left, right].forEach(function (side) {
      Object.keys(side.taken).forEach(function (kind) {
        taken[kind] = !taken[kind] ? side.taken[kind]
          : taken[kind].filter(function (choice) { return side.taken[kind].indexOf(choice) >= 0; });
      });
    });
    return { left: left, right: right, taken: taken,
      far: left.far || right.far || !together(left, right),
      met: { inverse: left.met.inverse || right.met.inverse, base: left.met.base || right.met.base } };
  }

  /* The values of a list of readings at the points, each computed once.  `at` computes a
     reading at a point. */
  function remembered(readings, points, at) {
    var known = readings.map(function () { return []; });
    return function (reading, point) {
      var row = known[readings.indexOf(reading)];
      var place = points.indexOf(point);
      row[place] = row[place] || at(reading, point);
      return row[place];
    };
  }

  /* A number typed with more figures than the page computes with. */
  function hasLongNumber(node) {
    if (!node) { return false; }
    if (node.op === "num" && node.text !== undefined) {
      var figures = node.text.split(/[eE]/)[0].replace(".", "").replace(/^0+/, "")
        .replace(/0+$/, "");
      if (figures.length > LONG) { return true; }
    }
    return hasLongNumber(node.a) || hasLongNumber(node.b);
  }

  function hasDecimal(node) {
    if (!node) { return false; }
    if (node.op === "num" && node.text !== undefined && !isExactDecimal(node.text, node.value)) {
      return true;
    }
    return hasDecimal(node.a) || hasDecimal(node.b);
  }

  /* What an outcome says, as plain data: the page makes its sentences of it. */
  function told(kind, chosen, letters, labels) {
    var out = { kind: kind, result: chosen.result, tried: chosen.tried, same: chosen.same,
      letters: letters, other: chosen.other, cause: chosen.cause,
      read: labels.map(function (label, k) {
        return [label, show(chosen.readings[k].node, chosen.readings[k].log10)];
      }) };
    if (chosen.differ) {
      var a = chosen.differ.a;
      var b = chosen.differ.b;
      var figures = figuresFor(a, b);
      out.at = pointText(letters, chosen.differ.point.values);
      out.values = [valueText(a, figures), valueText(b, figures)];
      var size = Math.max(Math.abs(a.v), Math.abs(b.v));
      out.close = Math.abs(a.v - b.v) <= 1e-3 * size &&
        chosen.readings.some(function (reading) { return hasDecimal(reading.node); });
    } else {
      if (chosen.agreed && !letters.length) {
        var p = chosen.agreed.a;
        var q = chosen.agreed.b;
        out.values = [valueText(p, 10), valueText(q, 10)];
        // The two true values are no further apart than this.
        var spread = Math.abs(p.v - q.v) + p.e + q.e;
        var large = Math.max(Math.abs(p.v), Math.abs(q.v));
        if (spread > 0 && large > 0 && spread <= 1e-3 * large) {
          out.figures = Math.min(15, Math.floor(-Math.log10(spread / large)));
        }
      }
      ["first", "second"].forEach(function (which) {
        if (!chosen[which]) { return; }
        out[which] = { at: pointText(letters, chosen[which].point.values),
          value: valueText(chosen[which].value, 6) };
      });
    }
    return out;
  }

  /* ------------------------------------------------------------------------
     The five checks.
     ------------------------------------------------------------------------ */
  function reading(fields, name, names, constants, parts, labelled) {
    try {
      return formula(fields[name], names, constants, parts, labelled !== false);
    } catch (problem) {
      if (problem instanceof Problem) { problem.field = name; }
      throw problem;
    }
  }

  function derivative(fields, parts, anti) {
    var names = named(fields);
    var first = reading(fields, "function", names.all, false, parts);
    var second = reading(fields, "answer", names.all, anti, parts);
    first.concat(second).forEach(function (one) { mark(one.node, names.variable); });
    var points = places(names.all, names.variable);
    function compute(one, point) { return run(one.node, point.env, one.log10); }
    var whole = remembered(first, points, compute);
    var given = remembered(second, points, compute);
    // The derivative of the function against the answer, or that of the answer against the
    // function.
    var chosen = best(first, [outcomes(first, second, points, function (f, point, g) {
      return anti ? given(g, point).d : whole(f, point).d;
    }, function (g, point, f) {
      return anti ? whole(f, point).x : given(g, point).x;
    })])[0];
    return told(anti ? "antiderivative" : "derivative", chosen, names.all, ["function", "answer"]);
  }

  function equal(fields, parts) {
    var letters = lettersOf(fields.letters);
    if (letters.length > LETTERS) { throw new Problem("many"); }
    var first = reading(fields, "first", letters, false, parts);
    var second = reading(fields, "second", letters, false, parts);
    first.concat(second).forEach(function (one) { mark(one.node, null); });
    var points = places(letters, null);
    function value(one, point) { return run(one.node, point.env, one.log10).x; }
    var chosen = best(first, [outcomes(first, second, points, remembered(first, points, value),
      remembered(second, points, value))])[0];
    return told("equal", chosen, letters, ["first", "second"]);
  }

  /* The values that a text gives for an unknown: 2, 3 or x = 2 or x = 3, and with the
     sign of plus or minus both of the two. */
  function valuesOf(raw, variable, parts) {
    var text = String(raw === undefined || raw === null ? "" : raw);
    if (text.length > LIMIT) { throw new Problem("long"); }
    var plain;
    try {
      plain = parts.normal(text);
    } catch (problem) {
      if (problem instanceof parts.Unread) { throw new Problem("form"); }
      throw problem;
    }
    var own = new RegExp("^\\s*" + variable + "\\s*(?:_?\\s*\\(?\\s*\\d\\s*\\)?)?\\s*=\\s*");
    var out = [];
    parts.splitTop(plain.replace(/\b(?:or|and)\b/gi, ","), ",;").forEach(function (piece) {
      piece = piece.replace(own, "").trim();
      if (!piece) { return; }
      var signs = piece.split("\u00b1");
      if (signs.length === 2) {
        out.push(signs.join("+"), signs.join("-"));
      } else {
        out.push(piece);
      }
    });
    if (!out.length) { throw new Problem("empty"); }
    if (out.length > VALUES) { throw new Problem("values"); }
    return out;
  }

  function equation(fields, parts) {
    var names = named(fields);
    var text = String(fields.equation === undefined || fields.equation === null ? "" : fields.equation);
    var both;
    var pairs = [];
    try {
      if (text.length > LIMIT) { throw new Problem("long"); }
      var plain;
      try {
        plain = parts.normal(text);
      } catch (problem) {
        if (problem instanceof parts.Unread) { throw new Problem("form"); }
        throw problem;
      }
      if (!plain) { throw new Problem("empty"); }
      both = parts.splitTop(plain, "=");
      if (both.length !== 2 || !both[0].trim() || !both[1].trim()) {
        throw new Problem("equation");
      }
      both = both.map(function (side) { return formula(side, names.all, false, parts, false); });
      both[0].forEach(function (left) {
        both[1].forEach(function (right) { pairs.push(sides(left, right)); });
      });
      if (pairs.length > 2 * WAYS) { throw new Problem("ways"); }
    } catch (problem) {
      if (problem instanceof Problem) { problem.field = "equation"; }
      throw problem;
    }
    var points = places(names.others, null);
    var given;
    try {
      given = valuesOf(fields.answer, names.variable, parts).map(function (piece) {
        try {
          return formula(piece, names.others, false, parts, false);
        } catch (problem) {
          if (problem instanceof Problem && problem.reason === "letter" &&
              problem.detail.letters.indexOf(names.variable) >= 0) {
            throw new Problem("self", { letter: names.variable });
          }
          throw problem;
        }
      });
    } catch (problem) {
      if (problem instanceof Problem) { problem.field = "answer"; }
      throw problem;
    }
    pairs.forEach(function (pair) {
      mark(pair.left.node, names.variable);
      mark(pair.right.node, names.variable);
    });
    var tables = given.map(function (value) {
      value.forEach(function (one) { mark(one.node, null); });
      var number = remembered(value, points, function (v, point) {
        return run(v.node, point.env, v.log10).x;
      });
      // Each side of the equation in each reading, at each reading of the value, and how it
      // changes with the unknown.
      var known = value.map(function (v) {
        function side(one, point) {
          var env = {};
          Object.keys(point.env).forEach(function (letter) { env[letter] = point.env[letter]; });
          env[names.variable] = D(number(v, point), ONE);
          return run(one.node, env, one.log10);
        }
        return both.map(function (readings) { return remembered(readings, points, side); });
      });
      function left(pair, point, v) { return known[value.indexOf(v)][0](pair.left, point); }
      function right(v, point, pair) { return known[value.indexOf(v)][1](pair.right, point); }
      return outcomes(pairs, value, points, function (pair, point, v) {
        return left(pair, point, v).x;
      }, function (v, point, pair) {
        return right(v, point, pair).x;
      }, function (pair, point, v) {
        var slope = sub(left(pair, point, v).d, right(v, point, pair).d);
        return ok(slope)
          ? FINE * Math.abs(number(v, point).v) * (Math.abs(slope.v) - slope.e) : 0;
      });
    });
    // The page shows one reading of the equation, and every value is judged by that one.
    var chosen = best(pairs, tables);
    var read = chosen[0].readings[0];
    var each = chosen.map(function (one) {
      var value = one.readings[1];
      var out = { result: one.result, other: one.other, cause: one.cause,
        same: one.same, tried: one.tried, value: show(value.node, value.log10) };
      var shown = one.differ || (names.others.length ? null : one.agreed);
      if (shown) {
        var figures = one.differ ? figuresFor(shown.a, shown.b) : 10;
        out.values = [valueText(shown.a, figures), valueText(shown.b, figures)];
        out.at = pointText(names.others, shown.point.values);
        var size = Math.max(Math.abs(shown.a.v), Math.abs(shown.b.v));
        out.close = Boolean(one.differ) && Math.abs(shown.a.v - shown.b.v) <= 1e-3 * size &&
          hasDecimal(value.node);
      }
      return out;
    });
    var results = each.map(function (one) { return one.result; });
    return { kind: "equation", variable: names.variable, letters: names.others, each: each,
      tried: points.length,
      other: each.some(function (one) { return one.other; }),
      cause: each.reduce(function (cause, one) { return cause || one.cause; }, null),
      read: [["equation", show(read.left.node, read.left.log10) + " = " +
        show(read.right.node, read.right.log10)]],
      result: results.indexOf("differs") >= 0 ? "differs"
        : results.indexOf("cannot") >= 0 ? "cannot" : "none" };
  }

  /* The unit of a dimension in the base units of the SI. */
  var BASE = ["m", "kg", "s", "A", "K", "mol"];
  /* The units of the SI that have a name of their own, by their powers of the base units. */
  var NAMED = { "-1,1,-2,0,0,0": "Pa", "1,1,-2,0,0,0": "N", "2,1,-2,0,0,0": "J",
    "2,1,-3,0,0,0": "W", "0,0,1,1,0,0": "C", "2,1,-3,-1,0,0": "V", "2,1,-3,-2,0,0": "\u03a9" };

  function baseUnit(dimension) {
    if (NAMED[dimension.join(",")]) { return NAMED[dimension.join(",")]; }
    var over = [];
    var under = [];
    dimension.forEach(function (power, k) {
      if (!power) { return; }
      var size = Math.abs(power);
      (power > 0 ? over : under).push(BASE[k] + (size === 1 ? "" : "^" + size));
    });
    if (!over.length && !under.length) { return ""; }
    var top = over.join("\u00b7") || "1";
    return under.length ? top + "/" + (under.length > 1 ? "(" + under.join("\u00b7") + ")" : under[0]) : top;
  }

  /* Two numbers with units.  The values are compared in the base units of the SI, each
     with the bound of its error: the factor of a unit is a rounded number of the computer,
     and a temperature in degrees Celsius gets 273.15 added, which costs figures near
     absolute zero. */
  function quantities(fields, parts) {
    var read = ["first", "second"].map(function (name) {
      var text = String(fields[name] === undefined || fields[name] === null ? "" : fields[name]);
      try {
        if (!text.trim()) { throw new Problem("empty"); }
        if (text.length > LIMIT) { throw new Problem("long"); }
        return parts.readQuantity(text);
      } catch (problem) {
        if (problem instanceof parts.Unread) { problem = new Problem("unit"); }
        if (problem instanceof Problem) { problem.field = name; }
        throw problem;
      }
    });
    var withUnit = read.map(function (list) { return Boolean(list[0].unit); });
    if (withUnit[0] !== withUnit[1]) {
      return { kind: "number", result: "differs", why: "one_unit", bare: withUnit[0] ? "second" : "first" };
    }
    var chosen = null;
    var kinds = false;
    read[0].forEach(function (a) {
      read[1].forEach(function (b) {
        var unitsA = a.unit ? a.readings : [{ factor: 1, dimension: [0, 0, 0, 0, 0, 0], level: false }];
        var unitsB = b.unit ? b.readings : [{ factor: 1, dimension: [0, 0, 0, 0, 0, 0], level: false }];
        unitsA.forEach(function (ua) {
          unitsB.forEach(function (ub) {
            if (!parts.sameDimension(ua.dimension, ub.dimension)) { return; }
            kinds = true;
            var shift = near(parts.quantity.offset);
            var ta = mul(near(a.number.value), T(ua.factor, 8 * U * Math.abs(ua.factor)));
            var tb = mul(near(b.number.value), T(ub.factor, 8 * U * Math.abs(ub.factor)));
            if (ua.level) { ta = add(ta, shift); }
            if (ub.level) { tb = add(tb, shift); }
            if (isNone(ta) || isNone(tb) || isVague(ta) || isVague(tb)) { return; }
            var how = relate(ta, tb);
            var result = how === "same" ? "none" : how === "differ" ? "differs" : "cannot";
            var long = a.number.figures > LONG || b.number.figures > LONG;
            if (result === "none" && long) { result = "cannot"; }
            if (!chosen || RANK[result] < RANK[chosen.result]) {
              chosen = { result: result, values: [ta.v, tb.v], bounds: [ta.e, tb.e],
                unit: baseUnit(ua.dimension), level: ua.level || ub.level, long: long };
            }
          });
        });
      });
    });
    if (!kinds) { return { kind: "number", result: "differs", why: "kinds" }; }
    if (!chosen) { return { kind: "number", result: "cannot", why: "size" }; }
    var gap = Math.abs(chosen.values[0] - chosen.values[1]);
    var size = Math.max(Math.abs(chosen.values[0]), Math.abs(chosen.values[1]));
    var figures = chosen.result === "none" || gap === 0 ? 12
      : Math.min(15, Math.max(6, Math.ceil(-Math.log10(gap / size)) + 2));
    var out = { kind: "number", result: chosen.result,
      why: chosen.result !== "cannot" ? "" : chosen.long ? "digits" : "close",
      unit: chosen.unit, plain: !withUnit[0],
      values: chosen.values.map(function (v) { return written(v, figures); }) };
    var spread = gap + chosen.bounds[0] + chosen.bounds[1];
    if (chosen.result === "none" && spread > 0 && size > 0 && spread <= 1e-3 * size) {
      out.figures = Math.min(15, Math.floor(-Math.log10(spread / size)));
    }
    if (chosen.result === "differs" && size > 0 && gap <= 1e-3 * size) {
      out.parts = Math.min(15, Math.floor(-Math.log10(gap / size)));
    }
    return out;
  }

  /* Two numbers: as formulas without letters when both read so (1/3, sqrt(2)/2), and as
     numbers with units otherwise. */
  function number(fields, parts) {
    var both;
    try {
      both = ["first", "second"].map(function (name) {
        return reading(fields, name, [], false, parts);
      });
    } catch (problem) {
      // What is a formula, but has no one reading, is no number with a unit either.
      if (!(problem instanceof Problem) ||
          ["empty", "long", "inverse", "ways"].indexOf(problem.reason) >= 0) {
        throw problem;
      }
      return quantities(fields, parts);
    }
    both[0].concat(both[1]).forEach(function (one) { mark(one.node, null); });
    var points = places([], null);
    function value(one, point) { return run(one.node, point.env, one.log10).x; }
    var chosen = best(both[0], [outcomes(both[0], both[1], points,
      remembered(both[0], points, value), remembered(both[1], points, value))])[0];
    var out = told("number", chosen, [], ["first", "second"]);
    out.plain = true;
    // Two numbers that the computer holds exactly are the same for certain.
    var certain = chosen.agreed && chosen.agreed.a.e === 0 && chosen.agreed.b.e === 0;
    if (out.result === "none" && !certain &&
        chosen.readings.some(function (one) { return hasLongNumber(one.node); })) {
      out.result = "cannot";
      out.why = "digits";
    }
    return out;
  }

  function make(parts) {
    /* Check two texts.  `kind` is derivative, antiderivative, equation, equal or number;
       `fields` holds the texts by the names of their boxes.  Returns what was found, as
       data: result is none, differs, cannot, unread or empty. */
    function verify(kind, fields) {
      try {
        if (kind === "derivative") { return derivative(fields, parts, false); }
        if (kind === "antiderivative") { return derivative(fields, parts, true); }
        if (kind === "equation") { return equation(fields, parts); }
        if (kind === "equal") { return equal(fields, parts); }
        if (kind === "number") { return number(fields, parts); }
        return { kind: kind, result: "unread", reason: "form", field: "" };
      } catch (problem) {
        if (problem instanceof Problem) {
          return { kind: kind, result: problem.reason === "empty" ? "empty" : "unread",
            reason: problem.reason, field: problem.field || "", detail: problem.detail };
        }
        if (problem instanceof RangeError) {
          return { kind: kind, result: "unread", reason: "long", field: "", detail: {} };
        }
        throw problem;
      }
    }
    function plain(a) { return isNone(a) ? "none" : isVague(a) ? "vague" : [a.v, a.e]; }
    /* For the tests of the guide: every reading of a formula at given values of its
       letters.  For each reading its text, and the value and the derivative for the first
       letter, each as [value, bound]; "none" where the page finds no value and "vague"
       where it cannot tell. */
    function probe(text, letters, values, constants) {
      var env = {};
      letters.forEach(function (letter, k) {
        env[letter] = D(pointValue(values[k]), k === 0 ? ONE : ZERO);
      });
      return formula(text, letters, Boolean(constants), parts, true).map(function (one) {
        mark(one.node, letters[0]);
        var found = run(one.node, env, one.log10);
        return { read: show(one.node, one.log10), x: plain(found.x), d: plain(found.d) };
      });
    }
    /* For the page "Prepare your exercises": a formula, given as its tree, as a function of
       the values of its letters, each a fraction [top, bottom].  What it returns is written
       as in `probe`. */
    function value(node) {
      exponents(node, parts);
      mark(node, "");
      return function (at) {
        var env = {};
        Object.keys(at).forEach(function (letter) {
          env[letter] = D(div(exact(at[letter][0]), exact(at[letter][1])), ZERO);
        });
        return plain(run(node, env, false).x);
      };
    }
    /* Two such values: same, differ or vague, as `relate` says it. */
    function compare(a, b) {
      return a === "vague" || b === "vague" ? "vague" : relate(T(a[0], a[1]), T(b[0], b[1]));
    }
    /* What the page says about the check in figures, for the tests of the page. */
    var facts = {
      points: NICE.length + ODDS.length, enough: ENOUGH, odd: ODD,
      low: Math.min.apply(null, NICE.concat(ODDS)), high: Math.max.apply(null, NICE.concat(ODDS)),
      letters: LETTERS, values: VALUES, limit: LIMIT, long: LONG
    };
    return { verify: verify, say: say, show: show, probe: probe, value: value,
      compare: compare, facts: facts };
  }

  /* ------------------------------------------------------------------------
     What the page says.
     ------------------------------------------------------------------------ */
  var FIELD = {
    derivative: { "function": "the function", answer: "the answer" },
    antiderivative: { "function": "the function", answer: "the answer" },
    equation: { equation: "the equation", answer: "the value" },
    equal: { first: "the first expression", second: "the second expression" },
    number: { first: "the first number", second: "the second number" }
  };
  /* The two things that are compared, as the sentences name them. */
  var SIDES = {
    derivative: ["the derivative of the function", "the answer"],
    antiderivative: ["the derivative of the answer", "the function"],
    equal: ["the first expression", "the second expression"],
    number: ["the first number", "the second number"]
  };
  /* The two of them in one word, where there is one. */
  var PAIR = { equal: "the two expressions", number: "the two numbers" };

  function capital(text) { return text.charAt(0).toUpperCase() + text.slice(1); }
  function list(items) {
    if (items.length < 2) { return items.join(""); }
    return items.slice(0, -1).join(", ") + " and " + items[items.length - 1];
  }

  function unreadLine(found) {
    var field = (FIELD[found.kind] || {})[found.field] || "what you typed";
    var detail = found.detail || {};
    switch (found.reason) {
      case "long": return capital(field) + " is too long for this page.";
      case "equals":
        return capital(field) + " has an equals sign in it. Write the expression alone.";
      case "sign":
        return capital(field) + " has the sign " + detail.sign + " in it, which this page does not read." +
          (detail.sign === "," ? " Write a decimal with a point, as in 1.5." : "");
      case "letter":
        if (found.kind === "number") {
          return capital(field) + " has the letter" + (detail.letters.length > 1 ? "s " : " ") +
            list(detail.letters) + " in it, which this page cannot read as a number or a unit.";
        }
        if (detail.letters.length > 1) {
          return capital(field) + " has the letters " + list(detail.letters) + " in it. Name them " +
            "in the boxes for letters if they stand for numbers.";
        }
        return capital(field) + " has the letter " + detail.letters[0] + " in it. " +
          (found.kind === "equal" ? "Name it in the box for letters if it stands for a number."
            : "If " + detail.letters[0] + " is the variable, write it in the box for the variable; " +
              "if it stands for a number, name it among the other letters.");
      case "word":
        return capital(field) + " has \u201c" + detail.word + "\u201d in it, which this page does not " +
          "know. The functions that it reads are listed below.";
      case "infinity": return capital(field) + " has infinity in it, which this page does not compute with.";
      case "beside":
        return capital(field) + " has a number directly after another number, a letter or a " +
          "bracket. Write the sign * or ^ between them." +
          (found.kind === "equation" && found.field === "answer"
            ? " Separate several values with commas." : "");
      case "inverse":
        return capital(field) + " has " + detail.name + "^(-1) in it, which may mean the inverse " +
          "function or 1/" + detail.name + ". Write it in another way: the functions that this " +
          "page reads are listed below.";
      case "ways":
        return capital(field) + " can be read in too many ways for this page. Write brackets and " +
          "the sign * in it.";
      case "letters":
        return "\u201c" + detail.text + "\u201d is not a single letter. Name the letters one by one, as in a, b.";
      case "letter_e":
        return "The letter e stands for the number 2.718\u2026 on this page, so it cannot be named as a letter.";
      case "variable": return "Name one letter as the variable, such as x.";
      case "many": return "This page takes at most " + LETTERS + " letters.";
      case "values": return "This page checks at most " + VALUES + " values at a time.";
      case "equation":
        return "Write the equation with one equals sign, as in x^2 - 5x + 6 = 0.";
      case "self":
        return "The value has the letter " + detail.letter + " in it, the unknown of the equation.";
      case "unit":
        return capital(field) + " could not be read as a number, or as a number with a unit.";
      default:
        return capital(field) + " could not be read as a formula. Check the brackets, and see below how to write it.";
    }
  }

  var READ = { "function": "The function", answer: "The answer", equation: "The equation",
    first: "The first", second: "The second" };
  var READ_OF = { equal: " expression", number: " number" };
  var DEPENDS = "This depends on how it is read.";
  var OTHER = "What you typed can be read in more than one way. This is what the page found " +
    "for the reading shown below; another reading gives a different result. Write brackets " +
    "and the sign * to say which you mean.";
  /* The same where one way of writing makes the difference: what it may mean, and how to
     write each of the two. */
  function otherOne(cause) {
    var name = cause.name;
    var may = cause.kind === "log" ? "log may mean ln or log10"
      : cause.kind === "inverse" ? name + "^(-1) may mean the inverse function or 1/" + name
        : "log" + name + " may mean the logarithm to base " + name + ", or log and then the number " + name;
    var write = cause.kind === "log" ? "ln or log10"
      : cause.kind === "inverse" ? inverseOf(name) + "(x) or 1/" + name + "(x)"
        : "log_" + name + " for the base, or a bracket directly after log,";
    return "What you typed can be read in more than one way: " + may + ". This is what the page " +
      "found for the reading shown below; the other one gives a different result. Write " +
      write + " to say which you mean.";
  }
  var CLOSE = "The two values are close. A rounded number would explain that.";

  function readLines(found) {
    return (found.read || []).map(function (pair) {
      var of = pair[0] === "first" || pair[0] === "second" ? READ_OF[found.kind] || "" : "";
      return [READ[pair[0]] + of, pair[1]];
    });
  }

  /* A place where only one of the two has a value.  Without letters there is no place to
     name. */
  function onlyOne(found, lines) {
    ["first", "second"].forEach(function (which, k) {
      var one = found[which];
      if (!one) { return; }
      lines.push((one.at ? "At " + one.at + " the" : "The") + " page finds a value for " +
        SIDES[found.kind][k] + " (" + one.value + ") and none for " + SIDES[found.kind][1 - k] + ".");
    });
  }

  function sayEquation(found) {
    var lines = [];
    var x = found.variable;
    var letters = list(found.letters);
    found.each.forEach(function (one) {
      var where = one.at ? " at " + one.at : "";
      if (one.result === "none") {
        lines.push(found.letters.length
          ? x + " = " + one.value + " fits: the two sides agree at " +
            (one.same === one.tried ? "all " + one.same + " sets of values tried for " + letters
              : "each of the " + one.same + " sets of values for " + letters +
                " where the page could compute both closely enough, out of " + one.tried +
                " tried") + "."
          : x + " = " + one.value + " fits: " + alike(one.values, "both sides are ", "the left side",
            "the right side"));
      } else if (one.result === "differs") {
        lines.push(x + " = " + one.value + " does not fit: the left side is " + one.values[0] +
          " and the right side " + one.values[1] + where + "." + (one.close ? " " + CLOSE : ""));
      } else {
        lines.push(x + " = " + one.value + " could not be checked: the page could not compute " +
          "both sides" + (found.letters.length ? " at enough values of " + letters : "") + ".");
      }
    });
    var count = found.each.length;
    var wrong = found.each.filter(function (one) { return one.result === "differs"; }).length;
    var head = found.result === "none"
      ? (count === 1 ? "The value fits the equation."
        : count === 2 ? "Both values fit the equation." : "All " + count + " values fit the equation.")
      : found.result === "differs"
        ? (count === 1 ? "The value does not fit the equation."
          : wrong === count ? (count === 2 ? "Neither value fits the equation."
            : "None of the values fits the equation.")
            : wrong + " of the " + count + " values " + (wrong === 1 ? "does" : "do") + " not fit the equation.")
        : "This cannot be checked here.";
    if (found.result !== "cannot") { lines.push("The page does not look for other solutions."); }
    return { head: head, lines: lines };
  }

  /* Two values between which no difference was found, in words. */
  function alike(values, both, first, second) {
    var bare = values.map(function (value) { return value.replace(/^about /, ""); });
    if (values[0] === values[1]) { return both + values[0] + "."; }
    if (bare[0] === bare[1]) { return both + "about " + bare[0] + "."; }
    return first + " comes to " + values[0] + " and " + second + " to " + values[1] +
      ". That is within the rounding of the computation.";
  }

  function sayNumber(found) {
    var unit = found.unit ? " " + found.unit : "";
    if (found.why === "one_unit") {
      return { head: "The two are not the same.",
        lines: [capital(FIELD.number[found.bare]) + " has no unit, and the other has one."] };
    }
    if (found.why === "kinds") {
      return { head: "The two are not the same.",
        lines: ["Their units measure different kinds of quantity."] };
    }
    if (found.why === "size") {
      return { head: "This cannot be checked here.", lines: ["The numbers are too large for this page."] };
    }
    if (found.why === "digits") {
      return { head: "This cannot be checked here.",
        lines: ["A number here has more than " + LONG + " figures. This page computes with " +
          "about 15, so it cannot compare numbers that long."] };
    }
    var where = found.plain ? "" : "Converted to the same unit, ";
    if (found.result === "none") {
      var same = [found.plain ? "Both are " + found.values[0] + "."
        : where + "both are " + found.values[0] + unit + "."];
      if (found.figures) {
        same.push("The page compared them to " + found.figures + " significant figures.");
      }
      return { head: "No difference found.", lines: same };
    }
    if (found.result === "differs") {
      var apart = [(found.plain ? "The" : where + "the") + " first is " + found.values[0] + unit +
        " and the second " + found.values[1] + unit + "."];
      if (found.parts) {
        apart.push("The two are close: they differ by less than 1 part in " +
          String(Math.pow(10, found.parts)).replace(/\B(?=(\d{3})+(?!\d))/g, ",") + ".");
      }
      return { head: "The two are not the same.", lines: apart };
    }
    return { head: "This cannot be checked here.",
      lines: ["The two are too close for this page to tell them apart: " + found.values[0] + unit +
        " and " + found.values[1] + unit + "."] };
  }

  var HEADS = {
    derivative: "The answer is not the derivative of the function.",
    antiderivative: "The answer is not an antiderivative of the function.",
    equal: "The two expressions are not equal.",
    number: "The two are not the same."
  };

  /* What the page says of what was found: its tone (right, wrong, unsure or plain), a
     heading, lines under it, and how each text was read. */
  function say(found) {
    if (found.result === "empty") {
      var missing = (FIELD[found.kind] || {})[found.field] || "both boxes";
      return { tone: "plain", head: "The box for " + missing + " is empty.", lines: [], read: [] };
    }
    if (found.result === "unread") {
      return { tone: "plain", head: "This could not be read.", lines: [unreadLine(found)], read: [] };
    }
    var tone = found.result === "none" ? "right" : found.result === "differs" ? "wrong" : "unsure";
    var said;
    if (found.kind === "equation") {
      said = sayEquation(found);
    } else if (found.kind === "number" && found.read === undefined) {
      said = sayNumber(found);
    } else {
      var sides = SIDES[found.kind];
      var lines = [];
      var single = !found.letters.length;
      if (found.result === "none") {
        if (single) {
          lines.push(capital(alike(found.values, "both are ", sides[0], sides[1])));
          if (found.figures) {
            lines.push("The page compared them to " + found.figures + " significant figures.");
          }
        } else {
          lines.push(capital(PAIR[found.kind] || sides[0] + " and " + sides[1]) + " agree at " +
            (found.same === found.tried ? "all " + found.same + " points tried."
              : "each of the " + found.same + " points where the page could compute both closely " +
                "enough, out of " + found.tried + " tried."));
        }
        onlyOne(found, lines);
        said = { head: "No difference found.", lines: lines };
      } else if (found.result === "differs") {
        lines.push((single ? capital(sides[0]) : "At " + found.at + " " + sides[0]) + " is " +
          found.values[0] + (found.kind === "derivative" ? ", and the answer gives " : " and " + sides[1] + " is ") +
          found.values[1] + ".");
        if (found.close) { lines.push(CLOSE); }
        said = { head: HEADS[found.kind], lines: lines };
      } else {
        lines.push(found.why === "digits"
          ? "A number here has more than " + LONG + " figures. This page computes with about " +
            "15, so it cannot compare numbers that long."
          : single ? "The page could not compute both of them."
          : "The page tried " + found.tried + " points and could compute both at " +
            (found.same === 0 ? "none" : "only " + found.same) + " of them.");
        onlyOne(found, lines);
        said = { head: "This cannot be checked here.", lines: lines };
      }
    }
    // When the readings of a text give different results, the page gives no verdict.
    if (found.other) {
      said.lines.push(found.cause ? otherOne(found.cause) : OTHER);
      return { tone: "unsure", head: DEPENDS, lines: said.lines, read: readLines(found) };
    }
    return { tone: tone, head: said.head, lines: said.lines, read: readLines(found) };
  }

  /* What the page says when its own script fails on a text. */
  var STOPPED = { tone: "plain", head: "This cannot be checked here.",
    lines: ["The page stopped with an error of its own on what you typed. Try to write it in " +
      "another way."], read: [] };

  /* ------------------------------------------------------------------------
     The form of the page.
     ------------------------------------------------------------------------ */
  function attach(box, api) {
    var form = box.querySelector("form");
    var kinds = Array.prototype.slice.call(box.querySelectorAll("input[name=kind]"));
    var blocks = Array.prototype.slice.call(box.querySelectorAll("[data-kind]"));
    var out = box.querySelector(".verify-result");
    var example = box.querySelector("button[data-example]");

    function chosen() {
      var marked = kinds.filter(function (kind) { return kind.checked; })[0] || kinds[0];
      return marked.value;
    }
    function block() {
      var kind = chosen();
      return blocks.filter(function (one) { return one.getAttribute("data-kind") === kind; })[0];
    }
    function clear() {
      out.textContent = "";
      out.className = "verify-result";
    }
    function arrange() {
      var kind = chosen();
      blocks.forEach(function (one) { one.hidden = one.getAttribute("data-kind") !== kind; });
      clear();
    }
    function line(tag, css, text) {
      var element = document.createElement(tag);
      if (css) { element.className = css; }
      element.textContent = text;
      return element;
    }
    function tell(said) {
      clear();
      out.className = "verify-result verify-" + said.tone;
      out.appendChild(line("p", "verify-head", said.head));
      said.lines.forEach(function (text) { out.appendChild(line("p", "", text)); });
      if (said.read.length) {
        var read = document.createElement("dl");
        read.className = "verify-read";
        said.read.forEach(function (pair) {
          read.appendChild(line("dt", "", pair[0] + ", as it was read"));
          var cell = document.createElement("dd");
          cell.appendChild(line("code", "", pair[1]));
          read.appendChild(cell);
        });
        out.appendChild(read);
      }
    }

    kinds.forEach(function (kind) { kind.addEventListener("change", arrange); });
    if (example) {
      example.addEventListener("click", function () {
        Array.prototype.forEach.call(block().querySelectorAll("input[data-example]"), function (input) {
          input.value = input.getAttribute("data-example");
        });
        clear();
      });
    }
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var fields = {};
      Array.prototype.forEach.call(block().querySelectorAll("input[data-box]"), function (input) {
        fields[input.getAttribute("data-box")] = input.value;
      });
      var said;
      // Whatever goes wrong, the result of an earlier check does not stay on the page.
      try { said = api.say(api.verify(chosen(), fields)); } catch (problem) { said = STOPPED; }
      tell(said);
    });
    box.hidden = false;
    arrange();
  }

  function connect(parts) {
    var api = make(parts);
    if (typeof document !== "undefined") {
      Array.prototype.forEach.call(document.querySelectorAll("[data-verify]"), function (box) {
        attach(box, api);
      });
    }
    return api;
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = make; }
  return connect;
})();
