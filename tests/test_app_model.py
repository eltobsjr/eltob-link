import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from link_app import model  # noqa: E402


class ModelTest(unittest.TestCase):
    def test_dates_search_and_calls(self):
        now = time.mktime((2026, 12, 13, 15, 0, 0, 0, 0, -1))
        self.assertEqual(model.when(now - 3600, now), '14:00')
        self.assertEqual(model.when(now - 86400, now), '12/12')
        self.assertEqual(model.when(None), '')
        self.assertTrue(model.matches('ANA', 'Ana Souza'))
        self.assertFalse(model.matches('zé', 'Ana', None))
        self.assertEqual(model.call_text({'kind': 'perdida', 'duration': 0}), 'Perdida')
        self.assertEqual(model.call_text({'kind': 'feita', 'duration': 75}), 'Feita · 1:15')
        self.assertFalse(model.adb_ready({'adb': 'never'}))

    def test_sections_old_names_and_recent_list(self):
        self.assertEqual(model.route('ligar'), ('conversas', 'ligacoes'))
        self.assertEqual(model.route('pc'), ('pc', ''))
        self.assertEqual(model.route('arquivos'), ('arquivos', 'arquivos'))
        self.assertEqual(model.terminal_command(['tmux'], lambda p: p == 'kgx'), ['kgx', '--', 'tmux'])
        self.assertIsNone(model.terminal_command(['tmux'], lambda _p: None))
        self.assertEqual([model.greeting(h) for h in (6, 13, 22, 2)], ['Bom dia', 'Boa tarde', 'Boa noite', 'Boa noite'])
        out = model.recent([{'at': 5}], [{'at': 9}], [{'date': 7}, {'date': None}])
        self.assertEqual([(at, kind) for at, kind, _ in out], [(9, 'aviso'), (7, 'ligacao'), (5, 'sms'), (0, 'ligacao')])

    def test_without_service_or_phone(self):
        self.assertEqual(model.status(None), 'unknown')
        self.assertEqual(model.device_name(None), 'Celular')
        self.assertEqual(model.subtitle({'status': 'no_device'}), 'Nenhum celular pareado')
        self.assertEqual(model.signal(None), ('—', ''))

    def test_texts(self):
        state = {'status': 'connected', 'adb': 'never', 'device': {'name': 'G', 'signal': 4, 'network_type': '5G'}}
        self.assertEqual(model.signal(state), ('4', 'de 4 · 5G'))
        self.assertEqual(model.adb_status(state), ('Não pareada', ''))
        self.assertEqual(model.pin('4F2A91C0'), '4F2A 91C0')


if __name__ == '__main__':
    unittest.main()
