"""One-time Gmail setup. No credentials are written to disk."""
import app
import base64
import hashlib
import hmac
import json
import secrets
import time
import webbrowser
from email.utils import parseaddr
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = 'https://gmail.googleapis.com/gmail/v1/users/me/'
FROM = 'mailer-daemon@googlemail.com'
SUBJECT = 'Delivery Status Notification (Failure)'
QUERY = f'from:{FROM} subject:"{SUBJECT}"'
SCOPES = ['https://www.googleapis.com/auth/gmail.settings.basic',
          'https://www.googleapis.com/auth/gmail.modify']
RULE = {'criteria': {'from': FROM, 'subject': '"' + SUBJECT + '"'},
        'action': {'removeLabelIds': ['INBOX']}}


def configure(call, account):
    if call('profile')['emailAddress'].lower() != account.lower():
        raise ValueError('Wrong Google account. No changes made.')
    def installed():
        return any(all(f.get(k) == v for k, v in RULE.items())
                   for f in call('settings/filters').get('filter', []))
    if not installed():
        call('settings/filters', RULE)
    if not installed():
        raise ValueError('Could not verify filter.')
    print('Verified archive filter.', flush=True)
    def matches():
        ids = []
        options = {'q': 'in:inbox ' + QUERY, 'maxResults': 500}
        while True:
            result = call('messages?' + urlencode(options))
            for item in result.get('messages', []):
                msg = call('messages/' + item['id'] +
                           '?format=metadata&metadataHeaders=From&metadataHeaders=Subject')
                headers = {h['name'].lower(): h['value'] for h in msg['payload']['headers']}
                if (parseaddr(headers.get('from', ''))[1].lower() == FROM
                        and headers.get('subject', '').strip() == SUBJECT
                        and 'INBOX' in msg['labelIds']):
                    ids.append(item['id'])
            if not result.get('nextPageToken'):
                return ids
            options['pageToken'] = result['nextPageToken']
    ids = matches()
    for i in range(0, len(ids), 500):
        call('messages/batchModify', {'ids': ids[i:i+500], 'removeLabelIds': ['INBOX']})
    remaining = len(matches())
    print('Archived:', len(ids), 'Remaining:', remaining, flush=True)
    return f'Gmail filter active. Archived {len(ids)} failure notices. {remaining} still in Inbox. Nothing deleted.'


def main():
    state = json.loads(app.protect(app.FILE.read_bytes(), True))
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    finished = False

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal finished
            q = parse_qs(urlsplit(self.path).query)
            if (urlsplit(self.path).path != '/callback' or self.headers.get('Host') != host
                    or not hmac.compare_digest(q.get('state', [''])[0].encode(), nonce.encode())):
                self.send_error(404)
                return
            finished = True
            try:
                if not q.get('code'):
                    raise ValueError('Google permission was not granted.')
                data = dict(state['client'], code=q['code'][0], redirect_uri=redirect,
                            grant_type='authorization_code', code_verifier=verifier)
                auth = app.call('https://oauth2.googleapis.com/token', urlencode(data).encode())
                if not set(SCOPES).issubset(auth.get('scope','').split()):
                    raise ValueError('Both Gmail permissions are needed. No changes made.')
                def call(path, payload=None):
                    req = Request(ROOT + path, json.dumps(payload).encode() if payload else None,
                                  {'Authorization':'Bearer ' + auth['access_token'],
                                   'Content-Type':'application/json'})
                    with urlopen(req, timeout=30) as response:
                        return json.loads(response.read() or b'{}')
                message = configure(call, state['account'])
            except HTTPError as exc:
                message = f'Google returned error {exc.code}. Setup incomplete.'
            except ValueError as exc:
                message = str(exc)
            except Exception:
                message = 'Setup incomplete. Check Gmail filters.'
            print(message, flush=True)
            self.send_response(200)
            self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(message.encode())

    with HTTPServer(('127.0.0.1', 0), Callback) as server:
        host = f'127.0.0.1:{server.server_port}'
        redirect = 'http://' + host + '/callback'
        params = dict(client_id=state['client']['client_id'], redirect_uri=redirect,
                      response_type='code', scope=' '.join(SCOPES), access_type='online',
                      login_hint=state['account'], state=nonce, code_challenge=challenge,
                      code_challenge_method='S256')
        if not webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(params)):
            raise SystemExit('Could not open Google consent.')
        print('Waiting for Google approval for up to 15 minutes.', flush=True)
        server.timeout = 2
        deadline = time.monotonic() + 900
        while not finished and time.monotonic() < deadline:
            server.handle_request()
        if not finished:
            print('Approval timed out.')


if __name__ == '__main__':
    main()
