/* Shared helpers: namespace, fetch wrapper, toasts, small utilities. */
(function () {
  "use strict";
  var RB = (window.RB = window.RB || {});

  RB.debounce = function (fn, ms) {
    var t;
    return function () {
      var args = arguments, ctx = this;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(ctx, args); }, ms);
    };
  };

  RB.esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };

  /* JSON request helper. Throws Error(message) with a user-friendly message.
     opts: { method, body, timeout (ms), raw (return Response) } */
  RB.api = async function (path, opts) {
    opts = opts || {};
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, opts.timeout || 280000);
    try {
      var res = await fetch(path, {
        method: opts.method || (opts.body ? "POST" : "GET"),
        headers: opts.body ? { "Content-Type": "application/json" } : undefined,
        body: opts.body ? JSON.stringify(opts.body) : undefined,
        signal: controller.signal,
      });
      if (!res.ok) {
        var msg = "Something went wrong. Please try again.";
        try { var j = await res.json(); if (j && j.error) msg = j.error; } catch (e) { /* not JSON */ }
        throw new Error(msg);
      }
      return opts.raw ? res : await res.json();
    } catch (err) {
      if (err.name === "AbortError") throw new Error("This took too long. Check that Ollama is running, then try again.");
      if (err instanceof TypeError) throw new Error("Cannot reach the server. Is the Flask app still running?");
      throw err;
    } finally {
      clearTimeout(timer);
    }
  };

  /* Toasts: RB.toast(message, 'ok'|'err'|'warn'|'', {label, fn}) */
  RB.toast = function (message, kind, action) {
    var host = document.getElementById("toasts");
    if (!host) return;
    var el = document.createElement("div");
    el.className = "toast " + (kind || "");
    var span = document.createElement("span");
    span.textContent = message;
    el.appendChild(span);
    var remove = function () { if (el.parentNode) el.parentNode.removeChild(el); };
    if (action) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = action.label;
      b.addEventListener("click", function () { action.fn(); remove(); });
      el.appendChild(b);
    }
    host.appendChild(el);
    while (host.children.length > 4) host.removeChild(host.firstChild);
    setTimeout(remove, kind === "err" || kind === "warn" ? 9000 : 6000);
  };

  RB.setLoading = function (btn, on) {
    if (!btn) return;
    btn.classList.toggle("loading", on);
    btn.disabled = on;
    btn.setAttribute("aria-busy", String(on));
  };
})();
