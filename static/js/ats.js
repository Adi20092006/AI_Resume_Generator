/* ATS analysis panel + job-description analysis. */
(function () {
  "use strict";
  var RB = window.RB, esc = RB.esc;
  var seq = 0;

  function tone(n) { return n >= 80 ? "good" : n >= 65 ? "mid" : n >= 45 ? "low" : "bad"; }
  function color(n) { return { good: "var(--teal)", mid: "var(--blue)", low: "#F59E0B", bad: "#EF4444" }[tone(n)]; }
  function chips(list, cls) {
    return list.length ? '<div class="chips">' + list.map(function (k) { return '<span class="chip ' + cls + '">' + esc(k) + "</span>"; }).join("") + "</div>" : "";
  }

  function setBadge(score) {
    ["atsBadge", "atsBadge2"].forEach(function (id) {
      var b = document.getElementById(id);
      if (!b) return;
      if (score == null) { b.hidden = true; return; }
      b.hidden = false; b.textContent = score; b.dataset.tone = tone(score);
    });
  }

  function empty(msg) {
    document.getElementById("atsBody").innerHTML = '<p class="ats-empty">' + esc(msg) + "</p>";
    setBadge(null);
  }

  function render(r) {
    var body = document.getElementById("atsBody");
    var h = [];
    h.push('<div class="ats-head"><div class="ring" style="--p:' + r.overall + ";--c:" + color(r.overall) + '"><span>' + r.overall + "</span></div>" +
      "<div><h3>" + esc(r.band) + '</h3><small>Estimated ATS readiness, out of 100</small></div></div>');

    h.push('<div class="ats-sec"><h4>Keyword match</h4>');
    if (r.has_job_description && r.keyword_match != null) {
      h.push('<div class="kw-big"><strong>' + r.keyword_match + '%</strong><span class="hint">of the job&rsquo;s keywords appear in your resume</span></div>');
      if (r.matched_keywords.length) h.push(chips(r.matched_keywords, "ok"));
    } else {
      h.push('<p class="hint">Paste a job description in &ldquo;Target job&rdquo; to see your keyword match.</p>');
    }
    h.push("</div>");

    h.push('<div class="ats-sec"><h4>Score breakdown</h4>');
    r.breakdown.forEach(function (b) {
      h.push('<div class="bar-row"><span class="name">' + esc(b.label) + '</span><b>' + b.score + '</b><div class="track" role="progressbar" aria-valuenow="' + b.score +
        '" aria-valuemin="0" aria-valuemax="100" aria-label="' + esc(b.label) + '"><i data-tone="' + tone(b.score) + '" style="width:' + b.score + '%"></i></div></div>');
    });
    h.push("</div>");

    if (r.missing_keywords.length) {
      h.push('<div class="ats-sec"><h4>Missing relevant keywords</h4>' + chips(r.missing_keywords, "miss") +
        '<p class="note-line">Add a keyword only if you genuinely have that skill or experience.</p></div>');
    }

    h.push('<div class="ats-sec"><h4>Formatting</h4>');
    if (r.formatting_issues.length) h.push('<ul class="ats-list">' + r.formatting_issues.map(function (i) { return "<li>" + esc(i) + "</li>"; }).join("") + "</ul>");
    else h.push('<p class="ok-line">No formatting issues found. Text reads cleanly from the PDF.</p>');
    if (r.formatting_note) h.push('<p class="note-line">' + esc(r.formatting_note) + "</p>");
    h.push("</div>");

    var req = r.missing_sections.filter(function (s) { return s.required; });
    var opt = r.missing_sections.filter(function (s) { return !s.required; });
    h.push('<div class="ats-sec"><h4>Sections</h4>');
    if (!req.length) h.push('<p class="ok-line">All essential sections are filled in.</p>');
    else h.push("<p class=\"hint\">Missing essentials:</p>" + chips(req.map(function (s) { return s.name; }), "miss"));
    if (opt.length) h.push('<p class="hint" style="margin-top:8px">Optional, if they apply to you:</p>' + chips(opt.map(function (s) { return s.name; }), ""));
    h.push("</div>");

    if (r.suggestions.length) {
      h.push('<div class="ats-sec"><h4>Improvement suggestions</h4><ul class="ats-list">' +
        r.suggestions.map(function (s) { return "<li>" + esc(s) + "</li>"; }).join("") + "</ul></div>");
    }
    h.push('<p class="disclaimer">' + esc(r.disclaimer) + "</p>");
    body.innerHTML = h.join("");
    setBadge(r.overall);
  }

  async function refresh() {
    var doc = RB.editor.collect();
    if (!RB.editor.hasContent(doc)) { empty("Add a few details and your estimated ATS readiness will appear here."); return; }
    var mine = ++seq, body = document.getElementById("atsBody");
    body.classList.add("ats-loading");
    try {
      var kw = RB.state.keywords;
      var r = await RB.api("/api/ats-score", { body: { doc: doc, keywords: kw }, timeout: 30000 });
      if (mine === seq) render(r);
    } catch (e) {
      if (mine === seq && !body.querySelector(".ats-head")) empty("Could not calculate the score: " + e.message);
    } finally {
      if (mine === seq) body.classList.remove("ats-loading");
    }
  }

  /* ---------- job description analysis ---------- */
  function renderJD(res) {
    var box = document.getElementById("jdResult");
    var k = res.keywords, matched = {};
    res.matched.forEach(function (m) { matched[m.toLowerCase()] = 1; });
    function group(title, arr) {
      if (!arr.length) return "";
      return "<div><h3>" + title + '</h3><div class="chips">' + arr.map(function (x) {
        return '<span class="chip ' + (matched[x.toLowerCase()] ? "ok" : "miss") + '">' + esc(x) + "</span>"; }).join("") + "</div></div>";
    }
    var h = [];
    if (k.job_title) h.push("<div><h3>Role</h3><div>" + esc(k.job_title) + "</div></div>");
    h.push('<div class="hint">Green: already in your resume. Amber: not found. Add only what is true for you.</div>');
    h.push(group("Technical skills", k.technical_skills), group("Industry keywords", k.industry_keywords), group("Soft skills", k.soft_skills));
    if (k.qualifications.length) h.push("<div><h3>Qualifications asked for</h3><ul>" + k.qualifications.map(function (q) { return "<li>" + esc(q) + "</li>"; }).join("") + "</ul></div>");
    if (k.advice.length) h.push("<div><h3>Tailoring tips</h3><ul>" + k.advice.map(function (q) { return "<li>" + esc(q) + "</li>"; }).join("") + "</ul></div>");
    if (res.match_pct != null) h.push("<div><strong>" + res.match_pct + "% keyword match</strong> with your current resume.</div>");
    if (res.source === "fallback") h.push('<div class="hint">The AI was unavailable, so keywords were found with the built-in skill list. Results may be less complete.</div>');
    box.innerHTML = h.join("");
    box.hidden = false;
  }

  async function analyzeJD(btn) {
    var doc = RB.editor.collect();
    if (doc.job_description.length < 40) { RB.toast("Paste the full job description first.", "warn"); return; }
    RB.setLoading(btn, true);
    try {
      var res = await RB.api("/api/analyze-jd", { body: { doc: doc } });
      RB.state.keywords = res.keywords;
      RB.state.jdText = doc.job_description;
      renderJD(res);
      RB.toast("Job description analyzed.", "ok");
      refresh();
    } catch (e) { RB.toast(e.message, "err"); }
    finally { RB.setLoading(btn, false); }
  }

  function invalidateJD() {
    RB.state.keywords = null;
    var box = document.getElementById("jdResult");
    if (box && !box.hidden) box.hidden = true;
  }

  RB.ats = { refresh: refresh, analyzeJD: analyzeJD, invalidateJD: invalidateJD, render: render, empty: empty };
})();
