"""Reddit hiring feedback. Only an employer name goes to public search."""
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
import reddit_access
import daily

FILE = Path(__file__).with_name('reddit-reviews.json')
POST = re.compile(r'https://(?:(?:www|old)\.)?reddit\.com/r/[\w]+/comments/([a-z0-9]+)(?:/[^\s]*)?')


def result(status, reason, links=()):
    return dict(status=status, reason=reason, links=list(links), checked=str(date.today()))


def evaluate(record):
    # One independent account and one thread per vote. Unclear posts are
    # excluded from the denominator, never treated as positive experiences.
    authors, posts, links = set(), set(), []
    warnings = positive = 0
    for report in record['reports']:
        match = POST.fullmatch(report['url'])
        author = report['author'].strip().lower()
        if not match or not author or author == '[deleted]':
            raise ValueError('Invalid evidence')
        if report['type'] not in ('warning', 'positive', 'unclear'):
            raise ValueError('Unknown report type')
        links.append(report['url'])
        if report['type'] == 'unclear' or author in authors or match[1] in posts:
            continue
        posts.add(match[1])
        authors.add(author)
        warnings += report['type'] == 'warning'
        positive += report['type'] == 'positive'
    total = warnings + positive
    if warnings >= 2 and warnings > positive:
        return result('Blocked', f'{warnings} of {total} independent hiring reports flag possible fraud.', links)
    if any(r['type'] == 'warning' for r in record['reports']) or record.get('uncertain') is True:
        return result('Review', 'Possible hiring risk or unclear company identity. Check sources.', links)
    url = urlsplit(record.get('source', ''))
    if record.get('listingVerified') is not True or url.scheme != 'https' or not url.hostname:
        return result('Review', 'Verify the employer and hiring address first.', links)
    if not total:
        return result('Limited', 'No conclusive Reddit feedback. Hiring contact independently checked.', links)
    return result('Checked', f'{total} independent positive reports. No reported warning found.', links)


def search(company, connection=None, record=None):
    if not connection:
        return result('Review', 'Reddit not connected. A current web review is required.')
    if not re.fullmatch(r"[\w .&'()+-]{2,120}", company):
        raise ValueError('Check company name')
    data = reddit_access.search(connection, company)
    if data.get('kind') != 'Listing' or not isinstance(data['data']['children'], list):
        raise ValueError('Invalid search result')
    links = []
    for item in data['data']['children']:
        url = 'https://www.reddit.com' + item['data']['permalink']
        if not POST.fullmatch(url):
            raise ValueError('Invalid post link')
        links.append(url)
    if record:
        reviewed = {POST.fullmatch(r['url'])[1] for r in record['reports']}
        unseen = [u for u in links if POST.fullmatch(u)[1] not in reviewed]
        if not unseen and not data['data'].get('after'):
            return evaluate(record)
        links = unseen or links
    if data['data']['children']:
        return result('Review', 'Reddit posts found. Check employer identity and hiring experiences.', links[:10])
    return result('Review', 'No Reddit results. Verify the vacancy and contact before releasing.', [])


def check(row, connection=None):
    try:
        company = daily.employer(row['company'])
        records = json.loads(FILE.read_text(encoding='utf-8-sig')) if FILE.exists() else []
        mailbox = daily.mailbox(row['email'])
        for record in records:
            if (daily.employer(record['company']) != company
                    and daily.mailbox(record['email']) != mailbox):
                continue
            outcome = evaluate(record)
            if outcome['status'] == 'Blocked' or record.get('uncertain') is True or any(
                    report['type'] == 'warning' for report in record['reports']):
                return outcome
        for record in reversed(records):
            if (daily.employer(record['company']) == company
                    and daily.mailbox(record['email']) == mailbox
                    and date.fromisoformat(record['date']) == date.today()):
                if record.get('searched') is not True:
                    return result('Review', 'Search incomplete. Mail held.')
                if connection:
                    return search(row['company'], connection, record)
                return evaluate(record)
        return search(row['company'], connection)
    except Exception:
        return result('Review', 'Reddit check unavailable or evidence invalid. Mail held.')


def allowed(row, connection=None):
    row['screening'] = check(row, connection)
    return row['screening']['status'] in ('Checked', 'Limited')
