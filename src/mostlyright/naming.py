"""The names of the project.

People read "Mostly Right".  The program has the same name in one word,
``mostlyright``: its package, its command, its Inspect tasks and its folders
on a server.

At first the program had the project's working name, ``knownanswer``.  The
logs that were made under that name keep it, in their file names and in the
names of their tasks: a log is a record of a run and is not rewritten.  They
are read like every other log (see ``earlier_name``).
"""

#: The name on the page and in messages.
NAME = "Mostly Right"

#: The name of the program: of its package, its command and its tasks.
PROGRAM = "mostlyright"

#: The name of the program in the logs that were made before it was renamed.
EARLIER_PROGRAM = "knownanswer"

#: The full title, for a citation; CITATION.cff gives the same.
TITLE = f"{NAME}: how often AI models answer course questions correctly, by subject"

#: Who wrote the program and its questions: the author of what its DOI leads to, whoever makes
#: a guide with it.  CITATION.cff gives the same name.
PROGRAM_AUTHOR = "Mykola Korolov"

#: The guide whose steps `plan.toml` lists; CITATION.cff gives the same address.  Another guide
#: that is made with the program announced none of them.
HOME = "https://mostlyright.org/"

#: What the guide is about, for search engines and link previews.
DESCRIPTION = (
    f"{NAME} measures how often AI models answer course questions right, wrong or not at "
    "all, subject by subject, and warns where a model is often wrong. Every answer is "
    "checked by computation, and every reply is published."
)


def earlier_name(task: str) -> str:
    """Return the name that a task of the program had before the program was renamed."""
    return EARLIER_PROGRAM + task.removeprefix(PROGRAM) if task.startswith(PROGRAM) else task
