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

  let mode = "single_role";

  function fillFunctions() {
    const sel = $("job_function");
    JOB_FUNCTIONS.forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      sel.appendChild(opt);
    });
  }

  function setMode(next) {
    mode = next;
    const single = mode === "single_role";
    $("mode-single").classList.toggle("is-on", single);
    $("mode-careers").classList.toggle("is-on", !single);
    $("mode-single").setAttribute("aria-selected", single ? "true" : "false");
    $("mode-careers").setAttribute("aria-selected", single ? "false" : "true");
    $("single-fields").hidden = !single;
    $("careers-fields").hidden = single;
    $("job-submit").textContent = single ? "Submit role" : "Add careers page";
    $("job-submit").dataset.label = $("job-submit").textContent;
    S.clearErrors($("job-form"));
  }

  function validateSingle() {
    let ok = true;
    if (!$("company_name").value.trim()) {
      S.showFieldError("company_name", "Enter the company name.");
      ok = false;
    } else S.showFieldError("company_name", "");
    if (!$("job_title").value.trim()) {
      S.showFieldError("job_title", "Enter the job title.");
      ok = false;
    } else S.showFieldError("job_title", "");
    if (!$("location").value.trim()) {
      S.showFieldError("location", "Enter a location.");
      ok = false;
    } else S.showFieldError("location", "");
    if (!S.isHttpsUrl($("apply_url").value)) {
      S.showFieldError("apply_url", "Enter a valid https application link.");
      ok = false;
    } else S.showFieldError("apply_url", "");
    if (!S.isEmail($("contact_email").value)) {
      S.showFieldError("contact_email", "Enter a valid contact email.");
      ok = false;
    } else S.showFieldError("contact_email", "");
    return ok;
  }

  function validateCareers() {
    let ok = true;
    if (!$("careers_company").value.trim()) {
      S.showFieldError("careers_company", "Enter the company name.");
      ok = false;
    } else S.showFieldError("careers_company", "");
    if (!S.isHttpsUrl($("careers_or_ats_url").value)) {
      S.showFieldError("careers_or_ats_url", "Enter a valid https careers page or ATS URL.");
      ok = false;
    } else S.showFieldError("careers_or_ats_url", "");
    if (!S.isEmail($("careers_email").value)) {
      S.showFieldError("careers_email", "Enter a valid contact email.");
      ok = false;
    } else S.showFieldError("careers_email", "");
    return ok;
  }

  function payload() {
    if (mode === "single_role") {
      return {
        type: "job",
        submission_kind: "single_role",
        company_name: $("company_name").value.trim(),
        job_title: $("job_title").value.trim(),
        location: $("location").value.trim(),
        work_style: S.selectedChips($("work_style"))[0] || "",
        job_function: $("job_function").value,
        apply_url: $("apply_url").value.trim(),
        careers_or_ats_url: "",
        contact_email: $("contact_email").value.trim(),
        notes: $("notes_single").value.trim(),
        website_url: $("website_url").value.trim(),
      };
    }
    return {
      type: "job",
      submission_kind: "careers_page",
      company_name: $("careers_company").value.trim(),
      job_title: "",
      location: "",
      work_style: "",
      job_function: "",
      apply_url: "",
      careers_or_ats_url: $("careers_or_ats_url").value.trim(),
      contact_email: $("careers_email").value.trim(),
      notes: $("notes_careers").value.trim(),
      website_url: $("website_url").value.trim(),
    };
  }

  function renderPreview(data) {
    if (data.submission_kind === "single_role") {
      $("confirm-title").textContent = "Role submitted";
      $("confirm-copy").textContent = "Thanks — FIRE will review this listing before it appears on the board.";
      $("job-preview").innerHTML = `<div class="job-preview">
        <h3>${S.escapeHtml(data.job_title)}</h3>
        <p>${S.escapeHtml(data.company_name)} · ${S.escapeHtml(data.location)}${data.work_style ? " · " + S.escapeHtml(data.work_style) : ""}</p>
        ${data.job_function ? `<p>${S.escapeHtml(data.job_function)}</p>` : ""}
      </div>`;
    } else {
      $("confirm-title").textContent = "Careers page submitted";
      $("confirm-copy").textContent = "Thanks — FIRE will add this company to the automated board sync after review.";
      $("job-preview").innerHTML = `<div class="job-preview">
        <h3>${S.escapeHtml(data.company_name)}</h3>
        <p>${S.escapeHtml(data.careers_or_ats_url)}</p>
      </div>`;
    }
  }

  async function onSubmit(e) {
    e.preventDefault();
    const form = $("job-form");
    S.clearErrors(form);
    const valid = mode === "single_role" ? validateSingle() : validateCareers();
    if (!valid) {
      S.showBanner(form, "Please fix the highlighted fields and try again.", "error");
      return;
    }

    const data = payload();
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
      await S.postSubmission(data);
      renderPreview(data);
      form.classList.add("is-hidden");
      document.querySelector(".mode-toggle").hidden = true;
      $("confirm-view").classList.add("is-on");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      S.showBanner(form, err.message || "Something went wrong. Please try again.", "error");
    } finally {
      S.setSubmitting(form, false);
    }
  }

  fillFunctions();
  S.initNav();
  S.bindChips($("work_style"), { exclusive: true });
  $("mode-single").addEventListener("click", () => setMode("single_role"));
  $("mode-careers").addEventListener("click", () => setMode("careers_page"));
  $("job-form").addEventListener("submit", onSubmit);
})();
