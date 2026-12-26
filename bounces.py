"""Match Gmail failure notices to sent IDs using only metadata."""
from email.utils import parseaddr
from urllib.parse import urlencode, quote
from follow import ROOT


def mark(row):
    row['status'] = 'Bounced'
    if row.get('follow') in ('Scheduled', 'Check failed'):
        row['follow'] = 'Cancelled'


def failures(rows, key, call):
    def read(path, **params):
        return call(ROOT + path + '?' + urlencode(params, doseq=True), key=key)

    query = ('newer_than:30d from:mailer-daemon@googlemail.com '
             'subject:"Delivery Status Notification (Failure)"')
    page = {}
    threads = set()
    while True:
        result = read('messages', q=query, fields='messages(threadId),nextPageToken', **page)
        threads.update(m['threadId'] for m in result.get('messages', []))
        if not result.get('nextPageToken'):
            break
        page = dict(pageToken=result['nextPageToken'])

    targets = {mid: r for r in rows for mid in (r.get('message'), r.get('followId')) if mid}
    failed = set()
    references = {}
    by_address = {}
    for mid, row in targets.items():
        by_address.setdefault(row['email'].lower(), []).append(mid)
    for tid in threads:
        thread = read('threads/' + quote(tid, safe=''), format='metadata',
                      metadataHeaders=['From', 'Subject', 'X-Failed-Recipients',
                                       'Message-ID', 'In-Reply-To'],
                      fields='messages(id,internalDate,payload(headers))')
        originals = {}
        for msg in sorted(thread['messages'], key=lambda m: int(m['internalDate'])):
            h = {v['name'].lower(): v['value'] for v in msg['payload'].get('headers', [])}
            if msg['id'] in targets:
                originals[msg['id']] = h.get('message-id')
                continue
            if (parseaddr(h.get('from', ''))[1].lower() != 'mailer-daemon@googlemail.com'
                    or h.get('subject', '').lower() != 'delivery status notification (failure)'):
                continue
            recipient = h.get('x-failed-recipients', '').strip().lower()
            reply = h.get('in-reply-to', '').strip()
            # Gmail can put the failure in its own thread. Never match on
            # address alone across threads: the user may have sent other mail.
            if recipient and reply and not originals:
                for mid in by_address.get(recipient, []):
                    row = targets[mid]
                    if row['id'] in failed:
                        continue
                    if mid not in references:
                        original = read('messages/' + quote(mid, safe=''), format='metadata',
                                        metadataHeaders=['Message-ID'],
                                        fields='payload(headers)')
                        references[mid] = next((v['value'].strip() for v in
                            original['payload'].get('headers', [])
                            if v['name'].lower() == 'message-id'), None)
                    if references[mid] == reply:
                        failed.add(row['id'])
            for mid, ref in originals.items():
                row = targets[mid]
                if recipient and recipient != row['email'].lower():
                    continue
                if recipient or (ref and ref == h.get('in-reply-to')):
                    failed.add(row['id'])
    return failed
