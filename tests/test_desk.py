import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
from link_service.desk import DEFAULTS, mirror_args  # noqa: E402
from link_service.phone import digits, parse_vcard  # noqa: E402


class DeskTest(unittest.TestCase):
    def test_mirror_keeps_the_safety_limits_by_default(self):
        args = mirror_args(dict(DEFAULTS))
        self.assertIn('--gpu-safe', args)
        self.assertEqual(args[args.index('--memory-limit') + 1], '1024')
        self.assertNotIn('--cpu-limit', args)          # fica o padrão do backend (3 núcleos)
        self.assertNotIn('--pair', args)

    def test_app_window_and_no_limits(self):
        args = mirror_args(dict(DEFAULTS, resource_limits=False), 'com.whatsapp', 'WhatsApp')
        self.assertEqual(args[args.index('--app') + 1], 'com.whatsapp')
        self.assertEqual(args[args.index('--memory-limit') + 1], '0')

    def test_numbers_and_vcards(self):
        self.assertEqual(digits('+55 (11) 98888-7777'), digits('988887777'))
        self.assertEqual(digits('29000'), '29000')
        card = parse_vcard('FN:Zé\r\nTEL:1\r\nTEL;HOME:2\r\nEND:VCARD')
        self.assertEqual((card['name'], card['numbers'], card['photo']), ('Zé', ['1', '2'], ''))


if __name__ == '__main__':
    unittest.main()
