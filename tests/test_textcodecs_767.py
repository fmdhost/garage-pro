"""GitHub #767 (1.69.0): a Mac whose Python answers "unknown encoding: ascii" in the middle of a download, although it
knows ascii when tried on its own. The encodings package keeps a failed load for as long as the program runs, which is
how it is made to happen here, in a Python of its own."""
import pathlib
import re
import subprocess
import sys
import unittest

ENGINE = pathlib.Path(__file__).resolve().parents[1] / 'engine'
POISON = ("import encodings, pathlib, sys, tempfile, zipfile, io\n"
          "f = pathlib.Path(tempfile.mkdtemp()) / 'x'\n"
          "for n in ('ascii', 'cp437'): encodings._cache[n] = None\n")
WRITE = ("f.write_text('ab', 'ascii')\n"
         "b = io.BytesIO(); z = zipfile.ZipFile(b, 'w'); z.writestr('a.txt', 'x'); z.close()\n"
         "print(f.read_text('ascii'), zipfile.ZipFile(b).namelist())\n")


def python(code):
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, cwd=str(ENGINE))


class TheCodecIsLoadedAgain(unittest.TestCase):
    def test_the_players_error(self):
        r = python(POISON + WRITE)
        self.assertIn('LookupError: unknown encoding: ascii', r.stderr)

    def test_a_codec_python_gave_up_on_is_loaded_again(self):
        r = python("import sys; sys.path.insert(0, '.')\n" + POISON + 'import textcodecs\nassert textcodecs.MISSING == []\n' + WRITE)
        self.assertEqual((r.stdout.strip(), r.stderr), ("ab ['a.txt']", ''))

    def test_an_unknown_name_stays_unknown(self):
        r = python("import sys; sys.path.insert(0, '.')\nimport textcodecs, codecs\ncodecs.lookup('no-such-codec')")
        self.assertIn('LookupError: unknown encoding: no-such-codec', r.stderr)

    def test_the_app_loads_them_before_its_own_modules(self):
        src = (ENGINE / 'app.py').read_text('utf-8')
        self.assertLess(src.index('import textcodecs'), src.index('import money, garlic'))


class NoFileNeedsAscii(unittest.TestCase):
    def test_no_text_file_is_opened_as_ascii(self):
        """utf-8 reads and writes the same bytes, and Python has it without loading anything."""
        for p in ENGINE.rglob('*.py'):
            for line in p.read_text('utf-8').split('\n'):
                self.assertIsNone(re.search(r"(?:read_text|write_text)\([^#]*['\"]ascii['\"]|\bopen\([^#]*encoding=['\"]ascii", line), (p.name, line))


if __name__ == '__main__':
    unittest.main()
