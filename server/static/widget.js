// AskAU chat widget (starter). Add to any page: <script src="/widget.js"></script>
(function () {
  const API = "/api/v1/chat";
  const BADGES = { verified_from_source: "Verified from source", fee_record: "From fee record",
                   extract_only: "Quoted from page", conflict: "Sources disagree" };
  let sessionId = sessionStorage.getItem("askau_session");
  if (!sessionId) {
    sessionId = crypto.randomUUID();
    sessionStorage.setItem("askau_session", sessionId);
  }

  const box = document.createElement("div");
  box.innerHTML = `
    <button id="au-open" aria-label="Open AskAU chat">Ask AU</button>
    <section id="au-panel" hidden role="dialog" aria-label="AskAU chat">
      <header>AskAU <small>Answers from AU Bank's official pages</small></header>
      <div id="au-log" aria-live="polite"></div>
      <form id="au-form">
        <input id="au-in" maxlength="500" autocomplete="off"
               placeholder="Ask in English, Hindi or Hinglish">
        <button>Send</button>
      </form>
      <footer>Never share your OTP, PIN, CVV or password.</footer>
    </section>`;
  document.body.appendChild(box);
  const $ = (id) => document.getElementById(id);
  $("au-open").onclick = () => {
    $("au-panel").hidden = !$("au-panel").hidden;
    $("au-in").focus();
  };

  function add(cls, text) {            // textContent only: never insert server text as HTML
    const el = document.createElement("div");
    el.className = "au-msg " + cls; el.textContent = text;
    $("au-log").appendChild(el); $("au-log").scrollTop = 1e9; return el;
  }

  function render(r) {
    if (r.warning) add("au-warning", r.warning);
    const el = add("au-bot au-" + r.status, r.answer);
    if (BADGES[r.badge]) { const b = document.createElement("span"); b.className = "au-badge";
      b.textContent = BADGES[r.badge]; el.prepend(b); }
    for (const s of r.sources || []) {
      const a = document.createElement("a");
      a.href = s.url; a.target = "_blank"; a.rel = "noopener";
      a.textContent = s.title; a.className = "au-source"; el.appendChild(a);
    }
    for (const q of r.suggested_followups || []) {
      const c = document.createElement("button"); c.type = "button"; c.className = "au-chip";
      c.textContent = q; c.onclick = () => send(q); el.appendChild(c);
    }
  }

  async function send(text) {
    add("au-user", text);
    const thinking = add("au-thinking", "Searching AU's official pages...");
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: text }),
        signal: AbortSignal.timeout(120000),   // AI answers can take up to a minute on a laptop
      });
      thinking.remove();
      if (res.status === 429) {
        return add("au-bot au-error", "Too many messages. Please wait a minute.");
      }
      render(await res.json());
    } catch (e) {
      thinking.remove();
      add("au-bot au-error", "Sorry, something went wrong. Please try again.");
    }
  }

  $("au-form").onsubmit = (e) => {
    e.preventDefault(); const t = $("au-in").value.trim();
    if (t) { $("au-in").value = ""; send(t); }
  };
})();
