"""Os ficheiros do painel têm de chegar intactos ao navegador: um erro de sintaxe ou acentos estragados num só ficheiro
fazem desaparecer páginas inteiras (foi assim que a página da Vigil sumiu duas vezes)."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / 'web'
# UTF-8 lido como Windows-1252 e gravado outra vez: «ção» vira «Ã§Ã£o». Nunca há texto português assim.
MOJIBAKE = re.compile('[ÃÂ][\u0080-¿]')


class WebEncodingTests(unittest.TestCase):
    def test_no_double_encoded_text_and_no_bom(self):
        bad = []
        for path in sorted(list(WEB.rglob('*.js')) + list(WEB.rglob('*.css')) + list(WEB.rglob('*.html'))):
            raw = path.read_bytes()
            if raw.startswith(b'\xef\xbb\xbf'):
                bad.append(f'{path.relative_to(WEB)}: BOM no início')
            text = raw.decode('utf-8', errors='replace')
            found = MOJIBAKE.search(text)
            if found:
                line = text.count('\n', 0, found.start()) + 1
                bad.append(f'{path.relative_to(WEB)}:{line}: acentos estragados ({found.group(0)!r})')
        self.assertEqual(bad, [])

    def test_every_action_has_one_owner(self):
        # Dois ficheiros com a mesma ação: ganha o último, sem erro. Foi assim que «Novo utilizador» do painel abria o das contas Linux.
        seen, bad = {}, []
        for path in sorted(WEB.glob('*.js')):
            for name in re.findall(r"(?m)^\s{2,6}(?:async )?'([a-z0-9]+(?:-[a-z0-9]+)+)'(?:\s*:\s*(?:async\s*)?(?:\(|\w+\s*=>)|\()", path.read_text(encoding='utf-8')):
                if name in seen:
                    bad.append(f'{name}: {seen[name]} e {path.name}')
                seen[name] = path.name
        self.assertGreater(len(seen), 200)
        self.assertEqual(bad, [])

    def test_vigil_and_private_network_tabs_join_their_group(self):
        group = "'Acesso e segurança'"
        for name in ('vigil.js', 'privatenet.js'):
            self.assertIn(group, (WEB / name).read_text(encoding='utf-8'), f'{name} tem de se juntar ao grupo {group} (senão some do menu)')


@unittest.skipUnless(shutil.which('node'), 'Node.js não está instalado (o CI tem-no)')
class WebSyntaxTests(unittest.TestCase):
    def test_every_script_parses(self):
        bad = []
        for path in sorted(WEB.rglob('*.js')):
            result = subprocess.run(['node', '--check', str(path)], capture_output=True, text=True, timeout=60)
            if result.returncode:
                bad.append(f'{path.relative_to(WEB)}: {result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "erro"}')
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
