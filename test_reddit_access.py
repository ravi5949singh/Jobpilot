import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import app, reddit_access as reddit, screening


class RedditTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(reddit,'USER','example_user'))
        self.addCleanup(reddit.pending.clear)
        self.call = self.enterContext(patch.object(reddit, 'request'))
        self.token = dict(access_token='access', refresh_token='refresh', scope='identity read')
        self.auth = parse_qs(urlsplit(reddit.start('mock_client',app.URL)).query)
        self.query = dict(state=self.auth['state'][0], code='one')

    def test_identity_and_one_use(self):
        self.assertEqual(self.auth['scope'], ['identity read'])
        self.assertEqual(self.auth['redirect_uri'], [app.URL+'/reddit/callback'])
        with self.assertRaises(ValueError):
            reddit.finish(dict(self.query,state='wrong'))
        self.call.assert_not_called()
        self.call.side_effect=[self.token,dict(name=reddit.USER)]
        connection=reddit.finish(self.query)
        with self.assertRaises(ValueError):
            reddit.finish(self.query)
        with patch.object(app,'s',dict(rows=[],reddit=connection),create=True):
            self.assertTrue(app.action('redditStatus',{})['connected'])
            for path in ('redditStatus','state'):
                self.assertNotIn('refresh',str(app.action(path,{})))

    def test_wrong_user(self):
        self.call.side_effect=[self.token,dict(name='wrong')]
        with self.assertRaises(ValueError):
            reddit.finish(self.query)

    def test_scope(self):
        self.call.return_value=dict(self.token,scope='identity')
        with self.assertRaises(ValueError):
            reddit.finish(self.query)

    def test_live_results_on_reviewed_employer(self):
        record=dict(reports=[], listingVerified=True,source='https://example.org/jobs')
        connection=dict(user=reddit.USER,client='mock_client',refresh='refresh')
        listing=dict(kind='Listing',data=dict(children=[]))
        self.call.side_effect=[self.token,dict(name=reddit.USER),listing]
        self.assertEqual(screening.search('Company',connection,record)['status'],'Limited')
        self.assertTrue(self.call.call_args.args[0].startswith('https://oauth.reddit.com/search?'))
        listing['data']['children'].append(dict(data=dict(permalink='/r/jobs/comments/abc/new/')))
        self.call.side_effect=[self.token,dict(name=reddit.USER),listing]
        self.assertEqual(screening.search('Company',connection,record)['status'],'Review')

    def test_offline(self):
        self.assertEqual(screening.search('Demo')['status'],'Review')
        self.call.assert_not_called()
