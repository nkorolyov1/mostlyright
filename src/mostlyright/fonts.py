"""The typefaces of the pages: two open families, which the site serves itself.

Headings are set in Besley and everything else in Libre Franklin.  Both are
under the SIL Open Font License, whose text lies beside each file here and in
the folder `fonts` of the site.  The files hold the Latin letters, figures and
marks that the pages use; a sign that they lack, such as a Greek letter, comes
from a typeface of the reader's device.  A page names the files by a relative
address, so a browser asks no other site for them, and a page that is shown
without its site falls back on the typefaces of the device.
"""

from __future__ import annotations

from functools import cache
from importlib import resources

#: The folder of the typefaces beside the main page.
FOLDER = "fonts/"

#: The files, as (file, family, style, weights): a file with two weights holds every
#: weight between them.
FACES = (
    ("besley.woff2", "Besley", "normal", "600 800"),
    ("libre-franklin.woff2", "Libre Franklin", "normal", "400 700"),
    ("libre-franklin-italic.woff2", "Libre Franklin", "italic", "400"),
)

#: The licence texts that go with the files, by family.
LICENCE_OF = {"Besley": "OFL-Besley.txt", "Libre Franklin": "OFL-LibreFranklin.txt"}
LICENCES = tuple(LICENCE_OF.values())

#: The signs that the files hold; a browser takes any other sign from another typeface.
SIGNS = (
    "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,"
    "U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"
)


def faces(root: str) -> str:
    """Return the rules that tell a page where its typefaces are.

    Args:
        root: the way from the page to the main page, such as "../"; empty on it.
    """
    return "".join(
        f'@font-face{{font-family:"{family}";font-style:{style};font-weight:{weights};'
        f'font-display:swap;src:url({root}{FOLDER}{name}) format("woff2");'
        f"unicode-range:{SIGNS}}}"
        for name, family, style, weights in FACES
    )


def credit(root: str) -> str:
    """Return a paragraph that names the typefaces and leads to their licence texts.

    Args:
        root: as for `faces`.
    """
    heads, rest = (
        f'<a href="{root}{FOLDER}{text}">{family}</a>' for family, text in LICENCE_OF.items()
    )
    return (
        f"<p>Headings are set in {heads} and everything else in {rest}. Both typefaces are "
        "under the SIL Open Font License 1.1; each name leads to its licence text. The site "
        "serves their files itself, so a browser asks no other site for them.</p>"
    )


@cache
def files() -> dict[str, bytes]:
    """Return the files of the typefaces and their licences, by their path from the main page."""
    folder = resources.files(__package__).joinpath("fonts")
    names = [name for name, *_ in FACES] + list(LICENCES)
    return {f"{FOLDER}{name}": folder.joinpath(name).read_bytes() for name in names}
