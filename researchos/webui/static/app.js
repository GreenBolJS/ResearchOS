"use strict";

const SESSION_KEY = "researchos.web.session";
const EXAMPLE_QUESTIONS = [
  "What are the main approaches to retrieval-augmented generation?",
  "How do graph neural networks address over-smoothing?",
  "Compare sparse and dense retrieval for open-domain question answering.",
  "What limits long-context language models?"
];

const VERDICT_LABELS = {
  SUPPORTED: "Supported",
  PARTIAL: "Partly supported",
  UNVERIFIED: "Could not verify",
  UNSUPPORTED: "Not supported",
  UNCHECKED: "Not checked"
};

const state = {
  sessionId: null,
  session: null,
  health: null,
  busy: false,
  timer: null,
  startedAt: 0
};

const els = {
  health: document.getElementById("health"),
  model: document.getElementById("model"),
  newSession: document.getElementById("new-session"),
  conversation: document.getElementById("conversation"),
  error: document.getElementById("error"),
  working: document.getElementById("working"),
  workingText: document.getElementById("working-text"),
  workingTime: document.getElementById("working-time"),
  composer: document.getElementById("composer"),
  message: document.getElementById("message"),
  send: document.getElementById("send"),
  fullTextOption: document.getElementById("full-text-option"),
  fullText: document.getElementById("full-text"),
  showEvidence: document.getElementById("show-evidence"),
  composerHint: document.getElementById("composer-hint"),
  sources: document.getElementById("sources"),
  sourceCount: document.getElementById("source-count"),
  plan: document.getElementById("plan"),
  queries: document.getElementById("queries")
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function safeUrl(value) {
  try {
    const url = new URL(value, window.location.origin);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch (_error) {
    return null;
  }
}

function setPaperLink(anchor, url) {
  const safe = safeUrl(url);
  if (!safe) {
    anchor.removeAttribute("href");
    return;
  }
  anchor.href = safe;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
}

async function request(path, options = {}) {
  const response = await fetch(path, options);
  let data = {};
  try {
    data = await response.json();
  } catch (_error) {
    data = {};
  }
  if (!response.ok) {
    const error = new Error(data.error || `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function messageLabel(name) {
  const label = el("p", "message-label");
  label.append(el("span", "", name), el("span", "rule"));
  return label;
}

function appendCitations(container, text, cited) {
  const pattern = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > cursor) {
      container.append(document.createTextNode(text.slice(cursor, match.index)));
    }
    const sup = el("sup");
    const numbers = match[1]
      .split(",")
      .map((part) => Number.parseInt(part.trim(), 10))
      .filter((number) => Number.isInteger(number) && number > 0);
    numbers.forEach((number, index) => {
      if (index) sup.append(document.createTextNode(", "));
      const paper = cited[number - 1];
      if (!paper) {
        sup.append(document.createTextNode(String(number)));
        return;
      }
      const link = el("a", "citation", number);
      setPaperLink(link, paper.url);
      link.title = paper.title;
      sup.append(link);
    });
    container.append(sup);
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) {
    container.append(document.createTextNode(text.slice(cursor)));
  }
}

function renderAnswer(container, answer, cited) {
  const lines = String(answer || "").split("\n");
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (!line.trim()) continue;
    const trimmed = line.trimStart();
    let className = "answer-line";
    if (/^\d+[.)]\s/.test(trimmed)) className += " numbered";
    if (trimmed.startsWith("evidence [")) className += " evidence-line";
    if (trimmed.startsWith("rejected [")) className += " evidence-line rejected-line";
    const paragraph = el("p", className);
    appendCitations(paragraph, line, cited);
    container.append(paragraph);
  }
}

function authorLine(authors) {
  const names = Array.isArray(authors) ? authors : [];
  if (!names.length) return "Unknown authors";
  const shown = names.slice(0, 3).join(", ");
  return names.length > 3 ? `${shown} et al.` : shown;
}

function renderCitedSources(cited) {
  const section = el("section", "turn-sources");
  section.append(el("h4", "", "Sources in this answer"));
  const list = el("ol", "cited-list");
  cited.forEach((paper, index) => {
    const item = el("li", "cited-item");
    item.append(el("span", "cited-number", index + 1));
    const body = el("div");
    const title = el("a", "cited-title", paper.title);
    setPaperLink(title, paper.url);
    body.append(title);
    body.append(el("span", "cited-authors", authorLine(paper.authors)));
    item.append(body);
    list.append(item);
  });
  section.append(list);
  return section;
}

function quoteRow(sourceNumber, quote, kind, cited) {
  const item = el("li", `quote ${kind}`);
  item.append(el("span", "quote-kind", kind === "rejected" ? "Rejected" : "Verified"));
  const source = el("a", "quote-source", `[${sourceNumber}]`);
  const paper = Array.isArray(cited) ? cited[sourceNumber - 1] : null;
  if (paper) {
    setPaperLink(source, paper.url);
    source.title = paper.title;
  }
  item.append(source);
  item.append(el("span", "quote-text", `“${quote}”`));
  return item;
}

function renderCheckDetail(turn) {
  const claims = Array.isArray(turn.claims) ? turn.claims : [];
  const unchecked = Array.isArray(turn.unchecked_claims) ? turn.unchecked_claims : [];
  if (!claims.length && !unchecked.length) return null;

  const verdicts = turn.verdicts && typeof turn.verdicts === "object" ? turn.verdicts : {};
  const cited = Array.isArray(turn.cited) ? turn.cited : [];
  const details = el("details", "check-detail");
  const summary = el("summary", "check-summary");
  const label = claims.length === 0
    ? "No cited claims"
    : claims.length === 1
      ? "1 cited claim"
      : `${claims.length} cited claims`;
  summary.append(el("span", "", `Claim-level citation check · ${label}`));
  if (unchecked.length) {
    summary.append(el("span", "check-warning", `${unchecked.length} unchecked`));
  }
  details.append(summary);

  const list = el("ol", "check-list");
  claims.forEach((claim, index) => {
    const result = verdicts[String(index + 1)] || null;
    const verdict = String((result && result.verdict) || "UNCHECKED").toUpperCase();
    const item = el("li", "check-item");

    const head = el("div", "check-head");
    head.append(
      el("span", `verdict verdict-${verdict.toLowerCase()}`, VERDICT_LABELS[verdict] || verdict)
    );
    if (result && result.reason) head.append(el("span", "check-reason", result.reason));
    item.append(head);

    const claimText = el("p", "check-claim");
    appendCitations(claimText, claim, cited);
    item.append(claimText);

    const quotes = el("ul", "quote-list");
    if (result && Array.isArray(result.evidence)) {
      for (const entry of result.evidence) {
        quotes.append(quoteRow(entry.source, entry.quote, "verified", cited));
      }
    }
    if (result && Array.isArray(result.rejected)) {
      for (const entry of result.rejected) {
        quotes.append(quoteRow(entry.source, entry.quote, "rejected", cited));
      }
    }
    if (quotes.childElementCount) item.append(quotes);
    list.append(item);
  });
  details.append(list);

  const shown = new Set(claims.map((claim) => String(claim).trim()));
  const missing = unchecked.filter(
    (entry) => entry && !shown.has(String(entry.claim || "").trim())
  );
  if (missing.length) {
    const note = el("section", "check-unchecked");
    note.append(el("p", "check-unchecked-title", "The checker returned no result for:"));
    const extra = el("ul", "quote-list");
    for (const entry of missing) {
      const item = el("li", "check-item");
      item.append(el("p", "check-claim", entry.claim));
      extra.append(item);
    }
    note.append(extra);
    details.append(note);
  }
  return details;
}

function renderTurn(turn) {
  const article = el("article", "turn");

  const user = el("div", "message user");
  user.append(messageLabel("You"));
  const userBody = el("div", "message-body");
  userBody.append(el("p", "", turn.question));
  user.append(userBody);
  article.append(user);

  const assistant = el("div", "message assistant");
  assistant.append(messageLabel("ResearchOS"));
  const assistantBody = el("div", "message-body");
  const cited = Array.isArray(turn.cited) ? turn.cited : [];
  renderAnswer(assistantBody, turn.answer, cited);
  assistant.append(assistantBody);

  const meta = el("div", "turn-meta");
  if (turn.verdict_summary) {
    const note = el("span", "status-note", turn.verdict_summary);
    if (/partial|unverified|unsupported|unchecked/.test(turn.verdict_summary)) {
      note.classList.add("warn");
    }
    meta.append(note);
  }
  if (!cited.length) meta.append(el("span", "", "No cited sources in this answer"));
  assistant.append(meta);

  const checkDetail = renderCheckDetail(turn);
  if (checkDetail) assistant.append(checkDetail);

  if (cited.length) assistant.append(renderCitedSources(cited));
  article.append(assistant);
  return article;
}

function renderEmpty() {
  const wrapper = el("div", "empty-state");
  wrapper.append(el("p", "eyebrow", "Start a conversation"));
  wrapper.append(el("h2", "", "Ask a question. Then follow up."));
  wrapper.append(
    el(
      "p",
      "",
      "ResearchOS searches arXiv, reads the abstracts, answers with numbered citations, and checks the quoted evidence against each source. Follow-ups reuse the papers already loaded."
    )
  );

  const examples = el("div", "examples");
  for (const question of EXAMPLE_QUESTIONS) {
    const button = el("button", "example", question);
    button.type = "button";
    button.addEventListener("click", () => {
      els.message.value = question;
      els.message.focus();
      resizeComposer();
    });
    examples.append(button);
  }
  wrapper.append(examples);
  els.conversation.append(wrapper);
}

function renderSourceCard(paper, index) {
  const card = el("article", "source-card");
  card.append(el("span", "source-number", index + 1));
  const body = el("div");
  const title = el("a", "source-title", paper.title);
  setPaperLink(title, paper.url);
  body.append(title);
  body.append(el("p", "source-authors", authorLine(paper.authors)));
  if (paper.abstract) body.append(el("p", "source-abstract", paper.abstract));
  card.append(body);
  return card;
}

function renderRail() {
  const session = state.session;
  const papers = session && Array.isArray(session.papers) ? session.papers : [];
  els.sources.replaceChildren();
  els.sourceCount.textContent = String(papers.length);

  if (!papers.length) {
    els.sources.append(
      el("p", "empty-note", "Sources will appear here after the first answer.")
    );
  } else {
    papers.forEach((paper, index) => {
      els.sources.append(renderSourceCard(paper, index));
    });
  }

  const queries = session && Array.isArray(session.queries) ? session.queries : [];
  els.plan.hidden = !queries.length;
  els.queries.replaceChildren();
  for (const query of queries) els.queries.append(el("li", "", query));
}

function render() {
  els.conversation.replaceChildren();
  if (!state.session) {
    renderEmpty();
  } else {
    const turns = Array.isArray(state.session.turns) ? state.session.turns : [];
    for (const turn of turns) els.conversation.append(renderTurn(turn));
  }
  renderRail();
  updateComposer();
}

function updateComposer() {
  const hasSession = Boolean(state.session);
  els.fullTextOption.hidden = hasSession;
  els.fullText.disabled = hasSession;
  els.message.placeholder = hasSession
    ? "Ask a follow-up using these sources…"
    : "Ask a research question…";
  els.composerHint.textContent = hasSession
    ? "Follow-ups reuse the sources above. Start a new conversation to search again."
    : "The first question searches arXiv; follow-ups reuse those sources.";
  els.send.textContent = hasSession ? "Send" : "Ask";
  const ready = Boolean(state.health && state.health.groq_configured);
  els.send.disabled = state.busy || !ready;
  els.message.disabled = state.busy;
  els.newSession.disabled = state.busy;
}

function updateTimer() {
  const seconds = Math.max(0, Math.floor((Date.now() - state.startedAt) / 1000));
  els.workingTime.textContent = `${seconds}s`;
}

function setBusy(busy, text) {
  state.busy = busy;
  els.working.hidden = !busy;
  if (busy) {
    els.workingText.textContent = text;
    state.startedAt = Date.now();
    updateTimer();
    state.timer = window.setInterval(updateTimer, 1000);
  } else if (state.timer) {
    window.clearInterval(state.timer);
    state.timer = null;
  }
  updateComposer();
}

function showError(message) {
  els.error.textContent = message;
  els.error.hidden = false;
}

function hideError() {
  els.error.hidden = true;
  els.error.textContent = "";
}

function scrollToLatest() {
  window.requestAnimationFrame(() => {
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "smooth" });
  });
}

function resizeComposer() {
  els.message.style.height = "auto";
  els.message.style.height = `${Math.min(els.message.scrollHeight, 220)}px`;
}

function clearSession() {
  if (state.sessionId) {
    fetch(`/api/sessions/${encodeURIComponent(state.sessionId)}`, {
      method: "DELETE"
    }).catch(() => {});
  }
  state.sessionId = null;
  state.session = null;
  window.sessionStorage.removeItem(SESSION_KEY);
  hideError();
  render();
  els.message.value = "";
  resizeComposer();
  els.message.focus();
}

function expireSession() {
  state.sessionId = null;
  state.session = null;
  window.sessionStorage.removeItem(SESSION_KEY);
  render();
  resizeComposer();
}

async function createConversation(question) {
  setBusy(true, "Planning searches, retrieving papers, and checking citations…");
  hideError();
  try {
    const data = await request("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        full_text: els.fullText.checked,
        show_evidence: els.showEvidence.checked
      })
    });
    state.session = data.session;
    state.sessionId = data.session.id;
    window.sessionStorage.setItem(SESSION_KEY, state.sessionId);
    els.message.value = "";
    resizeComposer();
    render();
    scrollToLatest();
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
  }
}

async function continueConversation(message) {
  setBusy(true, "Answering from the loaded sources and checking citations…");
  hideError();
  try {
    const data = await request(
      `/api/sessions/${encodeURIComponent(state.sessionId)}/messages`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          show_evidence: els.showEvidence.checked
        })
      }
    );
    state.session = data.session;
    els.message.value = "";
    resizeComposer();
    render();
    scrollToLatest();
  } catch (error) {
    if (error.status === 404) {
      expireSession();
      showError(
        "That conversation expired on the server. Ask your question again to start a new one."
      );
    } else {
      showError(error.message);
    }
  } finally {
    setBusy(false);
  }
}

async function loadHealth() {
  try {
    const health = await request("/api/health");
    state.health = health;
    const configured = Boolean(health.groq_configured);
    els.health.textContent = configured ? "Groq ready" : "Groq not configured";
    els.health.classList.toggle("warn", !configured);
    els.model.textContent = health.model ? `Model: ${health.model}` : "";
    if (!configured) {
      showError(
        "Set GROQ_API_KEY and GROQ_MODEL in .env, then restart the web server."
      );
    }
  } catch (_error) {
    state.health = null;
    els.health.textContent = "Server unavailable";
    els.health.classList.add("warn");
    showError("Could not reach the local ResearchOS server.");
  }
  updateComposer();
}

async function restoreConversation() {
  const sessionId = window.sessionStorage.getItem(SESSION_KEY);
  if (!sessionId) return;
  try {
    const data = await request(`/api/sessions/${encodeURIComponent(sessionId)}`);
    state.sessionId = sessionId;
    state.session = data.session;
  } catch (_error) {
    window.sessionStorage.removeItem(SESSION_KEY);
  }
}

function bindEvents() {
  els.composer.addEventListener("submit", (event) => {
    event.preventDefault();
    if (state.busy) return;
    const message = els.message.value.trim();
    if (!message) return;
    if (!state.health || !state.health.groq_configured) {
      showError(
        "Set GROQ_API_KEY and GROQ_MODEL in .env, then restart the web server."
      );
      return;
    }
    if (state.sessionId) {
      continueConversation(message);
    } else {
      createConversation(message);
    }
  });

  els.message.addEventListener("input", resizeComposer);
  els.message.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      els.composer.requestSubmit();
    }
  });

  els.newSession.addEventListener("click", () => {
    if (!state.busy) clearSession();
  });
}

async function init() {
  bindEvents();
  await loadHealth();
  await restoreConversation();
  render();
  if (!state.session) {
    els.message.focus();
  } else {
    scrollToLatest();
  }
}

init();
