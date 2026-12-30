# Submissions receiver

This Apps Script Web App accepts JSON from **Upload Your Profile** and **Post a Job**. Rows land in a Google Sheet with `status = pending` for FIRE review. Candidate emails and resume PDFs stay private.

## Spreadsheet

Create a Google Sheet (or reuse an existing FIRE talent sheet) with two tabs:

- `Candidates`
- `Jobs`
- `Alerts`

Header rows are created automatically on the first submission if a tab is empty.

**Candidates columns:** `id, submitted_at, status, linkedin_url, full_name, headline, current_title, current_company, location, years_experience, job_functions, seniority, work_style, preferred_locations, search_status, interests, email, resume_file_url, public_consent, notes`

**Jobs columns:** `id, submitted_at, status, submission_kind, company_name, careers_or_ats_url, job_title, location, work_style, job_function, apply_url, contact_email, notes`

## Install (container-bound, recommended)

1. Open the Google Sheet.
2. Choose **Extensions → Apps Script**.
3. Replace the default `Code.gs` contents with `submissions.gs`.
4. Leave `SPREADSHEET_ID` blank. Because the project is bound to the Sheet, the script uses `SpreadsheetApp.getActiveSpreadsheet()`.
5. Optional: create a private Drive folder for resumes.

## Script Properties

In the Apps Script editor: **Project Settings → Script Properties**. Do not commit real IDs or emails to git.

| Property | Required | Purpose |
| --- | --- | --- |
| `SPREADSHEET_ID` | Only for a standalone script | Target spreadsheet. Omit when the script is opened from the Sheet. |
| `RESUMES_FOLDER_ID` | Only if candidates may attach a PDF | Private Drive folder. The file URL is stored in `resume_file_url`. |
| `NOTIFY_EMAIL` | Optional | Inbox for a short notice after each accepted submission. Failures are ignored. |

The placeholders at the top of `submissions.gs` are empty on purpose. Script Properties override them when set.

## Deploy

1. **Deploy → New deployment → Web app**.
2. Execute as: **Me**.
3. Who has access: **Anyone**.
4. Copy the Web App URL.
5. Paste it into the repo root `submit-config.js`:

```js
window.PTT_CONFIG = { SUBMIT_URL: "https://script.google.com/macros/s/…/exec" };
```

A `GET` to the Web App URL returns `{ "ok": true, "service": "proptechtalent-submissions" }`.

The site posts JSON with `Content-Type: text/plain;charset=utf-8` so the browser does not send a CORS preflight.

## Review

New rows use `status = pending`. After review, FIRE can copy approved public candidate fields into the directory data and approved roles into the job board workflow. Do not publish emails, resume files, or Drive links.
