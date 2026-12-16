const PAGE = 20;
const SENIORITY = { internship: "Internship", entry_level: "Entry Level", associate: "Associate", mid_senior: "Mid-Senior Level", senior: "Senior", director: "Director", vice_president: "Vice President", executive: "Executive" };
const STAGE = { pre_seed: "Pre-Seed", seed: "Seed", series_a: "Series A", series_b: "Series B", series_c: "Series C", series_d: "Series D", series_e: "Series E", growth: "Growth", ipo: "IPO", acquisition: "Acquired", private_equity: "Private Equity" };
const $ = (id) => document.getElementById(id);
const inputs = ["q", "workplace", "location", "role", "seniority", "company", "sector"].map($);
let jobs = [];
let shown = PAGE;

const escape = (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const amount = (n) => (n >= 1000 ? Math.round(n / 1000) + "k" : String(+n.toFixed(2)));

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

function card(j) {
  const where = j.locations.concat(j.remote && !j.locations.includes("Remote") ? ["Remote"] : []).join("; ");
  const tags = [STAGE[j.stage], ...j.sectors, SENIORITY[j.seniority]].filter(Boolean);
  return `<li class="job">
  <img src="${escape(j.logo || "")}" alt="${escape(j.company)}" loading="lazy">
  <div class="body">
    <h4><a href="${escape(j.url)}" target="_blank" rel="noopener">${escape(j.title)}</a></h4>
    <div class="company">${escape(j.company)}</div>
    <div class="meta">${where ? `<span class="loc">${escape(where)}</span>` : ""}${j.comp ? `<span class="pay">${escape(pay(j.comp))}</span>` : ""}${j.posted ? `<span class="posted">${posted(j.posted)}</span>` : ""}</div>
    <div class="tags">${tags.map((t) => `<span>${escape(t)}</span>`).join("")}</div>
  </div>
  <a class="view" href="${escape(j.url)}" target="_blank" rel="noopener">View job</a>
</li>`;
}

function matches(j) {
  const [q, workplace, location, role, seniority, company, sector] = inputs.map((el) => el.value.trim().toLowerCase());
  return (!q || (j.title + " " + j.company).toLowerCase().includes(q))
    && (!workplace || (workplace === "remote") === j.remote)
    && (!location || (location === "remote" ? j.remote : j.locations.some((l) => l.toLowerCase().includes(location))))
    && (!role || j.roles.some((r) => r.toLowerCase() === role))
    && (!seniority || j.seniority === seniority)
    && (!company || j.company_slug === company)
    && (!sector || j.sectors.some((s) => s.toLowerCase() === sector));
}

function render() {
  const hits = jobs.filter(matches);
  $("showing").textContent = "Showing " + hits.length.toLocaleString() + " jobs";
  $("jobs").innerHTML = hits.slice(0, shown).map(card).join("");
  $("more").hidden = hits.length <= shown;
}

function fill(select, entries) {
  select.insertAdjacentHTML("beforeend", entries.map(([value, label]) => `<option value="${escape(value)}">${escape(label)}</option>`).join(""));
}

const sorted = (values) => [...new Set(values)].sort((a, b) => a.localeCompare(b));

fetch("data/jobs.json").then((r) => r.json()).then((data) => {
  jobs = data;
  const companies = new Map(jobs.map((j) => [j.company_slug, j.company]));
  $("job-count").textContent = jobs.length.toLocaleString();
  $("company-count").textContent = companies.size.toLocaleString();
  fill($("role"), sorted(jobs.flatMap((j) => j.roles)).map((r) => [r.toLowerCase(), r]));
  fill($("seniority"), Object.entries(SENIORITY).filter(([k]) => jobs.some((j) => j.seniority === k)));
  fill($("company"), [...companies].sort((a, b) => a[1].localeCompare(b[1])));
  fill($("sector"), sorted(jobs.flatMap((j) => j.sectors)).map((s) => [s.toLowerCase(), s]));
  const counts = {};
  jobs.forEach((j) => j.locations.forEach((l) => (counts[l] = (counts[l] || 0) + 1)));
  $("locations").innerHTML = ["Remote", ...Object.keys(counts).sort((a, b) => counts[b] - counts[a]).slice(0, 300)].map((l) => `<option value="${escape(l)}">`).join("");
  render();
});

inputs.forEach((el) => el.addEventListener("input", () => { shown = PAGE; render(); }));
$("more").addEventListener("click", () => { shown += PAGE; render(); });
