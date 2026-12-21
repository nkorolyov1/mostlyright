# Question editions

Each `.jsonl` file in this folder is one edition: a fixed set of questions
with their reference answers. The first line describes the edition and holds
the SHA-256 digest of its questions. Every other line is one question.

| Edition | Questions | Use |
|---|---|---|
| `pilot` | 1,200 | a full run |
| `demo` | 120 | to see that a model and its key work; too small for any decision |

`knownanswer verify-edition NAME` builds an edition again from its name and
compares the result with the file.

## Licence

Copyright (c) 2026 Mykola Korolov.

The editions are licensed under the Creative Commons Attribution 4.0
International licence (CC BY 4.0):
<https://creativecommons.org/licenses/by/4.0/>. The text of the licence comes
with the package as `LICENSE-DATA`.

If you use an edition, name Mostly Right, the edition and its digest, so that
a reader can find exactly the questions you used.
