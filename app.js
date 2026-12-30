const PAGE = 20;
const PREVIEW = 8;
const ROLE_PREVIEW = 6;
const { cleanTitle, cleanLocations, normalizeSector, isRemote, sectorMatches } = DisplayClean;
const SENIORITY = {
  internship: "Internship",
  entry_level: "Entry Level",
  associate: "Associate",
  mid_senior: "Mid-Senior Level",
  senior: "Senior",
  director: "Director",
  vice_president: "Vice President",
  executive: "Executive",
};
const DATE_OPTIONS = [
  ["any", "Any time"],
  ["1", "Past 24 hours"],
  ["7", "Past 7 days"],
  ["30", "Past 30 days"],
];

const $ = (id) => document.getElementById(id);
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const amount = (n) => (n >= 1000 ? Math.round(n / 1000) + "K" : String(+n.toFixed(2)));
const companyInitials = (name) => {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
};
const daysAgo = (iso) => Math.floor((Date.now() - Date.parse(iso)) / 864e5);
const hoursAgo = (iso) => (Date.now() - Date.parse(iso)) / 36e5;
const jobKey = (j) => `${j.company_slug || ""}:${j.id}`;
const isMobileDrawer = () => window.matchMedia("(max-width: 767px)").matches;

let jobs = [];
let shown = PAGE;
let allLocations = [];
let companies = [];
let companyCount = 0;
let companyProfiles = {};
let searchIndex = {};
let syncingUrl = false;
let openJobKey = null;
let drawerTrigger = null;
let detailSeq = 0;
const detailCache = new Map();
const DETAIL_TAGS = new Set(["P", "BR", "DIV", "SPAN", "H1", "H2", "H3", "H4", "H5", "H6", "UL", "OL", "LI", "STRONG", "B", "EM", "I", "U", "A", "BLOCKQUOTE", "PRE", "CODE", "HR", "TABLE", "THEAD", "TBODY", "TR", "TH", "TD"]);
const DETAIL_SKIP = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "NOSCRIPT", "SVG", "FORM", "TEXTAREA", "SELECT", "BUTTON", "INPUT", "LINK", "META"]);
let copyResetTimer = 0;
let searchDebounce = 0;
const expanded = { roles: false, locations: false, companies: false, seniority: false, sizes: false };
const collapsed = {
  roles: false,
  workplace: false,
  location: true,
  companies: true,
  pay: false,
  sizes: true,
  datePosted: true,
  seniority: true,
};
const filters = {
  q: "",
  roles: new Set(),
  workplace: "any",
  locationText: "",
  locationFind: "",
  locations: new Set(),
  companies: new Set(),
  companyFind: "",
  datePosted: "any",
  seniority: new Set(),
  hasPay: false,
  minPay: "",
  sizes: new Set(),
};
let sortMode = "newest";
const expandedCompanies = new Set();

function pay(c) {
  if (!c) return "";
  const currency = !c.currency || c.currency === "USD" ? "$" : c.currency + " ";
  const range = c.min && c.max && c.min !== c.max ? currency + amount(c.min) + "–" + currency + amount(c.max) : currency + amount(c.min || c.max);
  return range + (c.period ? " / " + c.period : "");
}

function posted(iso) {
  if (!iso) return "";
  const days = daysAgo(iso);
  if (days < 1) return "Today";
  if (days < 2) return "Yesterday";
  if (days <= 30) return days + " days ago";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

function jobLocations(j) {
  const list = cleanLocations(j.locations);
  const hasRemoteWord = list.some((l) => /\bremote\b/i.test(l));
  if (j.remote && !hasRemoteWord) list.push("Remote");
  return list.filter((l, i, arr) => {
    if (!isRemote(l)) return true;
    return !arr.some((other, idx) => idx !== i && /\bremote\b/i.test(other) && !isRemote(other));
  });
}

function locationLabel(list) {
  if (!list.length) return "";
  if (list.length <= 2) return list.join(" · ");
  return list.slice(0, 2).join(" · ") + " +" + (list.length - 2);
}

function workModeLabel(j, detail) {
  return (detail && detail.workplace_type) || "";
}

function dedupeJobs(list) {
  const seen = new Set();
  const out = [];
  for (const j of list) {
    const title = cleanTitle(j.title).toLowerCase();
    const locs = jobLocations(j).map((l) => l.toLowerCase()).join("\0");
    const key = (j.company_slug || j.company || "") + "\0" + title + "\0" + locs;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(j);
  }
  return out;
}

function jobPagePath(j) {
  const stem = `${j.company_slug || ""}__${j.id || ""}`.replace(/[^A-Za-z0-9._-]+/g, "_");
  return `jobs/${stem}/`;
}

function annualPay(comp) {
  if (!comp) return 0;
  const n = Number(comp.max || comp.min || 0);
  if (!n) return 0;
  if (comp.period === "hour") return n * 2080;
  if (comp.period === "month") return n * 12;
  return n;
}

function companySize(slug) {
  return (companyProfiles[slug] && companyProfiles[slug].size) || "";
}

function activeFilterCount() {
  let n = 0;
  if (filters.q.trim()) n += 1;
  if (filters.locationText.trim()) n += 1;
  n += filters.roles.size;
  if (filters.workplace !== "any") n += 1;
  n += filters.locations.size;
  n += filters.companies.size;
  if (filters.datePosted !== "any") n += 1;
  n += filters.seniority.size;
  if (filters.hasPay) n += 1;
  if (String(filters.minPay || "").trim()) n += 1;
  n += filters.sizes.size;
  return n;
}

function filtersActive() {
  return activeFilterCount() > 0;
}

function groupHasFilters(group) {
  if (group === "roles") return filters.roles.size > 0;
  if (group === "workplace") return filters.workplace !== "any";
  if (group === "location") return filters.locations.size > 0 || !!filters.locationText.trim();
  if (group === "companies") return filters.companies.size > 0;
  if (group === "datePosted") return filters.datePosted !== "any";
  if (group === "seniority") return filters.seniority.size > 0;
  if (group === "pay") return filters.hasPay || !!String(filters.minPay || "").trim();
  if (group === "sizes") return filters.sizes.size > 0;
  return false;
}

function clearGroup(group) {
  if (group === "roles") filters.roles.clear();
  else if (group === "workplace") filters.workplace = "any";
  else if (group === "location") {
    filters.locations.clear();
    filters.locationText = "";
    filters.locationFind = "";
  }
  else if (group === "companies") filters.companies.clear();
  else if (group === "datePosted") filters.datePosted = "any";
  else if (group === "seniority") filters.seniority.clear();
  else if (group === "pay") { filters.hasPay = false; filters.minPay = ""; }
  else if (group === "sizes") filters.sizes.clear();
}

function matchExcept(j, skip) {
  const q = filters.q.trim().toLowerCase();
  if (skip !== "q" && q) {
    if (!(j._search || "").includes(q)) return false;
  }

  if (skip !== "roles" && filters.roles.size && !j.roles.some((r) => filters.roles.has(r))) return false;

  if (skip !== "workplace" && filters.workplace !== "any") {
    if (filters.workplace === "remote" ? !j.remote : j.remote) return false;
  }

  if (skip !== "location") {
    const text = filters.locationText.trim().toLowerCase();
    const checked = filters.locations;
    const locs = jobLocations(j);
    if (text || checked.size) {
      const textHit = text
        ? text === "remote"
          ? j.remote
          : locs.some((l) => l.toLowerCase().includes(text)) || (text.includes("remote") && j.remote)
        : false;
      const boxHit = [...checked].some((loc) => locs.some((l) => l === loc));
      if (!(textHit || boxHit)) return false;
    }
  }

  if (skip !== "companies" && filters.companies.size && !filters.companies.has(j.company_slug)) return false;

  if (skip !== "datePosted" && filters.datePosted !== "any") {
    if (!j.posted) return false;
    if (daysAgo(j.posted) > Number(filters.datePosted)) return false;
  }

  if (skip !== "seniority" && filters.seniority.size && !filters.seniority.has(j.seniority)) return false;
  if (skip !== "pay" && filters.hasPay && !j.comp) return false;
  if (skip !== "pay" && String(filters.minPay || "").trim()) {
    const min = Number(filters.minPay);
    if (!j.comp || annualPay(j.comp) < min) return false;
  }
  if (skip !== "sizes" && filters.sizes.size && !filters.sizes.has(companySize(j.company_slug))) return false;
  return true;
}

const matches = (j) => matchExcept(j, null);

function filteredJobs() {
  return sortHits(jobs.filter(matches));
}

function countFor(predicate, skip) {
  let n = 0;
  for (const j of jobs) if (matchExcept(j, skip) && predicate(j)) n += 1;
  return n;
}

function sortHits(hits) {
  const list = hits.slice();
  const q = filters.q.trim().toLowerCase();
  const titleRank = (j) => (q && String(j.title || "").toLowerCase().includes(q) ? 0 : 1);
  if (sortMode === "company") {
    list.sort((a, b) => titleRank(a) - titleRank(b) || a.company.localeCompare(b.company) || a.title.localeCompare(b.title));
  } else {
    list.sort((a, b) => {
      const ap = a.posted ? Date.parse(a.posted) : 0;
      const bp = b.posted ? Date.parse(b.posted) : 0;
      return titleRank(a) - titleRank(b) || bp - ap || a.company.localeCompare(b.company);
    });
  }
  return list;
}

function shouldUnfoldCompany(hits, slug) {
  if (expandedCompanies.has(slug)) return true;
  if (filters.companies.size === 1 && filters.companies.has(slug)) return true;
  const unique = new Set(hits.map((j) => j.company_slug));
  if (unique.size === 1 && unique.has(slug) && filtersActive()) return true;
  return false;
}

function foldNewest(hits) {
  if (sortMode !== "newest") return hits.map((j) => ({ type: "job", job: j }));
  const out = [];
  let i = 0;
  while (i < hits.length) {
    const slug = hits[i].company_slug;
    let end = i;
    while (end < hits.length && hits[end].company_slug === slug) end += 1;
    const run = hits.slice(i, end);
    if (run.length <= 2 || shouldUnfoldCompany(hits, slug)) {
      run.forEach((j) => out.push({ type: "job", job: j }));
    } else {
      out.push({ type: "job", job: run[0] });
      out.push({ type: "job", job: run[1] });
      out.push({ type: "more", company: run[0].company, slug, count: run.length - 2, jobs: run.slice(2) });
    }
    i = end;
  }
  return out;
}

function isNewJob(j) {
  const stamp = j.first_seen || j.posted;
  return !!(stamp && hoursAgo(stamp) <= 24);
}

function optionRow(type, value, label, count, checked) {
  const empty = count === 0 && !checked;
  return `<label class="filter-option${empty ? " is-empty" : ""}">
    <input type="${type}" name="${escape(type === "radio" ? "datePosted" : value)}" value="${escape(value)}" ${checked ? "checked" : ""} ${empty ? "disabled" : ""}>
    <span>${escape(label)} <span class="count">(${count.toLocaleString()})</span></span>
  </label>`;
}

function limitedOptions(items, key, all, limit) {
  const max = limit || PREVIEW;
  const show = all || items.length <= max ? items : items.slice(0, max);
  const more = items.length > max
    ? `<button type="button" class="show-all" data-expand="${escape(key)}">${all ? "Show fewer" : "Show all"}</button>`
    : "";
  return `<div class="filter-options">${show.join("")}</div>${more}`;
}

function groupShell(key, title, body) {
  const has = groupHasFilters(key);
  return `<div class="filter-group ${collapsed[key] ? "collapsed" : ""}" data-group="${escape(key)}">
    <div class="filter-head">
      <button type="button" class="filter-toggle" data-collapse="${escape(key)}">${escape(title)}</button>
      <button type="button" class="group-clear" data-clear-group="${escape(key)}" ${has ? "" : "hidden"}>Clear</button>
    </div>
    <div class="filter-body">${body}</div>
  </div>`;
}

function setCsv(params, key, set) {
  if (set.size) params.set(key, [...set].join(","));
}

function stateToParams() {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  if (filters.locationText.trim()) params.set("loc", filters.locationText.trim());
  if (filters.workplace !== "any") params.set("workplace", filters.workplace);
  setCsv(params, "roles", filters.roles);
  setCsv(params, "locations", filters.locations);
  setCsv(params, "companies", filters.companies);
  setCsv(params, "seniority", filters.seniority);
  setCsv(params, "sizes", filters.sizes);
  if (filters.hasPay) params.set("pay", "1");
  if (String(filters.minPay || "").trim()) params.set("minpay", String(filters.minPay).trim());
  if (filters.datePosted !== "any") params.set("date", filters.datePosted);
  if (sortMode !== "newest") params.set("sort", sortMode);
  if (openJobKey) params.set("job", openJobKey);
  return params;
}

function writeUrl(replace) {
  if (syncingUrl) return;
  const params = stateToParams();
  const qs = params.toString();
  const url = qs ? `${location.pathname}?${qs}` : location.pathname;
  const method = replace ? "replaceState" : "pushState";
  history[method]({ job: openJobKey }, "", url);
}

function parseCsv(params, key) {
  const raw = params.get(key);
  if (!raw) return [];
  return raw.split(",").map((s) => s.trim()).filter(Boolean);
}

function applyParams(params) {
  filters.q = params.get("q") || "";
  filters.locationText = params.get("loc") || "";
  filters.workplace = params.get("workplace") || "any";
  if (!["any", "remote", "onsite"].includes(filters.workplace)) filters.workplace = "any";
  filters.roles = new Set(parseCsv(params, "roles"));
  filters.locations = new Set(parseCsv(params, "locations"));
  filters.companies = new Set(parseCsv(params, "companies"));
  filters.seniority = new Set(parseCsv(params, "seniority"));
  filters.sizes = new Set(parseCsv(params, "sizes"));
  filters.hasPay = params.get("pay") === "1";
  filters.minPay = params.get("minpay") || "";
  filters.datePosted = params.get("date") || "any";
  sortMode = params.get("sort") === "company" ? "company" : "newest";
  openJobKey = params.get("job") || null;
}

function readUrlIntoState() {
  applyParams(new URLSearchParams(location.search));
}

function findJobByKey(key) {
  if (!key) return null;
  return jobs.find((j) => jobKey(j) === key) || null;
}

function canonicalJobUrl(key) {
  const params = stateToParams();
  if (key) params.set("job", key);
  else params.delete("job");
  const qs = params.toString();
  const path = location.pathname + (qs ? `?${qs}` : "");
  return location.origin + path;
}

function logoHtml(j, sizeClass) {
  const initials = escape(companyInitials(j.company));
  const cls = sizeClass ? `job-logo ${sizeClass}` : "job-logo";
  if (j.logo) {
    return `<img class="${cls}" src="${escape(j.logo)}" alt="" loading="lazy" data-initial="${initials}" data-domain="${escape(j.domain || "")}" data-fallback="favicon" onerror="logoFallback(this)">`;
  }
  return `<div class="${cls} fallback">${initials}</div>`;
}

function factCell(label, value) {
  if (!value) return "";
  return `<div class="drawer-fact"><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`;
}

function detailFile(j) {
  const stem = `${j.company_slug || ""}__${j.id || ""}`.replace(/[^A-Za-z0-9._-]+/g, "_");
  return `data/jobs/${stem}.json`;
}

function sanitizeHtml(raw) {
  const doc = new DOMParser().parseFromString(String(raw || ""), "text/html");
  const walk = (node) => {
    [...node.childNodes].forEach((child) => {
      if (child.nodeType === 8) {
        child.remove();
        return;
      }
      if (child.nodeType !== 1) return;
      if (DETAIL_SKIP.has(child.tagName)) {
        child.remove();
        return;
      }
      if (!DETAIL_TAGS.has(child.tagName)) {
        walk(child);
        child.replaceWith(...child.childNodes);
        return;
      }
      const href = child.tagName === "A" ? (child.getAttribute("href") || "") : "";
      [...child.attributes].forEach((attr) => child.removeAttribute(attr.name));
      if (child.tagName === "A" && /^(https?:|mailto:)/i.test(href)) {
        child.setAttribute("href", href);
        child.setAttribute("rel", "noopener noreferrer");
        child.setAttribute("target", "_blank");
      }
      walk(child);
    });
  };
  walk(doc.body);
  return doc.body.innerHTML;
}

function payRangeLabel(range) {
  if (!range) return "";
  if (range.min || range.max) {
    const text = pay({ currency: range.currency || "USD", min: range.min, max: range.max, period: range.period });
    return range.label ? `${range.label}: ${text}` : text;
  }
  return range.label || "";
}

function detailBodyHtml(j, detail) {
  const hosted = `<p class="drawer-note">Full job description is hosted on ${escape(j.company)}'s application page.</p>`;
  if (!detail) return `<p class="drawer-note">Loading job details…</p>`;
  const blocks = [];
  const ranges = (detail.pay_ranges || []).map(payRangeLabel).filter(Boolean);
  if (ranges.length) {
    blocks.push(`<div class="drawer-block"><h3>Pay</h3>${ranges.map((r) => `<p>${escape(r)}</p>`).join("")}</div>`);
  } else if (detail.pay_summary) {
    blocks.push(`<div class="drawer-block"><h3>Pay</h3><p>${escape(detail.pay_summary)}</p></div>`);
  }
  if (detail.pay_html) {
    blocks.push(`<div class="drawer-block drawer-desc">${sanitizeHtml(detail.pay_html)}</div>`);
  }
  if (detail.description_html) {
    blocks.push(`<div class="drawer-desc">${sanitizeHtml(detail.description_html)}</div>`);
  }
  (detail.sections || []).forEach((section) => {
    const title = section.title ? `<h3>${escape(section.title)}</h3>` : "";
    const html = section.html ? `<div class="drawer-desc">${sanitizeHtml(section.html)}</div>` : "";
    if (title || html) blocks.push(`<div class="drawer-block">${title}${html}</div>`);
  });
  if (detail.benefits_html) {
    blocks.push(`<div class="drawer-block"><h3>Benefits and other details</h3><div class="drawer-desc">${sanitizeHtml(detail.benefits_html)}</div></div>`);
  }
  return blocks.length ? blocks.join("") : hosted;
}

function renderDrawerContent(j, detail) {
  const title = cleanTitle(j.title);
  const age = j.posted ? posted(j.posted) : "";
  const mode = workModeLabel(j, detail);
  let locs = locationLabel(jobLocations(j));
  // Avoid duplicating Remote when Work mode already shows it.
  if (/^remote$/i.test(mode) && locs) locs = locs.replace(/\s*·\s*Remote$/i, "");
  const seniority = SENIORITY[j.seniority] || "";
  const comp = (detail && detail.comp && pay(detail.comp)) || (j.comp ? pay(j.comp) : "") || (detail && detail.pay_summary) || "";
  const facts = [
    factCell("Location", locs),
    factCell("Work mode", mode),
    factCell("Department", detail && detail.department),
    factCell("Team", detail && detail.team),
    factCell("Employment type", detail && detail.employment_type),
    factCell("Offices", detail && (detail.offices || []).join(" · ")),
    factCell("Seniority", seniority),
    factCell("Pay", comp),
    factCell("Updated", detail && detail.updated ? posted(detail.updated) : ""),
  ].filter(Boolean).join("");

  const roles = (j.roles || []).filter(Boolean);
  const rolePills = roles.map((r) => `<span>${escape(r)}</span>`).join("");

  $("drawer-body").innerHTML = `
    <div class="drawer-top">
      ${logoHtml(j, "drawer-logo")}
      <div class="drawer-heading">
        <h2 id="drawer-title" class="drawer-title">${escape(title)}</h2>
        <p class="drawer-company"><a href="companies/${escape(j.company_slug)}/">${escape(j.company)}</a></p>
        ${age ? `<p class="drawer-posted">${escape(age)}</p>` : ""}
      </div>
      <button type="button" class="drawer-close" id="drawer-close" aria-label="Close">✕</button>
    </div>
    ${facts ? `<dl class="drawer-facts">${facts}</dl>` : ""}
    ${roles.length ? `<div class="drawer-tags" aria-label="Roles">${rolePills}</div>` : ""}
    ${detailBodyHtml(j, detail)}
  `;

  const applyUrl = j.apply_url || j.url;
  const listingUrl = j.url || "";
  const showListing = listingUrl && applyUrl && listingUrl !== applyUrl;
  $("drawer-actions").innerHTML = `
    <a class="btn-solid drawer-apply" href="${escape(applyUrl)}" target="_blank" rel="noopener noreferrer">Apply at ${escape(j.company)} ↗</a>
    <a class="drawer-copy" href="${escape(jobPagePath(j))}">Full job page</a>
    <button type="button" class="drawer-copy" id="drawer-copy">Copy link</button>
    ${showListing ? `<a class="drawer-listing" href="${escape(listingUrl)}" target="_blank" rel="noopener noreferrer">Original posting ↗</a>` : ""}
  `;
}

function loadDrawerDetail(j) {
  const key = jobKey(j);
  const seq = ++detailSeq;
  if (detailCache.has(key)) {
    renderDrawerContent(j, detailCache.get(key));
    return;
  }
  renderDrawerContent(j, null);
  fetch(detailFile(j)).then((r) => (r.ok ? r.json() : {})).catch(() => ({})).then((detail) => {
    detailCache.set(key, detail || {});
    if (seq !== detailSeq || openJobKey !== key) return;
    renderDrawerContent(j, detail || {});
  });
}

function syncDrawerChrome() {
  const drawer = $("job-drawer");
  const mobile = isMobileDrawer();
  drawer.setAttribute("aria-modal", mobile ? "true" : "false");
  document.body.classList.toggle("drawer-open", !!openJobKey);
  document.body.classList.toggle("drawer-mobile-open", !!openJobKey && mobile);
}

function openDrawer(j, opts = {}) {
  if (!j) return;
  const key = jobKey(j);
  const wasOpen = !!openJobKey;
  openJobKey = key;
  if (opts.trigger) drawerTrigger = opts.trigger;

  // Ensure the opened job is within the currently rendered page window.
  const hits = filteredJobs();
  const idx = hits.findIndex((x) => jobKey(x) === key);
  let needsListRender = false;
  if (idx >= 0 && idx + 1 > shown) {
    shown = Math.ceil((idx + 1) / PAGE) * PAGE;
    needsListRender = true;
  }

  loadDrawerDetail(j);
  const drawer = $("job-drawer");
  drawer.hidden = false;
  syncDrawerChrome();
  if (needsListRender) render({ pushUrl: false });
  else highlightActiveCards();
  if (opts.focusClose !== false) {
    const closeBtn = $("drawer-close") || $("drawer-back");
    closeBtn?.focus();
  }
  if (opts.pushUrl !== false) writeUrl(!!opts.replaceUrl || wasOpen);
}

function closeDrawer(opts = {}) {
  if (!openJobKey && $("job-drawer").hidden) return;
  openJobKey = null;
  $("job-drawer").hidden = true;
  $("drawer-body").innerHTML = "";
  $("drawer-actions").innerHTML = "";
  syncDrawerChrome();
  highlightActiveCards();
  if (opts.pushUrl !== false) writeUrl(!!opts.replaceUrl);
  if (opts.restoreFocus !== false && drawerTrigger) {
    const el = drawerTrigger;
    drawerTrigger = null;
    if (el.isConnected) el.focus();
  } else {
    drawerTrigger = null;
  }
}

function highlightActiveCards() {
  document.querySelectorAll(".job.is-active").forEach((el) => el.classList.remove("is-active"));
  if (!openJobKey) return;
  document.querySelectorAll(`.job[data-job-key="${CSS.escape(openJobKey)}"]`).forEach((el) => {
    el.classList.add("is-active");
  });
}

function stepDrawer(delta) {
  if (!openJobKey) return;
  const hits = filteredJobs();
  if (!hits.length) return;
  const idx = hits.findIndex((j) => jobKey(j) === openJobKey);
  if (idx < 0) return;
  const next = hits[idx + delta];
  if (!next) return;
  const key = jobKey(next);
  if (idx + delta + 1 > shown) {
    shown = Math.ceil((idx + delta + 1) / PAGE) * PAGE;
  }
  openJobKey = key;
  loadDrawerDetail(next);
  syncDrawerChrome();
  render({ pushUrl: false });
  writeUrl(false);
  $("job-drawer").hidden = false;
}

function syncOpenJobFromState(opts = {}) {
  if (!openJobKey) {
    if (!$("job-drawer").hidden) closeDrawer({ pushUrl: false, restoreFocus: false });
    return;
  }
  const j = findJobByKey(openJobKey);
  if (!j) {
    openJobKey = null;
    closeDrawer({ pushUrl: false, restoreFocus: false });
    return;
  }
  openDrawer(j, { pushUrl: false, replaceUrl: true, focusClose: opts.focusClose });
}

function renderFilters() {
  const roleValues = [...new Set(jobs.flatMap((j) => j.roles))];
  const roleCounts = Object.fromEntries(roleValues.map((r) => [r, countFor((j) => j.roles.includes(r), "roles")]));
  const rolesSorted = roleValues.slice().sort((a, b) => roleCounts[b] - roleCounts[a] || a.localeCompare(b));
  const roleOpts = rolesSorted.map((r) => optionRow("checkbox", r, r, roleCounts[r], filters.roles.has(r)));

  const seniorityValues = Object.keys(SENIORITY).filter((k) => jobs.some((j) => j.seniority === k));
  const sizeValues = [...new Set(Object.values(companyProfiles).map((c) => c.size).filter(Boolean))].sort();

  const workplace = `
    <div class="segmented" role="group" aria-label="Workplace">
      <button type="button" class="segment ${filters.workplace === "any" ? "active" : ""}" data-workplace="any">Any</button>
      <button type="button" class="segment ${filters.workplace === "remote" ? "active" : ""}" data-workplace="remote">Remote</button>
      <button type="button" class="segment ${filters.workplace === "onsite" ? "active" : ""}" data-workplace="onsite">On-site</button>
    </div>`;

  const locFind = filters.locationFind.trim().toLowerCase();
  const locCandidates = allLocations
    .filter((l) => !locFind || l.toLowerCase().includes(locFind) || filters.locations.has(l))
    .slice(0, locFind ? 40 : PREVIEW);
  // Always include checked locations even if outside the preview slice.
  [...filters.locations].forEach((l) => {
    if (!locCandidates.includes(l)) locCandidates.unshift(l);
  });
  const locOpts = locCandidates.map((l) => optionRow(
    "checkbox",
    l,
    l,
    countFor((j) => jobLocations(j).includes(l), "location"),
    filters.locations.has(l),
  ));

  const find = filters.companyFind.trim().toLowerCase();
  const companyItems = companies
    .filter((c) => !find || c.name.toLowerCase().includes(find) || filters.companies.has(c.slug))
    .map((c) => optionRow("checkbox", c.slug, c.name, countFor((j) => j.company_slug === c.slug, "companies"), filters.companies.has(c.slug)));

  const sizeOpts = sizeValues.map((s) => optionRow("checkbox", s, s, countFor((j) => companySize(j.company_slug) === s, "sizes"), filters.sizes.has(s)));
  const payBody = `
    <label class="filter-option"><input type="checkbox" data-pay-toggle ${filters.hasPay ? "checked" : ""}> Only jobs with published pay</label>
    <input class="filter-input" id="min-pay" type="number" min="0" step="1000" placeholder="Minimum yearly pay" value="${escape(filters.minPay)}">`;
  const dateOpts = DATE_OPTIONS.map(([value, label]) => {
    const count = value === "any"
      ? countFor(() => true, "datePosted")
      : countFor((j) => j.posted && daysAgo(j.posted) <= Number(value), "datePosted");
    return optionRow("radio", value, label, count, filters.datePosted === value);
  });
  const seniorityOpts = seniorityValues.map((s) => optionRow("checkbox", s, SENIORITY[s], countFor((j) => j.seniority === s, "seniority"), filters.seniority.has(s)));

  $("filter-groups").innerHTML = [
    groupShell("roles", "Job function", limitedOptions(roleOpts, "roles", expanded.roles, ROLE_PREVIEW)),
    groupShell("workplace", "Workplace", workplace),
    groupShell(
      "location",
      "Location",
      `<input class="filter-input" id="location-find" type="search" placeholder="Type a city or metro" value="${escape(filters.locationFind)}" autocomplete="off">`
      + `<div class="filter-options">${locOpts.join("")}</div>`
      + (allLocations.length > PREVIEW && !locFind
        ? `<button type="button" class="show-all" data-expand="locations">${expanded.locations ? "Show fewer" : "Show all"}</button>`
        : ""),
    ),
    groupShell("companies", "Company", `<input class="filter-input" id="company-find" type="search" placeholder="Type to find a company" value="${escape(filters.companyFind)}">${limitedOptions(companyItems, "companies", expanded.companies)}`),
    groupShell("pay", "Pay", payBody),
    sizeValues.length ? groupShell("sizes", "Company size", limitedOptions(sizeOpts, "sizes", expanded.sizes)) : "",
    groupShell("datePosted", "Date posted", `<div class="filter-options">${dateOpts.join("")}</div>`),
    groupShell("seniority", "Seniority", limitedOptions(seniorityOpts, "seniority", expanded.seniority)),
  ].join("");

  // When expanded.locations and no typeahead, show a longer list.
  if (expanded.locations && !locFind) {
    const moreLocs = allLocations.slice(0, 60).map((l) => optionRow(
      "checkbox",
      l,
      l,
      countFor((j) => jobLocations(j).includes(l), "location"),
      filters.locations.has(l),
    ));
    const body = $("filter-groups").querySelector('[data-group="location"] .filter-body');
    if (body) {
      body.innerHTML = `<input class="filter-input" id="location-find" type="search" placeholder="Type a city or metro" value="${escape(filters.locationFind)}" autocomplete="off"><div class="filter-options">${moreLocs.join("")}</div><button type="button" class="show-all" data-expand="locations">Show fewer</button>`;
    }
  }
}

function activeChipsHtml() {
  const chips = [];
  if (filters.q.trim()) chips.push({ key: "q", label: filters.q.trim() });
  if (filters.locationText.trim()) chips.push({ key: "locationText", label: filters.locationText.trim() });
  [...filters.roles].sort().forEach((v) => chips.push({ key: "roles", value: v, label: v }));
  if (filters.workplace === "remote") chips.push({ key: "workplace", value: "remote", label: "Remote" });
  if (filters.workplace === "onsite") chips.push({ key: "workplace", value: "onsite", label: "On-site" });
  [...filters.locations].sort().forEach((v) => chips.push({ key: "locations", value: v, label: v }));
  [...filters.companies].forEach((slug) => {
    const name = companies.find((c) => c.slug === slug)?.name || slug;
    chips.push({ key: "companies", value: slug, label: name });
  });
  if (filters.hasPay) chips.push({ key: "hasPay", label: "Published pay" });
  if (String(filters.minPay || "").trim()) chips.push({ key: "minPay", label: "Pay at least " + filters.minPay });
  [...filters.sizes].sort().forEach((v) => chips.push({ key: "sizes", value: v, label: "Size " + v }));
  if (filters.datePosted !== "any") {
    const label = DATE_OPTIONS.find(([v]) => v === filters.datePosted)?.[1] || filters.datePosted;
    chips.push({ key: "datePosted", value: filters.datePosted, label });
  }
  [...filters.seniority].forEach((v) => chips.push({ key: "seniority", value: v, label: SENIORITY[v] || v }));

  if (!chips.length) return "";
  return chips.map((c) => {
    const valueAttr = c.value != null ? ` data-value="${escape(c.value)}"` : "";
    return `<span class="chip">${escape(c.label)}<button type="button" class="chip-remove" data-chip="${escape(c.key)}"${valueAttr} aria-label="Remove ${escape(c.label)}">×</button></span>`;
  }).join("") + `<button type="button" class="clear-all-link" id="clear-chips">Clear all</button>`;
}

window.logoFallback = (img) => {
  const step = img.getAttribute("data-fallback") || "favicon";
  const domain = img.getAttribute("data-domain");
  if (step === "favicon" && domain) {
    img.setAttribute("data-fallback", "initials");
    img.src = "https://www.google.com/s2/favicons?domain=" + encodeURIComponent(domain) + "&sz=128";
    return;
  }
  const el = document.createElement("div");
  el.className = img.className.includes("drawer-logo") ? "job-logo drawer-logo fallback" : "job-logo fallback";
  el.textContent = img.getAttribute("data-initial") || "?";
  img.replaceWith(el);
};

function cardInner(j, showNew) {
  const locs = jobLocations(j);
  const locText = locationLabel(locs);
  const tags = [SENIORITY[j.seniority], ...(j.roles || [])].filter(Boolean).slice(0, 3);
  const title = cleanTitle(j.title);
  const primary = [j.company, locText || null, j.comp ? pay(j.comp) : null].filter(Boolean);
  const age = j.posted ? posted(j.posted) : "";
  const key = jobKey(j);
  const active = openJobKey === key ? " is-active" : "";
  const href = jobPagePath(j);
  return `
  <a class="job${active}" href="${escape(href)}" data-job-key="${escape(key)}">
    ${logoHtml(j)}
    <div class="job-body">
      <div class="job-title-row">
        <h3 class="job-title">${escape(title)}</h3>
        ${showNew && isNewJob(j) ? `<span class="badge-new">New</span>` : ""}
      </div>
      <div class="job-meta">
        <span class="job-meta-primary">${primary.map((m) => `<span>${escape(m)}</span>`).join("")}</span>
        ${age ? `<span class="job-posted">${escape(age)}</span>` : ""}
      </div>
      ${tags.length ? `<div class="tags">${tags.map((t) => `<span>${escape(t)}</span>`).join("")}</div>` : ""}
    </div>
    <span class="job-view" aria-hidden="true">View</span>
  </a>`;
}

function card(j, showNew) {
  return `<li>${cardInner(j, showNew)}</li>`;
}

function moreButton(item) {
  return `<button type="button" class="company-more" data-expand-company="${escape(item.slug)}">+${item.count} more at ${escape(item.company)}</button>`;
}

function moreRow(item) {
  return `<li>${moreButton(item)}</li>`;
}

function jobGroup(job, more, showNew) {
  return `<li class="job-group">${cardInner(job, showNew)}${moreButton(more)}</li>`;
}

function renderJobItems(visible, showNew) {
  const html = [];
  for (let i = 0; i < visible.length; i++) {
    const item = visible[i];
    const next = visible[i + 1];
    if (item.type === "job" && next?.type === "more" && next.slug === item.job.company_slug) {
      html.push(jobGroup(item.job, next, showNew));
      i += 1;
    } else if (item.type === "job") {
      html.push(card(item.job, showNew));
    } else if (item.type === "more") {
      html.push(moreRow(item));
    }
  }
  return html.join("");
}

function emptyStateHtml() {
  return `<li class="empty-state">
    <p class="empty-title">No jobs match your filters</p>
    <p class="empty-copy">Try clearing filters or broadening your search.</p>
    <button type="button" class="btn-solid empty-clear" id="empty-clear">Clear all filters</button>
  </li>`;
}

function render(opts = {}) {
  const pushUrl = opts.pushUrl !== false;
  const replaceUrl = !!opts.replaceUrl;

  const hits = filteredJobs();
  const total = hits.length;
  const folded = foldNewest(hits);
  const newCount = hits.filter(isNewJob).length;
  const showNew = total > 0 && newCount / total <= 0.5;

  const visible = [];
  let jobCount = 0;
  for (const item of folded) {
    if (jobCount >= shown && item.type === "job") break;
    visible.push(item);
    if (item.type === "job") jobCount += 1;
    if (item.type === "more" && jobCount >= shown) break;
  }

  const remainingJobs = Math.max(0, hits.length - shown);
  const moreCount = Math.min(PAGE, remainingJobs);

  $("showing").textContent = total.toLocaleString() + " jobs";
  $("filters-apply").textContent = "Show " + total.toLocaleString() + " jobs";
  $("hero-job-count").textContent = jobs.length.toLocaleString();
  $("hero-company-count").textContent = companyCount.toLocaleString();

  const count = activeFilterCount();
  const filtersOpen = $("filters-open");
  filtersOpen.textContent = count ? `Filters · ${count}` : "Filters";
  filtersOpen.classList.toggle("has-filters", count > 0);

  const chips = $("active-chips");
  const chipsHtml = activeChipsHtml();
  chips.hidden = !chipsHtml;
  chips.innerHTML = chipsHtml;

  const more = $("more");
  if (total === 0) {
    $("jobs").innerHTML = emptyStateHtml();
    more.hidden = true;
    more.textContent = "";
  } else {
    $("jobs").innerHTML = renderJobItems(visible, showNew);
    more.hidden = remainingJobs <= 0 || shown >= total;
    more.textContent = remainingJobs > 0 ? `Show ${moreCount} more of ${remainingJobs.toLocaleString()}` : "";
  }

  $("q").value = filters.q;
  $("location-q").value = filters.locationText;
  $("sort").value = sortMode;
  const alertQs = stateToParams().toString();
  const alertHref = "alerts/" + (alertQs ? "?" + alertQs : "");
  if ($("alert-from-search")) $("alert-from-search").href = alertHref;
  if ($("alert-from-search-footer")) $("alert-from-search-footer").href = alertHref;
  renderFilters();
  highlightActiveCards();

  if (pushUrl) writeUrl(replaceUrl);
}

function clearFilters(opts) {
  clearTimeout(searchDebounce);
  filters.q = "";
  filters.roles.clear();
  filters.workplace = "any";
  filters.locationText = "";
  filters.locationFind = "";
  filters.locations.clear();
  filters.companies.clear();
  filters.companyFind = "";
  filters.datePosted = "any";
  filters.seniority.clear();
  filters.hasPay = false;
  filters.minPay = "";
  filters.sizes.clear();
  shown = PAGE;
  render(opts);
}

function removeChip(key, value) {
  if (key === "q") filters.q = "";
  else if (key === "locationText") filters.locationText = "";
  else if (key === "workplace") filters.workplace = "any";
  else if (key === "datePosted") filters.datePosted = "any";
  else if (key === "roles") filters.roles.delete(value);
  else if (key === "locations") filters.locations.delete(value);
  else if (key === "companies") filters.companies.delete(value);
  else if (key === "seniority") filters.seniority.delete(value);
  else if (key === "hasPay") filters.hasPay = false;
  else if (key === "minPay") filters.minPay = "";
  else if (key === "sizes") filters.sizes.delete(value);
  shown = PAGE;
  render();
}

function setFiltersOpen(open) {
  $("filters").classList.toggle("open", open);
  $("filters-backdrop").hidden = !open;
  document.body.style.overflow = open ? "hidden" : "";
}

function setNavOpen(open) {
  const bar = document.querySelector(".ptt-bar");
  bar?.classList.toggle("open", open);
  $("nav-toggle")?.setAttribute("aria-expanded", open ? "true" : "false");
  $("nav-toggle")?.classList.toggle("is-open", open);
}

$("nav-toggle").addEventListener("click", (e) => {
  e.stopPropagation();
  const bar = document.querySelector(".ptt-bar");
  setNavOpen(!bar.classList.contains("open"));
});

document.addEventListener("click", (e) => {
  const bar = document.querySelector(".ptt-bar");
  if (!bar?.classList.contains("open")) return;
  if (bar.contains(e.target)) return;
  setNavOpen(false);
});

document.addEventListener("keydown", (e) => {
  const tag = (e.target && e.target.tagName) || "";
  const inField = /^(INPUT|TEXTAREA|SELECT)$/.test(tag) || e.target?.isContentEditable;

  if (e.key !== "Escape") {
    if (!openJobKey || inField) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      stepDrawer(1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      stepDrawer(-1);
    }
    return;
  }

  // Flush any pending live-search debounce immediately.
  if (e.target === $("q") || e.target === $("location-q") || searchDebounce) {
    clearTimeout(searchDebounce);
    searchDebounce = 0;
    applyHeroSearch({ scroll: false });
  }

  if (document.querySelector(".ptt-bar")?.classList.contains("open")) {
    setNavOpen(false);
    return;
  }
  if ($("filters")?.classList.contains("open")) {
    setFiltersOpen(false);
    return;
  }
  if (openJobKey) {
    e.preventDefault();
    closeDrawer();
  }
});

window.addEventListener("resize", () => {
  if (openJobKey) syncDrawerChrome();
});

$("drawer-back").addEventListener("click", () => closeDrawer());

$("job-drawer").addEventListener("click", (e) => {
  if (e.target.closest("#drawer-close")) {
    closeDrawer();
    return;
  }
  const copyBtn = e.target.closest("#drawer-copy");
  if (!copyBtn) return;
  const url = canonicalJobUrl(openJobKey);
  const done = () => {
    copyBtn.textContent = "Copied";
    clearTimeout(copyResetTimer);
    copyResetTimer = setTimeout(() => {
      if (copyBtn.isConnected) copyBtn.textContent = "Copy link";
    }, 1500);
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(url).then(done).catch(() => {
      window.prompt("Copy link", url);
      done();
    });
  } else {
    window.prompt("Copy link", url);
    done();
  }
});

function applySearchIndex(index) {
  searchIndex = index || {};
  jobs.forEach((j) => {
    const key = jobKey(j);
    if (searchIndex[key]) j._search = searchIndex[key];
  });
}

function ensureSearchIndex() {
  if (searchIndex && Object.keys(searchIndex).length) return Promise.resolve(searchIndex);
  return fetch("data/search.json").then((r) => (r.ok ? r.json() : {})).catch(() => ({})).then((index) => {
    applySearchIndex(index);
    return searchIndex;
  });
}

function applyHeroSearch(opts = {}) {
  filters.q = $("q").value;
  filters.locationText = $("location-q").value;
  shown = PAGE;
  const ready = filters.q.trim() ? ensureSearchIndex() : Promise.resolve();
  ready.then(() => {
    render();
    if (opts.scroll) {
      const target = document.querySelector("#jobs-board .board") || $("jobs-board");
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
}

function scheduleLiveSearch() {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(() => {
    searchDebounce = 0;
    applyHeroSearch({ scroll: false });
  }, 150);
}

$("q").addEventListener("input", scheduleLiveSearch);
$("location-q").addEventListener("input", scheduleLiveSearch);

$("hero-search").addEventListener("submit", (e) => {
  e.preventDefault();
  clearTimeout(searchDebounce);
  applyHeroSearch({ scroll: true });
});

$("sort").addEventListener("change", () => {
  sortMode = $("sort").value;
  expandedCompanies.clear();
  shown = PAGE;
  render();
});

$("active-chips").addEventListener("click", (e) => {
  const clear = e.target.closest("#clear-chips");
  if (clear) { clearFilters(); return; }
  const btn = e.target.closest("[data-chip]");
  if (!btn) return;
  removeChip(btn.getAttribute("data-chip"), btn.getAttribute("data-value"));
});

$("jobs").addEventListener("click", (e) => {
  const emptyClear = e.target.closest("#empty-clear");
  if (emptyClear) { clearFilters(); return; }
  const expand = e.target.closest("[data-expand-company]");
  if (expand) {
    e.preventDefault();
    expandedCompanies.add(expand.getAttribute("data-expand-company"));
    render();
    return;
  }
  const cardEl = e.target.closest("a.job[data-job-key]");
  if (!cardEl) return;
  // Keep Ctrl/Cmd-click, Shift-click, and non-primary clicks as normal link opens.
  if (e.defaultPrevented) return;
  if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const key = cardEl.getAttribute("data-job-key");
  const j = findJobByKey(key);
  if (!j) return;
  openDrawer(j, { trigger: cardEl });
});

$("clear-overlay").addEventListener("click", () => clearFilters());
$("filters-open").addEventListener("click", () => setFiltersOpen(true));
$("filters-close").addEventListener("click", () => setFiltersOpen(false));
$("filters-backdrop").addEventListener("click", () => setFiltersOpen(false));
$("filters-apply").addEventListener("click", () => setFiltersOpen(false));
$("more").addEventListener("click", () => { shown += PAGE; render({ pushUrl: false }); });

$("filter-groups").addEventListener("click", (e) => {
  const workplace = e.target.closest("[data-workplace]");
  if (workplace) {
    filters.workplace = workplace.getAttribute("data-workplace");
    shown = PAGE;
    render();
    return;
  }
  const expand = e.target.closest("[data-expand]");
  if (expand) {
    const key = expand.getAttribute("data-expand");
    expanded[key] = !expanded[key];
    render({ pushUrl: false });
    return;
  }
  const clear = e.target.closest("[data-clear-group]");
  if (clear) {
    clearGroup(clear.getAttribute("data-clear-group"));
    shown = PAGE;
    render();
    return;
  }
  const collapse = e.target.closest("[data-collapse]");
  if (collapse) {
    const key = collapse.getAttribute("data-collapse");
    collapsed[key] = !collapsed[key];
    render({ pushUrl: false });
  }
});

$("filter-groups").addEventListener("change", (e) => {
  const input = e.target;
  if (!(input instanceof HTMLInputElement)) return;
  const group = input.closest(".filter-group")?.getAttribute("data-group");
  if (!group) return;

  if (input.type === "radio" && group === "datePosted") {
    filters.datePosted = input.value;
  } else if (group === "roles") {
    input.checked ? filters.roles.add(input.value) : filters.roles.delete(input.value);
  } else if (group === "location") {
    input.checked ? filters.locations.add(input.value) : filters.locations.delete(input.value);
  } else if (group === "companies") {
    input.checked ? filters.companies.add(input.value) : filters.companies.delete(input.value);
  } else if (group === "sizes") {
    input.checked ? filters.sizes.add(input.value) : filters.sizes.delete(input.value);
  } else if (group === "pay" && input.hasAttribute("data-pay-toggle")) {
    filters.hasPay = input.checked;
    shown = PAGE;
    render();
    return;
  } else if (group === "seniority") {
    input.checked ? filters.seniority.add(input.value) : filters.seniority.delete(input.value);
  }
  shown = PAGE;
  render();
});

$("filter-groups").addEventListener("input", (e) => {
  const input = e.target;
  if (!(input instanceof HTMLInputElement)) return;
  if (input.id === "min-pay") {
    filters.minPay = input.value;
    shown = PAGE;
    render({ pushUrl: true });
    const el = $("min-pay");
    if (el) { el.focus(); }
    return;
  }
  if (input.id === "company-find") {
    filters.companyFind = input.value;
    render({ pushUrl: false });
    const el = $("company-find");
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
    return;
  }
  if (input.id === "location-find") {
    filters.locationFind = input.value;
    expanded.locations = true;
    render({ pushUrl: false });
    const el = $("location-find");
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  }
});

function bootFromUrl() {
  syncingUrl = true;
  readUrlIntoState();
  const ready = filters.q.trim() ? ensureSearchIndex() : Promise.resolve();
  ready.then(() => {
    render({ pushUrl: false });
    syncOpenJobFromState({ focusClose: false });
    syncingUrl = false;
    writeUrl(true);
  });
}

window.addEventListener("popstate", () => {
  syncingUrl = true;
  readUrlIntoState();
  shown = PAGE;
  render({ pushUrl: false });
  if (openJobKey) syncOpenJobFromState({ focusClose: false });
  else closeDrawer({ pushUrl: false, restoreFocus: true });
  syncingUrl = false;
});

Promise.all([
  fetch("data/jobs.json").then((r) => r.json()),
  fetch("data/companies.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
]).then(([data, profiles]) => {
  (profiles || []).forEach((c) => { companyProfiles[c.slug] = c; });
  const live = data.filter((j) => !j.archived);
  jobs = dedupeJobs(live.map((j) => ({ ...j, title: cleanTitle(j.title) })));
  // Start with title/company/location; description text loads on the first keyword search.
  jobs.forEach((j) => {
    j._search = (j.title + " " + j.company + " " + jobLocations(j).join(" ")).toLowerCase();
  });
  const companyMap = new Map(jobs.map((j) => [j.company_slug, j.company]));
  companies = [...companyMap].map(([slug, name]) => ({ slug, name })).sort((a, b) => a.name.localeCompare(b.name));
  companyCount = (profiles && profiles.length) || companyMap.size;
  const counts = {};
  jobs.forEach((j) => jobLocations(j).forEach((l) => {
    if (isRemote(l)) return;
    counts[l] = (counts[l] || 0) + 1;
  }));
  allLocations = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || a.localeCompare(b));
  bootFromUrl();
});
