from proof.desk import seed_examples
from screening_runtime import ApiError
from tests import EDITION, SHOW, LivePair, ShowTest, film, issue, script


class TestPreparation(ShowTest):
    def test_fixed_issue(self):
        with LivePair() as pair:
            first = self.ok(pair.desk('issue_proof', issue('morning')))
            self.ok(pair.desk('put_script', script(revision_id='r2', text='灯影掠过桥洞。', duration=1)))
            corrected = self.ok(pair.desk('issue_proof', issue('evening', revision_id='r2')))
            readback = self.ok(pair.desk('get_proof', {'proof_id': 'morning'}))
            self.assertEqual(readback, first)
            self.assertEqual((readback['show_id'], readback['edition_id']), (SHOW, EDITION))
            self.assertEqual((readback['revision_id'], readback['text'], readback['duration']),
                             ('r1', '一盏纸灯映在河面上。', 2))
            self.assertEqual(readback['gaps'], [[8, 10]])
            self.assertEqual((corrected['revision_id'], corrected['text'], corrected['duration']),
                             ('r2', '灯影掠过桥洞。', 1))
            self.error(pair.desk('issue_proof', issue('morning', revision_id='r2')), 409, 'identity_conflict')
            self.assertEqual(self.ok(pair.desk('get_proof', {'proof_id': 'morning'})), first)

    def test_out_of_bounds_dialogue(self):
        with LivePair(seed=False) as pair:
            self.ok(pair.desk('put_script', script()))
            self.error(pair.desk('put_film', film(dialogue=[[14, 17]])), 400, 'invalid_input')
            self.error(pair.desk('issue_proof', issue('bad-edition')), 404, 'not_found')
            self.error(pair.desk('get_proof', {'proof_id': 'bad-edition'}), 404, 'not_found')
            self.ok(pair.desk('put_film', film(dialogue=[[14, 16]])))
            self.assertEqual(self.ok(pair.desk('issue_proof', issue('valid')))['gaps'], [[0, 14]])

    def test_reseed_keeps_correction(self):
        with LivePair() as pair:
            first_film = pair.seed['film']
            first_proof = pair.seed['proof']
            correction = self.ok(pair.desk('put_script', script(revision_id='staff', text='河上的灯灭了。', duration=1)))
            self.assertEqual(seed_examples(pair.desk_app), pair.seed)
            self.assertEqual(seed_examples(pair.desk_app)['film'], first_film)
            self.assertEqual(self.ok(pair.desk('get_proof', {'proof_id': 'opening'})), first_proof)
            newer = self.ok(pair.desk('issue_proof', issue('staff-copy', revision_id='staff')))
            self.assertEqual((newer['text'], newer['duration']), (correction['text'], 1))
            with pair.desk_app.database.transaction() as connection:
                counts = tuple(connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                               for table in ('editions', 'screenings', 'script_revisions', 'issued_proofs'))
            self.assertEqual(counts, (1, 1, 2, 2))

    def test_gap_union_and_full_film_boundaries(self):
        with LivePair() as pair:
            merged = self.ok(pair.desk('put_film', film(
                show_id='merge', edition_id='merge-cut', dialogue=[[9, 11], [0, 3], [2, 4], [4, 6], [13, 16]],
            )))
            self.assertEqual(merged['dialogue'], [[0, 6], [9, 11], [13, 16]])
            self.assertEqual(self.ok(pair.desk('issue_proof', issue('merge-copy', show_id='merge')))['gaps'],
                             [[6, 9], [11, 13]])
            for show_id, dialogue, gaps in (('silent', [], [[0, 16]]), ('spoken', [[0, 16]], [])):
                with self.subTest(show_id=show_id):
                    self.ok(pair.desk('put_film', film(show_id=show_id, edition_id=show_id, dialogue=dialogue)))
                    prepared = self.ok(pair.desk('issue_proof', issue(show_id, show_id=show_id)))
                    self.assertEqual(prepared['gaps'], gaps)

    def test_rehearsal_validation(self):
        with LivePair() as pair:
            for changes in ({'text': '   '}, {'duration': 0}, {'duration': -1}, {'duration': True}, {'duration': 1.5}):
                with self.subTest(changes=changes):
                    self.error(pair.desk('put_script', script(revision_id='invalid', **changes)), 400, 'invalid_input')
            self.error(pair.desk('issue_proof', issue('invalid-copy', revision_id='invalid')), 404, 'not_found')
            self.error(pair.desk('put_script', script(text='替换旧稿')), 409, 'identity_conflict')
            for candidates in ([], [{'a': 0, 'b': 1}], [{'a': '1/0', 'b': 1}], [{'a': 0.5, 'b': 1}]):
                with self.subTest(candidates=candidates):
                    self.error(pair.desk('issue_proof', issue('invalid-candidate', candidates=candidates)), 400, 'invalid_input')
            self.error(pair.desk('get_proof', {'proof_id': 'invalid-candidate'}), 404, 'not_found')

    def test_registration_is_atomic(self):
        with LivePair() as pair:
            self.error(pair.desk('put_film', film(edition_id='unused')), 409, 'identity_conflict')
            registered = self.ok(pair.desk('put_film', film(
                show_id='later', edition_id='unused', total_beats=20, dialogue=[[0, 5]],
            )))
            self.assertEqual(registered['total_beats'], 20)
            self.error(pair.desk('put_film', film(show_id='failed', edition_id='unused')), 409, 'identity_conflict')
            self.error(pair.desk('issue_proof', issue('failed-copy', show_id='failed')), 404, 'not_found')
            self.assertEqual(self.ok(pair.desk('get_proof', {'proof_id': 'opening'}))['edition_id'], EDITION)

    def test_seed_conflict_is_atomic(self):
        with LivePair(seed=False) as pair:
            original = self.ok(pair.desk('put_script', script(text='现场原稿。')))
            with self.assertRaises(ApiError) as raised:
                seed_examples(pair.desk_app)
            self.assertEqual(raised.exception.code, 'identity_conflict')
            self.error(pair.desk('issue_proof', issue('unseeded')), 404, 'not_found')
            self.error(pair.desk('get_proof', {'proof_id': 'opening'}), 404, 'not_found')
            self.assertEqual(self.ok(pair.desk('put_script', original)), original)
