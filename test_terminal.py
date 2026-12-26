import unittest,sys
from unittest.mock import patch,MagicMock
sys.path.insert(0,'.')
import local_mail as mail
import outreach

class Terminal(unittest.TestCase):
    def setUp(self):
        self.item=dict(email='jobs@example.org',company='Example',role='Developer Intern',
                       url='https://example.org/jobs',match='India',subject='Application',
                       body='Test email',description='React internship in India')
        self.state=dict(account='me@example.org',file='resume.pdf')
        self.payload=dict(applications=[self.item])
        self.enterContext(patch('builtins.print'))
        self.api=self.enterContext(patch.object(outreach,'api'))

    def test_cancel(self):
        with patch('sys.stdin.isatty',return_value=True),patch('builtins.input',return_value='SEND 2'),self.assertRaises(SystemExit):
            outreach.approve(self.payload,self.state)
        self.api.assert_not_called()

    def test_no_unattended_send(self):
        with patch('sys.stdin.isatty',return_value=False),self.assertRaises(SystemExit):
            outreach.approve(self.payload,self.state)
        self.api.assert_not_called()

    def test_approved(self):
        self.api.side_effect=[dict(ids=['one']),dict(running=False,rows=[dict(self.item,id='one',status='Sent',message='fake')])]
        with patch('sys.stdin.isatty',return_value=True),patch('builtins.input',return_value='SEND 1'):
            outreach.approve(self.payload,self.state)
        self.assertEqual(self.api.call_args_list[0].args,('daily',dict(self.payload,send=True)))

    def test_filter(self):
        self.assertTrue(mail.suitable(self.item))
        self.assertFalse(mail.suitable(dict(self.item,description='Only US and Canadian candidates')))

    def test_writers(self):
        profile=dict(name='Test Person',skills='React',facts='I created a React app.')
        with patch.object(mail.request,'urlopen') as post:
            body=mail.write(self.item,profile,False)['body']
            self.assertIn('Test Person',body)
            post.assert_not_called()
            with patch.object(mail.json,'load',return_value=dict(response=body)):
                self.assertEqual(mail.write(self.item,profile,True)['body'],body)
            self.assertEqual(post.call_args.args[0].full_url,'http://127.0.0.1:11434/api/generate')
