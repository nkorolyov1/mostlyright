"""Mathematics on the page: the LaTeX of the questions, drawn as MathML.

Browsers draw MathML themselves, so the page still loads nothing from
elsewhere.  Only the part of LaTeX that the questions of the guide use is
read: fractions, roots, powers and indices, fences, matrices, systems,
integrals, sums, limits and the usual functions.  Anything else is shown as
it is written, in code type, so that nothing is drawn wrongly.
"""

from __future__ import annotations

import re
from html import escape

__all__ = ["Unknown", "latex_to_mathml", "text_with_math"]


class Unknown(ValueError):
    """A part of the LaTeX that this module does not read."""


_TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[0-9]+(?:\.[0-9]+)?|\s+|.", re.S)
_MATH = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)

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
}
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
_PLAIN_FENCES = frozenset({"(", ")", "[", "]", "|", "\u27e8", "\u27e9"})


def _mo(text: str) -> str:
    return f"<mo>{escape(text)}</mo>" if text else ""


def _plain_mo(text: str) -> str:
    """Return an operator; a fence written as a plain character does not stretch."""
    if text in _PLAIN_FENCES:
        return f'<mo stretchy="false">{escape(text)}</mo>'
    return _mo(text)


class _Reader:
    """Reads one formula, token by token."""

    def __init__(self, tex: str) -> None:
        self.tokens = [token for token in _TOKEN.findall(tex) if not token.isspace()]
        self.at = 0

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
        base, kind = self.atom()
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
            return f"<mi>{_IDENTIFIERS[name]}</mi>", "plain"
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


def text_with_math(text: str) -> str:
    """Return a text with formulas between $ or $$ signs as HTML, the formulas drawn.

    A formula that cannot be read is shown as it is written, in code type.
    """
    parts = []
    at = 0
    for match in _MATH.finditer(text):
        parts.append(escape(text[at : match.start()], quote=False))
        block = match.group(1) is not None
        tex = match.group(1) if block else match.group(2)
        try:
            parts.append(latex_to_mathml(tex, block=block))
        except Unknown:
            parts.append(f"<code>{escape(match.group(0), quote=False)}</code>")
        at = match.end()
    parts.append(escape(text[at:], quote=False))
    return "".join(parts)
