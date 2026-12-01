from tests import LivePair, ShowTest, marker


class TestEvidence(ShowTest):
    def test_fractional_span(self):
        with LivePair() as pair:
            safe = self.issue_and_accept(pair, 'fraction', candidates=[{'a': '3/4', 'b': '11/2'}])
            self.assertEqual(safe['candidates'], [{'a': '3/4', 'b': '11/2'}])
            self.issue_and_accept(pair, 'overrun', candidates=[{'a': '3/4', 'b': '23/4'}])
            self.assertEqual(self.ok(pair.play('overrun', 4))['status'], 'wait')
            self.assertEqual(self.ok(pair.snapshot())['receipt_count'], 0)
            allowed = self.ok(pair.play('fraction', 4))
            self.assertEqual(allowed['status'], 'played')
            self.assertEqual(allowed['receipt']['film_span'], ['17/2', '10'])
            self.assertEqual(self.ok(pair.snapshot())['receipts'], [allowed['receipt']])

    def test_multiple_safe_relations_without_unique_film_span(self):
        with LivePair() as pair:
            self.issue_and_accept(pair, 'uncertain-span', candidates=[{'a': '1/2', 'b': 6}, {'a': 1, 'b': 4}])
            result = self.ok(pair.play('uncertain-span', 4))
            self.assertEqual(result['status'], 'played')
            self.assertIsNone(result['receipt']['film_span'])
            book = self.ok(pair.close_book('ambiguous-span'))
            self.assertEqual([entry['receipt'] for entry in book['played']], [result['receipt']])

    def test_marks_must_agree_with_the_same_relation(self):
        with LivePair() as pair:
            proof = self.ok(pair.desk('get_proof', {'proof_id': 'opening'}))
            self.ok(pair.seat('accept_proof', {'proof': proof}))
            self.ok(pair.seat('accept_marker', marker('second-beat', 2, 4)))
            self.assertEqual(self.ok(pair.play('opening', 4))['status'], 'wait')
            self.ok(pair.seat('accept_marker', marker('first-beat', 1, 5)))
            self.assertEqual(self.ok(pair.play('opening', 4))['status'], 'evidence_conflict')
            self.assertEqual(self.ok(pair.snapshot())['receipts'], [])

    def test_transfer_collision(self):
        results = []
        payloads = []
        scenarios = (({'a': 2, 'b': 0}, 'wait'), ({'a': 3, 'b': -4}, 'evidence_conflict'))
        for bad_relation, expected_status in scenarios:
            with self.subTest(bad_relation=bad_relation), LivePair() as pair:
                proof = self.issue_and_accept(pair, 'collision', candidates=[bad_relation, {'a': 1, 'b': 4}])
                payloads.append(proof)
                pair.stop_desk()
                pair.restart_seat()
                self.assertEqual(self.ok(pair.snapshot())['accepted'], [proof])
                self.assertEqual(self.ok(pair.play('collision', 4))['status'], 'wait')
                self.ok(pair.seat('accept_marker', marker('late-slate', 1, 2)))
                actual = self.ok(pair.play('collision', 4))
                snapshot = self.ok(pair.snapshot())
                self.assertEqual(actual['status'], expected_status)
                self.assertNotIn('receipt', actual)
                self.assertEqual(snapshot['receipt_count'], 0)
                pair.start_desk()
                book = self.ok(pair.close_book('collision-book'))
                self.assertEqual(book['played'], [])
                self.assertEqual([item['status'] for item in book['unplayed']], [expected_status])
                results.append(actual['status'])
        self.assertEqual(results, ['wait', 'evidence_conflict'])
        first, second = payloads
        self.assertNotEqual(first['candidates'], second['candidates'])
        self.assertEqual({k: v for k, v in first.items() if k != 'candidates'},
                         {k: v for k, v in second.items() if k != 'candidates'})
