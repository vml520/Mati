"""
Accented words, looked for and found.

    python3 -m unittest tests.test_accents

Uses a store of its own in a temporary folder, and runs no model.
"""

import os
import sqlite3
import tempfile
import unittest

os.environ["MATI_HOME"] = tempfile.mkdtemp(prefix="mati-accents-")

from Mati import (accents, bridge, inquiry, notes, projects, radio, rapport, schedule,  # noqa: E402
                  speaker, vault)

SAID = (
    "Mañana tengo una cita con el médico en Hermosillo.",
    "A la niña le gustan las canciones de Cri-Cri.",
    "El café de Coatepec es mi favorito.",
    "The dentist moved my appointment to Friday.",
    "Hernán Cortés arrived at Tenochtitlan.",
    "La reunión del equipo es los miércoles.",
)


def store():
    path = os.path.join(tempfile.mkdtemp(prefix="mati-store-"), "notes.db")
    conn = sqlite3.connect(path)
    notes._ensure(conn)
    cols = {r[1]: r for r in conn.execute("PRAGMA table_info(notes)")}
    for i, body in enumerate(SAID):
        row = {"body": vault.seal(body),
               "source": "test", "wall_created": f"2026-12-0{i + 1}T10:00:00+00:00"}
        for name, info in cols.items():             # whatever else may not be empty
            if info[3] and info[4] is None and not info[5] and name not in row:
                row[name] = b"" if "BLOB" in info[2].upper() else 0
        conn.execute(f"INSERT INTO notes ({','.join(row)}) VALUES ({','.join('?' * len(row))})",
                     tuple(row.values()))
    conn.commit()
    conn.close()
    notes._IDF.update(n_notes=0, df={})
    return path


class Folding(unittest.TestCase):
    def test_fold(self):
        for said, is_ in (("Mañana", "manana"), ("NIÑA", "nina"), ("Teōtl", "teotl"), ("pingüino", "pinguino"),
                          ("man\u0303ana", "manana"), ("plain English, isn't it?", "plain english, isn't it?"),
                          ("", ""), (None, "")):
            self.assertEqual(accents.fold(said), is_)

    def test_plurals(self):
        for many, one in (("citas", "cita"), ("reuniones", "reunión"), ("canciones", "canción"), ("primes", "prime")):
            self.assertEqual(schedule._stem(many), schedule._stem(one))

    def test_english_stop_list_is_not_widened(self):
        for w in ("son", "sin", "once", "era", "hay", "dime", "pan", "red", "come"):
            self.assertNotIn(w, notes.SEARCH_STOP)


class Searching(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = store()

    def first(self, query):
        got = notes.search(query, k=1, db_path=self.db)
        return got[0]["body"] if got else None

    def test_finds_the_right_memory(self):
        for query, at in (("¿Qué tengo mañana?", 0), ("que tengo manana", 0), ("el medico", 0),
                          ("¿Qué canción le gusta a la niña?", 1), ("nina", 1), ("cafe", 2), ("café de Coatepec", 2),
                          ("When is the dentist?", 3), ("Hernan Cortes", 4), ("Who was Hernán?", 4),
                          ("las reuniones de los miercoles", 5)):
            self.assertEqual(self.first(query), SAID[at], query)

    def test_pieces_of_words_find_nothing(self):
        for piece in ("ana", "dico", "rcole"):
            self.assertIsNone(self.first(piece), piece)


class Elsewhere(unittest.TestCase):
    def test_names(self):
        for text, name in (("I'm José", "José"), ("My name is Begoña", "Begoña"), ("This is Íñigo", "Íñigo"),
                           ("I'm Anna", "Anna")):
            got = next((m.group(1) for p in speaker._TELLS for m in [p.search(text)] if m), None)
            self.assertEqual(got, name)
        self.assertFalse(any(p.search("I'm just checking") for p in speaker._TELLS))

    def test_names_elsewhere(self):
        for name in ("José", "Íñigo", "Begoña", "Anna"):
            self.assertEqual(rapport._ITS_ME.search(f"It's {name}.").group(1), name)
            self.assertEqual(bridge._NAME_IN_PROFILE.search(f"The person I talk to is called {name}.").group(1), name)
        self.assertEqual(bridge._NAME_IN_PROFILE.search("They are called Mary-Jane.").group(1), "Mary-Jane")
        self.assertIsNone(rapport._ITS_ME.search("i am tired"))

    def test_topics(self):
        self.assertTrue(schedule.on_topic("la mudanza a Mérida", "hablamos de la mudanza a merida"))
        self.assertEqual(inquiry._subject_words("canción mexicana"), inquiry._subject_words("cancion mexicana"))
        self.assertEqual(projects.stems("jardín"), projects.stems("jardin"))
        self.assertEqual(radio._norm("Música Latina"), radio._norm("musica-latina"))


if __name__ == "__main__":
    unittest.main()
