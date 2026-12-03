# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""búsqueda de palabras clave que tolera cómo escribe la gente de verdad.

``página`` también encuentra ``pagina`` y ``páginas``, y ``no funciona`` también
encuentra ``no le funciona`` y ``no me funcionan``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache

# pronombres que la gente pone en el medio de una frase: "no LE funciona", "se NOS cayó"
_FILLERS = "me|te|se|le|les|nos|lo|la|los|las"

Span = tuple[int, int]


def normalize(text: str) -> str:
    """pasa a minúsculas y saca las tildes."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@lru_cache(maxsize=4096)
def _pattern(keyword: str) -> re.Pattern[str]:
    words = [re.escape(word) for word in normalize(keyword).split()]
    # entre las palabras puede haber pronombres, pero no un salto de línea ni puntuación
    phrase = rf"[ \t]+(?:(?:{_FILLERS})[ \t]+)*".join(words)
    # final opcional para plurales simples: clienteS, devolucionES, funcionaN
    return re.compile(rf"(?<!\w){phrase}(?:s|es|n)?(?!\w)")


def find_keywords(text: str, keywords: Iterable[str]) -> set[str]:
    """devuelve las palabras clave que aparecen en el texto.

    si una está adentro de otra más larga, cuenta solo la larga: en "no es
    urgente", la frase "no es urgente" tapa a "urgente".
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
