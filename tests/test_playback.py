from tests import EDITION, LivePair, ShowTest, film, issue, marker


class TestPlayback(ShowTest):
    def test_end_at_gap_boundary(self):
        with LivePair() as pair:
            self.issue_and_accept(pair, 'exact')
            played = self.ok(pair.play('exact', 4))
            self.assertEqual(played['status'], 'played')
            self.assertEqual(played['receipt']['film_span'], ['8', '10'])
            self.assertEqual(self.ok(pair.play('exact', 4)), played)
            snapshot = self.ok(pair.snapshot())
            self.assertEqual(snapshot['receipts'], [played['receipt']])
            self.assertEqual(snapshot['receipt_count'], 1)

    def test_foreign_proof_and_marker(self):
        with LivePair() as pair:
            self.ok(pair.desk('put_film', film(show_id='foreign', edition_id='foreign-cut')))
            foreign = self.ok(pair.desk('issue_proof', issue('foreign', show_id='foreign')))
            self.error(pair.seat('accept_proof', {'proof': foreign}), 409, 'scope_mismatch')
            self.issue_and_accept(pair, 'domestic')
            baseline = self.ok(pair.snapshot())
            self.error(pair.seat('accept_marker', marker('bad', 1, 2, edition_id='foreign-cut')), 409, 'scope_mismatch')
            self.error(pair.seat('accept_marker', marker('bad', 1, 2, show_id='foreign')), 409, 'scope_mismatch')
            self.assertEqual(self.ok(pair.snapshot()), baseline)
            played = self.ok(pair.play('domestic', 4))
            self.assertEqual(played['status'], 'played')
            self.assertEqual(played['receipt']['edition_id'], EDITION)

    def test_late_marker_changes_eligibility(self):
        for film_beat, expected in ((5, 'played'), (2, 'wait'), (3, 'evidence_conflict')):
            with self.subTest(film_beat=film_beat), LivePair() as pair:
                proof = self.ok(pair.desk('get_proof', {'proof_id': 'opening'}))
                self.ok(pair.seat('accept_proof', {'proof': proof}))
                pair.stop_desk()
                self.ok(pair.seat('accept_marker', marker('on-time', 4, 8)))
                self.assertEqual(self.ok(pair.play('opening', 4))['status'], 'wait')
                self.assertEqual(self.ok(pair.snapshot())['receipts'], [])
                self.ok(pair.seat('accept_marker', marker('late', 1, film_beat)))
                pair.restart_seat()
                result = self.ok(pair.play('opening', 4))
                snapshot = self.ok(pair.snapshot())
                self.assertEqual(result['status'], expected)
                if expected == 'played':
                    self.assertEqual(result['receipt']['film_span'], ['8', '10'])
                    self.assertEqual(snapshot['receipts'], [result['receipt']])
                    self.assertEqual(snapshot['attempts'], [])
                else:
                    self.assertNotIn('receipt', result)
                    self.assertEqual(snapshot['receipts'], [])
                    self.assertEqual(snapshot['attempts'], [{'proof_id': 'opening', 'local_beat': 4, 'status': expected}])

    def test_duplicate_identities(self):
        with LivePair() as pair:
            proof = self.issue_and_accept(pair, 'duplicate')
            accepted = self.ok(pair.seat('accept_proof', {'proof': proof}))
            altered = {**proof, 'text': '不是原稿。'}
            self.error(pair.seat('accept_proof', {'proof': altered}), 409, 'identity_conflict')
            first = self.ok(pair.seat('accept_marker', marker('slate', 1, 5)))
            self.assertEqual(self.ok(pair.seat('accept_marker', marker('slate', 1, '10/2'))), first)
            self.error(pair.seat('accept_marker', marker('slate', 1, 2)), 409, 'identity_conflict')
            pair.restart_seat()
            self.assertEqual(self.ok(pair.seat('accept_proof', {'proof': proof})), accepted)
            self.assertEqual(self.ok(pair.seat('accept_marker', marker('slate', 1, 5))), first)
            self.assertEqual(self.ok(pair.snapshot())['accepted'], [proof])
            self.assertEqual(self.ok(pair.play('duplicate', 4))['status'], 'played')
