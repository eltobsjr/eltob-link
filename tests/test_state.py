import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'service'))
from link_service import state  # noqa: E402


def dev(dev_id='a', paired=True, reachable=True, name='Galaxy'):
    return {'id': dev_id, 'name': name, 'paired': paired, 'reachable': reachable,
            'battery': 78, 'charging': False, 'network_type': '', 'signal': None}


class StateTest(unittest.TestCase):
    def test_statuses(self):
        self.assertEqual(state.build(None)['status'], 'no_daemon')
        self.assertEqual(state.build([])['status'], 'no_device')
        self.assertEqual(state.build([dev(paired=False)])['status'], 'no_device')
        self.assertEqual(state.build([dev(reachable=False)])['status'], 'offline')
        self.assertEqual(state.build([dev()])['status'], 'connected')
        self.assertEqual(state.build([dev()], adb='offline')['status'], 'no_adb')

    def test_nearby_only_unpaired_and_reachable(self):
        out = state.build([dev('a'), dev('b', paired=False), dev('c', paired=False, reachable=False)])
        self.assertEqual([d['id'] for d in out['nearby']], ['b'])

    def test_pick_prefers_reachable_then_last_seen(self):
        self.assertEqual(state.pick([dev('a', reachable=False), dev('b')], None)['id'], 'b')
        two = [dev('a', reachable=False, name='A'), dev('b', reachable=False, name='B')]
        self.assertEqual(state.pick(two, {'id': 'b'})['id'], 'b')

    def test_last_seen_only_when_away(self):
        last = {'id': 'a', 'at': 1}
        self.assertEqual(state.build([dev(reachable=False)], last=last)['last_seen'], last)
        self.assertIsNone(state.build([dev()], last=last)['last_seen'])

    def test_last_file_roundtrip_and_garbage(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'x/last.json'
            self.assertIsNone(state.load_last(path))
            state.save_last(path, {'id': 'a'})
            self.assertEqual(state.load_last(path), {'id': 'a'})
            path.write_text('[1')
            self.assertIsNone(state.load_last(path))


if __name__ == '__main__':
    unittest.main()
