"""
Translations: every text the code passes to tr(), ntr() or N_() has a
Spanish version with the same {placeholders}.
"""

import ast
import string
import unittest
from pathlib import Path

import i18n
from i18n import es

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ["api", "config", "detection", "platforms", "sync", "ui", "utils"]


def translatable_texts():
    """(text, file:line) for each literal passed to tr/ntr/N_ in the app's code"""
    files = [ROOT / "main.py"] + [p for d in SOURCE_DIRS for p in (ROOT / d).rglob("*.py")]
    found = []
    for path in files:
        tree = ast.parse(path.read_text(), str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            count = {"tr": 1, "N_": 1, "ntr": 2}.get(name)
            if count is None:
                continue
            where = f"{path.relative_to(ROOT)}:{node.lineno}"
            for arg in node.args[:count]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.append((arg.value, where))
    return found


def placeholders(text: str) -> set:
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


class TranslationTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_found_the_texts(self):
        self.assertGreater(len(translatable_texts()), 200)

    def test_every_text_has_spanish(self):
        missing = sorted({f"{where}: {text!r}" for text, where in translatable_texts()
                          if text not in es.TEXT})
        self.assertEqual(missing, [], "\n".join(missing))

    def test_placeholders_match(self):
        for text, spanish in es.TEXT.items():
            self.assertEqual(placeholders(text), placeholders(spanish), text)

    def test_no_unused_spanish(self):
        used = {text for text, _ in translatable_texts()}
        self.assertEqual(sorted(set(es.TEXT) - used), [])

    def test_tr(self):
        self.assertEqual(i18n.tr("Downloads"), "Downloads")
        i18n.set_language("es")
        self.assertEqual(i18n.tr("Downloads"), "Descargas")
        self.assertEqual(i18n.ntr("{n} GAME", "{n} GAMES", 1), "1 JUEGO")
        self.assertEqual(i18n.ntr("{n} GAME", "{n} GAMES", 3), "3 JUEGOS")
        self.assertEqual(i18n.tr("not in the table {x}", x=1), "not in the table 1")

    def test_resolve(self):
        self.assertEqual(i18n.resolve("es", ["en-US"]), "es")
        self.assertEqual(i18n.resolve("en", ["es-MX"]), "en")
        self.assertEqual(i18n.resolve("auto", ["es-MX", "en"]), "es")
        self.assertEqual(i18n.resolve("auto", ["fr-FR", "es_MX"]), "es")
        self.assertEqual(i18n.resolve("auto", ["fr-FR"]), "en")
        self.assertEqual(i18n.resolve("auto", []), "en")

    def test_lower_first(self):
        self.assertEqual(i18n.lower_first("Covers"), "covers")
        self.assertEqual(i18n.lower_first("Carpeta de BIOS"), "carpeta de BIOS")
        self.assertEqual(i18n.lower_first("ROMs folder"), "ROMs folder")
        self.assertEqual(i18n.lower_first("3D boxes"), "3D boxes")


if __name__ == "__main__":
    unittest.main()
