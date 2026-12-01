from http.client import RemoteDisconnected

from hold_lab import ManualClock
from tests import EDITION, LivePair, ShowTest, film


HOLD_SCRIPT = {
    'segment_id': 'lantern', 'revision_id': 'r4',
    'text': '一盏纸灯映在河面上。水纹向两侧散开。', 'duration': 4,
}


def with_hold_script(test, pair):
    test.ok(pair.desk('put_film', film()))
    test.ok(pair.desk('put_script', HOLD_SCRIPT))


class HoldTest(ShowTest):
    def open(self, pair, **changes):
        with_hold_script(self, pair)
        return self.ok(pair.open_hold(**changes))

    def test_open_stop_must_be_inside_silent_gap(self):
        with LivePair(clock=ManualClock(100)) as pair:
            with_hold_script(self, pair)
            self.error(pair.open_hold(film_beat=10), 400, 'invalid_input')
            self.error(pair.open_hold(film_beat=7), 400, 'invalid_input')
            ticket = self.ok(pair.open_hold(film_beat=9))
            self.assertEqual(ticket['film_beat'], 9)
            self.assertEqual(ticket['held_beat'], 100)
            self.assertEqual((ticket['edition_id'], ticket['policy']), (EDITION, 'deadline'))
            self.assertEqual(ticket['deadline_beat'], 108)
            self.assertEqual((ticket['segment_id'], ticket['revision_id'], ticket['duration']), ('lantern', 'r4', 4))

    def test_one_hold_per_show_and_identity_conflicts(self):
        with LivePair(clock=ManualClock(100)) as pair:
            with_hold_script(self, pair)
            ticket = self.ok(pair.open_hold())
            self.assertEqual(self.ok(pair.open_hold()), ticket)
            self.error(pair.open_hold(revision_id='r1'), 409, 'identity_conflict')
            self.error(pair.open_hold(hold_id='second'), 409, 'identity_conflict')
            self.assertEqual(self.ok(pair.open_hold()), ticket)

    def test_deadline_play_then_dropped_reply_and_resume(self):
        clock = ManualClock(100)
        with LivePair(clock=clock) as pair:
            ticket = self.open(pair)
            clock.advance_to(103)
            pair.stop_desk()
            pair.drop_first_seat_reply()
            with self.assertRaises(RemoteDisconnected):
                pair.seat_hold(ticket, 'play')
            self.assertTrue(pair.drop_lost.is_set())
            played = self.ok(pair.seat_hold(ticket, 'play'))
            self.assertEqual(played['status'], 'played')
            self.assertEqual((played['receipt']['start_beat'], played['receipt']['end_beat']), (103, 107))
            self.assertEqual(played['receipt']['revision_id'], 'r4')
            pair.close_drop_link()
            pair.start_desk()

            clock.advance_to(104)
            self.assertEqual(self.ok(pair.resume_hold())['status'], 'wait')
            clock.advance_to(108)
            resumed = self.ok(pair.resume_hold())
            self.assertEqual(resumed['status'], 'resumed')
            self.assertEqual(resumed['receipt']['film_beat'], 9)
            self.assertEqual(resumed['receipt']['resumed_beat'], 108)
            self.assertEqual(self.ok(pair.resume_hold()), resumed)

            pair.restart_seat()
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'play')), played)
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'read')), played)

    def test_deadline_boundary(self):
        for start, expected in ((104, 'played'), (105, 'identity_conflict')):
            with self.subTest(start=start), LivePair(clock=ManualClock(100)) as pair:
                ticket = self.open(pair)
                pair.clock.advance_to(start)
                if expected == 'played':
                    result = self.ok(pair.seat_hold(ticket, 'play'))
                    self.assertEqual(result['receipt']['end_beat'], 108)
                else:
                    self.error(pair.seat_hold(ticket, 'play'), 409, 'identity_conflict')

    def test_late_untried_request_cannot_start(self):
        clock = ManualClock(100)
        with LivePair(clock=clock) as pair:
            ticket = self.open(pair)
            clock.advance_to(108)
            self.error(pair.seat_hold(ticket, 'play'), 409, 'identity_conflict')

    def test_deadline_resume_while_seat_offline(self):
        clock = ManualClock(100)
        with LivePair(clock=clock) as pair:
            self.open(pair)
            pair.stop_seat()
            clock.advance_to(108)
            resumed = self.ok(pair.resume_hold())
            self.assertEqual(resumed['status'], 'resumed')

    def test_deadline_decline_is_rejected(self):
        with LivePair(clock=ManualClock(100)) as pair:
            ticket = self.open(pair)
            self.error(pair.seat_hold(ticket, 'decline'), 409, 'identity_conflict')

    def test_terminal_wait_without_receipt_then_play(self):
        clock = ManualClock(100)
        with LivePair(clock=clock, policy='terminal') as pair:
            ticket = self.open(pair)
            self.assertIsNone(ticket['deadline_beat'])
            self.assertEqual(ticket['policy'], 'terminal')
            self.assertEqual(self.ok(pair.resume_hold())['status'], 'wait')
            clock.advance_to(103)
            played = self.ok(pair.seat_hold(ticket, 'play'))
            receipt = played['receipt']
            self.assertEqual((receipt['start_beat'], receipt['end_beat']), (103, 107))
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'read')), played)
            self.assertEqual(self.ok(pair.resume_hold(receipt=receipt))['status'], 'wait')
            clock.advance_to(107)
            resumed = self.ok(pair.resume_hold(receipt=receipt))
            self.assertEqual((resumed['status'], resumed['receipt']['film_beat']), ('resumed', 9))

    def test_terminal_decline_blocks_first_play(self):
        clock = ManualClock(100)
        with LivePair(clock=clock, policy='terminal') as pair:
            ticket = self.open(pair)
            declined = self.ok(pair.seat_hold(ticket, 'decline'))
            self.assertEqual(declined['status'], 'declined')
            self.error(pair.seat_hold(ticket, 'play'), 409, 'identity_conflict')
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'read')), declined)
            resumed = self.ok(pair.resume_hold(receipt=declined['receipt']))
            self.assertEqual(resumed['status'], 'resumed')
            self.assertEqual(self.ok(pair.resume_hold(receipt=declined['receipt'])), resumed)

    def test_terminal_resume_requires_matching_receipt(self):
        clock = ManualClock(100)
        with LivePair(clock=clock, policy='terminal') as pair:
            ticket = self.open(pair)
            clock.advance_to(103)
            played = self.ok(pair.seat_hold(ticket, 'play'))
            foreign = {**played['receipt'], 'show_id': 'another'}
            self.error(pair.resume_hold(receipt=foreign), 409, 'identity_conflict')
            foreign = {**played['receipt'], 'hold_id': 'different'}
            self.error(pair.resume_hold(receipt=foreign), 409, 'identity_conflict')

    def test_mechanical_failure_is_not_a_first_play(self):
        with LivePair(clock=ManualClock(100)) as pair:
            ticket = self.open(pair)
            bad = {**ticket, 'show_id': 'elsewhere'}
            self.error(pair.seat_hold(bad, 'play'), 409, 'scope_mismatch')
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'read'))['status'], 'pending')

    def test_seat_scope_and_read_pending(self):
        clock = ManualClock(100)
        with LivePair(clock=clock, policy='terminal') as pair:
            ticket = self.open(pair)
            self.assertEqual(self.ok(pair.seat_hold(ticket, 'read'))['status'], 'pending')
            foreign = {**ticket, 'show_id': 'elsewhere'}
            self.error(pair.seat_hold(foreign, 'play'), 409, 'scope_mismatch')

    def test_resume_unknown_or_foreign_hold(self):
        with LivePair(clock=ManualClock(100)) as pair:
            self.open(pair)
            self.error(pair.resume_hold(hold_id='missing'), 404, 'not_found')
            self.error(pair.resume_hold(hold_id='lantern-hold', show_id='elsewhere'), 404, 'not_found')

    def test_resume_under_another_policy_waitlist(self):
        clock = ManualClock(100)
        with LivePair(clock=clock) as pair:
            self.open(pair)
            pair.stop_desk()
            pair.policy = 'terminal'
            pair.start_desk()
            clock.advance_to(108)
            self.error(pair.resume_hold(), 409, 'identity_conflict')
