/* Form editor: repeating entries, collect/fill, validation, checklist, autosave. */
(function () {
  "use strict";
  var RB = window.RB;
  var DRAFT_KEY = "resume-builder-draft-v2";
  var OLD_KEY = "resume-builder-draft-v1";
  var SIMPLE = ["name", "email", "phone", "location", "linkedin", "github", "career_interest",
    "summary", "skills", "achievements", "languages", "job_description"];
  var REPEATERS = {
    experience: { label: "Experience", start: 0 },
    education: { label: "Education", start: 1 },
    projects: { label: "Project", start: 1 },
    certifications: { label: "Certification", start: 0 },
  };

  function $(id) { return document.getElementById(id); }
  function listFor(type) { return $("list-" + type); }
  function val(id) { var el = $(id); return el ? el.value.trim() : ""; }

  /* ---------- repeating entries ---------- */
  function renumber(type) {
    var label = REPEATERS[type].label;
    var entries = listFor(type).querySelectorAll(".entry");
    entries.forEach(function (entry, i) {
      entry.querySelector(".entry-title").textContent = entries.length > 1 ? label + " " + (i + 1) : label;
    });
  }

  function addEntry(type, values, animate) {
    var tpl = $("tpl-" + type);
    var entry = document.createElement("div");
    entry.className = "entry" + (animate ? " entry-enter" : "");
    var head = document.createElement("div");
    head.className = "entry-head";
    head.innerHTML = '<span class="entry-title"></span><button type="button" class="link-btn" data-remove>Remove</button>';
    var grid = document.createElement("div");
    grid.className = "grid";
    grid.appendChild(tpl.content.cloneNode(true));
    grid.querySelectorAll(".field").forEach(function (field) {
      var input = field.querySelector("[data-field]");
      var lbl = field.querySelector("label");
      if (input && lbl) {
        input.id = type + "-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
        lbl.setAttribute("for", input.id);
      }
    });
    if (values) {
      grid.querySelectorAll("[data-field]").forEach(function (input) {
        input.value = values[input.dataset.field] || "";
      });
    }
    entry.append(head, grid);
    listFor(type).appendChild(entry);
    renumber(type);
    return entry;
  }

  function readEntries(type, keepBlank) {
    var items = [];
    listFor(type).querySelectorAll(".entry").forEach(function (entry) {
      var item = {}, has = false;
      entry.querySelectorAll("[data-field]").forEach(function (input) {
        var v = keepBlank ? input.value : input.value.trim();
        item[input.dataset.field] = v;
        if (input.value.trim()) has = true;
      });
      if (has || keepBlank) items.push(item);
    });
    return items;
  }

  /* ---------- collect / fill ---------- */
  function collect(forDraft) {
    var doc = {};
    SIMPLE.forEach(function (id) { doc[id] = forDraft ? $(id).value : val(id); });
    Object.keys(REPEATERS).forEach(function (t) { doc[t] = readEntries(t, forDraft); });
    doc.template = (RB.state && RB.state.template) || "classic";
    return doc;
  }

  function rebuildEntries(type, items) {
    listFor(type).innerHTML = "";
    if (items && items.length) items.forEach(function (v) { addEntry(type, v, false); });
    else for (var i = 0; i < REPEATERS[type].start; i++) addEntry(type, null, false);
  }

  /* Full replace (draft restore, undo, clear). */
  function fill(doc) {
    doc = doc || {};
    SIMPLE.forEach(function (id) { $(id).value = doc[id] || ""; });
    Object.keys(REPEATERS).forEach(function (t) {
      rebuildEntries(t, Array.isArray(doc[t]) && doc[t].length ? doc[t] : null);
    });
    if (doc.template && RB.state) RB.state.template = doc.template;
  }

  /* Apply an AI patch: only the returned fields change. */
  function applyPatch(patch) {
    ["summary", "skills", "achievements"].forEach(function (id) {
      if (typeof patch[id] === "string") $(id).value = patch[id];
    });
    ["experience", "projects"].forEach(function (type) {
      if (!Array.isArray(patch[type])) return;
      var entries = listFor(type).querySelectorAll(".entry");
      var filled = 0;
      // patch entries line up with the non-blank entries sent to the server
      entries.forEach(function (entry) {
        var any = Array.prototype.some.call(entry.querySelectorAll("[data-field]"), function (i) { return i.value.trim(); });
        if (!any) return;
        var p = patch[type][filled++];
        if (!p) return;
        var ta = entry.querySelector('[data-field="description"]');
        if (ta && typeof p.description === "string") ta.value = p.description;
      });
    });
  }

  function hasContent(doc) {
    doc = doc || collect();
    return !!(doc.name || doc.summary || doc.skills || doc.achievements ||
      Object.keys(REPEATERS).some(function (t) { return doc[t] && doc[t].length; }));
  }

  /* ---------- validation ---------- */
  function setError(id, message) {
    var input = $(id), field = input.closest(".field");
    var msg = document.querySelector('[data-error-for="' + id + '"]');
    field.classList.toggle("invalid", Boolean(message));
    input.setAttribute("aria-invalid", message ? "true" : "false");
    if (msg) msg.textContent = message || "";
  }

  function validateContact() {
    var name = val("name"), email = val("email"), phone = val("phone"), bad = null;
    var checks = [
      ["name", !name ? "Enter your full name." : ""],
      ["email", !email ? "Enter your email address."
        : !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) ? "Enter a valid email, like name@example.com." : ""],
      ["phone", !phone ? "Enter your phone number."
        : phone.replace(/\D/g, "").length < 7 || !/^[+\d][\d\s().-]*$/.test(phone) ? "Enter a valid phone number, like +91 98765 43210." : ""],
    ];
    checks.forEach(function (c) { setError(c[0], c[1]); if (c[1] && !bad) bad = c[0]; });
    if (bad) { $(bad).scrollIntoView({ block: "center" }); $(bad).focus(); }
    return !bad;
  }
  ["name", "email", "phone"].forEach(function (id) {
    $(id).addEventListener("input", function () { setError(id, ""); });
  });

  /* ---------- checklist ---------- */
  function updateChecklist() {
    var d = collect();
    var done = {
      contact: !!(d.name && d.email && d.phone), summary: !!d.summary, skills: !!d.skills,
      education: d.education.length > 0, projects: d.projects.length > 0,
      experience: d.experience.length > 0, certifications: d.certifications.length > 0,
    };
    document.querySelectorAll("#checklist li").forEach(function (li) {
      li.classList.toggle("done", !!done[li.dataset.check]);
    });
  }

  /* ---------- draft autosave (this browser only) ---------- */
  function saveDraft() {
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(collect(true))); } catch (e) { /* storage off */ }
  }
  function loadDraft() {
    try {
      var raw = localStorage.getItem(DRAFT_KEY) || localStorage.getItem(OLD_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  function clearDraft() { try { localStorage.removeItem(DRAFT_KEY); localStorage.removeItem(OLD_KEY); } catch (e) { /* ignore */ } }

  /* ---------- events ---------- */
  document.addEventListener("click", function (event) {
    var add = event.target.closest("[data-add]");
    if (add) {
      var entry = addEntry(add.dataset.add, null, true);
      var first = entry.querySelector("input, textarea");
      if (first) first.focus();
      if (RB.onChange) RB.onChange();
      return;
    }
    var rm = event.target.closest("[data-remove]");
    if (rm) {
      var e = rm.closest(".entry"), type = e.parentElement.dataset.type;
      e.remove();
      renumber(type);
      if (RB.onChange) RB.onChange();
    }
  });
  document.getElementById("editor").addEventListener("input", function () { if (RB.onChange) RB.onChange(); });

  RB.editor = {
    collect: collect, fill: fill, applyPatch: applyPatch, hasContent: hasContent,
    validateContact: validateContact, updateChecklist: updateChecklist,
    saveDraft: saveDraft, loadDraft: loadDraft, clearDraft: clearDraft, setError: setError,
  };
})();
