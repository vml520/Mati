"""
Accents, so that words with them can be found.

Memory is searched by its words, and the patterns that pick words out of a text
know only a to z. On their own they cut "mañana" into "ma" and "ana", and "José"
into "Jos". So text is folded first: "mañana" is looked for, and found, as
"manana".

⚠️ BOTH SIDES ARE FOLDED, THE QUESTION AND THE MEMORY. Many people type without
accents, and "que hice manana" has to find what was said with them. The price is
that "año" and "ano" are one word to a search. What is stored and shown keeps
its accents; only the comparison is folded.

⚠️ PLAIN ENGLISH IS UNTOUCHED. Text with nothing but a to z in it is only
lowercased, which is what the callers did before they read words.
"""

from __future__ import annotations

import unicodedata


def fold(text):
    """Lowercase, with accents taken off: "Teōtl" is "teotl"."""
    text = (text or "").lower()
    if text.isascii():
        return text
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if unicodedata.category(c) != "Mn")


# One capitalised name, accents and all: "José", "Íñigo", "Begoña".
_UPPER = "A-ZÀ-ÖØ-Þ"
_LOWER = "a-zß-öø-ÿ"
NAME = rf"[{_UPPER}][{_LOWER}]{{1,20}}"

# Words that say nothing of what a question is about, folded.
# ⚠️ ONLY THOSE THAT ARE NOT ALSO ENGLISH WORDS WITH A SUBJECT IN THEM: "son",
# "sin", "once", "era", "hay", "dime" and "pan" are left out, because the same list is
# used on both languages.
SPANISH_STOP = frozenset(
    "que cuando donde como quien quienes cual cuales por para con el la los las un una "
    "unos unas de del en lo le les se te tu tus mi mis yo ella ellos ellas nosotros usted "
    "ustedes es eres esta estas este esto estos estan estaba fue eran ser he "
    "ha han muy mas pero porque si ya sobre acerca dije dijiste dijo digo recuerdas "
    "recuerda acuerdas sabes".split())
