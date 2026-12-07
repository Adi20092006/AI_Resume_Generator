(function () {
  "use strict";

  const API_URL = "/api/generate-resume";
  const DRAFT_KEY = "resume-builder-draft-v1";

  const form = document.getElementById("resumeForm");
  const generateBtn = document.getElementById("generateBtn");
  const clearBtn = document.getElementById("clearBtn");
  const statusEl = document.getElementById("status");

  // Repeating sections: label shown on each entry + which entries start open
  const REPEATERS = {
    education:      { label: "Education",     startWith: 1 },
    projects:       { label: "Project",       startWith: 1 },
    experience:     { label: "Experience",    startWith: 0 },
    certifications: { label: "Certification", startWith: 0 },
  };

  /* ------------------------------------------------------------
   * Repeating entries
   * ---------------------------------------------------------- */
  function listFor(type) {
    return document.getElementById("list-" + type);
  }

  function renumber(type) {
    const { label } = REPEATERS[type];
    const entries = listFor(type).querySelectorAll(".entry");
    entries.forEach((entry, i) => {
      const title = entry.querySelector(".entry-title");
      title.textContent = entries.length > 1 ? label + " " + (i + 1) : label;
    });
  }

  function addEntry(type, values, animate) {
    const tpl = document.getElementById("tpl-" + type);
    const entry = document.createElement("div");
    entry.className = "entry" + (animate ? " entry-enter" : "");

    const head = document.createElement("div");
    head.className = "entry-head";
    head.innerHTML =
      '<span class="entry-title"></span>' +
      '<button type="button" class="link-btn" data-remove>Remove</button>';

    const grid = document.createElement("div");
    grid.className = "grid";
    grid.appendChild(tpl.content.cloneNode(true));

    // Give every input a unique id so its <label> is clickable and readable by screen readers
    grid.querySelectorAll(".field").forEach((field) => {
      const input = field.querySelector("[data-field]");
      const lbl = field.querySelector("label");
      if (input && lbl) {
        input.id = type + "-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
        lbl.setAttribute("for", input.id);
      }
    });

    if (values) {
      grid.querySelectorAll("[data-field]").forEach((input) => {
        input.value = values[input.dataset.field] || "";
      });
    }

    entry.append(head, grid);
    listFor(type).appendChild(entry);
    renumber(type);
    return entry;
  }

  document.addEventListener("click", (event) => {
    const addBtn = event.target.closest("[data-add]");
    if (addBtn) {
      const entry = addEntry(addBtn.dataset.add, null, true);
      const first = entry.querySelector("input, textarea");
      if (first) first.focus();
      updateChecklist();
      return;
    }

    const removeBtn = event.target.closest("[data-remove]");
    if (removeBtn) {
      const entry = removeBtn.closest(".entry");
      const list = entry.parentElement;
      const type = list.dataset.type;
      entry.remove();
      renumber(type);
      updateChecklist();
      saveDraft();
    }
  });

  /* ------------------------------------------------------------
   * Collect data -> payload for the Flask API
   * ---------------------------------------------------------- */
  function text(id) {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
  }

  function collectEntries(type) {
    const items = [];
    listFor(type).querySelectorAll(".entry").forEach((entry) => {
      const item = {};
      let hasContent = false;
      entry.querySelectorAll("[data-field]").forEach((input) => {
        const value = input.value.trim();
        item[input.dataset.field] = value;
        if (value) hasContent = true;
      });
      if (hasContent) items.push(item); // skip completely blank entries
    });
    return items;
  }

  function buildPayload() {
    const payload = {
      name: text("name"),
      email: text("email"),
      phone: text("phone"),
      location: text("location"),
      linkedin: text("linkedin"),
      github: text("github"),
      career_interest: text("career_interest"),
      skills: text("skills"),
      education: collectEntries("education"),
      projects: collectEntries("projects"),
      experience: collectEntries("experience"),
      certifications: collectEntries("certifications"),
    };

    // Do not send empty values, so the model never sees blanks it might "fill in"
    Object.keys(payload).forEach((key) => {
      const v = payload[key];
      if (v === "" || (Array.isArray(v) && v.length === 0)) delete payload[key];
    });
    return payload;
  }

  /* ------------------------------------------------------------
   * Validation
   * ---------------------------------------------------------- */
  function setError(id, message) {
    const input = document.getElementById(id);
    const msg = form.querySelector('[data-error-for="' + id + '"]');
    const field = input.closest(".field");
    field.classList.toggle("invalid", Boolean(message));
    input.setAttribute("aria-invalid", message ? "true" : "false");
    if (msg) msg.textContent = message || "";
  }

  function validate() {
    const name = text("name");
    const email = text("email");
    const phone = text("phone");
    let firstBad = null;

    const checks = [
      ["name", !name ? "Enter your full name." : ""],
      ["email",
        !email ? "Enter your email address."
          : !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) ? "Enter a valid email, like name@example.com." : ""],
      ["phone",
        !phone ? "Enter your phone number."
          : phone.replace(/\D/g, "").length < 7 || !/^[+\d][\d\s().-]*$/.test(phone)
            ? "Enter a valid phone number, like +91 98765 43210." : ""],
    ];

    checks.forEach(([id, message]) => {
      setError(id, message);
      if (message && !firstBad) firstBad = id;
    });

    if (firstBad) document.getElementById(firstBad).focus();
    return !firstBad;
  }

  ["name", "email", "phone"].forEach((id) => {
    document.getElementById(id).addEventListener("input", () => setError(id, ""));
  });

  /* ------------------------------------------------------------
   * Progress checklist
   * ---------------------------------------------------------- */
  function sectionHasContent(type) {
    return collectEntries(type).length > 0;
  }

  function updateChecklist() {
    const done = {
      contact: Boolean(text("name") && text("email") && text("phone")),
      education: sectionHasContent("education"),
      skills: Boolean(text("skills")),
      projects: sectionHasContent("projects"),
      experience: sectionHasContent("experience"),
      certifications: sectionHasContent("certifications"),
    };
    document.querySelectorAll("#checklist li").forEach((li) => {
      li.classList.toggle("done", Boolean(done[li.dataset.check]));
    });
  }

  /* ------------------------------------------------------------
   * Draft autosave (stays in this browser only)
   * ---------------------------------------------------------- */
  const SIMPLE_FIELDS = ["name", "email", "phone", "location", "linkedin", "github", "career_interest", "skills"];

  function saveDraft() {
    try {
      const draft = {};
      SIMPLE_FIELDS.forEach((id) => (draft[id] = text(id)));
      Object.keys(REPEATERS).forEach((type) => {
        const entries = [];
        listFor(type).querySelectorAll(".entry").forEach((entry) => {
          const item = {};
          entry.querySelectorAll("[data-field]").forEach((i) => (item[i.dataset.field] = i.value));
          entries.push(item);
        });
        draft[type] = entries;
      });
      localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    } catch (e) { /* storage unavailable: ignore */ }
  }

  function loadDraft() {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function initEntries(draft) {
    Object.keys(REPEATERS).forEach((type) => {
      const saved = draft && Array.isArray(draft[type]) ? draft[type] : null;
      if (saved && saved.length) {
        saved.forEach((values) => addEntry(type, values, false));
      } else {
        for (let i = 0; i < REPEATERS[type].startWith; i++) addEntry(type, null, false);
      }
    });
    if (draft) {
      SIMPLE_FIELDS.forEach((id) => {
        if (draft[id]) document.getElementById(id).value = draft[id];
      });
    }
  }

  let saveTimer = null;
  form.addEventListener("input", () => {
    updateChecklist();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveDraft, 400);
  });

  clearBtn.addEventListener("click", () => {
    if (!window.confirm("Clear everything you have entered?")) return;
    form.reset();
    Object.keys(REPEATERS).forEach((type) => (listFor(type).innerHTML = ""));
    initEntries(null);
    ["name", "email", "phone"].forEach((id) => setError(id, ""));
    try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ }
    updateChecklist();
    showStatus("", "");
  });

  /* ------------------------------------------------------------
   * Submit -> download PDF
   * ---------------------------------------------------------- */
  function showStatus(message, kind) {
    statusEl.textContent = message;
    statusEl.className = "status" + (kind ? " " + kind : "");
  }

  function setLoading(isLoading) {
    generateBtn.disabled = isLoading;
    generateBtn.classList.toggle("loading", isLoading);
    generateBtn.setAttribute("aria-busy", String(isLoading));
  }

  function fileNameFor(name) {
    const safe = name.replace(/[^\w\s-]/g, "").trim().replace(/\s+/g, "_");
    return (safe || "My") + "_Resume.pdf";
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showStatus("", "");

    if (!validate()) {
      showStatus("Fix the highlighted fields and try again.", "error-msg");
      return;
    }

    const payload = buildPayload();
    setLoading(true);
    showStatus("Writing your resume. Keep this tab open.", "");

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 200000);

    try {
      const response = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      if (!response.ok) {
        let message = "Could not create the resume. Try again.";
        try {
          const data = await response.json();
          if (data && data.error) message = data.error;
        } catch (e) { /* response was not JSON */ }
        throw new Error(message);
      }

      const blob = await response.blob();
      downloadBlob(blob, fileNameFor(payload.name));
      showStatus("Done. Your resume has been downloaded.", "success-msg");
      saveDraft();
    } catch (error) {
      const message = error.name === "AbortError"
        ? "This took too long. Check that Ollama is running, then try again."
        : error.message || "Something went wrong. Try again.";
      showStatus(message, "error-msg");
    } finally {
      clearTimeout(timeout);
      setLoading(false);
    }
  });

  /* ------------------------------------------------------------
   * Start
   * ---------------------------------------------------------- */
  initEntries(loadDraft());
  updateChecklist();
})();
