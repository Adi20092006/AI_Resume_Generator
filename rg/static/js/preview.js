/* Live HTML preview. Mirrors resume/docmodel.py (normalize) and resume/pdf.py
   using the same template definitions served by /api/templates. */
(function () {
  "use strict";
  var RB = window.RB;
  var esc = RB.esc;
  var LABELS = {
    summary: "Professional Summary", experience: "Work Experience", education: "Education",
    skills: "Technical Skills", projects: "Projects", certifications: "Certifications",
    achievements: "Achievements", languages: "Languages",
  };
  var FONTS = {
    sans: 'Calibri, Carlito, "Segoe UI", Arial, Helvetica, sans-serif',
    serif: '"Times New Roman", "Liberation Serif", Times, Georgia, serif',
  };
  var PX_PER_PT = 96 / 72, PAGE_W_PX = 595 * PX_PER_PT;

  /* ---------- normalize (same rules as the server) ---------- */
  function lines(v) {
    return String(v || "").split(/[\r\n]+/)
      .map(function (s) { return s.replace(/^\s*(?:[-*\u2022\u2013\u25cf\u25aa]+|\d+[.)])\s*/, "").trim(); })
      .filter(Boolean);
  }
  function items(v) {
    var seen = {}, out = [];
    String(v || "").split(/[,;|\n]+/).forEach(function (p) {
      p = p.trim();
      if (p && !seen[p.toLowerCase()]) { seen[p.toLowerCase()] = 1; out.push(p); }
    });
    return out;
  }
  function parseSkills(v) {
    var groups = [], plain = [];
    String(v || "").split(/[\r\n]+/).forEach(function (line) {
      line = line.trim();
      if (!line) return;
      var i = line.indexOf(":");
      if (i > -1) {
        var its = items(line.slice(i + 1));
        if (its.length) groups.push({ category: line.slice(0, i).trim(), items: its });
      } else plain = plain.concat(items(line));
    });
    if (plain.length) groups.push({ category: groups.length ? "Other Skills" : "", items: plain });
    return groups;
  }
  function t(v) { return String(v || "").trim(); }

  function normalize(d) {
    return {
      c: { name: t(d.name), email: t(d.email), phone: t(d.phone), location: t(d.location), linkedin: t(d.linkedin), github: t(d.github) },
      summary: t(d.summary),
      skills: parseSkills(d.skills),
      education: (d.education || []).filter(function (e) { return t(e.degree) || t(e.institution); }),
      experience: (d.experience || []).filter(function (e) { return t(e.role) || t(e.organization); })
        .map(function (e) { return { role: t(e.role), organization: t(e.organization), duration: t(e.duration), points: lines(e.description) }; }),
      projects: (d.projects || []).filter(function (e) { return t(e.name); })
        .map(function (e) { return { name: t(e.name), technologies: t(e.technologies), points: lines(e.description) }; }),
      certifications: (d.certifications || []).filter(function (e) { return t(e.name); }),
      achievements: lines(d.achievements),
      languages: items(d.languages),
    };
  }

  /* ---------- highlight (bold skills + percentages, like the PDF) ---------- */
  function reEsc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  function highlighter(skills, bold) {
    var words = [];
    skills.forEach(function (g) {
      g.items.forEach(function (it) {
        words.push(esc(it));
        var base = it.replace(/\s*\(.*?\)/, "").trim();
        if (base.length >= 2) words.push(esc(base));
      });
    });
    words = words.filter(function (w) { return w.length >= 2; })
      .sort(function (a, b) { return b.length - a.length; });
    var parts = [];
    if (bold && words.length) parts.push("(?<![\\w+#])(?:" + words.map(reEsc).join("|") + ")(?![\\w+#])");
    parts.push("\\d+(?:\\.\\d+)?\\s?%|\\d+(?:\\.\\d+)?\\s?/\\s?(?:10|4)(?!\\d)");
    var rx = new RegExp(parts.join("|"), "gi");
    return function (text) { return esc(text).replace(rx, function (m) { return "<b>" + m + "</b>"; }); };
  }

  /* ---------- render ---------- */
  function link(val, kind) {
    var h = esc(val);
    if (kind === "email") return '<a href="mailto:' + h + '">' + h + "</a>";
    return h;
  }

  function build(r, th) {
    var hl = highlighter(r.skills, th.bold_skills);
    var out = [];
    var contact = [];
    if (r.c.email) contact.push(link(r.c.email, "email"));
    ["phone", "location", "linkedin", "github"].forEach(function (k) { if (r.c[k]) contact.push(esc(r.c[k])); });

    out.push('<div class="s-name">' + esc(r.c.name || "Your Name") + "</div>");
    if (contact.length) out.push('<div class="s-contact">' + contact.join("&nbsp;&nbsp;|&nbsp;&nbsp;") + "</div>");
    if (th.header_rule) out.push('<div class="s-rule"></div>');

    function head(k) {
      var label = th.heading_case === "upper" ? LABELS[k].toUpperCase() : LABELS[k];
      out.push('<div class="s-h' + (th.heading_rule ? " rule" : "") + '">' + esc(label) + "</div>");
    }
    function bullets(points) {
      if (points.length) out.push("<ul>" + points.map(function (p) { return "<li>" + hl(p) + "</li>"; }).join("") + "</ul>");
    }
    th.order.forEach(function (k) {
      if (k === "summary" && r.summary) { head(k); out.push("<div>" + hl(r.summary) + "</div>"); }
      else if (k === "skills" && r.skills.length) {
        head(k);
        r.skills.forEach(function (g) {
          out.push("<div>" + (g.category ? "<b>" + esc(g.category) + ":</b> " : "") + esc(g.items.join(", ")) + "</div>");
        });
      } else if (k === "education" && r.education.length) {
        head(k);
        r.education.forEach(function (e) {
          var left = t(e.degree) ? "<b>" + esc(t(e.degree)) + "</b>" : "";
          if (t(e.institution)) left += (t(e.degree) ? ", " : "") + esc(t(e.institution));
          out.push('<div class="s-title"><span>' + left + '</span><span class="s-date">' + esc(t(e.duration)) + "</span></div>");
          if (t(e.score)) out.push('<div class="s-sub">' + hl(t(e.score)) + "</div>");
          out.push('<div class="s-gap"></div>');
        });
      } else if (k === "experience" && r.experience.length) {
        head(k);
        r.experience.forEach(function (e) {
          var left = e.role ? "<b>" + esc(e.role) + "</b>" : "";
          if (e.organization) left += (e.role ? " | " : "") + esc(e.organization);
          out.push('<div class="s-title"><span>' + left + '</span><span class="s-date">' + esc(e.duration) + "</span></div>");
          bullets(e.points);
          out.push('<div class="s-gap"></div>');
        });
      } else if (k === "projects" && r.projects.length) {
        head(k);
        r.projects.forEach(function (e) {
          var left = "<b>" + esc(e.name) + "</b>" + (e.technologies ? " | <i>" + esc(e.technologies) + "</i>" : "");
          out.push('<div class="s-title"><span>' + left + "</span></div>");
          bullets(e.points);
          out.push('<div class="s-gap"></div>');
        });
      } else if (k === "certifications" && r.certifications.length) {
        head(k);
        out.push("<ul>" + r.certifications.map(function (e) {
          return "<li><b>" + esc(t(e.name)) + "</b>" + (t(e.issuer) ? " \u2013 " + esc(t(e.issuer)) : "") + (t(e.year) ? " (" + esc(t(e.year)) + ")" : "") + "</li>";
        }).join("") + "</ul>");
      } else if (k === "achievements" && r.achievements.length) { head(k); bullets(r.achievements); }
      else if (k === "languages" && r.languages.length) { head(k); out.push("<div>" + esc(r.languages.join(", ")) + "</div>"); }
    });
    return out.join("");
  }

  var themes = [], sheet, wrap;

  function theme(key) {
    return themes.filter(function (x) { return x.key === key; })[0] || themes[0];
  }

  function fit() {
    if (!sheet || !wrap || !wrap.clientWidth) return;
    var scale = wrap.clientWidth / PAGE_W_PX;
    sheet.style.transform = "scale(" + scale + ")";
    wrap.style.height = Math.ceil(sheet.offsetHeight * scale) + "px";
  }

  function render(doc) {
    var th = theme(doc.template);
    if (!th || !sheet) return;
    var s = sheet.style;
    s.setProperty("--ff", FONTS[th.font] || FONTS.sans);
    s.setProperty("--fs", th.body_size + "pt");
    s.setProperty("--lh", String(th.leading / th.body_size));
    s.setProperty("--ns", th.name_size + "pt");
    s.setProperty("--hs", th.head_size + "pt");
    s.setProperty("--na", th.name_align);
    s.setProperty("--ca", th.contact_align);
    s.setProperty("--accent", th.accent);
    s.setProperty("--ink-c", th.text);
    s.setProperty("--muted-c", th.muted);
    s.setProperty("--mx", th.margin_x + "pt");
    s.setProperty("--mt", th.margin_top + "pt");
    s.setProperty("--mb", th.margin_bottom + "pt");
    s.setProperty("--sg", th.section_gap + "pt");
    s.setProperty("--eg", th.entry_gap + "pt");
    sheet.innerHTML = build(normalize(doc), th);
    fit();
  }

  function init(list) {
    themes = list;
    sheet = document.getElementById("sheet");
    wrap = document.getElementById("sheetWrap");
    if (window.ResizeObserver) new ResizeObserver(fit).observe(wrap);
    else window.addEventListener("resize", fit);
  }

  RB.preview = { init: init, render: render, fit: fit, themes: function () { return themes; } };
})();
