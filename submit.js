/* Shared helpers for Upload Your Profile and Post a Job. */
(function (global) {
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
  }

  function submitUrl() {
    return String((global.PTT_CONFIG && global.PTT_CONFIG.SUBMIT_URL) || "").trim();
  }

  function isEmail(value) {
    return EMAIL_RE.test(String(value || "").trim());
  }

  function isHttpsUrl(value) {
    try {
      const u = new URL(String(value || "").trim());
      return u.protocol === "https:" && !!u.hostname;
    } catch (_) {
      return false;
    }
  }

  function normalizeLinkedIn(raw) {
    let s = String(raw || "").trim();
    if (!s) return "";
    if (!/^https?:\/\//i.test(s)) s = "https://" + s.replace(/^\/+/, "");
    let u;
    try {
      u = new URL(s);
    } catch (_) {
      return "";
    }
    const host = u.hostname.replace(/^www\./i, "").toLowerCase();
    if (host !== "linkedin.com" && !host.endsWith(".linkedin.com")) return "";
    const m = u.pathname.match(/\/in\/([^/?#]+)/i);
    if (!m) return "";
    const slug = decodeURIComponent(m[1]).replace(/\/+$/, "").trim();
    if (!slug || /^(pub|company|school)$/i.test(slug)) return "";
    return "https://www.linkedin.com/in/" + slug;
  }

  function setNavOpen(open) {
    const bar = document.querySelector(".ptt-bar");
    bar?.classList.toggle("open", open);
    $("nav-toggle")?.setAttribute("aria-expanded", open ? "true" : "false");
    $("nav-toggle")?.classList.toggle("is-open", open);
  }

  function initNav() {
    $("nav-toggle")?.addEventListener("click", (e) => {
      e.stopPropagation();
      const bar = document.querySelector(".ptt-bar");
      setNavOpen(!bar.classList.contains("open"));
    });
    document.addEventListener("click", (e) => {
      const bar = document.querySelector(".ptt-bar");
      if (!bar?.classList.contains("open") || bar.contains(e.target)) return;
      setNavOpen(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && document.querySelector(".ptt-bar")?.classList.contains("open")) {
        setNavOpen(false);
      }
    });
  }

  function selectedChips(root) {
    return [...(root?.querySelectorAll(".choice-chip.is-on") || [])].map((el) => el.getAttribute("data-value"));
  }

  function bindChips(root, { exclusive = false } = {}) {
    if (!root) return;
    root.addEventListener("click", (e) => {
      const chip = e.target.closest(".choice-chip");
      if (!chip || !root.contains(chip)) return;
      if (exclusive) {
        const on = chip.classList.contains("is-on");
        root.querySelectorAll(".choice-chip").forEach((c) => c.classList.remove("is-on"));
        if (!on) chip.classList.add("is-on");
      } else {
        chip.classList.toggle("is-on");
      }
      chip.setAttribute("aria-pressed", chip.classList.contains("is-on") ? "true" : "false");
      root.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  function showFieldError(id, message) {
    const input = $(id);
    const err = $(id + "-error");
    if (input) input.classList.toggle("is-invalid", !!message);
    if (err) {
      err.hidden = !message;
      err.textContent = message || "";
    }
  }

  function clearErrors(form) {
    form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
    form.querySelectorAll(".field-error").forEach((el) => {
      el.hidden = true;
      el.textContent = "";
    });
    const banner = form.querySelector(".form-banner");
    if (banner) {
      banner.hidden = true;
      banner.textContent = "";
    }
  }

  function showBanner(form, message, kind) {
    const banner = form.querySelector(".form-banner");
    if (!banner) return;
    banner.hidden = !message;
    banner.textContent = message || "";
    banner.classList.toggle("is-error", kind === "error");
    banner.classList.toggle("is-notice", kind === "notice");
  }

  async function postSubmission(payload) {
    const url = submitUrl();
    if (!url) {
      const err = new Error("UNCONFIGURED");
      err.code = "UNCONFIGURED";
      throw err;
    }
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body: JSON.stringify(payload),
    });
    const text = await res.text();
    let data = null;
    try {
      data = JSON.parse(text);
    } catch (_) {
      data = null;
    }
    if (data && data.ok === false) {
      throw new Error(data.error || "Submission was not accepted.");
    }
    if (!res.ok && !(data && data.ok)) {
      throw new Error("Could not reach the submissions service. Please try again.");
    }
    return data || { ok: true };
  }

  function setSubmitting(form, busy) {
    const btn = form.querySelector('[type="submit"]');
    form.classList.toggle("is-submitting", busy);
    if (btn) {
      btn.disabled = busy;
      btn.dataset.label = btn.dataset.label || btn.textContent;
      btn.textContent = busy ? "Submitting…" : btn.dataset.label;
    }
  }

  global.PTTSubmit = {
    $,
    escapeHtml,
    submitUrl,
    isEmail,
    isHttpsUrl,
    normalizeLinkedIn,
    initNav,
    selectedChips,
    bindChips,
    showFieldError,
    clearErrors,
    showBanner,
    postSubmission,
    setSubmitting,
  };
})(window);
