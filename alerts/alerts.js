(function () {
  const { $, isEmail, postSubmission, showFieldError, clearErrors, showBanner, setSubmitting, initNav } = PTTSubmit;
  initNav();
  const form = $("alert-form");
  const params = new URLSearchParams(location.search);
  const query = params.get("q") || "";
  const filters = {};
  params.forEach((value, key) => {
    if (key !== "q") filters[key] = value;
  });
  if (query) $("alert-query").value = query;
  $("alert-filters").value = JSON.stringify(filters);
  const bits = [];
  if (query) bits.push(`keyword “${query}”`);
  Object.keys(filters).forEach((key) => bits.push(`${key}: ${filters[key]}`));
  if (bits.length) $("alert-summary").textContent = "Watching " + bits.join(" · ");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearErrors(form);
    const email = $("alert-email").value.trim();
    if (!isEmail(email)) {
      showFieldError("alert-email", "Enter a valid email.");
      return;
    }
    setSubmitting(form, true);
    try {
      await postSubmission({
        type: "alert",
        email,
        query: $("alert-query").value.trim(),
        filters: $("alert-filters").value,
        website_url: $("website_url").value,
      });
      form.hidden = true;
      $("alert-confirm").hidden = false;
    } catch (err) {
      if (err && err.code === "UNCONFIGURED") {
        showBanner(form, "Alert signup is ready, but the private submissions endpoint is not connected yet.", "notice");
      } else {
        showBanner(form, err.message || "Could not save this alert.", "error");
      }
    } finally {
      setSubmitting(form, false);
    }
  });
})();
