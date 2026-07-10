/**
 * Rig AI Agent — Frontend Application
 * Handles chat, PC build dashboard, and hardware comparison UI
 */

"use strict";

// ─── State ────────────────────────────────────────────────────
const State = {
  history:    [],          // [{role, content}]
  theme:      "dark",
  activePanel: "chat",
  isLoading:  false,
  lastBuild:  null,
  lastSearch: [],
};

// ─── DOM refs ─────────────────────────────────────────────────
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];

const DOM = {
  chatMessages:     $("#chatMessages"),
  chatInput:        $("#chatInput"),
  sendBtn:          $("#sendBtn"),
  themeToggle:      $("#themeToggle"),
  sidebar:          $(".sidebar"),
  hamburger:        $("#hamburger"),
  sidebarOverlay:   $(".sidebar-overlay"),
  navItems:         $$(".nav-item[data-panel]"),
  panels:           $$(".panel"),
  searchPanel:      $(".search-results-panel"),
  searchPanelList:  $("#searchResultsList"),
  // Build
  buildForm:        $("#buildForm"),
  buildResults:     $("#buildResults"),
  buildBudget:      $("#buildBudget"),
  buildUsage:       $("#buildUsage"),
  buildCountry:     $("#buildCountry"),
  buildCity:        $("#buildCity"),
  buildCurrency:    $("#buildCurrency"),
  buildComponentGrid: $("#buildComponentGrid"),
  buildAiNotes:     $("#buildAiNotes"),
  buildTotalAmount: $("#buildTotalAmount"),
  // Compare
  compareForm:      $("#compareForm"),
  compareResults:   $("#compareResults"),
  compareProductA:  $("#compareProductA"),
  compareProductB:  $("#compareProductB"),
  compareTableBody: $("#compareTableBody"),
  compareHeaderA:   $("#compareHeaderA"),
  compareHeaderB:   $("#compareHeaderB"),
  compareWinner:    $("#compareWinner"),
  // Status bar
  statusDot:        $("#statusDot"),
  statusText:       $("#statusText"),
  toastContainer:   $(".toast-container"),
};

// ─── Theme ────────────────────────────────────────────────────
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme === "light" ? "light" : "");
  if (DOM.themeToggle) DOM.themeToggle.textContent = theme === "light" ? "🌙" : "☀️";
  State.theme = theme;
  localStorage.setItem("rig-theme", theme);
}

function toggleTheme() {
  applyTheme(State.theme === "dark" ? "light" : "dark");
}

// ─── Navigation / panels ──────────────────────────────────────
function showPanel(name) {
  State.activePanel = name;
  DOM.panels.forEach(p => p.classList.toggle("active", p.dataset.panel === name));
  DOM.navItems.forEach(i => i.classList.toggle("active", i.dataset.panel === name));
  // Update topbar title
  const labels = {
    chat:    "💬 Chat",
    build:   "🖥️ PC Build Planner",
    compare: "⚡ Hardware Compare",
  };
  const subtitles = {
    chat:    "Ask anything about tech & PC building",
    build:   "Generate a custom build for your budget",
    compare: "Side-by-side technical comparison",
  };
  const tt = $("#topbarTitle");
  const ts = $("#topbarSubtitle");
  if (tt) tt.textContent = labels[name] || name;
  if (ts) ts.textContent = subtitles[name] || "";
}

// ─── Sidebar (mobile) ─────────────────────────────────────────
function openSidebar()  { DOM.sidebar.classList.add("open"); DOM.sidebarOverlay.classList.add("show"); }
function closeSidebar() { DOM.sidebar.classList.remove("open"); DOM.sidebarOverlay.classList.remove("show"); }

// ─── Toast notifications ──────────────────────────────────────
function toast(msg, type = "info", duration = 3500) {
  const icons = { success: "✅", error: "❌", info: "ℹ️" };
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${icons[type] || "ℹ️"}</span><span>${msg}</span>`;
  DOM.toastContainer.appendChild(el);
  setTimeout(() => el.remove(), duration);
}

// ─── Markdown → HTML (lightweight) ───────────────────────────
function md2html(text) {
  if (!text) return "";

  // ── Step 1: protect fenced code blocks before any escaping ──
  const codeBlocks = [];
  let s = text.replace(/```[\w]*\n?[\s\S]*?```/g, m => {
    codeBlocks.push(m);
    return `\x00CODE${codeBlocks.length - 1}\x00`;
  });

  // ── Step 2: escape HTML (except inside saved code blocks) ──
  s = s
    .replace(/&/g, "&amp;")
    .replace(/<(?!\x00)/g, "&lt;")
    .replace(/>/g, "&gt;");

  // ── Step 3: tables — process BEFORE link escaping so URLs in cells work ──
  s = s.replace(/^\|(.*)\|\s*\n\|[-| :]+\|\s*\n((?:\|.*\|\s*\n?)*)/gm, (_, header, body) => {
    const ths = header.split("|").filter(Boolean).map(c => `<th>${c.trim()}</th>`).join("");
    const rows = body.trim().split("\n").map(row => {
      const tds = row.split("|").filter(Boolean).map(cell => {
        cell = cell.trim();
        // linkify bare URLs inside table cells
        cell = cell.replace(/(https?:\/\/[^\s<>"]+)/g,
          u => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`);
        // markdown links inside table cells
        cell = cell.replace(/\[([^\]]+)\]\((https?:\/\/[^\)]+)\)/g,
          (_, label, url) => `<a href="${url}" target="_blank" rel="noopener">${label}</a>`);
        return `<td>${cell}</td>`;
      }).join("");
      return `<tr>${tds}</tr>`;
    }).join("");
    return `<table><thead><tr>${ths}</tr></thead><tbody>${rows}</tbody></table>`;
  });

  // ── Step 4: headings ──
  s = s.replace(/^### (.+)$/gm, "<h4>$1</h4>");
  s = s.replace(/^## (.+)$/gm,  "<h3>$1</h3>");
  s = s.replace(/^# (.+)$/gm,   "<h2>$1</h2>");

  // ── Step 5: inline formatting ──
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/\*(.+?)\*/g,     "<em>$1</em>");
  s = s.replace(/`([^`]+)`/g,     "<code>$1</code>");

  // ── Step 6: markdown links then bare URLs (outside tables already done) ──
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\)]+)\)/g,
    (_, label, url) => `<a href="${url}" target="_blank" rel="noopener">${label}</a>`);
  // bare URLs not already inside an href
  s = s.replace(/(?<!href=")(https?:\/\/[^\s<>"&]+)/g,
    u => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`);

  // ── Step 7: lists ──
  s = s.replace(/(?:^|\n)((?:[ \t]*[-*+] .+\n?)+)/gm, (_, block) => {
    const items = block.trim().split("\n").map(l => `<li>${l.replace(/^[ \t]*[-*+] /, "").trim()}</li>`).join("");
    return `<ul>${items}</ul>`;
  });
  s = s.replace(/(?:^|\n)((?:[ \t]*\d+\. .+\n?)+)/gm, (_, block) => {
    const items = block.trim().split("\n").map(l => `<li>${l.replace(/^[ \t]*\d+\. /, "").trim()}</li>`).join("");
    return `<ol>${items}</ol>`;
  });

  // ── Step 8: horizontal rule ──
  s = s.replace(/^---+$/gm, "<hr>");

  // ── Step 9: restore code blocks ──
  s = s.replace(/\x00CODE(\d+)\x00/g, (_, i) => {
    const raw = codeBlocks[+i];
    const m = raw.match(/```([\w]*)\n?([\s\S]*?)```/);
    if (!m) return `<pre><code>${raw}</code></pre>`;
    return `<pre><code class="lang-${m[1]}">${m[2].replace(/&/g,"&amp;").replace(/</g,"&lt;")}</code></pre>`;
  });

  // ── Step 10: paragraphs ──
  s = s.split(/\n{2,}/).map(para => {
    if (/^<(h[1-6]|ul|ol|pre|table|hr)/.test(para.trim())) return para;
    return `<p>${para.replace(/\n/g, "<br>")}</p>`;
  }).join("\n");

  return s;
}

// ─── Chat message rendering ───────────────────────────────────
function appendMessage({ role, content, modelUsed, sources, latencyMs }) {
  // Hide welcome splash
  const splash = $("#welcomeSplash");
  if (splash) splash.style.display = "none";

  const isUser = role === "user";
  const wrap = document.createElement("div");
  wrap.className = `message ${isUser ? "user" : "ai"}`;

  const avatar  = isUser ? "👤" : "🤖";
  const nameStr = isUser ? "You" : "Rig AI";
  const bubbleHtml = isUser ? escapeHtml(content) : md2html(content);

  let metaHtml = "";
  if (!isUser) {
    const modelBadge = modelUsed ? `<span class="model-badge">${modelUsed.split("/").pop()}</span>` : "";
    const latency    = latencyMs  ? `<span>${latencyMs}ms</span>` : "";
    // Only render source chips for results that have a real http(s) URL
    const validSources = (sources || []).filter(s => s.link && s.link.startsWith("http"));
    const srcChips = validSources.slice(0, 3).map(s =>
      `<a class="source-chip" href="${escapeHtml(s.link)}" target="_blank" rel="noopener" title="${escapeHtml(s.title || "")}">${escapeHtml(s.title || "Source")}</a>`
    ).join("");
    const srcWrap = srcChips ? `<div class="source-chips">${srcChips}</div>` : "";
    metaHtml = `<div class="msg-meta">${modelBadge}${latency}${srcWrap}</div>`;
  }

  wrap.innerHTML = `
    <div class="msg-avatar">${avatar}</div>
    <div class="msg-body">
      <div class="msg-name">${nameStr}</div>
      <div class="msg-bubble">${bubbleHtml}</div>
      ${metaHtml}
    </div>`;

  DOM.chatMessages.appendChild(wrap);
  scrollToBottom();
  return wrap;
}

function showTyping() {
  const wrap = document.createElement("div");
  wrap.className = "message ai";
  wrap.id = "typingIndicator";
  wrap.innerHTML = `
    <div class="msg-avatar">🤖</div>
    <div class="msg-body">
      <div class="msg-name">Rig AI</div>
      <div class="typing-indicator">
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
      </div>
    </div>`;
  DOM.chatMessages.appendChild(wrap);
  scrollToBottom();
}

function hideTyping() {
  const el = $("#typingIndicator");
  if (el) el.remove();
}

function scrollToBottom() {
  DOM.chatMessages.scrollTop = DOM.chatMessages.scrollHeight;
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
    .replace(/"/g,"&quot;").replace(/'/g,"&#39;");
}

// ─── Search results sidebar ───────────────────────────────────
function renderSearchResults(results) {
  // Only show results that have a real http(s) URL
  const valid = (results || []).filter(r => r.link && r.link.startsWith("http"));
  if (!valid.length) {
    DOM.searchPanel.classList.remove("show");
    return;
  }
  DOM.searchPanelList.innerHTML = valid.map(r => `
    <div class="search-result-item" onclick="window.open('${escapeHtml(r.link)}','_blank')">
      <div class="title">${escapeHtml(r.title || "Result")}</div>
      <div class="snippet">${escapeHtml(r.snippet || "")}</div>
    </div>`).join("");
  DOM.searchPanel.classList.add("show");
}

// ─── Send message ─────────────────────────────────────────────
async function sendMessage(text) {
  text = (text || DOM.chatInput.value).trim();
  if (!text || State.isLoading) return;

  DOM.chatInput.value = "";
  DOM.chatInput.style.height = "auto";
  State.isLoading = true;
  DOM.sendBtn.disabled = true;

  appendMessage({ role: "user", content: text });
  State.history.push({ role: "user", content: text });

  showTyping();

  try {
    const res = await fetch("/api/chat", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ message: text, history: State.history.slice(-16) }),
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    hideTyping();

    appendMessage({
      role:      "ai",
      content:   data.reply || "Sorry, I couldn't generate a response.",
      modelUsed: data.model_used,
      sources:   data.search_results || [],
      latencyMs: data.latency_ms,
    });

    State.history.push({ role: "assistant", content: data.reply || "" });
    renderSearchResults(data.search_results || []);

    // Auto-render build dashboard if build data returned
    if (data.build_data && data.build_data.length) {
      State.lastBuild = data;
      renderBuildCards(data.build_data, data.reply);
    }

  } catch (err) {
    hideTyping();
    appendMessage({ role: "ai", content: `❌ Error: ${err.message}` });
    toast("Failed to get response", "error");
  } finally {
    State.isLoading = false;
    DOM.sendBtn.disabled = false;
    DOM.chatInput.focus();
  }
}

// ─── Quick chips ──────────────────────────────────────────────
function handleChip(text) { sendMessage(text); }

// ─── PC Build Dashboard ───────────────────────────────────────
async function generateBuild() {
  const budget   = DOM.buildBudget.value.trim();
  const usage    = DOM.buildUsage.value.trim();
  const country  = DOM.buildCountry.value.trim();
  const city     = DOM.buildCity.value.trim();
  const currency = DOM.buildCurrency.value || "USD";

  if (!budget) { toast("Please enter your budget", "error"); return; }
  if (!usage)  { toast("Please describe your use case", "error"); return; }

  const btn = $("#buildSubmitBtn");
  btn.disabled = true;
  btn.innerHTML = `<span class="loading-spin">⟳</span> Building...`;

  try {
    const res = await fetch("/api/build", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ budget: `${currency} ${budget}`, usage, country, city }),
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    renderBuildCards(data.build_data || [], data.reply || "");
    DOM.buildResults.classList.add("show");
    DOM.buildResults.scrollIntoView({ behavior: "smooth" });
    toast("Build generated!", "success");

  } catch (err) {
    toast(`Build failed: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `🔧 Generate Build`;
  }
}

function renderBuildCards(components, rawText) {
  if (!components || !components.length) {
    // Fall back: show raw AI text in notes
    DOM.buildAiNotes.innerHTML = md2html(rawText || "No build data returned.");
    DOM.buildComponentGrid.innerHTML = "";
    DOM.buildResults.classList.add("show");
    return;
  }

  DOM.buildComponentGrid.innerHTML = components.map(c => `
    <div class="component-card">
      <div class="comp-type">${escapeHtml(c.component || "Part")}</div>
      <div class="comp-name">${escapeHtml(c.model || "—")}</div>
      <div class="comp-specs">${escapeHtml(c.specs || "")}</div>
      <div class="comp-footer">
        <div class="comp-price">${escapeHtml(c.price || "—")}</div>
        ${c.link ? `<a class="comp-link" href="${escapeHtml(c.link)}" target="_blank" rel="noopener">Buy ↗</a>` : ""}
      </div>
    </div>`).join("");

  DOM.buildAiNotes.innerHTML = md2html(rawText || "");

  // Compute rough total
  let total = 0;
  components.forEach(c => {
    const m = (c.price || "").match(/[\d,]+/);
    if (m) total += parseInt(m[0].replace(/,/g, ""), 10);
  });
  if (total > 0 && DOM.buildTotalAmount) {
    DOM.buildTotalAmount.textContent = `≈ ${total.toLocaleString()}`;
  }
}

// ─── Hardware Comparison ──────────────────────────────────────
async function runComparison() {
  const a = DOM.compareProductA.value.trim();
  const b = DOM.compareProductB.value.trim();
  if (!a || !b) { toast("Enter both products to compare", "error"); return; }

  const btn = $("#compareSubmitBtn");
  btn.disabled = true;
  btn.innerHTML = `<span class="loading-spin">⟳</span> Comparing...`;

  try {
    const res = await fetch("/api/compare", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ product_a: a, product_b: b }),
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    renderComparison(data.compare_data, data.reply || "", a, b);
    DOM.compareResults.classList.add("show");
    DOM.compareResults.scrollIntoView({ behavior: "smooth" });
    toast("Comparison ready!", "success");

  } catch (err) {
    toast(`Compare failed: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `⚡ Compare`;
  }
}

function renderComparison(compareData, rawText, a, b) {
  // Update header product names
  const nameA = (compareData && compareData.product_a) || a;
  const nameB = (compareData && compareData.product_b) || b;
  if (DOM.compareHeaderA) DOM.compareHeaderA.textContent = nameA;
  if (DOM.compareHeaderB) DOM.compareHeaderB.textContent = nameB;

  const specs = (compareData && compareData.specs) || [];

  if (specs.length) {
    DOM.compareTableBody.innerHTML = specs.map(row => `
      <div class="compare-spec-row">
        <div class="spec-label-cell">${escapeHtml(row.label || "")}</div>
        <div class="spec-value-cell">${escapeHtml(row.a || "—")}</div>
        <div class="spec-value-cell">${escapeHtml(row.b || "—")}</div>
      </div>`).join("");
  } else {
    // Fall back to showing AI text as spec rows
    DOM.compareTableBody.innerHTML = `
      <div class="compare-spec-row">
        <div class="spec-label-cell" style="grid-column:1/-1;color:var(--text-muted)">
          ${md2html(rawText || "No structured data. See chat for full comparison.")}
        </div>
      </div>`;
  }

  // Extract winner from raw text
  const winnerMatch = rawText.match(/winner[:\s]+([A-Za-z0-9 \-]+)/i);
  if (DOM.compareWinner && winnerMatch) {
    DOM.compareWinner.textContent = `🏆 Winner: ${winnerMatch[1].trim()}`;
    DOM.compareWinner.parentElement.style.display = "flex";
  } else if (DOM.compareWinner) {
    DOM.compareWinner.parentElement.style.display = "none";
  }
}

// ─── Health check ─────────────────────────────────────────────
async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const ok = data.api_key_set && data.project_id_set;
    if (DOM.statusDot) DOM.statusDot.className = `status-dot ${ok ? "green" : "red"}`;
    if (DOM.statusText) DOM.statusText.textContent = ok ? "Connected" : "Config needed";
  } catch {
    if (DOM.statusDot) DOM.statusDot.className = "status-dot red";
    if (DOM.statusText) DOM.statusText.textContent = "Offline";
  }
}

// ─── Auto-resize textarea ─────────────────────────────────────
function autoResize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 150) + "px";
}

// ─── New chat ─────────────────────────────────────────────────
function newChat() {
  State.history = [];
  DOM.chatMessages.innerHTML = `
    <div id="welcomeSplash" class="welcome-splash">
      <div class="splash-icon">🖥️</div>
      <h2>Welcome to Rig AI Agent</h2>
      <p>Your expert AI for PC building, hardware comparisons, and all things tech. Ask me anything!</p>
      <div class="quick-chips">
        <div class="chip" onclick="handleChip('Build me a gaming PC under ₹80,000 in Delhi')">🎮 Gaming PC ₹80k Delhi</div>
        <div class="chip" onclick="handleChip('Compare RTX 4060 Ti vs RX 7700 XT')">⚡ RTX 4060 Ti vs RX 7700 XT</div>
        <div class="chip" onclick="handleChip('Best laptop for video editing under $1500 in USA')">🎬 Video Editing Laptop $1500</div>
        <div class="chip" onclick="handleChip('What is DDR5 and should I upgrade?')">💡 What is DDR5?</div>
        <div class="chip" onclick="handleChip('Best gaming laptop under ₹1,20,000 in Mumbai with warranty support')">🖥️ Gaming Laptop Mumbai</div>
        <div class="chip" onclick="handleChip('AMD Ryzen 7 7800X3D vs Intel Core i7-14700K for gaming')">🔥 Ryzen 7800X3D vs i7-14700K</div>
      </div>
    </div>`;
  DOM.searchPanel.classList.remove("show");
}

// ─── Copy message ─────────────────────────────────────────────
DOM.chatMessages.addEventListener("dblclick", e => {
  const bubble = e.target.closest(".msg-bubble");
  if (!bubble) return;
  navigator.clipboard.writeText(bubble.innerText).then(() => toast("Copied!", "success"));
});

// ─── Init ─────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  // Theme
  const saved = localStorage.getItem("rig-theme") || "dark";
  applyTheme(saved);

  // Nav
  DOM.navItems.forEach(item => {
    item.addEventListener("click", () => {
      showPanel(item.dataset.panel);
      closeSidebar();
    });
  });

  showPanel("chat");

  // Theme toggle
  if (DOM.themeToggle) DOM.themeToggle.addEventListener("click", toggleTheme);

  // Hamburger
  if (DOM.hamburger) DOM.hamburger.addEventListener("click", openSidebar);
  if (DOM.sidebarOverlay) DOM.sidebarOverlay.addEventListener("click", closeSidebar);

  // Chat input
  DOM.chatInput.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
  DOM.chatInput.addEventListener("input", () => autoResize(DOM.chatInput));
  DOM.sendBtn.addEventListener("click", () => sendMessage());

  // Build form
  const buildSubmit = $("#buildSubmitBtn");
  if (buildSubmit) buildSubmit.addEventListener("click", generateBuild);

  // Compare form
  const compareSubmit = $("#compareSubmitBtn");
  if (compareSubmit) compareSubmit.addEventListener("click", runComparison);

  // New chat button
  const newChatBtn = $("#newChatBtn");
  if (newChatBtn) newChatBtn.addEventListener("click", newChat);

  // Health check
  checkHealth();
  setInterval(checkHealth, 30000);

  newChat();
});
