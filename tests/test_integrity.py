from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from proof.desk import seed_examples
from tests import LivePair, ShowTest, film, issue, marker


class TestIntegrity(ShowTest):
    def test_concurrent_replay(self):
        with LivePair() as pair:
            self.issue_and_accept(pair, 'concurrent')
            barrier = Barrier(2, timeout=4)

            def start_playback():
                barrier.wait()
                return pair.play('concurrent', 4)

            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(start_playback) for _ in range(2)]
                first, second = [self.ok(future.result(timeout=6)) for future in futures]
            self.assertEqual(first['status'], 'played')
            self.assertEqual(first, second)
            self.assertEqual(first['receipt']['sequence'], 1)
            self.assertEqual(self.ok(pair.snapshot())['receipts'], [first['receipt']])
            self.assertEqual(len(self.ok(pair.close_book('concurrent-book'))['played']), 1)

    def test_replay_after_window_and_reseed(self):
        with LivePair() as pair:
            proof = self.ok(pair.desk('get_proof', {'proof_id': 'opening'}))
            self.ok(pair.seat('accept_proof', {'proof': proof}))
            self.ok(pair.seat('accept_marker', marker('safe-slate', 1, 5)))
            first = self.ok(pair.play('opening', 4))
            self.assertEqual(first['status'], 'played')
            seed_examples(pair.desk_app)
            pair.restart_seat()
            self.ok(pair.seat('accept_proof', {'proof': proof}))
            self.ok(pair.seat('accept_marker', marker('later-contradiction', 2, 4)))
            self.assertEqual(self.ok(pair.play('opening', 18)), first)
            self.assertEqual(self.ok(pair.snapshot())['receipt_count'], 1)
            book = self.ok(pair.close_book('replayed'))
            self.assertEqual(book['played'], [{'receipt': first['receipt'], 'origin': proof}])

    def test_archive_uses_actual_play_order(self):
        with LivePair(seed=False) as pair:
            self.ok(pair.desk('put_film', film(dialogue=[[0, 4], [6, 8], [10, 16]])))
            self.ok(pair.desk('put_script', {
                'segment_id': 'lantern', 'revision_id': 'r1', 'text': '水面上的光。', 'duration': 2,
            }))
            for proof_id in ('A', 'B', 'C'):
                self.issue_and_accept(pair, proof_id, candidates=[{'a': 1, 'b': 0}])
            first = self.ok(pair.play('B', 4))
            second = self.ok(pair.play('A', 8))
            self.assertEqual((first['status'], second['status']), ('played', 'played'))
            book = self.ok(pair.close_book('order'))
            self.assertEqual([(entry['receipt']['proof_id'], entry['receipt']['sequence'], entry['origin']['proof_id'])
                              for entry in book['played']], [('B', 1, 'B'), ('A', 2, 'A')])
            self.assertEqual([item['proof_id'] for item in book['unplayed']], ['C'])
            self.assertEqual(self.ok(pair.desk('get_close', {'book_id': 'order'})), book)

    def test_unavailable_frozen_origin_is_retryable(self):
        with LivePair() as pair, LivePair() as other:
            self.issue_and_accept(pair, 'local')
            external = self.ok(other.desk('issue_proof', issue('external')))
            self.ok(pair.seat('accept_proof', {'proof': external}))
            local_play = self.ok(pair.play('local', 4))
            external_play = self.ok(pair.play('external', 4))
            self.assertEqual((local_play['status'], external_play['status']), ('played', 'played'))
            self.error(pair.close_book('check-origins'), 503, 'source_incomplete')
            self.error(pair.desk('get_close', {'book_id': 'check-origins'}), 404, 'not_found')
            self.assertEqual(self.ok(pair.desk('issue_proof', issue('external'))), external)
            book = self.ok(pair.close_book('check-origins'))
            self.assertEqual([entry['receipt'] for entry in book['played']],
                             [local_play['receipt'], external_play['receipt']])
            self.assertEqual(book['played'][1]['origin'], external)
            self.assertEqual(self.ok(pair.close_book('check-origins')), book)

    def test_complete_empty_show_can_be_archived(self):
        with LivePair() as pair:
            before = self.ok(pair.snapshot())
            self.assertTrue(before['complete'])
            self.assertEqual((before['accepted_count'], before['receipt_count']), (0, 0))
            book = self.ok(pair.close_book('quiet'))
            self.assertEqual((book['played'], book['unplayed']), ([], []))
            self.issue_and_accept(pair, 'after-close')
            self.assertEqual(self.ok(pair.play('after-close', 4))['status'], 'played')
            self.assertEqual(self.ok(pair.close_book('quiet')), book)
            subsequent = self.ok(pair.close_book('later-check'))
            self.assertEqual([entry['receipt']['proof_id'] for entry in subsequent['played']], ['after-close'])
