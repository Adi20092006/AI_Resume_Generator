/* Builder orchestration: state, AI actions, templates, views, download. */
(function () {
  "use strict";
  var RB = window.RB;
  var $ = function (id) { return document.getElementById(id); };

  RB.state = { template: "classic", keywords: null, jdText: "", snapshot: null, busy: false, view: "edit" };

  /* ---------- change pipeline ---------- */
  var slow = RB.debounce(function () { RB.editor.saveDraft(); }, 500);
  var scoreSoon = RB.debounce(function () { RB.ats.refresh(); }, 1200);
  var lastJD = "";

  RB.onChange = function () {
    var doc = RB.editor.collect();
    RB.preview.render(doc);
    RB.editor.updateChecklist();
    if (doc.job_description !== lastJD) { lastJD = doc.job_description; RB.ats.invalidateJD(); }
    slow();
    scoreSoon();
  };

  /* ---------- views (mobile tabs + desktop right tabs) ---------- */
  function setView(view) {
    RB.state.view = view;
    document.body.dataset.view = view;
    var atsOn = view === "ats";
    $("panel-preview").hidden = atsOn;
    $("panel-ats").hidden = !atsOn;
    document.querySelectorAll("[data-view-btn]").forEach(function (b) {
      var on = b.dataset.viewBtn === view || (view === "edit" && b.dataset.viewBtn === "preview" && b.closest(".side-tabs"));
      if (b.closest(".side-tabs")) b.setAttribute("aria-selected", String(on));
      else if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
    if (!atsOn) RB.preview.fit();
    window.scrollTo({ top: 0 });
  }
  document.querySelectorAll("[data-view-btn]").forEach(function (b) {
    b.addEventListener("click", function () { setView(b.dataset.viewBtn); });
  });

  /* ---------- AI service status ---------- */
  async function checkHealth() {
    var pill = $("aiStatus"), label = pill.querySelector("span");
    try {
      var h = await RB.api("/api/health", { timeout: 6000 });
      if (!h.ollama) { pill.dataset.state = "err"; label.textContent = "Ollama not running"; }
      else if (!h.model) { pill.dataset.state = "warn"; label.textContent = "Model missing: ollama pull " + h.model_name; }
      else { pill.dataset.state = "ok"; label.textContent = "AI ready (" + h.model_name + ")"; }
    } catch (e) { pill.dataset.state = "err"; label.textContent = "Server unreachable"; }
  }
  $("aiStatus").addEventListener("click", checkHealth);

  /* ---------- templates ---------- */
  function renderTemplateChips() {
    var host = $("tplChips");
    host.innerHTML = "";
    RB.preview.themes().forEach(function (th) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "tpl-chip"; b.textContent = th.name;
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", String(th.key === RB.state.template));
      b.addEventListener("click", function () {
        RB.state.template = th.key;
        renderTemplateChips();
        RB.onChange();
      });
      host.appendChild(b);
    });
    var cur = RB.preview.themes().filter(function (x) { return x.key === RB.state.template; })[0];
    $("tplBlurb").textContent = cur ? cur.blurb : "";
  }

  /* ---------- AI actions ---------- */
  var SECTION_NEEDS = {
    summary: function (d) { return d.skills || d.career_interest || d.education.length || d.projects.length || d.experience.length; },
    experience: function (d) { return d.experience.some(function (e) { return (e.description || "").trim(); }); },
    projects: function (d) { return d.projects.some(function (e) { return (e.description || "").trim(); }); },
    skills: function (d) { return d.skills; },
    achievements: function (d) { return d.achievements; },
    all: function (d) { return RB.editor.hasContent(d); },
  };
  var NEED_MSG = {
    summary: "Add some skills, education or projects first so the AI has facts to work from.",
    experience: "Write a few notes under \"What you did\" for an experience entry first.",
    projects: "Write a few notes about what you built in a project first.",
    skills: "List your skills first.",
    achievements: "Write your achievements first.",
    all: "Add some of your details first.",
  };

  function setBusy(on, btn) {
    RB.state.busy = on;
    document.querySelectorAll("[data-ai], #analyzeBtn").forEach(function (b) { b.disabled = on; });
    if (btn) { btn.classList.toggle("loading", on); btn.setAttribute("aria-busy", String(on)); }
  }

  function showSuggestions(list) {
    var box = $("skillSuggest");
    if (!list || !list.length) { box.hidden = true; return; }
    box.innerHTML = "<div><strong>Suggested from your details.</strong> Click to add only the ones you really know:</div>" +
      '<div class="chips">' + list.map(function (s) { return '<button type="button" class="chip" data-skill="' + RB.esc(s) + '">+ ' + RB.esc(s) + "</button>"; }).join("") + "</div>";
    box.hidden = false;
  }
  $("skillSuggest").addEventListener("click", function (e) {
    var b = e.target.closest("[data-skill]");
    if (!b) return;
    var ta = $("skills");
    ta.value = ta.value.trim() ? ta.value.trim().replace(/[,\s]+$/, "") + ", " + b.dataset.skill : b.dataset.skill;
    b.remove();
    RB.onChange();
  });

  function undo() {
    if (!RB.state.snapshot) return;
    RB.editor.fill(RB.state.snapshot);
    RB.state.snapshot = null;
    $("undoBtn").hidden = true;
    showSuggestions(null);
    RB.onChange();
    RB.toast("Restored your text from before the AI change.", "ok");
  }
  $("undoBtn").addEventListener("click", undo);

  async function runAI(section, btn) {
    if (RB.state.busy) return;
    var doc = RB.editor.collect();
    if (!SECTION_NEEDS[section](doc)) { RB.toast(NEED_MSG[section], "warn"); return; }
    var kw = null;
    if (RB.state.keywords) {
      var k = RB.state.keywords;
      kw = [].concat(k.technical_skills || [], k.industry_keywords || [], k.soft_skills || []);
    }
    setBusy(true, btn);
    try {
      var res = await RB.api("/api/improve", { body: { doc: doc, section: section, keywords: kw } });
      RB.state.snapshot = RB.editor.collect(true);
      RB.editor.applyPatch(res.patch);
      $("undoBtn").hidden = false;
      showSuggestions(res.extras && res.extras.suggested_skills);
      (res.warnings || []).forEach(function (w) { RB.toast(w, "warn"); });
      RB.onChange();
      RB.toast("Updated. Read it through and edit anything before downloading.", "ok", { label: "Undo", fn: undo });
    } catch (e) { RB.toast(e.message, "err"); }
    finally { setBusy(false, btn); }
  }
  document.querySelectorAll("[data-ai]").forEach(function (b) {
    b.addEventListener("click", function () { runAI(b.dataset.ai, b); });
  });
  $("analyzeBtn").addEventListener("click", function () {
    if (RB.state.busy) return;
    setBusy(true, null);
    $("analyzeBtn").classList.add("loading");
    RB.ats.analyzeJD($("analyzeBtn")).finally(function () {
      $("analyzeBtn").classList.remove("loading"); setBusy(false, null);
    });
  });

  /* ---------- job description upload (.txt / .md) ---------- */
  $("jdFile").addEventListener("change", function (e) {
    var f = e.target.files[0];
    if (!f) return;
    if (f.size > 200 * 1024) { RB.toast("That file is too large for a job description.", "warn"); return; }
    var reader = new FileReader();
    reader.onload = function () { $("job_description").value = String(reader.result).slice(0, 8000); RB.onChange(); };
    reader.readAsText(f);
    e.target.value = "";
  });

  /* ---------- download / exact preview ---------- */
  function pdfFileName(res, name) {
    var m = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") || "");
    if (m) return m[1];
    var safe = String(name || "").replace(/[^\w\s-]/g, "").trim().replace(/\s+/g, "_");
    return (safe || "My") + "_Resume.pdf";
  }

  async function fetchPdf() {
    var doc = RB.editor.collect();
    return { res: await RB.api("/api/pdf", { body: { doc: doc }, raw: true, timeout: 30000 }), doc: doc };
  }

  $("downloadBtn").addEventListener("click", async function () {
    var btn = this;
    if (!RB.editor.validateContact()) {
      setView("edit");
      RB.editor.validateContact();
      RB.toast("Add your name, email and phone to download.", "warn");
      return;
    }
    RB.setLoading(btn, true);
    try {
      var r = await fetchPdf();
      var blob = await r.res.blob();
      var url = URL.createObjectURL(blob), a = document.createElement("a");
      a.href = url; a.download = pdfFileName(r.res, r.doc.name);
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      RB.toast("Your resume was downloaded.", "ok");
      RB.editor.saveDraft();
    } catch (e) { RB.toast(e.message, "err"); }
    finally { RB.setLoading(btn, false); }
  });

  $("exactBtn").addEventListener("click", async function () {
    if (!RB.editor.validateContact()) { setView("edit"); RB.toast("Add your name, email and phone first.", "warn"); return; }
    var w = window.open("", "_blank");
    try {
      var r = await fetchPdf();
      var url = URL.createObjectURL(await r.res.blob());
      if (w) w.location = url; else window.location = url;
    } catch (e) { if (w) w.close(); RB.toast(e.message, "err"); }
  });

  /* ---------- clear ---------- */
  $("clearBtn").addEventListener("click", function () {
    if (!window.confirm("Clear everything you have entered?")) return;
    RB.editor.fill(null);
    RB.editor.clearDraft();
    RB.state.keywords = null; RB.state.snapshot = null;
    $("undoBtn").hidden = true; $("jdResult").hidden = true; showSuggestions(null);
    ["name", "email", "phone"].forEach(function (id) { RB.editor.setError(id, ""); });
    renderTemplateChips();
    RB.onChange();
  });

  /* ---------- start ---------- */
  (async function init() {
    var draft = RB.editor.loadDraft();
    if (draft && draft.template) RB.state.template = draft.template;
    try {
      var themes = await RB.api("/api/templates", { timeout: 8000 });
      RB.preview.init(themes);
      if (!themes.some(function (t) { return t.key === RB.state.template; })) RB.state.template = themes[0].key;
    } catch (e) {
      RB.toast("Could not load templates: " + e.message, "err");
      return;
    }
    RB.editor.fill(draft);
    lastJD = $("job_description").value.trim();
    renderTemplateChips();
    RB.onChange();
    setView("edit");
    checkHealth();
    setInterval(checkHealth, 45000);
    RB.ats.refresh();
  })();
})();
