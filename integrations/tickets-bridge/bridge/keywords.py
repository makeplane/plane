# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Keyword matching that tolerates how people really write.

``página`` also matches ``pagina`` and ``páginas``, and ``no funciona`` also
matches ``no le funciona`` and ``no me funcionan``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache

# Short pronouns people put in the middle of a phrase: "no LE funciona", "se NOS cayó".
_FILLERS = "me|te|se|le|les|nos|lo|la|los|las"

Span = tuple[int, int]


def normalize(text: str) -> str:
    """Lower case, without accents."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@lru_cache(maxsize=4096)
def _pattern(keyword: str) -> re.Pattern[str]:
    words = [re.escape(word) for word in normalize(keyword).split()]
    # Words may be separated by fillers, but not by a line break or punctuation.
    phrase = rf"[ \t]+(?:(?:{_FILLERS})[ \t]+)*".join(words)
    # Optional ending for simple plurals: clienteS, devolucionES, funcionaN.
    return re.compile(rf"(?<!\w){phrase}(?:s|es|n)?(?!\w)")


def find_keywords(text: str, keywords: Iterable[str]) -> set[str]:
    """Return the keywords present in the text.

    When one match is inside a longer one, only the longer counts: in "no es
    urgente", the keyword "no es urgente" hides "urgente".
    """
    normalized = normalize(text)
    spans: dict[str, list[Span]] = {
        keyword: [m.span() for m in _pattern(keyword).finditer(normalized)]
        for keyword in set(keywords)
        if keyword.strip()
    }
    every_span = {span for found in spans.values() for span in found}

    def hidden(span: Span) -> bool:
        return any(o != span and o[0] <= span[0] and span[1] <= o[1] for o in every_span)

    return {keyword for keyword, found in spans.items() if any(not hidden(span) for span in found)}
