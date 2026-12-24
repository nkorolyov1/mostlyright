"""Reading a written answer: plain text or the usual LaTeX forms.

The text of an answer is never passed to Python's ``eval`` or to a computer
algebra system.  It is cleaned, cut into tokens and read by the small parser
below, which only knows numbers, a fixed list of functions and constants, and
the variables that the question allows.

Some ways of writing are ambiguous: ``1/2x``, ``e^2x``, ``log(5)`` or
``2e-3``.  For those the parser returns every standard reading, and the
checker accepts an answer when one reading is right.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from fractions import Fraction

from .expr import Bin, Call, Const, Fact, Inf, Neg, Node, Num, Sym

MAX_ANSWER_CHARS = 400
_MAX_TOKENS = 240
_MAX_DEPTH = 40
_MAX_NUMBER_DIGITS = 60
_MAX_SCI_EXPONENT = 400


class ParseError(ValueError):
    """The text could not be read as a mathematical answer."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# --------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------

_SUPERSCRIPTS = {
    "⁰": "0",
    "¹": "1",
    "²": "2",
    "³": "3",
    "⁴": "4",
    "⁵": "5",
    "⁶": "6",
    "⁷": "7",
    "⁸": "8",
    "⁹": "9",
    "⁻": "-",
    "⁺": "+",
}
_SUPERSCRIPT_RUN = re.compile("[" + "".join(_SUPERSCRIPTS) + "]+")
_VULGAR = {
    "½": "(1/2)",
    "⅓": "(1/3)",
    "⅔": "(2/3)",
    "¼": "(1/4)",
    "¾": "(3/4)",
    "⅕": "(1/5)",
    "⅖": "(2/5)",
    "⅗": "(3/5)",
    "⅘": "(4/5)",
    "⅙": "(1/6)",
    "⅚": "(5/6)",
    "⅛": "(1/8)",
    "⅜": "(3/8)",
    "⅝": "(5/8)",
    "⅞": "(7/8)",
}
_MIXED_VULGAR = re.compile(r"(?<![\d.])(\d+)\s*([" + "".join(_VULGAR) + "])")
#: Marks, in normalised text, a LaTeX fraction of two whole numbers written
#: directly after a whole number.  ``2\frac{1}{3}`` has two standard readings:
#: the mixed number 2 + 1/3, and the product of 2 and 1/3.
_MIXED_MARK = "\u229e"
_MIXED_LATEX = re.compile(r"(\d+) ?" + _MIXED_MARK + r"\(\((\d+)\)/\((\d+)\)\)")
_WHOLE_NUMBER_BEFORE = re.compile(r"(?<![\w.^/])\d+ ?$")
_DIGITS = re.compile(r"\s*[0-9]+\s*")
_SYMBOLS = {
    "−": "-",
    "–": "-",
    "‐": "-",
    "‑": "-",
    "×": "*",
    "·": "*",
    "⋅": "*",
    "∙": "*",
    "∗": "*",
    "÷": "/",
    "⁄": "/",
    "∕": "/",
    "π": " pi ",
    "∞": " oo ",
    "√": " sqrt ",
    "∛": " cbrt ",
    "≃": "≈",
    "≅": "≈",
    "∈": " in ",
    "⟨": "(",
    "⟩": ")",
    "〈": "(",
    "〉": ")",
    "′": "'",
    "’": "'",
    "∣": "|",
    "ℯ": "e",
    "\u00a0": " ",
    "\u2009": " ",
    "\u202f": " ",
    "\u200b": "",
}

_LATEX_DROP = frozenset({
    "left",
    "right",
    "displaystyle",
    "textstyle",
    "limits",
    "nolimits",
    "big",
    "Big",
    "bigg",
    "Bigg",
    "bigl",
    "bigr",
    "Bigl",
    "Bigr",
    "quad",
    "qquad",
    "medspace",
    "thinspace",
    "enspace",
    "mathstrut",
    "phantom",
})
_LATEX_UNWRAP = frozenset({
    "boxed",
    "text",
    "textbf",
    "textit",
    "textrm",
    "mathrm",
    "mathbf",
    "mathit",
    "mathsf",
    "operatorname",
    "boldsymbol",
    "bm",
})
_LATEX_WORDS = {
    "pi": " pi ",
    "infty": " oo ",
    "cdot": "*",
    "times": "*",
    "ast": "*",
    "div": "/",
    "pm": "±",
    "approx": "≈",
    "simeq": "≈",
    "cong": "≈",
    "sim": "≈",
    "in": " in ",
    "lbrace": "⦃",
    "rbrace": "⦄",
    "langle": "(",
    "rangle": ")",
    "lvert": "|",
    "rvert": "|",
    "vert": "|",
    "mid": "|",
    "ldots": "...",
    "dots": "...",
    "cdots": "...",
    "lor": " or ",
    "land": " and ",
    "ln": " ln ",
    "log": " log ",
    "lg": " log10 ",
    "exp": " exp ",
    "sin": " sin ",
    "cos": " cos ",
    "tan": " tan ",
    "cot": " cot ",
    "sec": " sec ",
    "csc": " csc ",
    "arcsin": " arcsin ",
    "arccos": " arccos ",
    "arctan": " arctan ",
    "sinh": " sinh ",
    "cosh": " cosh ",
    "tanh": " tanh ",
    "lambda": " lambda ",
    "alpha": " alpha ",
    "beta": " beta ",
    "theta": " theta ",
}
_LATEX_FRACTIONS = frozenset({"frac", "dfrac", "tfrac", "cfrac"})
_LATEX_SYMBOL_COMMANDS = {
    "{": "⦃",
    "}": "⦄",
    ",": " ",
    ";": " ",
    ":": " ",
    "!": "",
    " ": " ",
    "\\": " ",
    "%": "%",
    "|": "|",
    "$": "",
}
_LETTERS = re.compile(r"[A-Za-z]+")
_EMPHASIS_ENDS = re.compile(r"^(?:\*\*|__)+|(?:\*\*|__)+$")


def _read_group(text: str, start: int) -> tuple[str, int]:
    """Read one TeX argument from ``start``: a braced group or one token."""
    index = start
    while index < len(text) and text[index] == " ":
        index += 1
    if index >= len(text):
        raise ParseError("syntax", "a LaTeX command lacks its argument")
    if text[index] == "{":
        depth = 0
        for end in range(index, len(text)):
            if text[end] == "{" and (end == 0 or text[end - 1] != "\\"):
                depth += 1
            elif text[end] == "}" and text[end - 1] != "\\":
                depth -= 1
                if depth == 0:
                    return text[index + 1 : end], end + 1
        raise ParseError("syntax", "an opening brace is never closed")
    if text[index] == "\\":
        match = _LETTERS.match(text, index + 1)
        if match:
            return text[index : match.end()], match.end()
        return text[index : index + 2], index + 2
    return text[index], index + 1


def _latex_to_plain(text: str, depth: int = 0) -> str:  # ruff: ignore[too-many-branches]
    if depth > _MAX_DEPTH:
        raise ParseError("too_complex", "the LaTeX is nested too deeply")
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "{":
            out.append("(")
            index += 1
            continue
        if char == "}":
            out.append(")")
            index += 1
            continue
        if char != "\\":
            out.append(char)
            index += 1
            continue
        match = _LETTERS.match(text, index + 1)
        if not match:
            symbol = text[index + 1 : index + 2]
            if symbol not in _LATEX_SYMBOL_COMMANDS:
                raise ParseError("syntax", f"unexpected LaTeX '\\{symbol}'")
            out.append(_LATEX_SYMBOL_COMMANDS[symbol])
            index += 2
            continue
        name = match.group(0)
        index = match.end()
        if name in _LATEX_DROP:
            continue
        if name in _LATEX_UNWRAP:
            inner, index = _read_group(text, index)
            out.append(" " + _latex_to_plain(inner, depth + 1) + " ")
        elif name in _LATEX_FRACTIONS:
            top, index = _read_group(text, index)
            bottom, index = _read_group(text, index)
            if (
                _DIGITS.fullmatch(top)
                and _DIGITS.fullmatch(bottom)
                and _WHOLE_NUMBER_BEFORE.search("".join(out))
            ):
                out.append(_MIXED_MARK)
            out.append(
                "(("
                + _latex_to_plain(top, depth + 1)
                + ")/("
                + _latex_to_plain(bottom, depth + 1)
                + "))"
            )
        elif name == "sqrt":
            root_index = None
            probe = index
            while probe < len(text) and text[probe] == " ":
                probe += 1
            if probe < len(text) and text[probe] == "[":
                close = text.find("]", probe)
                if close < 0:
                    raise ParseError("syntax", "a root index is never closed")
                root_index = text[probe + 1 : close]
                index = close + 1
            inner, index = _read_group(text, index)
            body = _latex_to_plain(inner, depth + 1)
            if root_index is None:
                out.append(" sqrt(" + body + ")")
            else:
                out.append(" root((" + body + "),(" + _latex_to_plain(root_index, depth + 1) + "))")
        elif name in _LATEX_WORDS:
            out.append(_LATEX_WORDS[name])
        else:
            raise ParseError("unknown_command", f"\\{name}")
    return "".join(out)


def _superscript(match: re.Match[str]) -> str:
    return "^(" + "".join(_SUPERSCRIPTS[char] for char in match.group(0)) + ")"


def normalize(raw: str) -> str:
    """Turn an answer as written into the plain form that the parser reads.

    Raises:
        ParseError: the text is empty, too long, or uses unsupported notation.
    """
    text = raw.strip()
    if not text:
        raise ParseError("empty", "there is no answer text")
    if len(text) > MAX_ANSWER_CHARS:
        raise ParseError("too_long", f"the answer is longer than {MAX_ANSWER_CHARS} characters")
    if _MIXED_MARK in text:
        raise ParseError("syntax", f"unexpected character '{_MIXED_MARK}'")
    # 2½ is the mixed number 2 + 1/2.
    text = _MIXED_VULGAR.sub(
        lambda match: f"({match.group(1)}+{_VULGAR[match.group(2)][1:-1]})", text
    )
    text = _SUPERSCRIPT_RUN.sub(_superscript, text)
    for vulgar, plain in _VULGAR.items():
        text = text.replace(vulgar, plain)
    for symbol, plain in _SYMBOLS.items():
        text = text.replace(symbol, plain)
    text = unicodedata.normalize("NFKC", text)
    for symbol, plain in _SYMBOLS.items():
        text = text.replace(symbol, plain)
    for marker in ("\\(", "\\)", "\\[", "\\]", "$", "`"):
        text = text.replace(marker, " ")
    # Markdown emphasis sits at the ends; two stars elsewhere are a power.
    text = _EMPHASIS_ENDS.sub("", text.strip()).strip()
    if len(text) > 2 and text[0] == "*" and text[-1] == "*":
        text = text[1:-1]
    text = _latex_to_plain(text)
    text = text.replace("⦃", "{").replace("⦄", "}")
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    while previous != text:
        previous = text
        # An exclamation mark is a factorial, so it is never removed here.
        text = text.rstrip(" .,;").removesuffix("...").strip()
    if not text:
        raise ParseError("empty", "there is no answer text")
    return text


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------

_FUNCTIONS = {
    "sqrt": "sqrt",
    "cbrt": "cbrt",
    "root": "root",
    "ln": "ln",
    "log": "log",
    "exp": "exp",
    "sin": "sin",
    "cos": "cos",
    "tan": "tan",
    "cot": "cot",
    "sec": "sec",
    "csc": "csc",
    "cosec": "csc",
    "arcsin": "asin",
    "asin": "asin",
    "arccos": "acos",
    "acos": "acos",
    "arctan": "atan",
    "atan": "atan",
    "sinh": "sinh",
    "cosh": "cosh",
    "tanh": "tanh",
    "arcsinh": "asinh",
    "asinh": "asinh",
    "arccosh": "acosh",
    "acosh": "acosh",
    "arctanh": "atanh",
    "atanh": "atanh",
    "abs": "abs",
}
_INFINITY_WORDS = frozenset({"oo", "inf", "infinity", "infty"})
_WORDS = sorted({*_FUNCTIONS, *_INFINITY_WORDS, "pi"}, key=len, reverse=True)
_NUMBER = re.compile(r"\d+(?:\.\d+)?|\.\d+")
_SCI_SUFFIX = re.compile(r"[eE]([+-]?\d+)")
_SCI_ANYWHERE = re.compile(r"\d[eE][+-]?\d")
_OPERATORS = frozenset("+-*/^(),!|_[]{}")
#: Functions whose argument, written without brackets, is one token only.
_SINGLE_TOKEN_ARGUMENT = frozenset({"sqrt", "cbrt"})


@dataclass(frozen=True, slots=True)
class Token:
    """One token of an answer."""

    kind: str  # "num", "var", "const", "inf", "func" or "op"
    text: str
    space: bool
    value: Fraction | None = None
    decimals: int | None = None


def _tokenize(  # ruff: ignore[too-many-branches, too-many-statements]
    text: str,
    variables: Collection[str],
    constants: Collection[str],
    scientific: bool,
) -> list[Token]:
    tokens: list[Token] = []
    index = 0
    space = False
    while index < len(text):
        char = text[index]
        if char.isspace():
            space = True
            index += 1
            continue
        if len(tokens) >= _MAX_TOKENS:
            raise ParseError("too_complex", "the answer has too many parts")
        number = _NUMBER.match(text, index)
        if number:
            literal = number.group(0)
            if len(literal) > _MAX_NUMBER_DIGITS:
                raise ParseError("too_complex", "a number has too many digits")
            value = Fraction(literal)
            decimals = len(literal.split(".")[1]) if "." in literal else None
            index = number.end()
            suffix = _SCI_SUFFIX.match(text, index) if scientific else None
            if suffix:
                power = int(suffix.group(1))
                if abs(power) > _MAX_SCI_EXPONENT:
                    raise ParseError("too_complex", "a power of ten is too large")
                value *= Fraction(10) ** power
                decimals = max((decimals or 0) - power, 0)
                index = suffix.end()
            tokens.append(Token("num", literal, space, value, decimals))
            space = False
            continue
        letters = _LETTERS.match(text, index)
        if letters:
            run = letters.group(0)
            position = 0
            while position < len(run):
                rest = run[position:]
                lowered = rest.lower()
                word = next((w for w in _WORDS if lowered.startswith(w)), None)
                if word is not None and len(word) > 1:
                    end = index + position + len(word)
                    if word == "log" and position + 3 == len(run):
                        # log10( and log2( name the base in the function name.
                        base = re.match(r"(10|2)(?=\s*\()", text[end:])
                        if base:
                            tokens.append(Token("func", "log" + base.group(1), space))
                            space = False
                            position = len(run)
                            index = end + len(base.group(1)) - len(run)
                            continue
                    if word in _INFINITY_WORDS:
                        tokens.append(Token("inf", word, space))
                    elif word == "pi":
                        tokens.append(Token("const", "pi", space))
                    else:
                        tokens.append(Token("func", _FUNCTIONS[word], space))
                    position += len(word)
                else:
                    letter = rest[0]
                    if letter in variables or letter in constants:
                        tokens.append(Token("var", letter, space))
                    elif letter in ("e", "E"):
                        tokens.append(Token("const", "e", space))
                    else:
                        raise ParseError("unknown_name", f"'{run}' is not a known name")
                    position += 1
                space = False
            index += len(run)
            continue
        if char == "*" and text.startswith("**", index):
            tokens.append(Token("op", "^", space))
            index += 2
        elif char in _OPERATORS:
            tokens.append(Token("op", char, space))
            index += 1
        else:
            raise ParseError("syntax", f"unexpected character {char!r}")
        space = False
    if not tokens:
        raise ParseError("empty", "there is no answer text")
    return tokens


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------

_CLOSERS = {"(": ")", "[": "]"}


class _Parser:
    def __init__(self, tokens: list[Token], *, tight: bool, log10: bool) -> None:
        self.tokens = tokens
        self.pos = 0
        self.tight = tight
        self.log10 = log10
        self.bare_log = False
        self.depth = 0
        self.abs_depth = 0

    # -- token helpers ------------------------------------------------------

    def _peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _next(self) -> Token:
        if self.pos >= len(self.tokens):
            raise ParseError("syntax", "the answer ends too early")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def _at(self, text: str) -> bool:
        token = self._peek()
        return token is not None and token.kind == "op" and token.text == text

    def _expect(self, text: str) -> None:
        if not self._at(text):
            raise ParseError("syntax", f"expected '{text}'")
        self.pos += 1

    def _enter(self) -> None:
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise ParseError("too_complex", "the answer is nested too deeply")

    # -- grammar ------------------------------------------------------------

    def parse(self) -> Node:
        node = self._expr()
        if self.pos != len(self.tokens):
            raise ParseError("syntax", f"unexpected '{self.tokens[self.pos].text}'")
        return node

    def _expr(self) -> Node:
        self._enter()
        node = self._term()
        while self._at("+") or self._at("-"):
            op = self._next().text
            node = Bin(op, node, self._term())
        self.depth -= 1
        return node

    def _starts_factor(self, token: Token) -> bool:
        """Tell whether ``token`` begins a factor multiplied without a sign."""
        if token.kind == "num":
            # "2 1/3", "x2" and ")2" have no single standard meaning.
            raise ParseError("ambiguous_notation", "a number directly after another value")
        if token.kind in ("var", "const", "inf", "func"):
            return True
        if token.kind == "op" and token.text in ("(", "["):
            return True
        if token.kind == "op" and token.text == "|":
            return self.abs_depth == 0
        return False

    def _term(self) -> Node:
        node = self._unary()
        while True:
            token = self._peek()
            if token is None:
                break
            if token.kind == "op" and token.text in ("*", "/"):
                self.pos += 1
                right = self._unary()
                if token.text == "/" and self.tight:
                    right = self._absorb(right)
                node = Bin(token.text, node, right)
            elif token.kind == "op" and (
                token.text in ("+", "-", ")", "]", ",", "}", "!")
                or (token.text == "|" and self.abs_depth > 0)
            ):
                break
            elif self._starts_factor(token):
                node = Bin("*", node, self._power())
            else:
                break
        return node

    def _unary(self) -> Node:
        if self._at("-"):
            self.pos += 1
            self._enter()
            node = Neg(self._unary())
            self.depth -= 1
            return node
        if self._at("+"):
            self.pos += 1
            return self._unary()
        return self._power()

    def _power(self) -> Node:
        base = self._postfix()
        if self._at("^"):
            self.pos += 1
            return Bin("^", base, self._exponent())
        return base

    def _exponent(self) -> Node:
        self._enter()
        if self._at("-"):
            self.pos += 1
            node: Node = Neg(self._exponent())
        elif self._at("+"):
            self.pos += 1
            node = self._exponent()
        else:
            node = self._postfix()
            if self.tight:
                node = self._absorb(node, in_exponent=True)
            if self._at("^"):
                self.pos += 1
                node = Bin("^", node, self._exponent())
        self.depth -= 1
        return node

    def _absorb(self, node: Node, *, in_exponent: bool = False) -> Node:
        """In the tight reading, ``1/2x`` is ``1/(2x)`` and ``e^2x`` is ``e^(2x)``.

        In an exponent only variables and pi are absorbed, so that
        ``x^2e^3x`` is ``x^2`` times ``e^(3x)`` and ``e^3x(x+1)`` is
        ``e^(3x)`` times ``(x+1)``.
        """
        while True:
            token = self._peek()
            if token is None or token.space:
                return node
            previous = self.tokens[self.pos - 1]
            if previous.kind not in ("num", "var", "const"):
                return node
            if in_exponent and (token.kind not in ("var", "const") or token.text == "e"):
                return node
            if token.kind in ("var", "const", "func") or (token.kind == "op" and token.text == "("):
                node = Bin("*", node, self._power())
            else:
                return node

    def _postfix(self) -> Node:
        node = self._primary()
        while self._at("!"):
            self.pos += 1
            node = Fact(node)
        return node

    def _primary(self) -> Node:
        token = self._next()
        if token.kind == "num":
            assert token.value is not None
            return Num(token.value, token.decimals)
        if token.kind == "var":
            return Sym(token.text)
        if token.kind == "const":
            return Const(token.text)
        if token.kind == "inf":
            return Inf()
        if token.kind == "func":
            return self._function(token)
        if token.text in _CLOSERS:
            # Inside brackets a bar opens a new absolute value.
            saved, self.abs_depth = self.abs_depth, 0
            node = self._expr()
            self._expect(_CLOSERS[token.text])
            self.abs_depth = saved
            return node
        if token.text == "|":
            self.abs_depth += 1
            inner = self._expr()
            self._expect("|")
            self.abs_depth -= 1
            return Call("abs", (inner,))
        raise ParseError("syntax", f"unexpected '{token.text}'")

    def _whole_number(self) -> Num:
        token = self._next()
        if (
            token.kind != "num"
            or token.value is None
            or token.decimals is not None
            or token.value.denominator != 1
        ):
            raise ParseError("syntax", "expected a whole number")
        return Num(token.value)

    def _bracketed_whole_number(self) -> Num:
        if self._at("("):
            self.pos += 1
            number = self._whole_number()
            self._expect(")")
            return number
        return self._whole_number()

    def _function(self, token: Token) -> Node:
        name = token.text
        base: Num | None = None
        power: Num | None = None
        if name == "log" and self._at("_"):
            self.pos += 1
            base = self._bracketed_whole_number()
            if base.value < 2:
                raise ParseError("syntax", "the base of a logarithm must be at least 2")
        if self._at("^"):
            # sin^2 x means (sin x)^2; sin^-1 x has two meanings and is refused.
            self.pos += 1
            if self._at("-") or (self._at("(") and self._minus_follows()):
                raise ParseError("ambiguous_notation", "a negative power of a function name")
            power = self._bracketed_whole_number()
        args = self._arguments(name)
        if name == "log":
            if len(args) != 1:
                raise ParseError("ambiguous_notation", "a logarithm with two arguments")
            if base is not None:
                node: Node = Call("logb", (base, args[0]))
            else:
                self.bare_log = True
                node = Call("log10" if self.log10 else "ln", (args[0],))
        elif name in ("log10", "log2"):
            if len(args) != 1:
                raise ParseError("syntax", f"{name} takes one argument")
            node = Call(name, (args[0],))
        elif name == "root":
            if len(args) != 2:
                raise ParseError("syntax", "root takes a value and an index")
            node = Call("root", (args[0], args[1]))
        else:
            if len(args) != 1:
                raise ParseError("syntax", f"{name} takes one argument")
            node = Call(name, (args[0],))
        if power is not None:
            node = Bin("^", node, power)
        return node

    def _minus_follows(self) -> bool:
        following = self.tokens[self.pos + 1] if self.pos + 1 < len(self.tokens) else None
        return following is not None and following.kind == "op" and following.text == "-"

    def _arguments(self, name: str) -> list[Node]:
        if self._at("("):
            self.pos += 1
            self._enter()
            saved, self.abs_depth = self.abs_depth, 0
            args = [self._expr()]
            while self._at(","):
                self.pos += 1
                args.append(self._expr())
            self._expect(")")
            self.abs_depth = saved
            self.depth -= 1
            return args
        if self._at("|") or self._at("["):
            return [self._primary()]
        return [self._bare_argument(name)]

    def _bare_argument(self, name: str) -> Node:
        """Read the argument of ``sin 2x`` or ``ln 2``: written without brackets."""
        factors: list[Node] = []
        token = self._peek()
        single = name in _SINGLE_TOKEN_ARGUMENT and not self.tight
        if token is not None and token.kind == "num":
            factors.append(self._primary())
        while not (single and factors):
            token = self._peek()
            if token is None or token.kind not in ("var", "const"):
                break
            if factors and name in _SINGLE_TOKEN_ARGUMENT and token.space:
                break
            factor = self._primary()
            if self._at("^"):
                self.pos += 1
                factor = Bin("^", factor, self._exponent())
            factors.append(factor)
        if not factors:
            raise ParseError("syntax", f"{name} has no argument")
        node = factors[0]
        for factor in factors[1:]:
            node = Bin("*", node, factor)
        return node


@dataclass(frozen=True, slots=True)
class Reading:
    """One way of reading an answer, with the conventions that it used."""

    node: Node
    notes: tuple[str, ...] = ()


def parse_expression(
    text: str,
    *,
    variables: Collection[str] = (),
    constants: Collection[str] = (),
    strict: bool = False,
) -> list[Reading]:
    """Read one expression from normalised text.

    Returns every standard reading of the text, most literal first.  With
    ``strict`` there is one reading: ``log`` is the natural logarithm, a
    number next to a letter multiplies at the usual precedence, ``2e3`` is
    not read as a power of ten, and a whole number before a fraction
    multiplies it.

    Raises:
        ParseError: no reading is possible.
    """
    texts = [(text.replace(_MIXED_MARK, ""), False)]
    if not strict and _MIXED_LATEX.search(text):
        mixed = _MIXED_LATEX.sub(r"(\1+\2/\3)", text).replace(_MIXED_MARK, "")
        texts.append((mixed, True))
    readings: list[Reading] = []
    first_error: ParseError | None = None
    for plain, mixed_number in texts:
        scientific_options = [False]
        if not strict and _SCI_ANYWHERE.search(plain):
            scientific_options.append(True)
        for scientific in scientific_options:
            try:
                tokens = _tokenize(plain, variables, constants, scientific)
            except ParseError as error:
                first_error = first_error or error
                continue
            for tight in (False,) if strict else (False, True):
                for log10 in (False,) if strict else (False, True):
                    parser = _Parser(tokens, tight=tight, log10=log10)
                    try:
                        node = parser.parse()
                    except ParseError as error:
                        first_error = first_error or error
                        continue
                    if log10 and not parser.bare_log:
                        continue
                    notes = tuple(
                        note
                        for note, used in (
                            ("mixed number", mixed_number),
                            ("scientific notation", scientific),
                            ("tight multiplication", tight),
                            ("log base 10", log10),
                        )
                        if used
                    )
                    if all(existing.node != node for existing in readings):
                        readings.append(Reading(node, notes))
    if not readings:
        raise first_error or ParseError("syntax", "the answer could not be read")
    return readings


def split_items(text: str, *, words: bool = False) -> list[str]:
    """Split a list of values at the top-level commas (and semicolons).

    One pair of brackets around the whole list is removed first.  With
    ``words`` the list is also split at the words "and" and "or".
    """
    text = text.strip()
    pairs = {"(": ")", "[": "]", "{": "}"}
    if text and text[0] in pairs and text.endswith(pairs[text[0]]):
        depth = 0
        wraps = True
        for index, char in enumerate(text):
            if char in pairs:
                depth += 1
            elif char in pairs.values():
                depth -= 1
                if depth == 0 and index != len(text) - 1:
                    wraps = False
                    break
        if wraps and _has_top_level_separator(text[1:-1], words):
            text = text[1:-1]
    if words:
        text = re.sub(r"\s+(?:and|or)\s+", ",", text)
        text = re.sub(r",\s*,", ",", text)
    items: list[str] = []
    depth = 0
    current: list[str] = []
    for char in text:
        if char in pairs:
            depth += 1
        elif char in pairs.values():
            depth -= 1
        if char in ",;" and depth == 0:
            items.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    items.append("".join(current).strip())
    return items


def _has_top_level_separator(text: str, words: bool) -> bool:
    depth = 0
    for char in text:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char in ",;" and depth == 0:
            return True
    return bool(words and re.search(r"\s(?:and|or)\s", text))
