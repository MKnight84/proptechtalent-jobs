const PAGE = 20;
const PREVIEW = 8;
const STATUS_LABEL = {
  actively_looking: "Actively looking",
  open: "Open to the right opportunity",
  not_looking: "Not looking",
};
const STATUS_ORDER = ["actively_looking", "open", "not_looking"];

const $ = (id) => document.getElementById(id);
const escape = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");

let candidates = [];
let filtered = [];
let shown = PAGE;
let syncingUrl = false;
let openId = null;
let resumeCalloutOpen = false;
let searchDebounce = 0;

const expanded = {
  functions: false,
  levels: false,
  locations: false,
  status: true,
  interests: false,
};
const collapsed = {
  quick: false,
  functions: false,
  levels: false,
  locations: true,
  status: false,
  interests: true,
};

const filters = {
  q: "",
  functions: new Set(),
  levels: new Set(),
  locations: new Set(),
  locationFind: "",
  statuses: new Set(),
  interests: new Set(),
  namedOnly: false,
  resumeOnly: false,
};

const DOC_ICON = `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4.5 2.5h5l2 2v9h-7v-11z"/><path d="M9.5 2.5v2h2"/><path d="M6 8h4M6 10.5h4"/></svg>`;

function linkedinSlug(url) {
  const m = String(url || "").match(/linkedin\.com\/in\/([^/?#]+)/i);
  return m ? decodeURIComponent(m[1]).replace(/\/$/, "") : "";
}

function initials(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function hasPreferences(c) {
  return !!(
    (c.job_functions && c.job_functions.length) ||
    (c.levels && c.levels.length) ||
    c.job_search_status ||
    (c.interests?.industry && c.interests.industry.length) ||
    (c.interests?.property_type && c.interests.property_type.length) ||
    (c.preferred_locations && c.preferred_locations.length) ||
    (c.work_environment && c.work_environment.length)
  );
}

function completenessRank(c) {
  const named = !!c.name;
  const resume = !!c.has_resume;
  const title = !!(c.current_title || c.headline);
  const prefs = hasPreferences(c);
  const activeOrPrefs =
    c.job_search_status === "actively_looking" ||
    c.job_search_status === "open" ||
    prefs;

  if (named && resume && activeOrPrefs) return 1;
  if (named && title) return 2;
  if (named) return 3;
  if (prefs || resume) return 4;
  return 5;
}

function sortCandidates(list) {
  return [...list].sort((a, b) => {
    const ra = completenessRank(a);
    const rb = completenessRank(b);
    if (ra !== rb) return ra - rb;
    const na = (a.name || "").toLowerCase();
    const nb = (b.name || "").toLowerCase();
    if (na && nb && na !== nb) return na.localeCompare(nb);
    if (na && !nb) return -1;
    if (!na && nb) return 1;
    return (a.id || "").localeCompare(b.id || "");
  });
}

function interestLabels(c) {
  const industry = c.interests?.industry || [];
  const property = c.interests?.property_type || [];
  return [...industry, ...property];
}

function locationOptionsFor(c) {
  const out = [];
  const seen = new Set();
  const add = (v) => {
    const s = String(v || "").trim();
    if (!s) return;
    const key = s.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    out.push(s);
  };
  (c.location_cities || []).forEach(add);
  (c.location_countries || []).forEach(add);
  if (c.location) add(c.location);
  return out;
}

function monogramHtml(c) {
  if (c.name) {
    return `<span class="cand-mono" aria-hidden="true">${escape(initials(c.name))}</span>`;
  }
  return `<span class="cand-mono is-li" aria-hidden="true">in</span>`;
}

function statusBadge(c, { forceNotLooking = false } = {}) {
  const st = c.job_search_status;
  if (st === "actively_looking") {
    return `<span class="pill pill-active"><span class="dot"></span>Actively looking</span>`;
  }
  if (st === "open") {
    return `<span class="pill pill-open">Open</span>`;
  }
  if (st === "not_looking" && (forceNotLooking || filters.statuses.has("not_looking"))) {
    return `<span class="pill pill-open">Not looking</span>`;
  }
  return "";
}

function resumeBadge(c) {
  if (!c.has_resume) return "";
  return `<span class="pill pill-resume">${DOC_ICON}Resume on file</span>`;
}

function roleLine(c) {
  if (c.current_title || c.current_company) {
    const parts = [c.current_title, c.current_company].filter(Boolean);
    return parts.join(" · ");
  }
  return c.headline || "";
}

function cardTags(c) {
  const tags = [];
  (c.levels || []).slice(0, 1).forEach((t) => tags.push(t));
  (c.job_functions || []).slice(0, 1).forEach((t) => tags.push(t));
  interestLabels(c).slice(0, 2).forEach((t) => {
    if (!tags.includes(t)) tags.push(t);
  });
  const all = [
    ...(c.levels || []),
    ...(c.job_functions || []),
    ...interestLabels(c),
  ].filter((t, i, arr) => arr.indexOf(t) === i);
  const max = 4;
  const shownTags = tags.slice(0, max);
  const more = Math.max(0, all.length - shownTags.length);
  return { shownTags, more };
}

function cardHtml(c) {
  const slug = linkedinSlug(c.linkedin_url);
  const nameHtml = c.name
    ? `<h3 class="cand-name">${escape(c.name)}</h3>`
    : `<h3 class="cand-name is-placeholder">PropTech Candidate</h3>${
        slug ? `<span class="cand-handle">in/${escape(slug)}</span>` : ""
      }`;
  const badges = [statusBadge(c), resumeBadge(c)].filter(Boolean).slice(0, 2).join("");
  const role = roleLine(c);
  const loc = c.location || "";
  const { shownTags, more } = cardTags(c);
  const tagsHtml = shownTags.length
    ? `<div class="cand-line3">${shownTags
        .map((t) => `<span class="tag">${escape(t)}</span>`)
        .join("")}${more ? `<span class="tag tag-more">+${more}</span>` : ""}</div>`
    : "";

  return `<li>
    <article class="candidate-card${openId === c.id ? " is-active" : ""}" data-id="${escape(c.id)}" tabindex="0" role="button" aria-label="${escape(c.name || "PropTech Candidate")}">
      ${monogramHtml(c)}
      <div class="cand-body">
        <div class="cand-line1">
          <div class="cand-name-wrap">${nameHtml}</div>
          ${badges ? `<div class="cand-badges">${badges}</div>` : ""}
        </div>
        ${
          role || loc
            ? `<div class="cand-line2">${
                role ? `<span class="cand-role">${escape(role)}</span>` : ""
              }${loc ? `<span class="cand-loc">${escape(loc)}</span>` : ""}</div>`
            : ""
        }
        ${tagsHtml}
      </div>
    </article>
  </li>`;
}

function buildSearchHaystack(c) {
  const slug = linkedinSlug(c.linkedin_url);
  return [
    c.name,
    c.headline,
    c.current_title,
    c.current_company,
    c.location,
    ...(c.job_functions || []),
    ...interestLabels(c),
    slug,
    slug ? `in/${slug}` : "",
    ...(c.preferred_locations || []),
    ...(c.location_cities || []),
    ...(c.location_countries || []),
    ...(c.levels || []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

function matchExcept(c, skip) {
  const q = filters.q.trim().toLowerCase();
  if (skip !== "q" && q) {
    if (!(c._haystack || "").includes(q)) return false;
  }

  if (skip !== "functions" && filters.functions.size) {
    if (!(c.job_functions || []).some((f) => filters.functions.has(f))) return false;
  }
  if (skip !== "levels" && filters.levels.size) {
    if (!(c.levels || []).some((l) => filters.levels.has(l))) return false;
  }
  if (skip !== "locations" && filters.locations.size) {
    const opts = locationOptionsFor(c).map((x) => x.toLowerCase());
    if (![...filters.locations].some((loc) => opts.includes(loc.toLowerCase()))) return false;
  }
  if (skip !== "statuses" && filters.statuses.size) {
    if (!c.job_search_status || !filters.statuses.has(c.job_search_status)) return false;
  }
  if (skip !== "interests" && filters.interests.size) {
    const labels = interestLabels(c);
    if (![...filters.interests].some((i) => labels.includes(i))) return false;
  }
  if (skip !== "namedOnly" && filters.namedOnly && !c.name) return false;
  if (skip !== "resumeOnly" && filters.resumeOnly && !c.has_resume) return false;
  return true;
}

function matches(c) {
  return matchExcept(c, null);
}

function countFacet(skip, predicate) {
  let n = 0;
  for (const c of candidates) {
    if (!matchExcept(c, skip)) continue;
    if (predicate(c)) n += 1;
  }
  return n;
}

function facetCounts(skip, values, getValues) {
  const counts = {};
  values.forEach((v) => { counts[v] = 0; });
  for (const c of candidates) {
    if (!matchExcept(c, skip)) continue;
    for (const v of getValues(c)) {
      if (v in counts) counts[v] += 1;
    }
  }
  return counts;
}

function allFacetValues(getter) {
  const set = new Set();
  candidates.forEach((c) => getter(c).forEach((v) => { if (v) set.add(v); }));
  return [...set];
}

function activeFilterCount() {
  let n = 0;
  if (filters.q.trim()) n += 1;
  n += filters.functions.size;
  n += filters.levels.size;
  n += filters.locations.size;
  n += filters.statuses.size;
  n += filters.interests.size;
  if (filters.namedOnly) n += 1;
  if (filters.resumeOnly) n += 1;
  return n;
}

function clearGroup(group) {
  if (group === "functions") filters.functions.clear();
  else if (group === "levels") filters.levels.clear();
  else if (group === "locations") {
    filters.locations.clear();
    filters.locationFind = "";
  } else if (group === "status") filters.statuses.clear();
  else if (group === "interests") filters.interests.clear();
  else if (group === "quick") {
    filters.namedOnly = false;
    filters.resumeOnly = false;
  }
}

function groupHasFilters(group) {
  if (group === "functions") return filters.functions.size > 0;
  if (group === "levels") return filters.levels.size > 0;
  if (group === "locations") return filters.locations.size > 0;
  if (group === "status") return filters.statuses.size > 0;
  if (group === "interests") return filters.interests.size > 0;
  if (group === "quick") return filters.namedOnly || filters.resumeOnly;
  return false;
}

function clearFilters() {
  clearTimeout(searchDebounce);
  filters.q = "";
  filters.functions.clear();
  filters.levels.clear();
  filters.locations.clear();
  filters.locationFind = "";
  filters.statuses.clear();
  filters.interests.clear();
  filters.namedOnly = false;
  filters.resumeOnly = false;
  if ($("q")) $("q").value = "";
  shown = PAGE;
  render();
}

function optionList(values, counts, selected, limit, expandKey) {
  const sorted = [...values].sort((a, b) => (counts[b] || 0) - (counts[a] || 0) || a.localeCompare(b));
  const showAll = expanded[expandKey];
  const list = showAll ? sorted : sorted.slice(0, limit);
  const rows = list
    .map((v) => {
      const count = counts[v] || 0;
      const checked = selected.has(v);
      const empty = count === 0 && !checked;
      return `<label class="filter-option${empty ? " is-empty" : ""}">
        <input type="checkbox" value="${escape(v)}" ${checked ? "checked" : ""} ${empty ? "disabled" : ""}>
        <span>${escape(v)} <span class="count">(${count})</span></span>
      </label>`;
    })
    .join("");
  const more =
    sorted.length > limit
      ? `<button type="button" class="show-all" data-expand="${expandKey}">${
          showAll ? "Show less" : `Show all (${sorted.length})`
        }</button>`
      : "";
  return rows + more;
}

function statusOptions() {
  const counts = {};
  STATUS_ORDER.forEach((k) => { counts[k] = 0; });
  for (const c of candidates) {
    if (!matchExcept(c, "statuses")) continue;
    if (c.job_search_status && counts[c.job_search_status] !== undefined) {
      counts[c.job_search_status] += 1;
    }
  }
  return STATUS_ORDER.map((k) => {
    const count = counts[k] || 0;
    const checked = filters.statuses.has(k);
    const empty = count === 0 && !checked;
    return `<label class="filter-option${empty ? " is-empty" : ""}">
      <input type="checkbox" value="${escape(k)}" ${checked ? "checked" : ""} ${empty ? "disabled" : ""}>
      <span>${escape(STATUS_LABEL[k])} <span class="count">(${count})</span></span>
    </label>`;
  }).join("");
}

function filterGroup(key, title, bodyHtml) {
  const isCollapsed = collapsed[key];
  const clear = groupHasFilters(key)
    ? `<button type="button" class="group-clear" data-clear-group="${key}">Clear</button>`
    : `<button type="button" class="group-clear" data-clear-group="${key}" hidden>Clear</button>`;
  return `<div class="filter-group${isCollapsed ? " collapsed" : ""}" data-group="${key}">
    <div class="filter-head">
      <button type="button" class="filter-toggle" data-collapse="${key}">${escape(title)}</button>
      ${clear}
    </div>
    <div class="filter-body">${bodyHtml}</div>
  </div>`;
}

function renderFilters() {
  const namedCount = countFacet("namedOnly", (c) => !!c.name);
  const resumeCount = countFacet("resumeOnly", (c) => !!c.has_resume);

  const functions = allFacetValues((c) => c.job_functions || []);
  const funcCounts = facetCounts("functions", functions, (c) => c.job_functions || []);
  const levels = allFacetValues((c) => c.levels || []);
  const levelCounts = facetCounts("levels", levels, (c) => c.levels || []);
  const locations = allFacetValues((c) => locationOptionsFor(c));
  const locCounts = facetCounts("locations", locations, (c) => locationOptionsFor(c));
  const find = filters.locationFind.trim().toLowerCase();
  const locFiltered = find
    ? locations.filter((l) => l.toLowerCase().includes(find))
    : locations;
  const interests = allFacetValues((c) => interestLabels(c));
  const interestCounts = facetCounts("interests", interests, (c) => interestLabels(c));

  const quick = `<div class="quick-toggles">
    <label class="filter-option">
      <input type="checkbox" data-quick="namedOnly" ${filters.namedOnly ? "checked" : ""}>
      <span>Named profiles only <span class="count">(${namedCount})</span></span>
    </label>
    <label class="filter-option">
      <input type="checkbox" data-quick="resumeOnly" ${filters.resumeOnly ? "checked" : ""}>
      <span>Resume on file <span class="count">(${resumeCount})</span></span>
    </label>
  </div>`;

  const locBody = `
    <input class="filter-input" id="location-find" type="search" placeholder="Find a city or country" value="${escape(filters.locationFind)}" autocomplete="off">
    <div class="filter-options">${optionList(
      locFiltered,
      locCounts,
      filters.locations,
      PREVIEW,
      "locations"
    )}</div>`;

  $("filter-groups").innerHTML =
    filterGroup("quick", "Quick filters", quick) +
    filterGroup("functions", "Job Function", `<div class="filter-options">${optionList(functions, funcCounts, filters.functions, PREVIEW, "functions")}</div>`) +
    filterGroup("levels", "Level", `<div class="filter-options">${optionList(levels, levelCounts, filters.levels, PREVIEW, "levels")}</div>`) +
    filterGroup("locations", "Location", locBody) +
    filterGroup("status", "Search Status", `<div class="filter-options">${statusOptions()}</div>`) +
    filterGroup("interests", "Interests", `<div class="filter-options">${optionList(interests, interestCounts, filters.interests, PREVIEW, "interests")}</div>`);
}

function renderChips() {
  const chips = [];
  if (filters.q.trim()) chips.push({ key: "q", value: filters.q, label: `“${filters.q.trim()}”` });
  if (filters.namedOnly) chips.push({ key: "namedOnly", value: "1", label: "Named only" });
  if (filters.resumeOnly) chips.push({ key: "resumeOnly", value: "1", label: "Resume on file" });
  [...filters.functions].forEach((v) => chips.push({ key: "functions", value: v, label: v }));
  [...filters.levels].forEach((v) => chips.push({ key: "levels", value: v, label: v }));
  [...filters.locations].forEach((v) => chips.push({ key: "locations", value: v, label: v }));
  [...filters.statuses].forEach((v) => chips.push({ key: "statuses", value: v, label: STATUS_LABEL[v] || v }));
  [...filters.interests].forEach((v) => chips.push({ key: "interests", value: v, label: v }));

  const el = $("active-chips");
  if (!chips.length) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  el.hidden = false;
  el.innerHTML =
    chips
      .map(
        (c) => `<span class="chip">${escape(c.label)}
        <button type="button" class="chip-remove" data-chip="${escape(c.key)}" data-value="${escape(c.value)}" aria-label="Remove ${escape(c.label)}">×</button>
      </span>`
      )
      .join("") +
    `<button type="button" class="clear-all-link" id="clear-chips">Clear filters</button>`;
}

function writeUrl(replace) {
  if (syncingUrl) return;
  const url = new URL(window.location.href);
  const params = url.searchParams;
  ["q", "function", "level", "location", "status", "interest", "named", "resume", "candidate"].forEach((k) =>
    params.delete(k)
  );
  if (filters.q.trim()) params.set("q", filters.q.trim());
  [...filters.functions].forEach((v) => params.append("function", v));
  [...filters.levels].forEach((v) => params.append("level", v));
  [...filters.locations].forEach((v) => params.append("location", v));
  [...filters.statuses].forEach((v) => params.append("status", v));
  [...filters.interests].forEach((v) => params.append("interest", v));
  if (filters.namedOnly) params.set("named", "1");
  if (filters.resumeOnly) params.set("resume", "1");
  if (openId) params.set("candidate", openId);
  const next = url.pathname + (params.toString() ? "?" + params.toString() : "") + url.hash;
  if (replace) history.replaceState(null, "", next);
  else history.pushState(null, "", next);
}

function readUrlIntoState() {
  const params = new URLSearchParams(window.location.search);
  filters.q = params.get("q") || "";
  filters.functions = new Set(params.getAll("function"));
  filters.levels = new Set(params.getAll("level"));
  filters.locations = new Set(params.getAll("location"));
  filters.statuses = new Set(params.getAll("status"));
  filters.interests = new Set(params.getAll("interest"));
  filters.namedOnly = params.get("named") === "1";
  filters.resumeOnly = params.get("resume") === "1";
  if ($("q")) $("q").value = filters.q;
  openId = params.get("candidate") || null;
}

function setFiltersOpen(open) {
  $("filters").classList.toggle("open", open);
  $("filters-backdrop").hidden = !open;
  document.body.style.overflow = open ? "hidden" : "";
}

function renderList() {
  filtered = sortCandidates(candidates.filter(matches));
  const total = candidates.length;
  const count = filtered.length;
  $("showing").textContent = `Showing ${count} of ${total} candidates`;
  $("hero-candidate-count").textContent = String(total);
  $("filters-apply").textContent = `Show ${count} candidate${count === 1 ? "" : "s"}`;
  $("filters-open").classList.toggle("has-filters", activeFilterCount() > 0);

  const slice = filtered.slice(0, shown);
  if (!slice.length) {
    $("candidates").innerHTML = `<li class="empty-state">
      <p class="empty-title">No candidates match</p>
      <p class="empty-copy">Try clearing filters or broadening your search.</p>
      <button type="button" class="btn-solid empty-clear" id="empty-clear">Clear filters</button>
    </li>`;
  } else {
    $("candidates").innerHTML = slice.map(cardHtml).join("");
  }
  $("more").hidden = shown >= filtered.length;
}

function profileField(label, valueHtml) {
  if (!valueHtml) return "";
  return `<div class="profile-field"><dt>${escape(label)}</dt><dd>${valueHtml}</dd></div>`;
}

function pillsHtml(items) {
  if (!items || !items.length) return "";
  return `<div class="field-pills">${items.map((t) => `<span>${escape(t)}</span>`).join("")}</div>`;
}

function renderDrawer() {
  const drawer = $("candidate-drawer");
  if (!openId) {
    drawer.classList.remove("open");
    drawer.hidden = true;
    drawer.setAttribute("aria-hidden", "true");
    document.body.classList.remove("drawer-open");
    resumeCalloutOpen = false;
    document.querySelectorAll(".candidate-card.is-active").forEach((el) => el.classList.remove("is-active"));
    return;
  }

  const c = filtered.find((x) => x.id === openId) || candidates.find((x) => x.id === openId);
  if (!c) {
    openId = null;
    writeUrl(true);
    renderDrawer();
    return;
  }

  const slug = linkedinSlug(c.linkedin_url);
  const name = c.name || "PropTech Candidate";
  const role = roleLine(c);
  const loc = c.location || "";
  const statusText = STATUS_LABEL[c.job_search_status] || "";
  const industry = c.interests?.industry || [];
  const property = c.interests?.property_type || [];

  const grid =
    profileField("Search Status", statusText ? escape(statusText) : "") +
    profileField("Level", pillsHtml(c.levels)) +
    profileField("Job Function", pillsHtml(c.job_functions)) +
    profileField("Location", loc ? escape(loc) : "") +
    profileField("Industry Interests", pillsHtml(industry)) +
    profileField("Property Types", pillsHtml(property));

  $("drawer-body").innerHTML = `
    <div class="drawer-header">
      ${monogramHtml(c)}
      <div class="drawer-header-text">
        <h2 id="drawer-name">${escape(name)}</h2>
        ${!c.name && slug ? `<span class="cand-handle">in/${escape(slug)}</span>` : ""}
        ${
          role || loc
            ? `<p class="drawer-sub">${role ? escape(role) : ""}${
                role && loc ? " · " : ""
              }${loc ? `<span class="loc">${escape(loc)}</span>` : ""}</p>`
            : ""
        }
        <div class="drawer-header-badges">
          ${statusBadge(c, { forceNotLooking: true })}
          ${resumeBadge(c)}
        </div>
      </div>
      <button type="button" class="drawer-close drawer-close-desktop" id="drawer-close" aria-label="Close">✕</button>
    </div>
    ${grid ? `<dl class="profile-grid">${grid}</dl>` : `<p class="drawer-sub">LinkedIn profile available via the button below.</p>`}
  `;

  const resumeBtn = c.has_resume
    ? `<button type="button" class="btn-secondary" id="request-resume">Request resume via FIRE</button>`
    : "";

  $("drawer-cta").innerHTML = `
    <div class="resume-callout" id="resume-callout" ${resumeCalloutOpen && c.has_resume ? "" : "hidden"}>
      <p>Resumes are kept private in FIRE's talent archive. Share this reference ID with FIRE to request the resume.</p>
      <div class="ref-row">
        <code id="resume-ref">${escape(c.id)}</code>
        <button type="button" class="copy-ref" id="copy-ref">Copy reference ID</button>
      </div>
    </div>
    <a class="btn-primary" id="view-linkedin" href="${escape(c.linkedin_url)}" target="_blank" rel="noopener noreferrer">View LinkedIn ↗</a>
    ${resumeBtn}
    <button type="button" class="btn-ghost drawer-copy-desktop" id="copy-link">Copy link</button>
  `;

  const copyTop = $("copy-link-mobile");
  if (copyTop) {
    copyTop.textContent = "Copy link";
    copyTop.classList.remove("is-copied");
  }

  drawer.hidden = false;
  drawer.setAttribute("aria-hidden", "false");
  requestAnimationFrame(() => drawer.classList.add("open"));
  document.body.classList.toggle("drawer-open", window.matchMedia("(max-width: 767px)").matches);

  document.querySelectorAll(".candidate-card").forEach((el) => {
    el.classList.toggle("is-active", el.getAttribute("data-id") === c.id);
  });

  $("drawer-close")?.addEventListener("click", closeDrawer);
  $("request-resume")?.addEventListener("click", () => {
    resumeCalloutOpen = !resumeCalloutOpen;
    const callout = $("resume-callout");
    if (callout) callout.hidden = !resumeCalloutOpen;
  });
  $("copy-ref")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(c.id);
      const btn = $("copy-ref");
      if (btn) {
        btn.textContent = "Copied";
        btn.classList.add("is-copied");
        setTimeout(() => {
          btn.textContent = "Copy reference ID";
          btn.classList.remove("is-copied");
        }, 1500);
      }
    } catch (_) {}
  });
  $("copy-link")?.addEventListener("click", () => copyCandidateLink($("copy-link")));
}

async function copyCandidateLink(btn) {
  if (!btn || !openId) return;
  const url = new URL(window.location.href);
  url.searchParams.set("candidate", openId);
  try {
    await navigator.clipboard.writeText(url.toString());
    btn.textContent = "Copied";
    btn.classList.add("is-copied");
    setTimeout(() => {
      btn.textContent = "Copy link";
      btn.classList.remove("is-copied");
    }, 1500);
  } catch (_) {}
}

function openDrawer(id, { pushUrl = true } = {}) {
  openId = id;
  resumeCalloutOpen = false;
  if (pushUrl) writeUrl(false);
  else writeUrl(true);
  renderDrawer();
}

function closeDrawer() {
  if (!openId) return;
  openId = null;
  resumeCalloutOpen = false;
  writeUrl(false);
  const drawer = $("candidate-drawer");
  drawer.classList.remove("open");
  document.body.classList.remove("drawer-open");
  setTimeout(() => {
    if (!openId) {
      drawer.hidden = true;
      drawer.setAttribute("aria-hidden", "true");
      $("drawer-body").innerHTML = "";
      $("drawer-cta").innerHTML = "";
    }
  }, 220);
  document.querySelectorAll(".candidate-card.is-active").forEach((el) => el.classList.remove("is-active"));
}

function navigateDrawer(delta) {
  if (!openId || !filtered.length) return;
  const idx = filtered.findIndex((c) => c.id === openId);
  if (idx < 0) return;
  const next = filtered[(idx + delta + filtered.length) % filtered.length];
  openDrawer(next.id);
}

function render(opts = {}) {
  renderFilters();
  renderChips();
  renderList();
  renderDrawer();
  if (opts.pushUrl !== false) writeUrl(!!opts.replaceUrl);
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
  const inField = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable;

  if (e.key === "Escape") {
    if (document.querySelector(".ptt-bar")?.classList.contains("open")) setNavOpen(false);
    if ($("filters")?.classList.contains("open")) setFiltersOpen(false);
    else if (openId) closeDrawer();
    return;
  }
  if (inField) return;
  if (openId && e.key === "ArrowDown") {
    e.preventDefault();
    navigateDrawer(1);
  } else if (openId && e.key === "ArrowUp") {
    e.preventDefault();
    navigateDrawer(-1);
  }
});

function applySearch(opts = {}) {
  filters.q = $("q").value;
  shown = PAGE;
  render();
  if (opts.scroll) {
    document.querySelector(".board")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

$("q").addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(() => applySearch({ scroll: false }), 150);
});
$("q").addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("q").value && !filters.q) return;
  e.preventDefault();
  e.stopPropagation();
  clearTimeout(searchDebounce);
  $("q").value = "";
  filters.q = "";
  shown = PAGE;
  render();
});
$("hero-search").addEventListener("submit", (e) => {
  e.preventDefault();
  clearTimeout(searchDebounce);
  applySearch({ scroll: true });
});

$("active-chips").addEventListener("click", (e) => {
  if (e.target.closest("#clear-chips")) {
    clearFilters();
    return;
  }
  const btn = e.target.closest("[data-chip]");
  if (!btn) return;
  const key = btn.getAttribute("data-chip");
  const value = btn.getAttribute("data-value");
  if (key === "q") {
    filters.q = "";
    $("q").value = "";
  } else if (key === "namedOnly") filters.namedOnly = false;
  else if (key === "resumeOnly") filters.resumeOnly = false;
  else if (key === "functions") filters.functions.delete(value);
  else if (key === "levels") filters.levels.delete(value);
  else if (key === "locations") filters.locations.delete(value);
  else if (key === "statuses") filters.statuses.delete(value);
  else if (key === "interests") filters.interests.delete(value);
  shown = PAGE;
  render();
});

$("candidates").addEventListener("click", (e) => {
  if (e.target.closest("#empty-clear")) {
    clearFilters();
    return;
  }
  const card = e.target.closest(".candidate-card");
  if (!card) return;
  const id = card.getAttribute("data-id");
  if (openId === id) closeDrawer();
  else openDrawer(id);
});

$("candidates").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const card = e.target.closest(".candidate-card");
  if (!card) return;
  e.preventDefault();
  const id = card.getAttribute("data-id");
  if (openId === id) closeDrawer();
  else openDrawer(id);
});

$("clear-overlay").addEventListener("click", () => clearFilters());
$("filters-open").addEventListener("click", () => setFiltersOpen(true));
$("filters-close").addEventListener("click", () => setFiltersOpen(false));
$("filters-backdrop").addEventListener("click", () => setFiltersOpen(false));
$("filters-apply").addEventListener("click", () => setFiltersOpen(false));
$("more").addEventListener("click", () => {
  shown += PAGE;
  render({ pushUrl: false });
});
$("drawer-back").addEventListener("click", closeDrawer);
$("drawer-close-mobile").addEventListener("click", closeDrawer);
$("copy-link-mobile")?.addEventListener("click", () => copyCandidateLink($("copy-link-mobile")));

$("filter-groups").addEventListener("click", (e) => {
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
  if (input.hasAttribute("data-quick")) {
    const key = input.getAttribute("data-quick");
    if (key === "namedOnly") filters.namedOnly = input.checked;
    if (key === "resumeOnly") filters.resumeOnly = input.checked;
    shown = PAGE;
    render();
    return;
  }
  const group = input.closest(".filter-group")?.getAttribute("data-group");
  if (!group) return;
  if (group === "functions") {
    input.checked ? filters.functions.add(input.value) : filters.functions.delete(input.value);
  } else if (group === "levels") {
    input.checked ? filters.levels.add(input.value) : filters.levels.delete(input.value);
  } else if (group === "locations") {
    input.checked ? filters.locations.add(input.value) : filters.locations.delete(input.value);
  } else if (group === "status") {
    input.checked ? filters.statuses.add(input.value) : filters.statuses.delete(input.value);
  } else if (group === "interests") {
    input.checked ? filters.interests.add(input.value) : filters.interests.delete(input.value);
  }
  shown = PAGE;
  render();
});

$("filter-groups").addEventListener("input", (e) => {
  const input = e.target;
  if (!(input instanceof HTMLInputElement)) return;
  if (input.id === "location-find") {
    filters.locationFind = input.value;
    expanded.locations = true;
    render({ pushUrl: false });
    const el = $("location-find");
    if (el) {
      el.focus();
      el.setSelectionRange(el.value.length, el.value.length);
    }
  }
});

window.addEventListener("popstate", () => {
  syncingUrl = true;
  readUrlIntoState();
  shown = PAGE;
  render({ pushUrl: false });
  syncingUrl = false;
});

fetch("../data/candidates.json")
  .then((r) => {
    if (!r.ok) throw new Error("Failed to load candidates");
    return r.json();
  })
  .then((data) => {
    candidates = (Array.isArray(data) ? data : []).map((c) => ({
      ...c,
      _haystack: buildSearchHaystack(c),
    }));
    syncingUrl = true;
    readUrlIntoState();
    render({ pushUrl: false });
    syncingUrl = false;
    writeUrl(true);
  })
  .catch((err) => {
    console.error(err);
    $("showing").textContent = "Unable to load candidates";
    $("candidates").innerHTML = `<li class="empty-state"><p class="empty-title">Couldn’t load candidates</p></li>`;
  });
