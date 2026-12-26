"""Isolated tests. No user account, resume, or outbound Gmail requests."""
import base64, json, subprocess, sys, tempfile, threading, unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch
from urllib import request, error
sys.path.insert(0,'.')
import app, outreach


class Integration(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.state=dict(rows=[],account='me@example.org',refresh='fake',client={},read=True,
                        profile=dict(name='Demo',skills='Python',facts=''),limit=5,
                        file='demo.pdf',pdf=base64.b64encode(b'%PDF-test').decode())
        self.enterContext(patch.multiple(app,create=True,s=self.state,running=False,
                                        notice='',FILE=Path(tmp)/'test.bin',bounce_error=False))
        self.sent=[]
        self.enterContext(patch.object(app,'call',side_effect=self.gmail))
        self.enterContext(patch.object(app.screening,'check',return_value=app.screening.result('Checked','Mock review')))
        self.contact=dict(company='Example',role='Developer',email='jobs@example.org')

    def gmail(self,url,data=None,key=None):
        if url=='https://oauth2.googleapis.com/token':
            return dict(access_token='fake')
        self.assertEqual(key,'fake')
        if url==app.follow.ROOT+'messages/send':
            self.sent.append(BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(data['raw'])))
            return dict(id='original')
        if url.startswith(app.follow.ROOT+'messages?'):
            return dict(messages=[dict(threadId='thread')])
        if url.startswith(app.follow.ROOT+'threads/thread?'):
            def message(mid,stamp,headers):
                return dict(id=mid,internalDate=stamp,payload=dict(headers=[
                    dict(name=k,value=v) for k,v in headers.items()]))
            return dict(messages=[message('original','1',{'Message-ID':'<id>'}),
                       message('notice','2',{'From':'mailer-daemon@googlemail.com',
                       'Subject':'Delivery Status Notification (Failure)','In-Reply-To':'<id>'})])
        raise AssertionError(url)

    def queue(self):
        app.action('add',self.contact)
        r=self.state['rows'][0]
        app.action('run',dict(ids=[r['id']],account=self.state['account'],limit=5,days=3))
        return r

    def test_uncertain_no_retry(self):
        r=self.queue()
        with patch.object(app,'deliver',side_effect=TimeoutError) as send:
            app.tick()
            app.tick()
            self.assertEqual(send.call_count,1)
        self.assertEqual(r['status'],'Check Gmail')
        self.assertFalse(app.running)
        self.assertEqual(json.loads(app.protect(app.FILE.read_bytes(),True))['rows'][0],r)

    def test_alias_duplicate(self):
        app.action('add',dict(self.contact,email='a.b@gmail.com'))
        app.action('add',dict(self.contact,email='ab+sales@googlemail.com'))
        self.assertEqual(len(self.state['rows']),1)

    def test_bad_domain(self):
        for email in ['jobs@-example.org','jobs@bad-.org','jobs@example.123']:
            with self.subTest(email=email),self.assertRaises(ValueError):
                app.action('add',dict(self.contact,email=email))

    def test_old_queue_cannot_resend_to_bounced_alias(self):
        self.contact['email']='old+test@gmail.com'
        r=self.queue()
        self.state['rows'].append(dict(id='prior',status='Bounced',email='o.ld@gmail.com'))
        app.tick()
        self.assertFalse(self.sent)
        self.assertEqual(r['status'],'Ready')
        self.assertFalse(app.running)

    def test_followup_held_on_reply(self):
        r=self.queue()
        app.tick()
        app.tick()
        r['due']=0
        with patch.object(app.follow,'inspect',return_value=None):
            app.tick()
        self.assertEqual(r['follow'],'Activity detected')
        self.assertEqual(len(self.sent),1)

    def test_storage_failure_rolls_back(self):
        r=self.queue()
        app.tick()
        with patch.object(app,'save',side_effect=OSError),self.assertRaises(OSError):
            app.check_bounces()
        self.assertEqual((r['status'],r['follow']),('Sent','Scheduled'))
        app.check_bounces()
        self.assertEqual(r['status'],'Bounced')

    def test_disconnect_during_check(self):
        r=self.queue()
        app.tick()
        def switch(*args):
            self.state['account']='other@example.org'
            return {r['id']}
        with patch.object(app.bounces,'failures',side_effect=switch):
            app.check_bounces()
        self.assertEqual(r['status'],'Sent')


class BrowserHandler(app.Handler):
    def do_GET(self):
        if self.path=='/app.js':
            script=(app.ROOT/'app.js').read_bytes()+b"""
            ;(async()=>{
              await refresh()
              $('history').click()
              if (!$('list').innerText.includes('Bounced')) return
              document.querySelector('#list button').click()
              if (!dlg.open || !$('fields').innerText.includes('Delivery failed.')) return
              if ($('retry') || !$('fbody').readOnly) return
              $('close').click()
              $('home').click()
              if (!$('list').innerText.includes('jobs@example.org'))
                document.title='BOUNCE_TEST_PASSED'
            })()
            """
            return self.reply(script,'text/javascript')
        return super().do_GET()


class System(unittest.TestCase):
    gmail=Integration.gmail
    def setUp(self):
        Integration.setUp(self)
        handler=BrowserHandler if self._testMethodName=='test_browser' else app.Handler
        server=self.enterContext(app.ThreadingHTTPServer(('127.0.0.1',0),handler))
        self.url='http://127.0.0.1:'+str(server.server_port)
        for module in (app,outreach):
            self.enterContext(patch.object(module,'URL',self.url))
        thread=threading.Thread(target=server.serve_forever,args=(0.02,),daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def test_browser(self):
        chrome=Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        if not chrome.exists():
            self.skipTest('Chrome unavailable')
        app.action('add',self.contact)
        app.bounces.mark(self.state['rows'][0])
        profile=self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        result=subprocess.run([str(chrome),'--headless','--disable-background-networking',
            '--no-first-run','--disable-sync','--user-data-dir='+profile,
            '--virtual-time-budget=4000','--dump-dom',self.url],capture_output=True,
            timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertIn(b'<title>BOUNCE_TEST_PASSED</title>',result.stdout)

    def test_http_lifecycle(self):
        for path in ['/','/app.js','/style.css']:
            with request.urlopen(self.url+path,timeout=3) as response:
                self.assertTrue(response.read())
        api=outreach.api
        api('add',self.contact)
        state=api('state')
        self.assertNotIn('refresh',state)
        self.assertNotIn('pdf',state)
        row=state['rows'][0]
        args=dict(account=state['account'],limit=5,days=3,ids=[row['id']])
        api('run',args)
        app.tick()
        app.tick()
        self.assertEqual(api('state')['rows'][0]['status'],'Sent')
        msg=self.sent[0]
        self.assertEqual(str(msg['To']),self.contact['email'])
        self.assertEqual(str(msg['Subject']),row['subject'])
        self.assertEqual(next(msg.iter_attachments()).get_payload(decode=True),b'%PDF-test')
        app.check_bounces()
        app.s=json.loads(app.protect(app.FILE.read_bytes(),True))
        saved=api('state')
        self.assertEqual(saved['today'],1)
        self.assertEqual(saved['rows'][0]['status'],'Bounced')
        self.assertEqual(saved['rows'][0]['follow'],'Cancelled')
        with self.assertRaisesRegex(SystemExit,'bounced'):
            api('add',self.contact)
        app.tick()
        self.assertEqual(len(self.sent),1)

    def test_reject_foreign_origin(self):
        # Avoid Windows resetting the connection when a rejected body remains unread.
        req=request.Request(self.url+'/add',b'',{'Origin':'https://example.org','Content-Type':'application/json'})
        with self.assertRaises(error.HTTPError) as result:
            request.urlopen(req,timeout=3)
        self.assertEqual(result.exception.code,403)
        self.assertEqual(self.state['rows'],[])
