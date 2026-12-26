import sys, unittest
from datetime import date
from unittest.mock import Mock, patch
sys.path.insert(0,'.')
import app, bounces

class BounceTest(unittest.TestCase):
    def setUp(self):
        self.row=dict(id='r', message='original', status='Sent', sender='me@example.com',
                      email='jobs@example.org', follow='Scheduled', date=str(date.today()))
        self.headers={'From':'Mail Delivery Subsystem <mailer-daemon@googlemail.com>',
                      'Subject':'Delivery Status Notification (Failure)',
                      'X-Failed-Recipients':self.row['email']}

    def match(self, **changes):
        headers={**self.headers, **changes}
        def msg(mid, when, fields):
            return dict(id=mid,internalDate=when,payload=dict(headers=[
                dict(name=k,value=v) for k,v in fields.items()]))
        thread=[msg('original',1,{'Message-ID':'<one>'}),msg('notice',2,headers)]
        call=Mock(side_effect=[dict(messages=[dict(threadId='t')]),dict(messages=thread)])
        return bounces.failures([self.row],'key',call)

    def test_metadata(self):
        self.assertEqual(self.match(),{'r'})
        self.assertEqual(self.match(**{'X-Failed-Recipients':'','In-Reply-To':'<one>'}),{'r'})
        self.assertFalse(self.match(**{'X-Failed-Recipients':'other@example.org'}))
        self.assertFalse(self.match(From='person@example.org'))
        self.assertFalse(self.match(Subject='Delivery Status Notification (Delay)'))
        self.row['message']='unrelated'
        self.assertFalse(self.match())

    def test_separate_thread_requires_reference_and_recipient(self):
        for ref, address, expected in [('<one>', self.row['email'], {'r'}),
                                       ('<two>', self.row['email'], set()),
                                       ('<one>', 'other@example.org', set()),
                                       ('', self.row['email'], set())]:
            headers = {**self.headers, 'In-Reply-To':ref, 'X-Failed-Recipients':address}
            notice = dict(id='notice',internalDate=2,payload=dict(headers=[
                dict(name=k,value=v) for k,v in headers.items()]))
            call = Mock(side_effect=[dict(messages=[dict(threadId='other')]),
                dict(messages=[notice]),dict(payload=dict(headers=[
                    dict(name='Message-ID',value='<one>')]))])
            self.assertEqual(bounces.failures([self.row],'key',call),expected)

    def test_update(self):
        state=dict(read=True,account=self.row['sender'],refresh='test',rows=[self.row],profile={'name':'Me'})
        with patch.object(app,'s',state,create=True),patch.object(app,'save') as save,patch.object(app,'token',return_value={'access_token':'test'}),patch.object(bounces,'failures',return_value={'r'}):
            app.check_bounces()
            app.check_bounces()
            save.assert_called_once()
            self.assertEqual(self.row['status'],'Bounced')
            self.assertEqual(self.row['follow'],'Cancelled')
            self.assertEqual(app.count(),1)
            with self.assertRaisesRegex(ValueError,'bounced'):
                app.action('add',dict(email=self.row['email'],company='Company',role='Developer'))

    def test_send_only(self):
        with patch.object(app,'s',dict(read=False,account='me'),create=True),patch.object(app,'token') as token:
            app.check_bounces()
            token.assert_not_called()

if __name__=='__main__':
    unittest.main()
