import json
import unittest
from datetime import date
from unittest.mock import Mock, patch
import app, screening


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(company='Demo', email='jobs@demo.org', status='Ready', id='r')
        self.record = dict(self.row, date=str(date.today()), searched=True,
                           listingVerified=True, source='https://demo.org/jobs', reports=[])
        self.file = self.enterContext(patch.object(screening, 'FILE'))
        self.fetch = self.enterContext(patch.object(screening, 'search', side_effect=TimeoutError))
        self.state = dict(rows=[self.row], limit=50, account='me@example.com', read=True, refresh='fake')
        self.enterContext(patch.multiple(app, create=True, s=self.state, running=True, notice=''))
        self.enterContext(patch.object(app, 'save'))

    def grade(self, *votes):
        self.record['reports'] = [
            dict(type=v, author=str(i), url=f'https://www.reddit.com/r/jobs/comments/abc{i}/')
            for i,v in enumerate(votes)]
        self.file.read_text.return_value = json.dumps([self.record])
        return screening.check(self.row)['status']

    def test_vote_threshold(self):
        self.assertEqual(self.grade('warning', 'warning', 'positive'), 'Blocked')
        self.assertEqual(self.grade('warning', 'positive'), 'Review')
        self.assertEqual(self.grade('warning'), 'Review')
        self.assertEqual(self.grade('positive'), 'Checked')
        self.assertEqual(self.grade(), 'Limited')
        self.record['listingVerified'] = False
        self.assertEqual(self.grade(), 'Review')

    def test_duplicates(self):
        for key in ('author','url'):
            self.grade('warning','warning')
            self.record['reports'][1][key] = self.record['reports'][0][key]
            self.assertEqual(screening.evaluate(self.record)['status'], 'Review')

    def test_expired_or_unavailable_holds(self):
        self.record['date']='2000-01-01'
        self.assertEqual(self.grade('positive'), 'Review')
        self.fetch.assert_called_once()
        self.file.read_text.return_value='bad json'
        self.assertFalse(screening.allowed(self.row))

    def test_other_address_blocked_and_next_draft_sent(self):
        self.grade('warning','warning')
        self.row.update(email='hr@demo.org',company='Demo Pvt Ltd')
        other=dict(company='Other', email='jobs@other.org', status='Ready', id='b')
        self.state['rows'].append(other)
        self.file.read_text.return_value=json.dumps([self.record,dict(self.record,**other,reports=[])])
        with patch.object(app,'deliver',return_value='sent') as deliver:
            app.tick()
            self.assertEqual(self.row['status'],'Blocked')
            self.assertEqual(app.count(),0)
            app.tick()
            deliver.assert_called_once_with(other)

    def test_follow_up_held(self):
        self.grade('warning','warning')
        self.row.update(status='Sent', follow='Scheduled', sender=self.state['account'], due=0)
        with patch.object(app,'token',return_value={'access_token':'test'}), patch.object(
                app.follow,'inspect',return_value={'raw':'test'}), patch.object(app,'call') as send:
            app.follow_tick()
            send.assert_not_called()
            self.assertEqual(self.row['follow'],'Check failed')

    def test_search_result_needs_reading(self):
        listing=dict(kind='Listing',data=dict(children=[
            dict(data=dict(permalink='/r/jobs/comments/abc/title/'))]))
        with patch.object(screening.reddit_access,'search',return_value=listing):
            with patch.object(screening,'search',self.original_search):
                self.file.exists.return_value=False
                self.assertFalse(screening.allowed(self.row,{'user':'mock'}))
                self.assertEqual(len(self.row['screening']['links']),1)

    original_search=staticmethod(screening.search)
