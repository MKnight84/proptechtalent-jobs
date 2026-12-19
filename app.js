const PAGE = 20;
const PREVIEW = 8;
const ROLE_PREVIEW = 6;
const { cleanTitle, cleanLocations, normalizeSector, isRemote } = DisplayClean;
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
const STAGE = {
  pre_seed: "Pre-Seed",
  seed: "Seed",
  series_a: "Series A",
  series_b: "Series B",
  series_c: "Series C",
  series_d: "Series D",
  series_e: "Series E",
  series_f: "Series F",
  series_unknown: "Series Unknown",
  growth: "Growth",
  ipo: "IPO",
  acquisition: "Acquired",
  private_equity: "Private Equity",
  other: "Other",
};
const DATE_OPTIONS = [
  ["any", "Any time"],
  ["1", "Past 24 hours"],
  ["7", "Past 7 days"],
  ["30", "Past 30 days"],
];

const $ = (id) => document.getElementById(id);
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const amount = (n) => (n >= 1000 ? Math.round(n / 1000) + "k" : String(+n.toFixed(2)));
const labelStage = (k) => STAGE[k] || String(k || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
const companyInitials = (name) => {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
};
const daysAgo = (iso) => Math.floor((Date.now() - Date.parse(iso)) / 864e5);
const hoursAgo = (iso) => (Date.now() - Date.parse(iso)) / 36e5;

let jobs = [];
let shown = PAGE;
let topLocations = [];
let companies = [];
let companyCount = 0;
const expanded = { roles: false, locations: false, sectors: false, companies: false, stages: false, seniority: false };
const collapsed = {
  roles: false,
  workplace: false,
  location: true,
  sectors: true,
  companies: true,
  stages: true,
  datePosted: true,
  seniority: true,
};
const filters = {
  q: "",
  roles: new Set(),
  workplace: "any",
  locationText: "",
  locations: new Set(),
  sectors: new Set(),
  companies: new Set(),
  companyFind: "",
  stages: new Set(),
  datePosted: "any",
  seniority: new Set(),
};
let sortMode = "newest";
const expandedCompanies = new Set();

function pay(c) {
  if (!c) return "";
  const range = c.min && c.max && c.min !== c.max ? amount(c.min) + "-" + amount(c.max) : amount(c.min || c.max);
  return c.currency + " " + range + (c.period ? " / " + c.period : "");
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
  // Drop bare "Remote" when another location already includes Remote (e.g. "US Remote").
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

function jobSectors(j) {
  const out = [];
  const seen = new Set();
  for (const s of j.sectors || []) {
    const n = normalizeSector(s);
    if (!n) continue;
    const key = n.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(n);
  }
  return out;
}

function activeFilterCount() {
  let n = 0;
  if (filters.q.trim()) n += 1;
  if (filters.locationText.trim()) n += 1;
  n += filters.roles.size;
  if (filters.workplace !== "any") n += 1;
  n += filters.locations.size;
  n += filters.sectors.size;
  n += filters.companies.size;
  n += filters.stages.size;
  if (filters.datePosted !== "any") n += 1;
  n += filters.seniority.size;
  return n;
}

function filtersActive() {
  return activeFilterCount() > 0;
}

function groupHasFilters(group) {
  if (group === "roles") return filters.roles.size > 0;
  if (group === "workplace") return filters.workplace !== "any";
  if (group === "location") return filters.locations.size > 0 || !!filters.locationText.trim();
  if (group === "sectors") return filters.sectors.size > 0;
  if (group === "companies") return filters.companies.size > 0;
  if (group === "stages") return filters.stages.size > 0;
  if (group === "datePosted") return filters.datePosted !== "any";
  if (group === "seniority") return filters.seniority.size > 0;
  return false;
}

function clearGroup(group) {
  if (group === "roles") filters.roles.clear();
  else if (group === "workplace") filters.workplace = "any";
  else if (group === "location") filters.locations.clear();
  else if (group === "sectors") filters.sectors.clear();
  else if (group === "companies") filters.companies.clear();
  else if (group === "stages") filters.stages.clear();
  else if (group === "datePosted") filters.datePosted = "any";
  else if (group === "seniority") filters.seniority.clear();
}

function matchExcept(j, skip) {
  const q = filters.q.trim().toLowerCase();
  if (skip !== "q" && q && !(j.title + " " + j.company).toLowerCase().includes(q)) return false;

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

  if (skip !== "sectors" && filters.sectors.size) {
    const sectors = jobSectors(j).map((s) => s.toLowerCase());
    if (![...filters.sectors].some((s) => sectors.includes(s.toLowerCase()))) return false;
  }
  if (skip !== "companies" && filters.companies.size && !filters.companies.has(j.company_slug)) return false;
  if (skip !== "stages" && filters.stages.size && !filters.stages.has(j.stage)) return false;

  if (skip !== "datePosted" && filters.datePosted !== "any") {
    if (!j.posted) return false;
    if (daysAgo(j.posted) > Number(filters.datePosted)) return false;
  }

  if (skip !== "seniority" && filters.seniority.size && !filters.seniority.has(j.seniority)) return false;
  return true;
}

const matches = (j) => matchExcept(j, null);

function countFor(predicate, skip) {
  let n = 0;
  for (const j of jobs) if (matchExcept(j, skip) && predicate(j)) n += 1;
  return n;
}

function sortHits(hits) {
  const list = hits.slice();
  if (sortMode === "company") {
    list.sort((a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title));
  } else {
    list.sort((a, b) => {
      const ap = a.posted ? Date.parse(a.posted) : 0;
      const bp = b.posted ? Date.parse(b.posted) : 0;
      return bp - ap || a.company.localeCompare(b.company);
    });
  }
  return list;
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
    if (run.length <= 2 || expandedCompanies.has(slug)) {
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

function renderFilters() {
  const roleValues = [...new Set(jobs.flatMap((j) => j.roles))];
  const roleCounts = Object.fromEntries(roleValues.map((r) => [r, countFor((j) => j.roles.includes(r), "roles")]));
  const rolesSorted = roleValues.slice().sort((a, b) => roleCounts[b] - roleCounts[a] || a.localeCompare(b));
  const roleOpts = rolesSorted.map((r) => optionRow("checkbox", r, r, roleCounts[r], filters.roles.has(r)));

  const sectorMap = new Map();
  jobs.forEach((j) => jobSectors(j).forEach((s) => {
    const key = s.toLowerCase();
    if (!sectorMap.has(key)) sectorMap.set(key, s);
  }));
  const sectorValues = [...sectorMap.values()].sort((a, b) => a.localeCompare(b));
  const stageValues = [...new Set(jobs.map((j) => j.stage).filter(Boolean))].sort((a, b) => labelStage(a).localeCompare(labelStage(b)));
  const seniorityValues = Object.keys(SENIORITY).filter((k) => jobs.some((j) => j.seniority === k));

  const workplace = `
    <div class="segmented" role="group" aria-label="Workplace">
      <button type="button" class="segment ${filters.workplace === "any" ? "active" : ""}" data-workplace="any">Any</button>
      <button type="button" class="segment ${filters.workplace === "remote" ? "active" : ""}" data-workplace="remote">Remote</button>
      <button type="button" class="segment ${filters.workplace === "onsite" ? "active" : ""}" data-workplace="onsite">On-site</button>
    </div>`;

  const locOpts = topLocations.map((l) => optionRow(
    "checkbox",
    l,
    l,
    countFor((j) => jobLocations(j).includes(l), "location"),
    filters.locations.has(l),
  ));

  const sectorOpts = sectorValues.map((s) => optionRow(
    "checkbox",
    s,
    s,
    countFor((j) => jobSectors(j).some((x) => x.toLowerCase() === s.toLowerCase()), "sectors"),
    [...filters.sectors].some((x) => x.toLowerCase() === s.toLowerCase()),
  ));

  const find = filters.companyFind.trim().toLowerCase();
  const companyItems = companies
    .filter((c) => !find || c.name.toLowerCase().includes(find) || filters.companies.has(c.slug))
    .map((c) => optionRow("checkbox", c.slug, c.name, countFor((j) => j.company_slug === c.slug, "companies"), filters.companies.has(c.slug)));

  const stageOpts = stageValues.map((s) => optionRow("checkbox", s, labelStage(s), countFor((j) => j.stage === s, "stages"), filters.stages.has(s)));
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
    groupShell("location", "Location", limitedOptions(locOpts, "locations", expanded.locations)),
    groupShell("sectors", "Property type", limitedOptions(sectorOpts, "sectors", expanded.sectors)),
    groupShell("companies", "Company", `<input class="filter-input" id="company-find" type="search" placeholder="Type to find a company" value="${escape(filters.companyFind)}">${limitedOptions(companyItems, "companies", expanded.companies)}`),
    groupShell("stages", "Company stage", limitedOptions(stageOpts, "stages", expanded.stages)),
    groupShell("datePosted", "Date posted", `<div class="filter-options">${dateOpts.join("")}</div>`),
    groupShell("seniority", "Seniority", limitedOptions(seniorityOpts, "seniority", expanded.seniority)),
  ].join("");
}

function activeChipsHtml() {
  const chips = [];
  if (filters.q.trim()) chips.push({ key: "q", label: filters.q.trim() });
  if (filters.locationText.trim()) chips.push({ key: "locationText", label: filters.locationText.trim() });
  [...filters.roles].sort().forEach((v) => chips.push({ key: "roles", value: v, label: v }));
  if (filters.workplace === "remote") chips.push({ key: "workplace", value: "remote", label: "Remote" });
  if (filters.workplace === "onsite") chips.push({ key: "workplace", value: "onsite", label: "On-site" });
  [...filters.locations].sort().forEach((v) => chips.push({ key: "locations", value: v, label: v }));
  [...filters.sectors].sort().forEach((v) => chips.push({ key: "sectors", value: v, label: v }));
  [...filters.companies].forEach((slug) => {
    const name = companies.find((c) => c.slug === slug)?.name || slug;
    chips.push({ key: "companies", value: slug, label: name });
  });
  [...filters.stages].sort().forEach((v) => chips.push({ key: "stages", value: v, label: labelStage(v) }));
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
  el.className = "job-logo fallback";
  el.textContent = img.getAttribute("data-initial") || "?";
  img.replaceWith(el);
};

function cardInner(j, showNew) {
  const locs = jobLocations(j);
  const locText = locationLabel(locs);
  const tags = [labelStage(j.stage), ...jobSectors(j), SENIORITY[j.seniority]].filter(Boolean).slice(0, 3);
  const initials = escape(companyInitials(j.company));
  const title = cleanTitle(j.title);
  const primary = [j.company, locText || null, j.comp ? pay(j.comp) : null].filter(Boolean);
  const age = j.posted ? posted(j.posted) : "";
  const logo = j.logo
    ? `<img class="job-logo" src="${escape(j.logo)}" alt="" loading="lazy" data-initial="${initials}" data-domain="${escape(j.domain || "")}" data-fallback="favicon" onerror="logoFallback(this)">`
    : `<div class="job-logo fallback">${initials}</div>`;
  return `
  <a class="job" href="${escape(j.url)}" target="_blank" rel="noopener">
    ${logo}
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
    <span class="job-view" aria-hidden="true">View ↗</span>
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

function render() {
  const hits = sortHits(jobs.filter(matches));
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

  $("jobs").innerHTML = renderJobItems(visible, showNew);
  const more = $("more");
  more.hidden = remainingJobs <= 0;
  more.textContent = remainingJobs > 0 ? `Show ${moreCount} more of ${remainingJobs.toLocaleString()}` : "";

  $("q").value = filters.q;
  $("location-q").value = filters.locationText;
  $("sort").value = sortMode;
  renderFilters();
}

function clearFilters() {
  filters.q = "";
  filters.roles.clear();
  filters.workplace = "any";
  filters.locationText = "";
  filters.locations.clear();
  filters.sectors.clear();
  filters.companies.clear();
  filters.companyFind = "";
  filters.stages.clear();
  filters.datePosted = "any";
  filters.seniority.clear();
  shown = PAGE;
  render();
}

function removeChip(key, value) {
  if (key === "q") filters.q = "";
  else if (key === "locationText") filters.locationText = "";
  else if (key === "workplace") filters.workplace = "any";
  else if (key === "datePosted") filters.datePosted = "any";
  else if (key === "roles") filters.roles.delete(value);
  else if (key === "locations") filters.locations.delete(value);
  else if (key === "sectors") {
    [...filters.sectors].forEach((s) => { if (s.toLowerCase() === String(value).toLowerCase()) filters.sectors.delete(s); });
  }
  else if (key === "companies") filters.companies.delete(value);
  else if (key === "stages") filters.stages.delete(value);
  else if (key === "seniority") filters.seniority.delete(value);
  shown = PAGE;
  render();
}

function setFiltersOpen(open) {
  $("filters").classList.toggle("open", open);
  $("filters-backdrop").hidden = !open;
  document.body.style.overflow = open ? "hidden" : "";
}

function showView(id) {
  ["jobs-board", "candidates", "coming-soon"].forEach((vid) => {
    const el = $(vid);
    if (el) el.hidden = vid !== id;
  });
  const activeView = id === "jobs-board" ? "jobs" : id === "candidates" ? "candidates" : "";
  document.querySelectorAll(".ptt-tabs a, .ptt-mobile-tabs a").forEach((a) => {
    a.classList.toggle("active", a.getAttribute("data-view") === activeView);
  });
  document.querySelector(".ptt-bar")?.classList.remove("open");
  $("nav-toggle")?.setAttribute("aria-expanded", "false");
  window.scrollTo(0, 0);
}

$("nav-toggle").addEventListener("click", () => {
  const bar = document.querySelector(".ptt-bar");
  const open = !bar.classList.contains("open");
  bar.classList.toggle("open", open);
  $("nav-toggle").setAttribute("aria-expanded", open ? "true" : "false");
});

document.querySelectorAll("[data-view]").forEach((el) => {
  el.addEventListener("click", (e) => {
    const view = el.getAttribute("data-view");
    if (!view) return;
    e.preventDefault();
    if (view === "jobs") showView("jobs-board");
    else if (view === "candidates") showView("candidates");
  });
});

document.querySelectorAll("[data-coming-soon]").forEach((el) => {
  el.addEventListener("click", (e) => {
    e.preventDefault();
    $("coming-soon-title").textContent = el.getAttribute("data-coming-soon") || "Coming soon";
    showView("coming-soon");
  });
});

$("hero-search").addEventListener("submit", (e) => {
  e.preventDefault();
  filters.q = $("q").value;
  filters.locationText = $("location-q").value;
  shown = PAGE;
  render();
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
  const btn = e.target.closest("[data-expand-company]");
  if (!btn) return;
  e.preventDefault();
  expandedCompanies.add(btn.getAttribute("data-expand-company"));
  render();
});

$("clear-overlay").addEventListener("click", clearFilters);
$("filters-open").addEventListener("click", () => setFiltersOpen(true));
$("filters-close").addEventListener("click", () => setFiltersOpen(false));
$("filters-backdrop").addEventListener("click", () => setFiltersOpen(false));
$("filters-apply").addEventListener("click", () => setFiltersOpen(false));
$("more").addEventListener("click", () => { shown += PAGE; render(); });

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
    render();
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
    render();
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
  } else if (group === "sectors") {
    if (input.checked) filters.sectors.add(input.value);
    else [...filters.sectors].forEach((s) => { if (s.toLowerCase() === input.value.toLowerCase()) filters.sectors.delete(s); });
  } else if (group === "companies") {
    input.checked ? filters.companies.add(input.value) : filters.companies.delete(input.value);
  } else if (group === "stages") {
    input.checked ? filters.stages.add(input.value) : filters.stages.delete(input.value);
  } else if (group === "seniority") {
    input.checked ? filters.seniority.add(input.value) : filters.seniority.delete(input.value);
  }
  shown = PAGE;
  render();
});

$("filter-groups").addEventListener("input", (e) => {
  const input = e.target;
  if (!(input instanceof HTMLInputElement) || input.id !== "company-find") return;
  filters.companyFind = input.value;
  render();
  const el = $("company-find");
  if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
});

fetch("data/jobs.json").then((r) => r.json()).then((data) => {
  jobs = dedupeJobs(data.map((j) => ({ ...j, title: cleanTitle(j.title) })));
  const companyMap = new Map(jobs.map((j) => [j.company_slug, j.company]));
  companies = [...companyMap].map(([slug, name]) => ({ slug, name })).sort((a, b) => a.name.localeCompare(b.name));
  companyCount = companyMap.size;
  const counts = {};
  jobs.forEach((j) => jobLocations(j).forEach((l) => {
    if (isRemote(l)) return;
    counts[l] = (counts[l] || 0) + 1;
  }));
  topLocations = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || a.localeCompare(b)).slice(0, 8);
  render();
});

window.addEventListener("hashchange", () => {
  const hash = location.hash.replace("#", "");
  if (hash === "candidates") showView("candidates");
  else if (hash === "coming-soon") showView("coming-soon");
  else showView("jobs-board");
});
