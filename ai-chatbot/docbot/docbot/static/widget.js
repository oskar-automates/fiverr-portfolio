/*
 * docbot chat widget. Add one line to any website:
 *
 *   <script src="https://YOUR-BOT.onrender.com/widget.js" defer></script>
 *
 * Optional attributes: data-open="true" (start opened), data-bot-url="https://..."
 * (if the script is served from somewhere else). No cookies, no tracking, no
 * personal data is collected. Styles live in a Shadow DOM, so the site's CSS and
 * the widget's CSS never clash.
 */
(function () {
  "use strict";
  var script = document.currentScript;
  var base = (script && script.getAttribute("data-bot-url")) || (script ? new URL(script.src).origin : "");
  var startOpen = script && script.getAttribute("data-open") === "true";

  var host = document.createElement("div");
  host.id = "docbot-widget";
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: "open" });

  var css = [
    ":host{all:initial}",
    "*{box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}",
    ".launcher{position:fixed;right:20px;bottom:20px;width:60px;height:60px;border-radius:50%;border:0;cursor:pointer;background:var(--accent);color:#fff;box-shadow:0 6px 20px rgba(0,0,0,.25);display:flex;align-items:center;justify-content:center;z-index:2147483000}",
    ".launcher svg{width:28px;height:28px}",
    ".panel{position:fixed;right:20px;bottom:92px;width:380px;max-width:calc(100vw - 32px);height:560px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.25);display:none;flex-direction:column;overflow:hidden;z-index:2147483000;color:#1d2521}",
    ".panel.open{display:flex}",
    ".head{background:var(--accent);color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}",
    ".head .dot{width:10px;height:10px;border-radius:50%;background:#8ef0b5}",
    ".head .name{font-weight:600;font-size:15px;flex:1}",
    ".head .sub{font-size:12px;opacity:.85}",
    ".head button{background:transparent;border:0;color:#fff;font-size:22px;cursor:pointer;line-height:1}",
    ".log{flex:1;overflow-y:auto;padding:14px;background:#f5f7f6;display:flex;flex-direction:column;gap:10px}",
    ".msg{max-width:88%;padding:10px 12px;border-radius:14px;font-size:14px;line-height:1.45;white-space:pre-wrap;word-wrap:break-word}",
    ".bot{background:#fff;border:1px solid #e1e6e3;align-self:flex-start;border-bottom-left-radius:4px}",
    ".me{background:var(--accent);color:#fff;align-self:flex-end;border-bottom-right-radius:4px}",
    ".cite{display:inline-block;font-size:11px;font-weight:600;color:var(--accent);background:#e8f1ec;border-radius:4px;padding:0 4px;margin-left:2px;vertical-align:1px}",
    ".sources{margin-top:8px;border-top:1px solid #edf0ee;padding-top:6px;display:flex;flex-direction:column;gap:4px}",
    ".sources .label{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#6b7771}",
    "details{font-size:12px;color:#3c4a43}",
    "summary{cursor:pointer;list-style:none}",
    "summary::-webkit-details-marker{display:none}",
    "summary b{color:var(--accent)}",
    "details p{margin:4px 0 2px 0;padding:6px 8px;background:#f5f7f6;border-radius:6px;color:#4b5852}",
    ".handoff{display:inline-block;margin-top:8px;padding:6px 10px;border-radius:8px;border:1px solid var(--accent);color:var(--accent);text-decoration:none;font-size:13px;font-weight:600}",
    ".chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 10px;background:#f5f7f6}",
    ".chip{border:1px solid #cfd8d3;background:#fff;border-radius:999px;padding:6px 10px;font-size:12px;cursor:pointer;color:#1d2521}",
    ".chip:hover{border-color:var(--accent)}",
    "form{display:flex;gap:8px;padding:10px;border-top:1px solid #e1e6e3;background:#fff}",
    "input{flex:1;border:1px solid #cfd8d3;border-radius:10px;padding:10px 12px;font-size:14px;outline:none}",
    "input:focus{border-color:var(--accent)}",
    "form button{border:0;border-radius:10px;background:var(--accent);color:#fff;padding:0 14px;font-weight:600;cursor:pointer}",
    "form button:disabled{opacity:.5;cursor:default}",
    ".typing span{display:inline-block;width:6px;height:6px;margin:0 2px;border-radius:50%;background:#9aa7a0;animation:b 1s infinite}",
    ".typing span:nth-child(2){animation-delay:.15s}.typing span:nth-child(3){animation-delay:.3s}",
    "@keyframes b{0%,80%,100%{opacity:.3}40%{opacity:1}}",
    ".foot{font-size:10px;color:#8a958f;text-align:center;padding:0 0 6px;background:#fff}"
  ].join("");

  root.innerHTML =
    "<style>" + css + "</style>" +
    '<button class="launcher" aria-label="Open chat"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg></button>' +
    '<div class="panel" role="dialog" aria-label="Chat">' +
    '<div class="head"><span class="dot"></span><div style="flex:1"><div class="name">Assistant</div><div class="sub">Answers from our documents, with sources</div></div><button class="close" aria-label="Close">&times;</button></div>' +
    '<div class="log" aria-live="polite"></div>' +
    '<div class="chips"></div>' +
    '<form><input type="text" placeholder="Type your question..." aria-label="Your question" autocomplete="off"><button type="submit">Send</button></form>' +
    '<div class="foot">AI answers can be wrong. Check the source.</div>' +
    "</div>";

  var launcher = root.querySelector(".launcher");
  var panel = root.querySelector(".panel");
  var log = root.querySelector(".log");
  var chips = root.querySelector(".chips");
  var form = root.querySelector("form");
  var input = root.querySelector("input");
  var sendBtn = root.querySelector("form button");
  var cfg = { greeting: "Hi! Ask me a question.", suggestions: [], max_question_chars: 500 };

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function scroll() { log.scrollTop = log.scrollHeight; }

  function addText(node, text) {
    // Show [1], [2] citations as small badges; everything else as plain text (no HTML injection).
    var parts = String(text).split(/(\[\d+\])/);
    parts.forEach(function (p) {
      if (/^\[\d+\]$/.test(p)) node.appendChild(el("span", "cite", p.slice(1, -1)));
      else if (p) node.appendChild(document.createTextNode(p));
    });
  }

  function addBot(data) {
    var m = el("div", "msg bot");
    addText(m, data.text);
    if (data.status === "answered" && data.sources && data.sources.length) {
      var box = el("div", "sources");
      box.appendChild(el("div", "label", "Sources"));
      data.sources.forEach(function (s, i) {
        var d = el("details");
        var sum = el("summary");
        sum.appendChild(el("b", null, "[" + (i + 1) + "] "));
        sum.appendChild(document.createTextNode(s.label));
        d.appendChild(sum);
        d.appendChild(el("p", null, s.snippet));
        box.appendChild(d);
      });
      m.appendChild(box);
    }
    if ((data.status === "no_answer" || data.status === "handoff" || data.status === "error") && data.handoff_url) {
      var a = el("a", "handoff", data.handoff_label || "Talk to a person");
      a.href = data.handoff_url; a.target = "_blank"; a.rel = "noopener";
      m.appendChild(el("br"));
      m.appendChild(a);
    }
    log.appendChild(m);
    scroll();
  }

  function ask(q) {
    q = (q || "").trim();
    if (!q) return;
    chips.style.display = "none";
    log.appendChild(el("div", "msg me", q));
    var typing = el("div", "msg bot typing");
    typing.innerHTML = "<span></span><span></span><span></span>";
    log.appendChild(typing);
    scroll();
    sendBtn.disabled = true;
    fetch(base + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q })
    })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        typing.remove();
        if (!res.ok && res.body && res.body.detail) addBot({ status: "error", text: res.body.detail });
        else addBot(res.body);
      })
      .catch(function () {
        typing.remove();
        addBot({ status: "error", text: "Sorry, the assistant can't be reached right now. Please try again in a minute." });
      })
      .then(function () { sendBtn.disabled = false; input.focus(); });
  }

  function open() { panel.classList.add("open"); input.focus(); }
  launcher.addEventListener("click", function () { panel.classList.contains("open") ? panel.classList.remove("open") : open(); });
  root.querySelector(".close").addEventListener("click", function () { panel.classList.remove("open"); });
  form.addEventListener("submit", function (e) { e.preventDefault(); var q = input.value; input.value = ""; ask(q); });

  fetch(base + "/api/config").then(function (r) { return r.json(); }).then(function (c) {
    cfg = c;
    host.style.setProperty("--accent", c.accent_color || "#2f6f4f");
    root.querySelector(".name").textContent = c.bot_name || "Assistant";
    input.maxLength = c.max_question_chars || 500;
    addBot({ status: "greeting", text: c.greeting });
    (c.suggestions || []).forEach(function (s) {
      var b = el("button", "chip", s);
      b.type = "button";
      b.addEventListener("click", function () { ask(s); });
      chips.appendChild(b);
    });
    if (startOpen) open();
  }).catch(function () {
    host.style.setProperty("--accent", "#2f6f4f");
    addBot({ status: "greeting", text: cfg.greeting });
  });
})();
