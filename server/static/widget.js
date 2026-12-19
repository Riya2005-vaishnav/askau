/*
 * AskAU chat widget (Part B, v1).
 * One file, no other files needed. Add to any page:
 *   <script src="https://YOUR-SERVER/widget.js"></script>
 * Optional settings (data attributes on the script tag):
 *   data-api="https://YOUR-SERVER/api/v1/chat"   (default: /api/v1/chat)
 *   data-color="#1e3a5f"                          (brand colour)
 *   data-position="right" or "left"
 *   data-title="AskAU"
 * Everything lives in a Shadow DOM, so the host page's CSS cannot break it
 * and the widget's CSS cannot leak into the page.
 */
(function () {
  "use strict";
  if (window.__askauLoaded) return;
  window.__askauLoaded = true;

  var script = document.currentScript;
  var ds = (script && script.dataset) || {};
  var CFG = {
    api: ds.api || "/api/v1/chat",
    color: /^#[0-9a-fA-F]{3,8}$/.test(ds.color || "") ? ds.color : "#1e3a5f",
    left: ds.position === "left",
    title: (ds.title || "AskAU").slice(0, 30),
  };

  // ---- content you can edit -------------------------------------------------
  var BADGES = {
    verified_from_source: "Verified from source",
    fee_record: "From fee record",
    extract_only: "Quoted from page",
    conflict: "Sources disagree",
  };
  var EXAMPLES = ["What is video KYC?", "Account kholne ke liye kya chahiye?", "What are the savings account charges?"];
  // Guided help: each button simply asks the engine one fixed question.
  var JOURNEYS = [
    { label: "Open a savings account", q: "What documents do I need to open a savings account?" },
    { label: "Find charges and fees", q: "Where can I find the latest schedule of charges?" },
    { label: "Lost or stolen card", q: "My card was lost or stolen. What should I do?" },
    { label: "Compare account types", q: "What are the different types of savings accounts?" },
  ];
  var TIMEOUT_MS = 120000; // the AI can take a while on a laptop

  // ---- session (one per browser tab; follow-up questions need it) ----------
  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "s" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  }
  var sessionId = null;
  try { sessionId = sessionStorage.getItem("askau_session"); } catch (e) {}
  if (!sessionId) {
    sessionId = newId();
    try { sessionStorage.setItem("askau_session", sessionId); } catch (e) {}
  }

  // ---- build the widget inside a shadow root --------------------------------
  var host = document.createElement("div");
  host.id = "askau-root";
  var root = host.attachShadow({ mode: "open" });
  var side = CFG.left ? "left" : "right";

  var CSS = "\n" +
    ":host{all:initial}\n" +
    "*{box-sizing:border-box}\n" +
    ".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}\n" +
    ".wrap{--c:" + CFG.color + ";--t:#0f766e;font:15px/1.45 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:#111827}\n" +
    "button{font:inherit;cursor:pointer}\n" +
    "button:focus-visible,input:focus-visible,select:focus-visible,a:focus-visible,.log:focus-visible{outline:3px solid #f59e0b;outline-offset:2px}\n" +
    ".launch{position:fixed;" + side + ":20px;bottom:20px;min-height:48px;padding:0 20px;border:0;border-radius:24px;background:var(--c);color:#fff;font-weight:600;box-shadow:0 4px 14px rgba(0,0,0,.25);z-index:2147483000}\n" +
    ".panel{position:fixed;" + side + ":20px;bottom:80px;width:380px;max-width:calc(100vw - 40px);height:580px;max-height:calc(100vh - 100px);display:flex;flex-direction:column;background:#fff;border:1px solid #d1d5db;border-radius:14px;box-shadow:0 10px 36px rgba(0,0,0,.22);overflow:hidden;z-index:2147483000}\n" +
    ".panel[hidden]{display:none}\n" +
    "header{display:flex;align-items:center;gap:8px;padding:12px 12px 12px 16px;background:var(--c);color:#fff}\n" +
    "header .ttl{flex:1;min-width:0;font-weight:700;font-size:16px}\n" +
    "header small{display:block;font-weight:400;font-size:12.5px;opacity:.9}\n" +
    ".hbtn{min-height:36px;padding:0 10px;border:1px solid rgba(255,255,255,.6);border-radius:8px;background:transparent;color:#fff;font-size:13px}\n" +
    ".hbtn.x{font-size:20px;line-height:1;padding:0 12px}\n" +
    ".log{flex:1;overflow-y:auto;padding:14px;background:#f3f4f6}\n" +
    ".msg{margin:0 0 10px;padding:10px 12px;border-radius:12px;max-width:92%;white-space:pre-wrap;overflow-wrap:anywhere}\n" +
    ".user{margin-left:auto;background:var(--c);color:#fff;border-bottom-right-radius:4px}\n" +
    ".bot{background:#fff;border:1px solid #e5e7eb;border-bottom-left-radius:4px}\n" +
    ".bot.not_found{border-left:4px solid #6b7280}\n" +
    ".bot.secure_channel{border-left:4px solid #2563eb;background:#eff6ff}\n" +
    ".bot.human_handoff{border-left:4px solid #dc2626;background:#fef2f2}\n" +
    ".bot.urgent{border:2px solid #dc2626}\n" +
    ".bot.blocked{border-left:4px solid #6b7280;background:#f9fafb}\n" +
    ".bot.error{border-left:4px solid #b91c1c;background:#fef2f2;color:#7f1d1d}\n" +
    ".warn{background:#fffbeb;border:1px solid #f59e0b;color:#78350f;border-radius:10px;padding:8px 10px;margin:0 0 10px;max-width:92%;font-size:13.5px}\n" +
    ".badge{display:inline-block;margin:0 6px 6px 0;padding:2px 8px;border-radius:10px;font-size:12px;font-weight:600;background:#ccfbf1;color:#115e59}\n" +
    ".badge.urgent{background:#dc2626;color:#fff}\n" +
    ".srcs{margin-top:8px;font-size:13px}\n" +
    ".srcs b{display:block;font-size:12px;color:#4b5563;margin-bottom:2px}\n" +
    ".srcs a{display:block;color:#1d4ed8;padding:3px 0;overflow-wrap:anywhere}\n" +
    ".chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 0}\n" +
    ".chip{min-height:36px;padding:4px 12px;border:1px solid var(--t);border-radius:18px;background:#fff;color:#115e59;font-size:13px;text-align:left}\n" +
    ".chip:hover{background:#f0fdfa}\n" +
    ".chip.j{border-color:var(--c);color:var(--c);font-weight:600}\n" +
    ".hint{margin:10px 0 4px;font-size:12.5px;font-weight:600;color:#4b5563}\n" +
    ".dots span{display:inline-block;width:7px;height:7px;margin-right:4px;border-radius:50%;background:#6b7280;animation:b 1.2s infinite ease-in-out}\n" +
    ".dots span:nth-child(2){animation-delay:.2s}.dots span:nth-child(3){animation-delay:.4s}\n" +
    "@keyframes b{0%,80%,100%{opacity:.25;transform:scale(.8)}40%{opacity:1;transform:scale(1)}}\n" +
    "@media (prefers-reduced-motion:reduce){.dots span{animation:none;opacity:.6}}\n" +
    ".form{display:flex;gap:6px;padding:10px;border-top:1px solid #e5e7eb;background:#fff;align-items:center}\n" +
    ".in{flex:1;min-width:0;min-height:44px;padding:0 12px;border:1px solid #9ca3af;border-radius:10px;font:inherit;color:#111827}\n" +
    ".send{min-height:44px;padding:0 16px;border:0;border-radius:10px;background:var(--t);color:#fff;font-weight:600}\n" +
    ".send:disabled{opacity:.55;cursor:not-allowed}\n" +
    ".mic{width:44px;height:44px;border:1px solid #9ca3af;border-radius:10px;background:#fff;color:#111827;display:flex;align-items:center;justify-content:center}\n" +
    ".mic.on{background:#dc2626;border-color:#dc2626;color:#fff}\n" +
    ".vl{min-height:44px;min-width:68px;border:1px solid #9ca3af;border-radius:10px;background:#fff;font:inherit;padding:0 8px}\n" +
    ".status{min-height:18px;padding:0 12px 4px;font-size:12.5px;color:#4b5563;background:#fff}\n" +
    "footer{padding:2px 12px 10px;font-size:12px;color:#4b5563;background:#fff}\n" +
    "[hidden]{display:none!important}\n" +
    "@media (max-width:480px){.panel{inset:0;width:100%;max-width:none;height:100%;max-height:none;border-radius:0;border:0}.launch{" + side + ":14px;bottom:14px}}\n";

  var MIC = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4"/></svg>';

  root.innerHTML =
    "<style>" + CSS + "</style>" +
    '<div class="wrap">' +
    '<button class="launch" aria-expanded="false" aria-controls="panel">Ask AU</button>' +
    '<section class="panel" id="panel" role="dialog" aria-label="AskAU chat" hidden>' +
    '<header><div class="ttl"><span class="name"></span><small>Answers from AU Bank\'s official pages</small></div>' +
    '<button class="hbtn new" type="button">New chat</button>' +
    '<button class="hbtn x close" type="button" aria-label="Close chat">&times;</button></header>' +
    '<div class="log" role="log" aria-live="polite" tabindex="0"></div>' +
    '<div class="status" aria-live="polite"></div>' +
    '<form class="form" autocomplete="off">' +
    '<label class="sr" for="in">Your question</label>' +
    '<input class="in" id="in" maxlength="500" placeholder="Ask in English, Hindi or Hinglish" enterkeyhint="send">' +
    '<select class="vl" aria-label="Voice language"><option value="en-IN">EN</option><option value="hi-IN">हिं</option></select>' +
    '<button class="mic" type="button" aria-label="Speak your question" aria-pressed="false">' + MIC + "</button>" +
    '<button class="send" type="submit">Send</button>' +
    "</form>" +
    "<footer>General information, not personal advice. Never share your OTP, PIN, CVV or password.</footer>" +
    "</section></div>";
  root.querySelector(".name").textContent = CFG.title;

  var $ = function (s) { return root.querySelector(s); };
  var launch = $(".launch"), panel = $(".panel"), log = $(".log"), input = $(".in"),
      form = $(".form"), sendBtn = $(".send"), mic = $(".mic"), vlang = $(".vl"), status = $(".status");
  var busy = false;

  // ---- helpers (all server text goes in with textContent, never as HTML) ----
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function scrollDown() { log.scrollTop = log.scrollHeight; }
  function safeUrl(u) {
    try { var p = new URL(u, location.href); return (p.protocol === "https:" || p.protocol === "http:") ? p.href : null; }
    catch (e) { return null; }
  }
  function clearChips() {
    var old = log.querySelectorAll(".chips.followups");
    for (var i = 0; i < old.length; i++) old[i].remove();
  }
  function addChips(parent, items, cls, onPick) {
    var box = el("div", "chips " + (cls || ""));
    items.forEach(function (it) {
      var b = el("button", "chip " + (it.cls || ""), it.label);
      b.type = "button";
      b.onclick = function () { onPick(it.q || it.label); };
      box.appendChild(b);
    });
    parent.appendChild(box);
    return box;
  }

  function welcome() {
    log.textContent = "";
    var m = el("div", "msg bot", "Hi! I answer questions using AU Bank's official pages. Ask in English, Hindi or Hinglish, by typing or speaking.");
    log.appendChild(m);
    var h1 = el("p", "hint", "Try asking");
    log.appendChild(h1);
    addChips(log, EXAMPLES.map(function (q) { return { label: q }; }), "", send);
    var h2 = el("p", "hint", "Guided help");
    log.appendChild(h2);
    addChips(log, JOURNEYS.map(function (j) { return { label: j.label, q: j.q, cls: "j" }; }), "", send);
  }

  function render(r) {
    if (r.warning) log.appendChild(el("div", "warn", r.warning));
    var cls = "msg bot " + (r.status || "") + (r.intent === "urgent" ? " urgent" : "");
    var m = el("div", cls);
    if (r.intent === "urgent") m.appendChild(el("span", "badge urgent", "Urgent"));
    if (BADGES[r.badge]) m.appendChild(el("span", "badge", BADGES[r.badge]));
    m.appendChild(el("div", "", r.answer || ""));
    var srcs = (r.sources || []).filter(function (s) { return safeUrl(s.url); });
    if (srcs.length) {
      var box = el("div", "srcs");
      box.appendChild(el("b", "", "Sources"));
      srcs.forEach(function (s) {
        var a = el("a", "", s.title || s.url);
        a.href = safeUrl(s.url); a.target = "_blank"; a.rel = "noopener noreferrer";
        box.appendChild(a);
      });
      m.appendChild(box);
    }
    log.appendChild(m);
    if ((r.suggested_followups || []).length) {
      addChips(log, r.suggested_followups.map(function (q) { return { label: q }; }), "followups", send);
    }
  }
  function addError(text) { log.appendChild(el("div", "msg bot error", text)); }

  function setBusy(b) {
    busy = b; sendBtn.disabled = b; status.textContent = b ? "AskAU is searching official pages..." : "";
  }

  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    clearChips();
    log.appendChild(el("div", "msg user", text));
    var thinking = el("div", "msg bot");
    thinking.setAttribute("aria-label", "Searching");
    var d = el("span", "dots"); d.appendChild(el("span")); d.appendChild(el("span")); d.appendChild(el("span"));
    thinking.appendChild(d);
    log.appendChild(thinking);
    scrollDown(); setBusy(true);

    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, TIMEOUT_MS);
    fetch(CFG.api, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text }),
      signal: ctl.signal,
    }).then(function (res) {
      thinking.remove();
      if (res.status === 429) return addError("Too many messages. Please wait a minute and try again.");
      if (res.status === 422) return addError("Please send a shorter question (up to 500 characters).");
      if (!res.ok) return addError("Sorry, something went wrong. Please try again.");
      return res.json().then(render);
    }).catch(function () {
      thinking.remove();
      addError("Sorry, I could not reach the server. Please check your connection and try again.");
    }).then(function () {
      clearTimeout(timer); setBusy(false); scrollDown();
      if (!panel.hidden) input.focus();
    });
  }

  // ---- open / close / new chat ----------------------------------------------
  function openPanel(open) {
    panel.hidden = !open;
    launch.setAttribute("aria-expanded", String(open));
    if (open) { input.focus(); scrollDown(); } else { stopListening(); launch.focus(); }
  }
  launch.onclick = function () { openPanel(panel.hidden); };
  $(".close").onclick = function () { openPanel(false); };
  root.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) openPanel(false); });
  $(".new").onclick = function () {
    sessionId = newId();
    try { sessionStorage.setItem("askau_session", sessionId); } catch (e) {}
    welcome(); input.value = ""; status.textContent = ""; input.focus();
  };
  form.onsubmit = function (e) {
    e.preventDefault();
    var t = input.value; input.value = ""; send(t);
  };

  // ---- voice input (browser speech recognition; no audio is sent to AskAU) --
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var rec = null;
  function stopListening() {
    if (rec) { try { rec.stop(); } catch (e) {} }
    mic.classList.remove("on"); mic.setAttribute("aria-pressed", "false");
  }
  if (!SR) {
    mic.hidden = true; vlang.hidden = true;
  } else {
    mic.onclick = function () {
      if (mic.classList.contains("on")) return stopListening();
      rec = new SR();
      rec.lang = vlang.value; rec.interimResults = false; rec.maxAlternatives = 1;
      rec.onstart = function () {
        mic.classList.add("on"); mic.setAttribute("aria-pressed", "true");
        status.textContent = "Listening... speak your question.";
      };
      rec.onresult = function (ev) {
        var t = ev.results[0][0].transcript || "";
        input.value = t.trim().slice(0, 500); input.focus();
        status.textContent = "Check the text, then press Send.";
      };
      rec.onerror = function (ev) {
        status.textContent = ev.error === "not-allowed" ? "Microphone is blocked. Allow it in your browser, or type your question."
          : "I could not hear that. Please try again or type your question.";
      };
      rec.onend = function () { mic.classList.remove("on"); mic.setAttribute("aria-pressed", "false"); };
      try { rec.start(); } catch (e) { status.textContent = "Voice input could not start. Please type your question."; }
    };
  }

  welcome();
  // works whether the script tag is in <head> or at the end of <body>
  if (document.body) document.body.appendChild(host);
  else document.addEventListener("DOMContentLoaded", function () { document.body.appendChild(host); });
})();
