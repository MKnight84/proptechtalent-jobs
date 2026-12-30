/**
 * PropTech Talent submissions receiver (Google Apps Script Web App).
 *
 * Preferred setup: open the destination Google Sheet → Extensions → Apps Script
 * (container-bound). Leave SPREADSHEET_ID blank and the script uses
 * SpreadsheetApp.getActiveSpreadsheet().
 *
 * Standalone projects can set SPREADSHEET_ID here or in Script Properties.
 * Keep Drive folder IDs and notification emails out of source control:
 * use Script Properties (File → Project settings → Script properties).
 *
 * Script Properties (override the placeholders below when set):
 *   SPREADSHEET_ID       optional; required only for standalone projects
 *   RESUMES_FOLDER_ID    Drive folder for privately attached candidate PDFs
 *   NOTIFY_EMAIL         inbox that receives a short notice on each submission
 */

var SPREADSHEET_ID = "";
var RESUMES_FOLDER_ID = "";
var NOTIFY_EMAIL = "";

var CANDIDATE_HEADERS = [
  "id",
  "submitted_at",
  "status",
  "linkedin_url",
  "full_name",
  "headline",
  "current_title",
  "current_company",
  "location",
  "years_experience",
  "job_functions",
  "seniority",
  "work_style",
  "preferred_locations",
  "search_status",
  "interests",
  "email",
  "resume_file_url",
  "public_consent",
  "notes",
];

var JOB_HEADERS = [
  "id",
  "submitted_at",
  "status",
  "submission_kind",
  "company_name",
  "careers_or_ats_url",
  "job_title",
  "location",
  "work_style",
  "job_function",
  "apply_url",
  "contact_email",
  "notes",
];

var ALERT_HEADERS = [
  "id",
  "submitted_at",
  "status",
  "email",
  "query",
  "filters",
];

var MAX_RESUME_BYTES = 5 * 1024 * 1024;

function doGet() {
  return json_({ ok: true, service: "proptechtalent-submissions" });
}

function doPost(e) {
  try {
    var raw = e && e.postData && e.postData.contents ? e.postData.contents : "";
    var data = JSON.parse(raw || "{}");

    if (String(data.website_url || "").trim()) {
      return json_({ ok: true });
    }

    var type = String(data.type || "").trim();
    if (type === "candidate") return handleCandidate_(data);
    if (type === "job") return handleJob_(data);
    if (type === "alert") return handleAlert_(data);
    return json_({ ok: false, error: "Unknown submission type." });
  } catch (err) {
    return json_({ ok: false, error: "Could not read submission." });
  }
}

function handleCandidate_(data) {
  var linkedin = normalizeLinkedIn_(data.linkedin_url);
  var email = String(data.email || "").trim();
  var fullName = String(data.full_name || "").trim();
  var searchStatus = String(data.search_status || "").trim();
  var consent = data.public_consent === true || data.public_consent === "true";

  if (!linkedin) return json_({ ok: false, error: "A valid LinkedIn profile URL is required." });
  if (!fullName) return json_({ ok: false, error: "Full name is required." });
  if (!isEmail_(email)) return json_({ ok: false, error: "A valid email is required." });
  if (!consent) return json_({ ok: false, error: "Public listing consent is required." });
  if (["actively_looking", "open", "not_looking"].indexOf(searchStatus) === -1) {
    return json_({ ok: false, error: "Job search status is required." });
  }

  var resumeUrl = "";
  if (data.resume_base64) {
    try {
      resumeUrl = saveResume_(data.resume_base64, data.resume_filename, fullName);
    } catch (err) {
      return json_({ ok: false, error: "Resume PDF could not be saved. Use a PDF of 5 MB or smaller." });
    }
  }

  var id = newId_("cand");
  var submittedAt = new Date().toISOString();
  var row = [
    id,
    submittedAt,
    "pending",
    linkedin,
    fullName,
    String(data.headline || "").trim(),
    String(data.current_title || "").trim(),
    String(data.current_company || "").trim(),
    String(data.location || "").trim(),
    data.years_experience === 0 || data.years_experience ? String(data.years_experience) : "",
    joinList_(data.job_functions),
    String(data.seniority || "").trim(),
    joinList_(data.work_style),
    joinList_(data.preferred_locations),
    searchStatus,
    formatInterests_(data.interests),
    email,
    resumeUrl,
    "yes",
    String(data.notes || "").trim(),
  ];

  appendRow_("Candidates", CANDIDATE_HEADERS, row);
  notify_(
    "New candidate profile: " + fullName,
    [
      "A candidate profile is waiting for review.",
      "Name: " + fullName,
      "LinkedIn: " + linkedin,
      "Status: pending",
      "Sheet row id: " + id,
    ].join("\n")
  );
  return json_({ ok: true, id: id });
}

function handleAlert_(data) {
  var email = String(data.email || "").trim();
  if (!isEmail_(email)) return json_({ ok: false, error: "A valid email is required." });
  var id = newId_("alert");
  var submittedAt = new Date().toISOString();
  appendRow_("Alerts", ALERT_HEADERS, [
    id,
    submittedAt,
    "pending",
    email,
    String(data.query || "").trim(),
    String(data.filters || "").trim(),
  ]);
  notify_(
    "New job alert signup",
    ["A job alert signup is waiting.", "Email: " + email, "Sheet row id: " + id].join("\n")
  );
  return json_({ ok: true, id: id });
}

function handleJob_(data) {
  var kind = String(data.submission_kind || "").trim();
  var company = String(data.company_name || "").trim();
  var email = String(data.contact_email || "").trim();

  if (kind !== "single_role" && kind !== "careers_page") {
    return json_({ ok: false, error: "submission_kind must be single_role or careers_page." });
  }
  if (!company) return json_({ ok: false, error: "Company name is required." });
  if (!isEmail_(email)) return json_({ ok: false, error: "A valid contact email is required." });

  if (kind === "single_role") {
    if (!String(data.job_title || "").trim()) return json_({ ok: false, error: "Job title is required." });
    if (!String(data.location || "").trim()) return json_({ ok: false, error: "Location is required." });
    if (!isHttpsUrl_(data.apply_url)) return json_({ ok: false, error: "A valid https application link is required." });
  } else if (!isHttpsUrl_(data.careers_or_ats_url)) {
    return json_({ ok: false, error: "A valid https careers page or ATS URL is required." });
  }

  var id = newId_("job");
  var submittedAt = new Date().toISOString();
  var row = [
    id,
    submittedAt,
    "pending",
    kind,
    company,
    String(data.careers_or_ats_url || "").trim(),
    String(data.job_title || "").trim(),
    String(data.location || "").trim(),
    String(data.work_style || "").trim(),
    String(data.job_function || "").trim(),
    String(data.apply_url || "").trim(),
    email,
    String(data.notes || "").trim(),
  ];

  appendRow_("Jobs", JOB_HEADERS, row);
  notify_(
    "New job submission: " + company,
    [
      "A job submission is waiting for review.",
      "Kind: " + kind,
      "Company: " + company,
      kind === "single_role" ? "Role: " + String(data.job_title || "") : "Careers URL: " + String(data.careers_or_ats_url || ""),
      "Status: pending",
      "Sheet row id: " + id,
    ].join("\n")
  );
  return json_({ ok: true, id: id });
}

function saveResume_(base64, filename, fullName) {
  var folderId = prop_("RESUMES_FOLDER_ID", RESUMES_FOLDER_ID);
  if (!folderId) return "";

  var cleaned = String(base64 || "").replace(/^data:application\/pdf;base64,/, "");
  var bytes = Utilities.base64Decode(cleaned);
  if (!bytes || bytes.length > MAX_RESUME_BYTES) {
    throw new Error("Resume PDF is missing or larger than 5 MB.");
  }

  var safeName = String(filename || "resume.pdf").replace(/[^\w.\-]+/g, "_");
  if (!/\.pdf$/i.test(safeName)) safeName += ".pdf";
  var stamp = Utilities.formatDate(new Date(), "UTC", "yyyyMMdd-HHmmss");
  var blob = Utilities.newBlob(bytes, "application/pdf", stamp + "-" + safeName);
  var file = DriveApp.getFolderById(folderId).createFile(blob);
  file.setDescription("Private resume for " + fullName + " — FIRE review only");
  return file.getUrl();
}

function appendRow_(sheetName, headers, row) {
  var ss = getSpreadsheet_();
  var sheet = ss.getSheetByName(sheetName) || ss.insertSheet(sheetName);
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(headers);
  }
  sheet.appendRow(row);
}

function getSpreadsheet_() {
  var id = prop_("SPREADSHEET_ID", SPREADSHEET_ID);
  if (id) return SpreadsheetApp.openById(id);
  var active = SpreadsheetApp.getActiveSpreadsheet();
  if (!active) {
    throw new Error("No spreadsheet available. Bind this script to a Sheet or set SPREADSHEET_ID.");
  }
  return active;
}

function notify_(subject, body) {
  var to = prop_("NOTIFY_EMAIL", NOTIFY_EMAIL);
  if (!to) return;
  try {
    MailApp.sendEmail(to, "[PropTech Talent] " + subject, body);
  } catch (err) {
    // Notification failures should not block the submission.
  }
}

function prop_(key, fallback) {
  var value = "";
  try {
    value = PropertiesService.getScriptProperties().getProperty(key) || "";
  } catch (err) {
    value = "";
  }
  value = String(value || fallback || "").trim();
  return value;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function newId_(prefix) {
  return prefix + "_" + Utilities.getUuid().replace(/-/g, "").slice(0, 12);
}

function joinList_(value) {
  if (Array.isArray(value)) return value.map(function (v) { return String(v || "").trim(); }).filter(String).join(", ");
  return String(value || "").trim();
}

function formatInterests_(interests) {
  if (!interests) return "";
  if (typeof interests === "string") return interests;
  var industry = joinList_(interests.industry);
  var property = joinList_(interests.property_type);
  return [industry, property].filter(String).join(" | ");
}

function isEmail_(value) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(value || "").trim());
}

function isHttpsUrl_(value) {
  return /^https:\/\/[^\s]+$/i.test(String(value || "").trim());
}

function normalizeLinkedIn_(raw) {
  var s = String(raw || "").trim();
  if (!s) return "";
  if (!/^https?:\/\//i.test(s)) s = "https://" + s.replace(/^\/+/, "");
  var m = s.match(/linkedin\.com\/in\/([^/?#]+)/i);
  if (!m) return "";
  var slug = decodeURIComponent(m[1]).replace(/\/+$/, "");
  return slug ? "https://www.linkedin.com/in/" + slug : "";
}
