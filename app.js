const PAGE = 20;
const PREVIEW = 8;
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
const PIN = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5A4.5 4.5 0 0 0 3.5 6c0 2.8 3.4 7.1 4.1 8a.5.5 0 0 0 .8 0c.7-.9 4.1-5.2 4.1-8A4.5 4.5 0 0 0 8 1.5Zm0 6.2A1.7 1.7 0 1 1 8 4.3a1.7 1.7 0 0 1 0 3.4Z"/></svg>`;

const $ = (id) => document.getElementById(id);
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const amount = (n) => (n >= 1000 ? Math.round(n / 1000) + "k" : String(+n.toFixed(2)));
const labelStage = (k) => STAGE[k] || String(k || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

let jobs = [];
let shown = PAGE;
let topLocations = [];
let companies = [];
const expanded = { roles: false, locations: false, sectors: false, companies: false, stages: false, seniority: false };
const collapsed = { seniority: true };
const filters = {
  q: "",
  roles: new Set(),
  workplace: new Set(),
  locationText: "",
  locations: new Set(),
  sectors: new Set(),
  companies: new Set(),
  companyFind: "",
  stages: new Set(),
  datePosted: "any",
  seniority: new Set(),
};

function pay(c) {
  if (!c) return "";
  const range = c.min && c.max && c.min !== c.max ? amount(c.min) + "-" + amount(c.max) : amount(c.min || c.max);
  return c.currency + " " + range + (c.period ? " / " + c.period : "");
}

function posted(iso) {
  if (!iso) return "";
  const days = Math.floor((Date.now() - Date.parse(iso)) / 864e5);
  if (days < 1) return "Today";
  if (days < 2) return "Yesterday";
  if (days <= 30) return days + " days ago";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

function locationList(j) {
  const list = j.locations.slice();
  if (j.remote && !list.some((l) => /^remote$/i.test(l))) list.push("Remote");
  return list;
}

function locationLabel(list) {
  if (!list.length) return "";
  if (list.length <= 2) return list.join("; ");
  return list.slice(0, 2).join("; ") + " +" + (list.length - 2);
}

function filtersActive() {
  return !!(
    filters.q ||
    filters.roles.size ||
    filters.workplace.size ||
    filters.locationText ||
    filters.locations.size ||
    filters.sectors.size ||
    filters.companies.size ||
    filters.stages.size ||
    filters.datePosted !== "any" ||
    filters.seniority.size
  );
}

function matchExcept(j, skip) {
  const q = filters.q.trim().toLowerCase();
  if (skip !== "q" && q && !(j.title + " " + j.company).toLowerCase().includes(q)) return false;

  if (skip !== "roles" && filters.roles.size && !j.roles.some((r) => filters.roles.has(r))) return false;

  if (skip !== "workplace" && filters.workplace.size) {
    const wantRemote = filters.workplace.has("remote");
    const wantOnsite = filters.workplace.has("onsite");
    if (!(wantRemote && wantOnsite) && !((wantRemote && j.remote) || (wantOnsite && !j.remote))) return false;
  }

  if (skip !== "location") {
    const text = filters.locationText.trim().toLowerCase();
    const checked = filters.locations;
    if (text || checked.size) {
      const textHit = text
        ? text === "remote"
          ? j.remote
          : j.locations.some((l) => l.toLowerCase().includes(text)) || (text.includes("remote") && j.remote)
        : false;
      const boxHit = [...checked].some((loc) => {
        if (/^remote$/i.test(loc)) return j.remote || j.locations.some((l) => /remote/i.test(l));
        return j.locations.some((l) => l === loc);
      });
      if (!(textHit || boxHit)) return false;
    }
  }

  if (skip !== "sectors" && filters.sectors.size && !j.sectors.some((s) => filters.sectors.has(s))) return false;
  if (skip !== "companies" && filters.companies.size && !filters.companies.has(j.company_slug)) return false;
  if (skip !== "stages" && filters.stages.size && !filters.stages.has(j.stage)) return false;

  if (skip !== "datePosted" && filters.datePosted !== "any") {
    if (!j.posted) return false;
    const days = Math.floor((Date.now() - Date.parse(j.posted)) / 864e5);
    if (days > Number(filters.datePosted)) return false;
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

function optionRow(type, value, label, count, checked) {
  return `<label class="filter-option">
    <input type="${type}" name="${escape(type === "radio" ? "datePosted" : value)}" value="${escape(value)}" ${checked ? "checked" : ""}>
    <span>${escape(label)} <span class="count">(${count.toLocaleString()})</span></span>
  </label>`;
}

function limitedOptions(items, key, all) {
  const show = all || items.length <= PREVIEW ? items : items.slice(0, PREVIEW);
  const more = items.length > PREVIEW
    ? `<button type="button" class="show-all" data-expand="${escape(key)}">${all ? "Show fewer" : "Show all"}</button>`
    : "";
  return `<div class="filter-options">${show.join("")}</div>${more}`;
}

function renderFilters() {
  const roleValues = [...new Set(jobs.flatMap((j) => j.roles))].sort((a, b) => a.localeCompare(b));
  const sectorValues = [...new Set(jobs.flatMap((j) => j.sectors))].sort((a, b) => a.localeCompare(b));
  const stageValues = [...new Set(jobs.map((j) => j.stage).filter(Boolean))].sort((a, b) => labelStage(a).localeCompare(labelStage(b)));
  const seniorityValues = Object.keys(SENIORITY).filter((k) => jobs.some((j) => j.seniority === k));

  const roleOpts = roleValues.map((r) => optionRow("checkbox", r, r, countFor((j) => j.roles.includes(r), "roles"), filters.roles.has(r)));
  const workplaceOpts = [
    optionRow("checkbox", "remote", "Remote", countFor((j) => j.remote, "workplace"), filters.workplace.has("remote")),
    optionRow("checkbox", "onsite", "On-site", countFor((j) => !j.remote, "workplace"), filters.workplace.has("onsite")),
  ];
  const locOpts = topLocations.map((l) => optionRow("checkbox", l, l, countFor((j) => {
    if (/^remote$/i.test(l)) return j.remote || j.locations.some((x) => /remote/i.test(x));
    return j.locations.includes(l);
  }, "location"), filters.locations.has(l)));
  const sectorOpts = sectorValues.map((s) => optionRow("checkbox", s, s, countFor((j) => j.sectors.includes(s), "sectors"), filters.sectors.has(s)));

  const find = filters.companyFind.trim().toLowerCase();
  const companyItems = companies
    .filter((c) => !find || c.name.toLowerCase().includes(find) || filters.companies.has(c.slug))
    .map((c) => optionRow("checkbox", c.slug, c.name, countFor((j) => j.company_slug === c.slug, "companies"), filters.companies.has(c.slug)));

  const stageOpts = stageValues.map((s) => optionRow("checkbox", s, labelStage(s), countFor((j) => j.stage === s, "stages"), filters.stages.has(s)));
  const dateOpts = DATE_OPTIONS.map(([value, label]) => {
    const count = value === "any"
      ? countFor(() => true, "datePosted")
      : countFor((j) => j.posted && Math.floor((Date.now() - Date.parse(j.posted)) / 864e5) <= Number(value), "datePosted");
    return optionRow("radio", value, label, count, filters.datePosted === value);
  });
  const seniorityOpts = seniorityValues.map((s) => optionRow("checkbox", s, SENIORITY[s], countFor((j) => j.seniority === s, "seniority"), filters.seniority.has(s)));

  $("filter-groups").innerHTML = `
    <div class="filter-group" data-group="roles">
      <h3>Job function</h3>
      <div class="filter-body">${limitedOptions(roleOpts, "roles", expanded.roles)}</div>
    </div>
    <div class="filter-group" data-group="workplace">
      <h3>Workplace</h3>
      <div class="filter-body"><div class="filter-options">${workplaceOpts.join("")}</div></div>
    </div>
    <div class="filter-group" data-group="location">
      <h3>Location</h3>
      <div class="filter-body">
        <input class="filter-input" id="location-text" type="search" placeholder="City, state or remote" value="${escape(filters.locationText)}">
        ${limitedOptions(locOpts, "locations", expanded.locations)}
      </div>
    </div>
    <div class="filter-group" data-group="sectors">
      <h3>Property type</h3>
      <div class="filter-body">${limitedOptions(sectorOpts, "sectors", expanded.sectors)}</div>
    </div>
    <div class="filter-group" data-group="companies">
      <h3>Company</h3>
      <div class="filter-body">
        <input class="filter-input" id="company-find" type="search" placeholder="Type to find a company" value="${escape(filters.companyFind)}">
        ${limitedOptions(companyItems, "companies", expanded.companies)}
      </div>
    </div>
    <div class="filter-group" data-group="stages">
      <h3>Company stage</h3>
      <div class="filter-body">${limitedOptions(stageOpts, "stages", expanded.stages)}</div>
    </div>
    <div class="filter-group" data-group="datePosted">
      <h3>Date posted</h3>
      <div class="filter-body"><div class="filter-options">${dateOpts.join("")}</div></div>
    </div>
    <div class="filter-group ${collapsed.seniority ? "collapsed" : ""}" data-group="seniority">
      <button type="button" class="filter-toggle" data-collapse="seniority">Seniority</button>
      <div class="filter-body">${limitedOptions(seniorityOpts, "seniority", expanded.seniority)}</div>
    </div>
  `;
}

window.logoFallback = (img) => {
  const el = document.createElement("div");
  el.className = "job-logo fallback";
  el.textContent = img.getAttribute("data-initial") || "?";
  img.replaceWith(el);
};

function card(j) {
  const locs = locationList(j);
  const locText = locationLabel(locs);
  const tags = [labelStage(j.stage), ...j.sectors, SENIORITY[j.seniority]].filter(Boolean);
  const initial = escape((j.company || "?").trim().charAt(0).toUpperCase() || "?");
  const logo = j.logo
    ? `<img class="job-logo" src="${escape(j.logo)}" alt="" loading="lazy" data-initial="${initial}" onerror="logoFallback(this)">`
    : `<div class="job-logo fallback">${initial}</div>`;
  return `<li>
  <a class="job" href="${escape(j.url)}" target="_blank" rel="noopener">
    ${logo}
    <div class="job-body">
      <div class="job-company">${escape(j.company)}</div>
      <h3 class="job-title">${escape(j.title)}</h3>
      ${locText ? `<div class="job-mobile-loc">${PIN}<span>${escape(locText)}</span></div>` : ""}
      <div class="tags">${tags.map((t) => `<span>${escape(t)}</span>`).join("")}</div>
    </div>
    <div class="job-aside">
      ${j.posted ? `<div class="job-posted">Posted ${escape(posted(j.posted))}</div>` : ""}
      ${locText ? `<div class="job-loc">${PIN}<span>${escape(locText)}</span></div>` : ""}
      ${j.comp ? `<div class="job-pay">${escape(pay(j.comp))}</div>` : ""}
    </div>
    <span class="job-view">View job</span>
  </a>
</li>`;
}

function render() {
  const hits = jobs.filter(matches);
  const label = "Showing " + hits.length.toLocaleString() + " jobs";
  $("showing").textContent = label;
  $("filters-apply").textContent = "Show " + hits.length.toLocaleString() + " jobs";
  const active = filtersActive();
  $("clear-top").hidden = !active;
  $("jobs").innerHTML = hits.slice(0, shown).map(card).join("");
  $("more").hidden = hits.length <= shown;
  renderFilters();
}

function clearFilters() {
  filters.q = "";
  filters.roles.clear();
  filters.workplace.clear();
  filters.locationText = "";
  filters.locations.clear();
  filters.sectors.clear();
  filters.companies.clear();
  filters.companyFind = "";
  filters.stages.clear();
  filters.datePosted = "any";
  filters.seniority.clear();
  $("q").value = "";
  shown = PAGE;
  render();
}

function setFiltersOpen(open) {
  $("filters").classList.toggle("open", open);
  $("filters-backdrop").hidden = !open;
  document.body.style.overflow = open ? "hidden" : "";
}

$("nav-toggle").addEventListener("click", () => {
  const nav = $("site-nav");
  const open = !nav.classList.contains("open");
  nav.classList.toggle("open", open);
  $("nav-toggle").setAttribute("aria-expanded", open ? "true" : "false");
});

$("q").addEventListener("input", () => {
  filters.q = $("q").value;
  shown = PAGE;
  render();
});

$("clear-top").addEventListener("click", clearFilters);
$("clear-bottom").addEventListener("click", clearFilters);
$("filters-open").addEventListener("click", () => setFiltersOpen(true));
$("filters-close").addEventListener("click", () => setFiltersOpen(false));
$("filters-backdrop").addEventListener("click", () => setFiltersOpen(false));
$("filters-apply").addEventListener("click", () => setFiltersOpen(false));
$("more").addEventListener("click", () => { shown += PAGE; render(); });

$("filter-groups").addEventListener("click", (e) => {
  const expand = e.target.closest("[data-expand]");
  if (expand) {
    const key = expand.getAttribute("data-expand");
    expanded[key] = !expanded[key];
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
  } else if (group === "workplace") {
    input.checked ? filters.workplace.add(input.value) : filters.workplace.delete(input.value);
  } else if (group === "location") {
    input.checked ? filters.locations.add(input.value) : filters.locations.delete(input.value);
  } else if (group === "sectors") {
    input.checked ? filters.sectors.add(input.value) : filters.sectors.delete(input.value);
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
  if (!(input instanceof HTMLInputElement)) return;
  if (input.id === "location-text") {
    filters.locationText = input.value;
    shown = PAGE;
    render();
    const el = $("location-text");
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
    return;
  }
  if (input.id === "company-find") {
    filters.companyFind = input.value;
    render();
    const el = $("company-find");
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  }
});

fetch("data/jobs.json").then((r) => r.json()).then((data) => {
  jobs = data;
  const companyMap = new Map(jobs.map((j) => [j.company_slug, j.company]));
  companies = [...companyMap].map(([slug, name]) => ({ slug, name })).sort((a, b) => a.name.localeCompare(b.name));
  const counts = {};
  jobs.forEach((j) => j.locations.forEach((l) => { counts[l] = (counts[l] || 0) + 1; }));
  topLocations = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || a.localeCompare(b)).slice(0, 8);
  $("job-count").textContent = jobs.length.toLocaleString();
  $("company-count").textContent = companyMap.size.toLocaleString();
  render();
});
