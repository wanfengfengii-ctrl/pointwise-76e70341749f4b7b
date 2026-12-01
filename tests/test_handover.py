from tests import SHOW, LivePair, ShowTest, marker, script


class TestHandover(ShowTest):
    def test_replay_and_close(self):
        with LivePair() as pair:
            first = self.issue_and_accept(pair, 'heard')
            self.issue_and_accept(pair, 'pending')
            result = self.ok(pair.play('heard', 4))
            self.assertEqual(result['status'], 'played')
            pair.restart_seat()
            self.ok(pair.seat('accept_proof', {'proof': first}))
            self.assertEqual(self.ok(pair.play('heard', 4)), result)
            book = self.ok(pair.close_book('original-book'))
            self.assertEqual(book['played'], [{'receipt': result['receipt'], 'origin': first}])
            self.assertEqual(book['unplayed'], [
                {'proof_id': 'pending', 'segment_id': 'lantern', 'revision_id': 'r1',
                 'status': 'not_requested', 'local_beat': None},
            ])
            self.ok(pair.desk('put_script', script(revision_id='next', text='新稿。')))
            pair.stop_desk()
            pair.start_desk()
            pair.stop_seat()
            self.assertEqual(self.ok(pair.desk('get_close', {'book_id': 'original-book'})), book)
            self.assertEqual(self.ok(pair.close_book('original-book')), book)
            self.error(pair.desk('close_show', {'show_id': 'different', 'book_id': 'original-book'}),
                       409, 'identity_conflict')

    def test_unavailable_playback_source(self):
        with LivePair() as pair:
            self.issue_and_accept(pair, 'heard')
            played = self.ok(pair.play('heard', 4))
            self.assertEqual(played['status'], 'played')
            pair.stop_seat()
            self.ok(pair.desk('get_proof', {'proof_id': 'heard'}))
            self.error(pair.close_book('retry'), 503, 'source_unavailable')
            self.error(pair.desk('get_close', {'book_id': 'retry'}), 404, 'not_found')
            pair.start_seat()
            book = self.ok(pair.close_book('retry'))
            self.assertEqual([entry['receipt'] for entry in book['played']], [played['receipt']])
            self.assertEqual(self.ok(pair.close_book('retry')), book)
            self.assertEqual(self.ok(pair.desk('get_close', {'book_id': 'retry'})), book)

    def test_unplayed_review_reasons(self):
        with LivePair() as pair:
            for proof_id in ('waited', 'conflicted', 'unstarted'):
                self.issue_and_accept(pair, proof_id)
            self.assertEqual(self.ok(pair.play('waited', 7))['status'], 'wait')
            self.ok(pair.seat('accept_marker', marker('contradiction', 1, 2)))
            self.assertEqual(self.ok(pair.play('conflicted', 4))['status'], 'evidence_conflict')
            book = self.ok(pair.close_book('review'))
            self.assertEqual(book['show_id'], SHOW)
            self.assertEqual(book['played'], [])
            self.assertEqual(
                [(item['proof_id'], item['status'], item['local_beat']) for item in book['unplayed']],
                [('waited', 'wait', 7), ('conflicted', 'evidence_conflict', 4), ('unstarted', 'not_requested', None)],
            )
            self.assertEqual(self.ok(pair.desk('get_close', {'book_id': 'review'})), book)
