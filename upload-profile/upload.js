(function () {
  const S = window.PTTSubmit;
  const $ = S.$;

  const JOB_FUNCTIONS = [
    "Accounting & Finance",
    "Administration",
    "Compliance / Regulatory",
    "Customer Service",
    "Data Science",
    "Design",
    "IT",
    "Legal",
    "Marketing & Communications",
    "Operations",
    "Other Engineering",
    "People & HR",
    "Product",
    "Quality Assurance",
    "Sales & Business Development",
    "Software Engineering",
  ];
  const LEVELS = ["Internship", "Entry level", "Mid-senior level", "Manager", "Director", "Executive"];
  const INTERESTS = [
    "CRE Technology",
    "Construction Technology",
    "Residential Technology",
    "All types",
    "Apartment",
    "Construction (hardware)",
    "Construction (software)",
    "Hotel",
    "Industrial",
    "Office",
    "Residential",
    "Retail",
  ];
  const INDUSTRY = new Set(["CRE Technology", "Construction Technology", "Residential Technology"]);
  const STATUS_LABEL = {
    actively_looking: "Actively looking",
    open: "Open to opportunities",
    not_looking: "Not looking right now",
  };
  const PDFJS_SRC = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
  const PDFJS_WORKER = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  const MAX_PDF = 5 * 1024 * 1024;

  let pdfFile = null;
  let pdfBase64 = "";
  let pdfjsReady = null;

  function chipButtons(values) {
    return values
      .map((v) => `<button type="button" class="choice-chip" data-value="${S.escapeHtml(v)}" aria-pressed="false">${S.escapeHtml(v)}</button>`)
      .join("");
  }

  function fillChipGroups() {
    $("job_functions").innerHTML = chipButtons(JOB_FUNCTIONS);
    $("seniority").innerHTML = chipButtons(LEVELS);
    $("interests").innerHTML = chipButtons(INTERESTS);
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const existing = document.querySelector(`script[src="${src}"]`);
      if (existing) {
        if (window.pdfjsLib) {
          resolve();
          return;
        }
        existing.addEventListener("load", () => resolve());
        existing.addEventListener("error", () => reject(new Error("pdf.js failed to load")));
        return;
      }
      const el = document.createElement("script");
      el.src = src;
      el.async = true;
      el.onload = () => resolve();
      el.onerror = () => reject(new Error("pdf.js failed to load"));
      document.head.appendChild(el);
    });
  }

  function ensurePdfJs() {
    if (pdfjsReady) return pdfjsReady;
    pdfjsReady = loadScript(PDFJS_SRC).then(() => {
      if (!window.pdfjsLib) throw new Error("pdf.js unavailable");
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
      return window.pdfjsLib;
    });
    return pdfjsReady;
  }

  function linesFromItems(items) {
    const rows = [];
    items.forEach((item) => {
      const str = String(item.str || "").replace(/\s+/g, " ").trim();
      if (!str) return;
      const y = Math.round((item.transform && item.transform[5]) || 0);
      const x = (item.transform && item.transform[4]) || 0;
      let row = rows.find((r) => Math.abs(r.y - y) <= 2);
      if (!row) {
        row = { y, parts: [] };
        rows.push(row);
      }
      row.parts.push({ x, str });
    });
    rows.sort((a, b) => b.y - a.y);
    return rows.map((r) =>
      r.parts
        .sort((a, b) => a.x - b.x)
        .map((p) => p.str)
        .join(" ")
        .replace(/\s+/g, " ")
        .trim()
    );
  }

  function looksLikeName(line) {
    if (!line || line.length > 60) return false;
    if (/linkedin|experience|education|skills|summary|contact|www\.|@/i.test(line)) return false;
    const parts = line.split(/\s+/);
    return parts.length >= 2 && parts.length <= 5 && parts.every((p) => /^[A-Z][A-Za-z.'’-]+$/.test(p));
  }

  function looksLikeLocation(line) {
    if (!line || line.length > 80) return false;
    if (/linkedin|experience|http|@/i.test(line)) return false;
    return /,/.test(line) || /\b(united states|usa|canada|remote|area)\b/i.test(line);
  }

  function parseYears(lines) {
    const now = new Date().getFullYear();
    const expIdx = lines.findIndex((l) => /^experience$/i.test(l));
    const scope = expIdx >= 0 ? lines.slice(expIdx + 1) : lines;
    const stop = scope.findIndex((l) => /^(education|skills|licenses|honors|certifications)$/i.test(l));
    const block = (stop >= 0 ? scope.slice(0, stop) : scope).join("\n");
    const years = [...block.matchAll(/\b((?:19|20)\d{2})\b/g)]
      .map((m) => Number(m[1]))
      .filter((y) => y >= 1970 && y <= now);
    if (!years.length) return "";
    const span = Math.max(0, now - Math.min(...years));
    return span > 60 ? "" : String(span);
  }

  function parseProfile(lines) {
    const cleaned = lines.filter(Boolean);
    const out = {
      full_name: "",
      headline: "",
      current_title: "",
      current_company: "",
      location: "",
      years_experience: parseYears(cleaned),
    };

    const nameIdx = cleaned.findIndex(looksLikeName);
    if (nameIdx >= 0) {
      out.full_name = cleaned[nameIdx];
      const next = cleaned[nameIdx + 1] || "";
      if (next && !looksLikeLocation(next) && !/^experience$/i.test(next)) out.headline = next;
      const locLine = cleaned.slice(nameIdx + 1, nameIdx + 5).find(looksLikeLocation);
      if (locLine) out.location = locLine.replace(/\s*[·|].*$/, "").trim();
    }

    const expIdx = cleaned.findIndex((l) => /^experience$/i.test(l));
    if (expIdx >= 0) {
      const after = cleaned.slice(expIdx + 1).filter((l) => !/^(education|skills|licenses|honors)/i.test(l));
      const title = after.find((l) => !/^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d{4}|present)/i.test(l) && l.length < 80);
      if (title) out.current_title = title;
      const titleAt = after.indexOf(title);
      const company = after.slice(titleAt + 1).find((l) => l !== title && !/\d{4}|present|month|year/i.test(l) && l.length < 80);
      if (company) out.current_company = company.replace(/\s*[·|].*$/, "").trim();
    }

    if (!out.current_title && out.headline) {
      const bits = out.headline.split(/\s+[|·]\s+/);
      out.current_title = bits[0] || "";
      if (!out.current_company && bits[1]) out.current_company = bits[1];
    }
    return out;
  }

  function applyParsed(parsed) {
    const filled = [];
    const map = [
      ["full_name", "Full Name"],
      ["headline", "Headline"],
      ["current_title", "Current Title"],
      ["current_company", "Current Company"],
      ["location", "Location"],
      ["years_experience", "Years of Experience"],
    ];
    map.forEach(([key, label]) => {
      if (!parsed[key]) return;
      const el = $(key);
      if (!el) return;
      if (!el.value.trim()) el.value = parsed[key];
      filled.push(label);
    });
    return filled;
  }

  function setPdfStatus(message, warn) {
    const el = $("pdf-status");
    el.textContent = message || "";
    el.classList.toggle("is-on", !!message);
    el.classList.toggle("is-warn", !!warn);
  }

  async function extractPdf(file) {
    const pdfjsLib = await ensurePdfJs();
    const buf = await file.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: buf }).promise;
    const lines = [];
    const maxPages = Math.min(pdf.numPages, 4);
    for (let i = 1; i <= maxPages; i++) {
      const page = await pdf.getPage(i);
      const content = await page.getTextContent();
      lines.push(...linesFromItems(content.items || []));
    }
    return parseProfile(lines);
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || "");
        resolve(result.includes(",") ? result.split(",")[1] : result);
      };
      reader.onerror = () => reject(new Error("Could not read PDF"));
      reader.readAsDataURL(file);
    });
  }

  async function handlePdf(file) {
    S.showFieldError("pdf_file", "");
    pdfFile = null;
    pdfBase64 = "";
    $("attach-row").classList.remove("is-on");
    $("attach_resume").checked = false;
    $("dropzone").classList.remove("has-file");
    $("dropzone-title").textContent = "Drop a PDF here, or click to browse";

    if (!file) return;
    if (file.type && file.type !== "application/pdf" && !/\.pdf$/i.test(file.name)) {
      S.showFieldError("pdf_file", "Please upload a PDF file.");
      return;
    }
    if (file.size > MAX_PDF) {
      S.showFieldError("pdf_file", "PDF must be 5 MB or smaller.");
      return;
    }

    pdfFile = file;
    $("dropzone").classList.add("has-file");
    $("dropzone-title").textContent = file.name;
    $("attach-row").classList.add("is-on");
    setPdfStatus("Reading PDF in your browser…");

    try {
      const parsed = await extractPdf(file);
      const filled = applyParsed(parsed);
      if (filled.length) {
        setPdfStatus("Filled from PDF: " + filled.join(", ") + ". Review and edit anything that looks off.");
      } else {
        setPdfStatus("PDF uploaded. We couldn’t auto-fill fields — please complete them below.", true);
      }
    } catch (_) {
      setPdfStatus("Couldn’t parse this PDF in the browser. You can still fill the form manually.", true);
    }
  }

  function splitLocations(value) {
    return String(value || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function interestsPayload() {
    const selected = S.selectedChips($("interests"));
    return {
      industry: selected.filter((v) => INDUSTRY.has(v)),
      property_type: selected.filter((v) => !INDUSTRY.has(v)),
    };
  }

  function validate() {
    let ok = true;
    const linkedin = S.normalizeLinkedIn($("linkedin_url").value);
    if (!linkedin) {
      S.showFieldError("linkedin_url", "Enter a LinkedIn profile URL like linkedin.com/in/your-name.");
      ok = false;
    } else {
      $("linkedin_url").value = linkedin;
      S.showFieldError("linkedin_url", "");
    }
    if (!$("full_name").value.trim()) {
      S.showFieldError("full_name", "Enter your full name.");
      ok = false;
    } else S.showFieldError("full_name", "");

    if (!S.selectedChips($("search_status")).length) {
      S.showFieldError("search_status", "Choose your job search status.");
      ok = false;
    } else S.showFieldError("search_status", "");

    if (!S.isEmail($("email").value)) {
      S.showFieldError("email", "Enter a valid email address.");
      ok = false;
    } else S.showFieldError("email", "");

    if (!$("public_consent").checked) {
      S.showFieldError("public_consent", "Consent is required to list a public profile.");
      ok = false;
    } else S.showFieldError("public_consent", "");

    return ok;
  }

  function initials(name) {
    const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function renderPreview(payload) {
    const role = [payload.current_title, payload.current_company].filter(Boolean).join(" · ") || payload.headline || "";
    const tags = [...(payload.seniority ? [payload.seniority] : []), ...(payload.job_functions || []), ...payload.interests.industry, ...payload.interests.property_type].slice(0, 4);
    const status = STATUS_LABEL[payload.search_status] || "";
    $("profile-preview").innerHTML = `<article class="preview-card">
      <span class="preview-mono">${S.escapeHtml(initials(payload.full_name))}</span>
      <div class="preview-body">
        <h3 class="preview-name">${S.escapeHtml(payload.full_name)}${status ? `<span class="preview-pill">${S.escapeHtml(status)}</span>` : ""}</h3>
        <p class="preview-role">${S.escapeHtml(role)}${payload.location ? ` · <span class="preview-loc">${S.escapeHtml(payload.location)}</span>` : ""}</p>
        ${tags.length ? `<div class="preview-tags">${tags.map((t) => `<span>${S.escapeHtml(t)}</span>`).join("")}</div>` : ""}
      </div>
    </article>`;
  }

  async function onSubmit(e) {
    e.preventDefault();
    const form = $("profile-form");
    S.clearErrors(form);
    if (!validate()) {
      S.showBanner(form, "Please fix the highlighted fields and try again.", "error");
      form.querySelector(".is-invalid, .field-error:not([hidden])")?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    const attach = $("attach_resume").checked && pdfFile;
    if (attach && !pdfBase64) {
      try {
        pdfBase64 = await fileToBase64(pdfFile);
      } catch (_) {
        S.showBanner(form, "Could not attach the PDF. Uncheck the resume option or try another file.", "error");
        return;
      }
    }

    const payload = {
      type: "candidate",
      linkedin_url: S.normalizeLinkedIn($("linkedin_url").value),
      full_name: $("full_name").value.trim(),
      headline: $("headline").value.trim(),
      current_title: $("current_title").value.trim(),
      current_company: $("current_company").value.trim(),
      location: $("location").value.trim(),
      years_experience: $("years_experience").value ? Number($("years_experience").value) : "",
      job_functions: S.selectedChips($("job_functions")),
      seniority: S.selectedChips($("seniority"))[0] || "",
      work_style: S.selectedChips($("work_style")),
      preferred_locations: splitLocations($("preferred_locations").value),
      search_status: S.selectedChips($("search_status"))[0] || "",
      interests: interestsPayload(),
      email: $("email").value.trim(),
      public_consent: true,
      notes: "",
      website_url: $("website_url").value.trim(),
    };
    if (attach) {
      payload.resume_base64 = pdfBase64;
      payload.resume_filename = pdfFile.name || "resume.pdf";
    }

    if (!S.submitUrl()) {
      S.showBanner(
        form,
        "This form is ready, but submissions aren’t connected yet. FIRE still needs to paste the Apps Script Web App URL into submit-config.js.",
        "notice"
      );
      return;
    }

    S.setSubmitting(form, true);
    try {
      await S.postSubmission(payload);
      renderPreview(payload);
      form.classList.add("is-hidden");
      $("confirm-view").classList.add("is-on");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      S.showBanner(form, err.message || "Something went wrong. Please try again.", "error");
    } finally {
      S.setSubmitting(form, false);
    }
  }

  fillChipGroups();
  S.initNav();
  S.bindChips($("search_status"), { exclusive: true });
  S.bindChips($("seniority"), { exclusive: true });
  S.bindChips($("job_functions"));
  S.bindChips($("work_style"));
  S.bindChips($("interests"));

  $("pdf_file").addEventListener("change", (e) => handlePdf(e.target.files && e.target.files[0]));
  const zone = $("dropzone");
  ["dragenter", "dragover"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      zone.classList.add("is-drag");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      zone.classList.remove("is-drag");
    });
  });
  zone.addEventListener("drop", (e) => {
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) handlePdf(file);
  });

  $("linkedin_url").addEventListener("blur", () => {
    const n = S.normalizeLinkedIn($("linkedin_url").value);
    if (n) $("linkedin_url").value = n;
  });

  $("profile-form").addEventListener("submit", onSubmit);

  ensurePdfJs().catch(() => {
    /* Manual entry still works if the CDN is unavailable. */
  });
})();
