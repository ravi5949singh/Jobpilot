# JobPilot

JobPilot is a Windows desktop tool for managing software job applications through a local browser dashboard. It extracts a profile from a PDF, drafts individual applications, checks employer feedback and tracks Gmail delivery failures.

## Run locally

Use Windows 10 or 11 with Python 3.13. From PowerShell in the repository folder, run the following commands.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B app.py
```

Open [the dashboard](http://127.0.0.1:51473/) and keep the terminal running. The app binds to localhost. Only run one copy per Windows account. Different copies share the same local profile and port.

## First application

1. Upload an unlocked PDF of up to 5 MB and 12 pages. Check the extracted skills, name and project details.
2. In [Google Cloud](https://console.cloud.google.com/), enable the Gmail API, configure the consent screen and create a Desktop OAuth client. Keep the downloaded JSON outside this repository. Use the Gmail button to connect. Sending needs Gmail send permission. Optional reply and bounce checks also use Gmail read access.
3. Use Find contacts to search Hacker News and Arbeitnow, or import a copy of the CSV template. The 100-source catalog is a research checklist. Broader site searches and scheduled runs require a separately configured research workflow.
4. Verify the vacancy and published application address. Review employer feedback and the draft before sending. Every application includes the full PDF. Follow-ups are optional and off by default.

## Employer screening

Missing evidence holds a draft. Store current reviews locally in an untracked `reddit-reviews.json` array. The example below shows the format. Replace the example only after checking the actual listing, recipient and feedback.

```json
[
  {
    "company": "Example",
    "email": "jobs@example.org",
    "date": "YYYY-MM-DD",
    "source": "https://example.org/jobs",
    "searched": false,
    "listingVerified": false,
    "uncertain": true,
    "reports": []
  }
]
```

Use the local date. Set each flag according to your research. Each report needs a Reddit thread URL in `url`, a stable pseudonym in `author` and a `type` of warning, positive or unclear. A warning holds the application. Two independent warnings forming a majority block the employer. No reports with a completed search and verified listing means limited evidence. It does not prove safety.

For optional direct Reddit access, set the environment variable `JOBPILOT_REDDIT_USER` to your username before starting. Only use an approved installed app with redirect URI `http://127.0.0.1:51473/reddit/callback`. Connect through Settings. JobPilot requests identity and read access.

## Privacy and delivery

Windows DPAPI protects the local profile at `%LOCALAPPDATA%\JobPilot\private.bin`. Other programs running as you may access that data. Never commit credentials, resumes, private reviews, screenshots or email logs. Optional AI drafting sends profile details and job information to an external API. Local templates work without an API key.

Daily batch submission is disabled until the owner explicitly pins the approved sender and PDF using `JOBPILOT_APPROVED_SHA256`. The digest covers the exact UTF-8 sender address followed by the original PDF bytes. Keep the value private. Manual dashboard use does not require this setting.

Sent means Gmail accepted the request. Check Gmail before retrying any uncertain delivery. Bounce detection can miss notices. The optional archive utility uses a separate Google permission grant to archive matching failure notices.

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover
```

The tests use mock delivery. The browser smoke test runs if Chrome is installed.
