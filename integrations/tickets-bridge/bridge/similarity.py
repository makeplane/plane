# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""compara tickets por sus palabras importantes, sin ia."""

from __future__ import annotations

import re

from .keywords import normalize

# palabras que no dicen de qué se trata el ticket (ya sin tildes)
_STOPWORDS = """
    a al algo alguien alguna alguno ahora aca ahi alla antes asi aun aunque ayer bien buen buena buenas bueno buenos cada
    casi como con contra cosa cosas cual cuales cualquier cuando cuanto de del desde despues dia dias dice dicen donde
    dos el ella ellas ellos en entonces entre era eran es esa esas ese eso esos esta estaba estamos estan estar estas este
    esto estos estoy favor fue fueron gracias ha hace hacer hacen haciendo hay hola hasta hoy igual ir ja la las le les lo
    los luego manana mas me mi mientras mis misma mismo mucha muchas mucho muchos muy nada nadie necesita necesitamos
    necesito ni ningun ninguna no nos nosotros nuestra nuestras nuestro nuestros o os otra otras otro otros para pasa
    pasan pasando pero persona personas pide piden pidio poco poder podemos podes podria porque por pueda puede pueden
    puedo pues que queda quedo queremos quien quienes quiere quieren quiero saber se sea ser si sido siempre sin sobre
    solo son soy su sus tal tambien tampoco tan tanto te tener tenemos tengo tiene tienen toda todas todavia todo todos
    tras tu tus un una unas uno unos urgente urgencia usa usar usted va vamos van ver vez veces vos voy ya yo
"""
STOPWORDS = frozenset(_STOPWORDS.split())

# son de casi todos los tickets, así que coincidir en estas vale la mitad
COMMON_WORDS = frozenset(normalize("web página sitio sistema tienda online cliente pedido").split())


def words(text: str) -> list[str]:
    """palabras importantes del texto, en orden y sin repetir."""
    found = re.findall(r"[^\W\d_]{3,}", normalize(text))
    return list(dict.fromkeys(word for word in found if word not in STOPWORDS))


def _singular(word: str) -> str:
    if len(word) > 5 and word.endswith("es") and word[-3] in "dlnrz":
        return word[:-2]
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def _weight(found: set[str]) -> float:
    return sum(0.5 if word in COMMON_WORDS else 1.0 for word in found)


# lo usan los repetidos, el ¿no es este? y los casos resueltos
def similarity(one: str, other: str, ignored: set[str]) -> float:
    """de 0 (nada que ver) a 1 (las mismas palabras importantes).

    ``ignored`` son las palabras del tipo de ticket ("no anda", "error"): dos errores distintos las
    comparten, así que no dicen si es el mismo problema.
    """
    skip = {_singular(word) for phrase in ignored for word in words(phrase)}
    first, second = ({_singular(word) for word in words(text)} - skip for text in (one, other))
    total = _weight(first) + _weight(second)
    return 2 * _weight(first & second) / total if total else 0.0
