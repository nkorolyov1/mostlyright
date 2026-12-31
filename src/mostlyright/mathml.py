"""Mathematics on the page: the LaTeX of the questions, drawn as MathML.

Browsers draw MathML themselves, so the page still loads nothing from
elsewhere.  Only a part of LaTeX is read.  It has all that the questions of the
guide use: fractions, roots, powers and indices, fences, matrices, systems,
integrals, sums, limits and the usual functions.  It also has what a question
that was sent in often needs: dots, words in a formula and the sets of
numbers.  Anything else is shown as it is written, in code type, so that
nothing is drawn wrongly.

A text holds its formulas between dollar signs, or between ``\\(`` and ``\\)``.
A dollar sign of the text itself, as in an amount of money, has a backslash
before it: ``\\$20``.  The other signs that LaTeX writes in this way, as in
``5\\%`` and ``R\\&D``, are read too.
"""

from __future__ import annotations

import re
from html import escape

__all__ = [
    "Unknown",
    "in_formula",
    "latex_to_mathml",
    "shown_as_written",
    "stray_dollar",
    "text_with_math",
]


class Unknown(ValueError):
    """A part of the LaTeX that this module does not read."""


#: The signs that LaTeX writes with a backslash before them.
_SIGNS = frozenset("$%&#_{}")
#: The parts of a formula.  Words in it, as in \text{ if }, are one part, with their spaces.
_TOKEN = re.compile(
    r"\\text\s*\{(?:[^{}$\\~^]|\\[$%&#_{} ])*\}|\\[A-Za-z]+|\\.|[0-9]+(?:\.[0-9]+)?|\s+|.", re.S
)
#: What a text is cut at: a formula on a line of its own, a formula in the line, and a backslash
#: with the name or the sign after it.  A backslash takes that sign along, so \$ neither opens
#: nor closes a formula.
_MATH = re.compile(
    r"\$\$(?P<block>(?:\\.|[^\\])+?)\$\$"
    r"|\$(?P<line>(?:\\.|[^\\$])+)\$"
    r"|\\\[(?P<square>(?:\\[^\]]|[^\\])+?)\\\]"
    r"|\\\((?P<round>(?:\\[^)]|[^\\])+?)\\\)"
    r"|\\(?P<name>[A-Za-z]+|.)",
    re.S,
)
_LINE_END = re.compile(r"[ \t]*\n")
_DIGITS = re.compile(r"[0-9]+")
#: An interval in square brackets, which can point away from it: ]0, 1[.  It holds no word, as
#: the text between the dollar signs of "price [$], cost [$]" does.
_INTERVAL = re.compile(
    r"[\[\]](?!\s*[,;:])(?=[^\[\]]*[,;])"
    r"(?:(?:\\[A-Za-z]+|[A-Za-z])(?![A-Za-z])|\\[^A-Za-z]|[^\\\[\]A-Za-z])+[\[\]]"
)
#: How no formula begins or ends: with the end of a bracket, with the start of one, or with a
#: sign that stands between two things.
_NO_START = re.compile(r"[)\]},;:/]")
_NO_END = re.compile(r"(?<!\\)[(\[{/]\Z")
#: A sign that a formula can end with, but not when text follows directly: "$2 + 3 =$ ?" has a
#: gap for the answer, and in "$5-$x" the second dollar sign begins an amount.  The space \, and
#: the side in 0^+ are no signs of this kind.
_OPEN_END = re.compile(r"(?:(?<!\\)[,;:=]|(?<![\\^_])[+\-\u2013\u2014])\Z")
#: The letters of a currency before its dollar sign, as in US$20.
_CURRENCY = re.compile(r"(?<![A-Za-z\\])[A-Z]{1,3}\Z")
#: What stands after the last word of a sentence or of a part of it, or a gap: ____.
_WORD_END = re.compile(r"""[.,;:?!)\]'"\u2019\u201d_]*(?:\s|\Z)""")
#: The deepest nesting that is read.  The questions of the guide need less than a quarter of
#: it, and the reader of answers has the same limit.
_MAX_DEPTH = 40

_FUNCTIONS = frozenset({
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "arcsin",
    "arccos",
    "arctan",
    "sinh",
    "cosh",
    "tanh",
    "ln",
    "log",
    "exp",
    "det",
})
_IDENTIFIERS = {
    "infty": "\u221e",
    "partial": "\u2202",
    "alpha": "\u03b1",
    "beta": "\u03b2",
    "gamma": "\u03b3",
    "delta": "\u03b4",
    "epsilon": "\u03f5",
    "varepsilon": "\u03b5",
    "theta": "\u03b8",
    "lambda": "\u03bb",
    "mu": "\u03bc",
    "pi": "\u03c0",
    "rho": "\u03c1",
    "sigma": "\u03c3",
    "tau": "\u03c4",
    "phi": "\u03d5",
    "varphi": "\u03c6",
    "omega": "\u03c9",
    "dots": "\u2026",
    "ldots": "\u2026",
    "cdots": "\u22ef",
    "$": "$",
    "%": "%",
    "&": "&",
    "#": "#",
    "_": "_",
}
#: The sets of numbers, by the letter that \mathbb is given.
_NUMBER_SETS = {"N": "\u2115", "Z": "\u2124", "Q": "\u211a", "R": "\u211d", "C": "\u2102"}
_OPERATORS = {
    "to": "\u2192",
    "rightarrow": "\u2192",
    "cdot": "\u22c5",
    "times": "\u00d7",
    "pm": "\u00b1",
    "le": "\u2264",
    "leq": "\u2264",
    "ge": "\u2265",
    "geq": "\u2265",
    "ne": "\u2260",
    "neq": "\u2260",
    "in": "\u2208",
    "langle": "\u27e8",
    "rangle": "\u27e9",
    "{": "{",
    "}": "}",
}
#: Large operators: the character, and where their limits go.
_LARGE = {
    "int": ("\u222b", "beside"),
    "iint": ("\u222c", "beside"),
    "iiint": ("\u222d", "beside"),
    "oint": ("\u222e", "beside"),
    "sum": ("\u2211", "under"),
    "prod": ("\u220f", "under"),
    "lim": ("lim", "under"),
}
#: Accents: the character that is put over a letter, as the bar of a mean and the hat of an
#: estimate.
_ACCENTS = {"bar": "\u203e", "hat": "\u02c6"}
_SPACES = {",": "0.1667em", ":": "0.2222em", ";": "0.2778em", " ": "0.25em", "quad": "1em"}
_CHARACTERS = {
    "+": "+",
    "-": "\u2212",
    "=": "=",
    "<": "<",
    ">": ">",
    ",": ",",
    ";": ";",
    ":": ":",
    "!": "!",
    "/": "/",
    "(": "(",
    ")": ")",
    "[": "[",
    "]": "]",
    "|": "|",
    "'": "\u2032",
    ".": ".",
}
#: Characters after which a minus or a plus is a sign, not an operation.
_EXPECTING = frozenset({"+", "-", "=", "<", ">", ",", ";", ":", "/", "(", "["})
#: Commands after which a minus or a plus is a sign.
_EXPECTING_COMMANDS = frozenset({
    "to",
    "rightarrow",
    "cdot",
    "times",
    "pm",
    "le",
    "leq",
    "ge",
    "geq",
    "ne",
    "neq",
    "in",
    "langle",
    "{",
})
#: What makes a fenced part tall enough for its fences to stretch.
_TALL = ("<mfrac", "<mtable", "<munder", "<mover", "<msubsup", "<msqrt", "<mroot")
_THIN_SPACE = '<mspace width="0.1667em"></mspace>'

_FENCES = {
    "(": "(",
    ")": ")",
    "[": "[",
    "]": "]",
    "\\{": "{",
    "\\}": "}",
    "|": "|",
    "\\|": "\u2016",
    "\\langle": "\u27e8",
    "\\rangle": "\u27e9",
    ".": "",
}
#: Environments: the fences around their table.
_ENVIRONMENTS = {
    "matrix": ("", ""),
    "pmatrix": ("(", ")"),
    "bmatrix": ("[", "]"),
    "vmatrix": ("|", "|"),
    "cases": ("{", ""),
}


def _row(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"<mrow>{''.join(items)}</mrow>"


#: Fences written as plain characters: drawn at their own size, as in TeX.
_PLAIN_FENCES = frozenset({"(", ")", "[", "]", "{", "}", "|", "\u27e8", "\u27e9"})


def _mo(text: str) -> str:
    return f"<mo>{escape(text)}</mo>" if text else ""


def _plain_mo(text: str) -> str:
    """Return an operator; a fence written as a plain character does not stretch."""
    if text in _PLAIN_FENCES:
        return f'<mo stretchy="false">{escape(text)}</mo>'
    return _mo(text)


def _words_in_formula(token: str) -> str:
    r"""Return the words of a \text{...} as HTML, with no-break spaces.

    A plain space at one of their ends would not be drawn.
    """
    words = re.sub(r"\\(.)", r"\1", token[token.index("{") + 1 : -1])
    return escape(re.sub(r"\s+", "\u00a0", words), quote=False)


class _Reader:
    """Reads one formula, token by token."""

    def __init__(self, tex: str) -> None:
        self.tokens = [token for token in _TOKEN.findall(tex) if not token.isspace()]
        self.at = 0
        self.depth = 0

    def enter(self) -> None:
        """Go one level deeper; whoever calls this takes the level off again."""
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            raise Unknown("the formula is nested too deeply")

    def peek(self) -> str | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise Unknown("the formula ends too early")
        self.at += 1
        return token

    def expect(self, wanted: str) -> None:
        found = self.take()
        if found != wanted:
            raise Unknown(f"{wanted} was expected, not {found}")

    def formula(self) -> str:
        items = self.row(frozenset())
        if self.peek() is not None:
            raise Unknown(f"{self.peek()} is out of place")
        return _row(items) if items else "<mrow></mrow>"

    def row(self, stops: frozenset[str]) -> list[str]:
        # A closing token that is not expected here is read by `atom`, which refuses it.
        # At the start of a row, or after an operator, a minus or a plus is a sign: it
        # is put in one row with what it applies to, so that it is drawn without the
        # spaces of an operation.  As in TeX, a function name after a value gets a
        # thin space.
        self.enter()
        items: list[str] = []
        expecting = True
        while (token := self.peek()) is not None and token not in stops:
            if token in ("-", "+") and expecting:
                self.take()
                sign = _mo(_CHARACTERS[token])
                if self.peek() is None or self.peek() in stops:
                    items.append(sign)
                    continue
                shown, kind = self.scripted()
                items.append(f"<mrow>{sign}{shown}</mrow>")
                # After a sign and an opening bracket, as in -(-47), a minus is a sign again.
                expecting = kind == "operator"
                continue
            shown, kind = self.scripted()
            if kind == "function" and not expecting:
                items.append(_THIN_SPACE)
            items.append(shown)
            if kind != "space":
                expecting = kind == "operator"
        self.depth -= 1
        return items

    def scripted(self) -> tuple[str, str]:
        """Return an atom with its scripts, and its kind (see `atom`)."""
        base, kind = self.atom()
        below = above = None
        while self.peek() in ("^", "_"):
            mark = self.take()
            argument = self.argument()
            if mark == "^":
                if above is not None:
                    raise Unknown("two superscripts")
                above = argument
            else:
                if below is not None:
                    raise Unknown("two subscripts")
                below = argument
        if below is None and above is None:
            shown = base
        elif kind == "under":
            if below is not None and above is not None:
                shown = f"<munderover>{base}{below}{above}</munderover>"
            elif below is not None:
                shown = f"<munder>{base}{below}</munder>"
            else:
                shown = f"<mover>{base}{above}</mover>"
        elif below is not None and above is not None:
            shown = f"<msubsup>{base}{below}{above}</msubsup>"
        elif below is not None:
            shown = f"<msub>{base}{below}</msub>"
        else:
            shown = f"<msup>{base}{above}</msup>"
        # A function name is followed by the invisible sign of a function applied.
        if kind == "function":
            return f"{shown}<mo>\u2061</mo>", kind
        if kind == "under" and base.startswith("<mi>"):
            # A limit written in letters, such as lim, is spaced like a function name.
            return f"{shown}{_THIN_SPACE}", "operator"
        return shown, "operator" if kind in ("under", "beside") else kind

    def argument(self) -> str:
        """Return a script or an argument: a group in braces, or one token."""
        token = self.peek()
        if token == "{":
            return self.group()
        if token is not None and token[0].isdigit() and len(token) > 1:
            # Without braces, x^23 is x squared, followed by 3.
            self.tokens[self.at] = token[1:]
            return f"<mn>{token[0]}</mn>"
        self.enter()
        base, kind = self.atom()
        self.depth -= 1
        if kind in ("function", "under", "beside"):
            raise Unknown("a function or a large operator as an argument")
        return base

    def group(self) -> str:
        self.expect("{")
        items = self.row(frozenset({"}"}))
        self.expect("}")
        return _row(items) if items else "<mrow></mrow>"

    def word(self) -> str:
        self.expect("{")
        letters = []
        while (token := self.take()) != "}":
            letters.append(token)
        return "".join(letters)

    def atom(self) -> tuple[str, str]:
        """Return one atom, and its kind.

        The kind is plain (a value), operator (after which a minus is a sign),
        function, under or beside (a large operator, with its limits under it
        or beside it), or space.
        """
        token = self.take()
        if token == "{":
            self.at -= 1
            return self.group(), "plain"
        if token[0].isdigit():
            return f"<mn>{token}</mn>", "plain"
        if len(token) == 1 and token.isascii() and token.isalpha():
            return f"<mi>{token}</mi>", "plain"
        if token in _CHARACTERS:
            kind = "operator" if token in _EXPECTING else "plain"
            return _plain_mo(_CHARACTERS[token]), kind
        if token.startswith("\\"):
            return self.command(token[1:])
        raise Unknown(f"the character {token!r}")

    def command(self, name: str) -> tuple[str, str]:
        if name in ("frac", "dfrac", "tfrac"):
            top = self.argument()
            bottom = self.argument()
            return f"<mfrac>{top}{bottom}</mfrac>", "plain"
        if name == "sqrt":
            if self.peek() == "[":
                self.take()
                index = self.row(frozenset({"]"}))
                self.expect("]")
                return f"<mroot>{self.argument()}{_row(index)}</mroot>", "plain"
            return f"<msqrt>{self.argument()}</msqrt>", "plain"
        if name in _ACCENTS:
            sign = f'<mo stretchy="false">{_ACCENTS[name]}</mo>'
            return f'<mover accent="true">{self.argument()}{sign}</mover>', "plain"
        if name == "left":
            return self.fenced(), "plain"
        if name == "begin":
            return self.environment(), "plain"
        if name in _FUNCTIONS:
            return f"<mi>{name}</mi>", "function"
        if name in _LARGE:
            sign, place = _LARGE[name]
            base = f"<mi>{sign}</mi>" if sign.isalpha() else _mo(sign)
            return base, place
        if name in _IDENTIFIERS:
            return f"<mi>{escape(_IDENTIFIERS[name])}</mi>", "plain"
        if name == "mathbb":
            letter = self.word() if self.peek() == "{" else self.take()
            if letter not in _NUMBER_SETS:
                raise Unknown(f"the letter {letter} in \\mathbb")
            return f"<mi>{_NUMBER_SETS[letter]}</mi>", "plain"
        if name.startswith("text") and name.endswith("}"):
            return f"<mtext>{_words_in_formula(name)}</mtext>", "plain"
        if name in _OPERATORS:
            kind = "operator" if name in _EXPECTING_COMMANDS else "plain"
            return _plain_mo(_OPERATORS[name]), kind
        if name in _SPACES:
            return f'<mspace width="{_SPACES[name]}"></mspace>', "space"
        if name == "!":
            return "", "space"
        raise Unknown(f"the command \\{name}")

    def fence(self) -> str:
        token = self.take()
        if token not in _FENCES:
            raise Unknown(f"the fence {token}")
        return _FENCES[token]

    def fenced(self) -> str:
        """Return a part between fences.

        The fences stretch only around a tall part, such as a fraction: around a
        flat one, stretched fences would be drawn with wide spaces.
        """
        opening = self.fence()
        inner = "".join(self.row(frozenset({"\\right"})))
        self.expect("\\right")
        closing = self.fence()
        if any(tag in inner for tag in _TALL):
            return f"<mrow>{_mo(opening)}{inner}{_mo(closing)}</mrow>"
        flat = [
            f'<mo stretchy="false">{escape(fence)}</mo>' if fence else ""
            for fence in (opening, closing)
        ]
        return f"<mrow>{flat[0]}{inner}{flat[1]}</mrow>"

    def environment(self) -> str:
        name = self.word()
        if name not in _ENVIRONMENTS:
            raise Unknown(f"the environment {name}")
        rows: list[list[str]] = []
        cells: list[str] = []
        while True:
            items = self.row(frozenset({"&", "\\\\", "\\end"}))
            cells.append(_row(items) if items else "")
            token = self.take()
            if token == "&":
                continue
            if any(cells):
                rows.append(cells)
            cells = []
            if token == "\\end":
                break
        if self.word() != name:
            raise Unknown(f"the environment {name} is not closed")
        table = "".join(
            "<mtr>" + "".join(f"<mtd>{cell}</mtd>" for cell in row) + "</mtr>" for row in rows
        )
        opening, closing = _ENVIRONMENTS[name]
        kind = ' class="cases"' if name == "cases" else ""
        return f"<mrow>{_mo(opening)}<mtable{kind}>{table}</mtable>{_mo(closing)}</mrow>"


def latex_to_mathml(tex: str, *, block: bool = False) -> str:
    """Return one formula as a MathML element.

    Raises:
        Unknown: the formula uses LaTeX that this module does not read.
    """
    inner = _Reader(tex).formula()
    shown = ' display="block"' if block else ""
    return f"<math{shown}>{inner}</math>"


def _formula(found: re.Match[str]) -> tuple[str, bool]:
    """Return the LaTeX of a formula in a text, and whether it has a line of its own."""
    own_line = found["block"] or found["square"]
    return own_line or found["line"] or found["round"], own_line is not None


def _words(text: str) -> str:
    """Return a part of a text without formulas as HTML; its line breaks stay line breaks."""
    return escape(text, quote=False).replace("\n", "<br>")


def text_with_math(text: str) -> str:
    r"""Return a text with its formulas as HTML, the formulas drawn.

    A formula stands between $ signs or between \( and \), and one with a line of its own
    between $$ signs or between \[ and \].  One that cannot be read is shown as it is
    written, in code type.  \$ is a dollar sign of the text, \% a percent sign, and a line
    break stays one.
    """
    parts = []
    at = 0
    for found in _MATH.finditer(text):
        parts.append(_words(text[at : found.start()]))
        at = found.end()
        if found["name"] is not None:
            parts.append(_words(found["name"] if found["name"] in _SIGNS else found[0]))
            continue
        tex, own_line = _formula(found)
        try:
            parts.append(latex_to_mathml(tex, block=own_line))
        except Unknown:
            parts.append(f"<code>{escape(found[0], quote=False)}</code>")
            continue
        # A formula that is drawn on a line of its own ends that line itself.
        if own_line and (end := _LINE_END.match(text, at)):
            at = end.end()
    parts.append(_words(text[at:]))
    return "".join(parts)


def in_formula(text: str, at: int) -> bool:
    """Tell whether a place in a text lies inside one of its formulas."""
    return any(
        found.start() < at < found.end() for found in _MATH.finditer(text) if found["name"] is None
    )


def _currency(text: str) -> str:
    """Return the letters of a currency at the end of a text, or an empty text."""
    letters = _CURRENCY.search(text[-4:])
    return letters[0] if letters else ""


def _cut_off(text: str, found: re.Match[str]) -> bool:
    """Tell whether what stands between two dollar signs begins or ends as no formula does.

    So it does in "the cost ($) and the price ($)", in "US$/kg or US$/lb", in "US$x and US$y"
    and in "$5-$x".
    """
    line = _INTERVAL.sub("0", found["line"])
    if len(line) == 1:  # a sign alone, as in "one of <, = and >"
        return False
    if _NO_START.match(line) or _NO_END.search(line):
        return True
    currency = _currency(text[: found.start()])
    if currency and currency == _currency(line):
        return True
    before = text[: found.start()][-1:]
    joined = line.startswith("=") and not (before.isspace() or before in "([\"'")
    return joined or bool(_OPEN_END.search(line) and not _WORD_END.match(text, found.end()))


def stray_dollar(text: str) -> str:
    """Return the place of a dollar sign that belongs to no formula, or an empty text.

    `text_with_math` takes two dollar signs for the ends of a formula, whatever stands
    between them, so it would draw two amounts of money in a sentence as one formula.  What
    tells them apart is what a formula in the line does not have: a space directly inside
    its dollar signs, a digit directly after them, or an end that is no end of a formula.
    No rule on the signs finds every such place: a person has to read the text as well.
    """
    at = 0
    for found in _MATH.finditer(text):
        if "$" in text[at : found.start()]:
            break
        at = found.end()
        if found["name"] is not None:
            continue
        line = found["line"]
        if line is None:
            tex, _ = _formula(found)
            if "$" in re.sub(r"\\.", "", tex, flags=re.S):
                return found[0]
        elif digits := _DIGITS.match(text, at):
            return found[0] + digits[0]
        elif line != line.strip() or _cut_off(text, found):
            return found[0]
    lone = text.find("$", at)
    return text[lone:] if lone >= 0 else ""


def shown_as_written(text: str) -> list[str]:
    r"""Return the LaTeX of a text that a page shows as it is written, because it is not read.

    These are the formulas that cannot be read, and the commands outside a formula, such as
    \frac without dollar signs around it.
    """
    shown = []
    for found in _MATH.finditer(text):
        if found["name"] is not None:
            shown += [found[0]] if found["name"] not in _SIGNS else []
            continue
        try:
            latex_to_mathml(_formula(found)[0])
        except Unknown:
            shown.append(found[0])
    return shown
