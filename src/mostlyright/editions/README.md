# Question editions

Each `.jsonl` file in this folder is one edition: a fixed set of questions
with their reference answers. The first line describes the edition and holds
the SHA-256 digest of its questions. Every other line is one question.
Section 6 of [docs/DATA.md](../../../docs/DATA.md) in the repository
describes every key, and shows how to read a file and how to check its
digest.

| Edition | Questions | Use |
|---|---|---|
| `pilot` | 1,200 | a full run |
| `demo` | 120 | to see that a model and its key work; too small for any decision |
| `harder-2026-12` | 600 | the harder questions, for the second table of the guide |
| `second-2026-12` | 1,200 | the second edition: the types of `pilot`, drawn again with new numbers |
| `units-2026-12` | 400 | questions of physics and chemistry, whose answer is a number with its unit |
| `geometry-2026-12` | 360 | questions of plane and solid geometry, whose answer is one exact number |
| `statistics-2026-12` | 360 | questions of probability and statistics, whose answer is one exact number or a pair of exact numbers |

A batch of questions that readers sent in is an edition too, named `readers-`
and four digits. Beside its `.jsonl` file stands the question file from which
it was made, `.toml`, with the sender's public entry and the computation of
each answer. A question that is withdrawn gets two more keys there,
`withdrawn` (the day) and `reason` (a sentence), and the edition stays as it
is. No batch is packaged yet.

`mostlyright verify-edition NAME` builds an edition again from its name and
its salt, and compares the result with the file. A batch of readers'
questions is made again from its question file, with every computation.

The salt of `harder-2026-12` is the output value of pulse 2077223 of chain 2
of the NIST Randomness Beacon, of 24 December 2026, 07:01 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2077223>.

The salt of `second-2026-12` is the output value of pulse 2078836 of the same
chain, of 25 December 2026, 09:54 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2078836>.
74 of its 1,200 questions are also questions of `pilot`.

The salt of `units-2026-12` is the output value of pulse 2079004 of the same
chain, of 25 December 2026, 12:42 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2079004>.

The salt of `geometry-2026-12` is the output value of pulse 2083667 of the
same chain, of 28 December 2026, 18:25 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2083667>.

The salt of `statistics-2026-12` is the output value of pulse 2084775 of the
same chain, of 29 December 2026, 12:53 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2084775>.

## Licence

Copyright (c) 2026 Mykola Korolov.

The editions are licensed under the Creative Commons Attribution 4.0
International licence (CC BY 4.0):
<https://creativecommons.org/licenses/by/4.0/>. The text of the licence comes
with the package as `LICENSE-DATA`.

If you use an edition, name Mostly Right, the edition and its digest, so that
a reader can find exactly the questions you used.
