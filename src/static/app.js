const STORAGE_KEY = "serviq_thread_id";

const state = {
  threadId: localStorage.getItem(STORAGE_KEY) || createThreadId(),
  busy: false,
  pendingApproval: null,
};

const els = {
  healthPill: document.getElementById("health-pill"),
  healthText: document.getElementById("health-text"),
  threadDisplay: document.getElementById("thread-id-display"),
  newChatBtn: document.getElementById("new-chat-btn"),
  chatMessages: document.getElementById("chat-messages"),
  welcomeState: document.getElementById("welcome-state"),
  approvalSlot: document.getElementById("approval-slot"),
  errorBanner: document.getElementById("error-banner"),
  errorText: document.getElementById("error-text"),
  errorClose: document.getElementById("error-close"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  charCount: document.getElementById("char-count"),
  sendBtn: document.getElementById("send-btn"),
  ordersList: document.getElementById("orders-list"),
  memoryMeta: document.getElementById("memory-meta"),
  factsList: document.getElementById("facts-list"),
  refundsList: document.getElementById("refunds-list"),
  eventsList: document.getElementById("events-list"),
  policiesList: document.getElementById("policies-list"),
};

function createThreadId() {
  const id = crypto.randomUUID ? crypto.randomUUID() : `thread-${Date.now()}`;
  localStorage.setItem(STORAGE_KEY, id);
  return id;
}

function updateThreadDisplay() {
  els.threadDisplay.textContent = state.threadId.slice(0, 8);
  els.threadDisplay.title = state.threadId;
}

function showError(message) {
  els.errorText.textContent = message;
  els.errorBanner.hidden = false;
}

function clearError() {
  els.errorBanner.hidden = true;
  els.errorText.textContent = "";
}

function setBusy(isBusy) {
  state.busy = isBusy;
  els.sendBtn.disabled = isBusy || Boolean(state.pendingApproval);
  els.chatInput.disabled = isBusy || Boolean(state.pendingApproval);
  els.sendBtn.querySelector(".send-label").textContent = isBusy ? "Thinking..." : "Send";
}

function appendMessage(role, content, isTyping = false) {
  els.welcomeState.hidden = true;

  const row = document.createElement("div");
  row.className = `msg-row ${role}`;

  const label = document.createElement("span");
  label.className = "msg-role";
  label.textContent = role === "user" ? "You" : "Serviq";

  const bubble = document.createElement("div");
  bubble.className = isTyping ? "msg-bubble typing-bubble" : "msg-bubble";
  bubble.textContent = content;

  row.append(label, bubble);
  els.chatMessages.appendChild(row);
  els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
  return row;
}

function renderApproval(approval) {
  state.pendingApproval = approval;
  els.approvalSlot.replaceChildren();

  if (!approval) {
    els.approvalSlot.hidden = true;
    setBusy(false);
    return;
  }

  const card = document.createElement("div");
  card.className = "approval-card";

  const header = document.createElement("div");
  header.className = "approval-header";
  const title = document.createElement("span");
  title.className = "approval-title";
  title.textContent = "Human Approval Required";
  const badge = document.createElement("span");
  badge.className = "badge badge-amber";
  badge.textContent = "Pending Review";
  header.append(title, badge);

  const meta = document.createElement("div");
  meta.className = "approval-meta";
  const orderSpan = document.createElement("span");
  orderSpan.textContent = `Order: ${approval.order_id}`;
  const amountSpan = document.createElement("span");
  amountSpan.textContent = `Amount: $${Number(approval.amount || 0).toFixed(2)}`;
  meta.append(orderSpan, amountSpan);

  const reason = document.createElement("p");
  reason.className = "approval-reason";
  reason.textContent = approval.reason || "A human reviewer must approve this refund request.";

  const actions = document.createElement("div");
  actions.className = "approval-actions";

  const approveBtn = document.createElement("button");
  approveBtn.type = "button";
  approveBtn.className = "btn btn-approve";
  approveBtn.textContent = "Approve Refund";
  approveBtn.addEventListener("click", () => submitApproval(true));

  const rejectBtn = document.createElement("button");
  rejectBtn.type = "button";
  rejectBtn.className = "btn btn-reject";
  rejectBtn.textContent = "Reject";
  rejectBtn.addEventListener("click", () => submitApproval(false));

  actions.append(approveBtn, rejectBtn);
  card.append(header, meta, reason, actions);
  els.approvalSlot.appendChild(card);
  els.approvalSlot.hidden = false;
  setBusy(false);
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

async function loadHealth() {
  try {
    const data = await fetchJson("/api/health");
    els.healthPill.className = data.ok ? "status-pill status-ok" : "status-pill status-error";
    els.healthText.textContent = data.ok ? `Online · ${data.index}` : "Initializing";
  } catch {
    els.healthPill.className = "status-pill status-error";
    els.healthText.textContent = "Offline";
  }
}

async function loadHistory() {
  // Keep welcome card on empty threads; restore messages on reload
  for (const node of [...els.chatMessages.querySelectorAll(".msg-row")]) {
    node.remove();
  }
  try {
    const rows = await fetchJson(`/api/history/${encodeURIComponent(state.threadId)}`);
    if (!rows.length) {
      els.welcomeState.hidden = false;
      return;
    }
    els.welcomeState.hidden = true;
    for (const msg of rows) {
      appendMessage(msg.role === "user" ? "user" : "assistant", msg.content || "");
    }
  } catch {
    els.welcomeState.hidden = false;
  }
}

function statusBadgeClass(status, refunded) {
  if (refunded || status === "Refund approved" || status === "approved") return "badge badge-green";
  if (status === "Delayed" || status === "pending" || status === "needs_return_review") return "badge badge-amber";
  if (status === "Lost in transit" || status === "Cancelled" || status === "rejected") return "badge badge-red";
  return "badge badge-indigo";
}

async function loadOrders() {
  try {
    const data = await fetchJson("/api/orders");
    const orders = data.orders || [];
    els.ordersList.replaceChildren();
    if (!orders.length) {
      els.ordersList.appendChild(emptyNote("No orders found."));
      return;
    }
    for (const order of orders) {
      const card = document.createElement("div");
      card.className = "item-card clickable";
      card.addEventListener("click", () => {
        if (state.pendingApproval) return;
        els.chatInput.value = `What is the status of order ${order.id}?`;
        els.charCount.textContent = `${els.chatInput.value.length} / 2000`;
        els.chatInput.focus();
      });

      const top = document.createElement("div");
      top.className = "item-top";
      const idEl = document.createElement("span");
      idEl.className = "item-title";
      idEl.textContent = order.id;

      const badge = document.createElement("span");
      badge.className = statusBadgeClass(order.status, order.refunded);
      badge.textContent = order.status;
      top.append(idEl, badge);

      const sub = document.createElement("div");
      sub.className = "item-sub";
      const amt = order.amount != null ? `$${Number(order.amount).toFixed(2)}` : "—";
      sub.textContent = `Amount: ${amt} · Refunded: ${order.refunded ? "Yes" : "No"}`;

      card.append(top, sub);
      els.ordersList.appendChild(card);
    }
  } catch (err) {
    els.ordersList.replaceChildren(emptyNote(err.message));
  }
}

async function loadMemoryAndRefunds() {
  try {
    const [mem, refunds] = await Promise.all([
      fetchJson(`/api/memory/${encodeURIComponent(state.threadId)}`),
      fetchJson(`/api/refund-requests/${encodeURIComponent(state.threadId)}`),
    ]);

    els.memoryMeta.textContent = `Pinecone: ${mem.index} / ${mem.namespace}`;
    els.factsList.replaceChildren();
    const entries = Object.entries(mem.facts || {});
    if (!entries.length) {
      els.factsList.appendChild(emptyNote("No saved facts for this thread yet."));
    } else {
      for (const [k, v] of entries) {
        const card = document.createElement("div");
        card.className = "item-card";
        const top = document.createElement("div");
        top.className = "item-top";
        const keyEl = document.createElement("span");
        keyEl.className = "item-title";
        keyEl.textContent = k;
        top.appendChild(keyEl);

        const valEl = document.createElement("div");
        valEl.className = "item-sub";
        valEl.textContent = v;

        card.append(top, valEl);
        els.factsList.appendChild(card);
      }
    }

    els.refundsList.replaceChildren();
    if (!refunds.length) {
      els.refundsList.appendChild(emptyNote("No refund requests in this thread."));
    } else {
      for (const req of refunds) {
        const card = document.createElement("div");
        card.className = "item-card";
        const top = document.createElement("div");
        top.className = "item-top";
        const title = document.createElement("span");
        title.className = "item-title";
        title.textContent = `${req.order_id} · $${Number(req.amount).toFixed(2)}`;
        const badge = document.createElement("span");
        badge.className = statusBadgeClass(req.decision, req.decision === "approved");
        badge.textContent = req.decision;
        top.append(title, badge);
        card.appendChild(top);
        els.refundsList.appendChild(card);
      }
    }
  } catch (err) {
    els.factsList.replaceChildren(emptyNote(err.message));
  }
}

async function loadTrace() {
  try {
    const events = await fetchJson(`/api/events/${encodeURIComponent(state.threadId)}`);
    els.eventsList.replaceChildren();
    if (!events.length) {
      els.eventsList.appendChild(emptyNote("No workflow events recorded yet."));
      return;
    }
    for (const ev of [...events].reverse()) {
      const card = document.createElement("div");
      card.className = "item-card";
      const top = document.createElement("div");
      top.className = "item-top";

      const kind = document.createElement("span");
      kind.className = "item-title";
      kind.textContent = ev.kind;

      const time = document.createElement("span");
      time.className = "item-sub";
      time.textContent = ev.created_at ? new Date(ev.created_at).toLocaleTimeString() : "";

      top.append(kind, time);

      const detail = document.createElement("div");
      detail.className = "item-sub";
      detail.textContent = JSON.stringify(ev.detail);

      card.append(top, detail);
      els.eventsList.appendChild(card);
    }
  } catch (err) {
    els.eventsList.replaceChildren(emptyNote(err.message));
  }
}

async function loadPolicies() {
  try {
    const data = await fetchJson("/api/knowledge");
    const docs = data.documents || [];
    els.policiesList.replaceChildren();
    if (!docs.length) {
      els.policiesList.appendChild(emptyNote("No policy documents indexed."));
      return;
    }
    for (const doc of docs) {
      const card = document.createElement("div");
      card.className = "item-card clickable";
      card.addEventListener("click", () => {
        if (state.pendingApproval) return;
        els.chatInput.value = `Explain the ${doc.title.toLowerCase()} policy.`;
        els.charCount.textContent = `${els.chatInput.value.length} / 2000`;
        els.chatInput.focus();
      });

      const top = document.createElement("div");
      top.className = "item-top";
      const title = document.createElement("span");
      title.className = "item-title";
      title.textContent = doc.title;
      const badge = document.createElement("span");
      badge.className = "badge badge-indigo";
      badge.textContent = doc.id;
      top.append(title, badge);
      card.appendChild(top);
      els.policiesList.appendChild(card);
    }
  } catch (err) {
    els.policiesList.replaceChildren(emptyNote(err.message));
  }
}

function emptyNote(text) {
  const div = document.createElement("div");
  div.className = "empty-note";
  div.textContent = text;
  return div;
}

async function refreshInspector() {
  await Promise.all([loadOrders(), loadMemoryAndRefunds(), loadTrace()]);
}

async function sendMessage(question) {
  clearError();
  const trimmed = question.trim();
  if (!trimmed || state.busy) return;

  appendMessage("user", trimmed);
  els.chatInput.value = "";
  els.chatInput.style.height = "auto";
  els.charCount.textContent = "0 / 2000";

  const typingRow = appendMessage("assistant", "Working on your request...", true);
  setBusy(true);

  try {
    const res = await fetchJson("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: trimmed, thread_id: state.threadId }),
    });

    typingRow.remove();

    if (res.thread_id && res.thread_id !== state.threadId) {
      state.threadId = res.thread_id;
      localStorage.setItem(STORAGE_KEY, state.threadId);
      updateThreadDisplay();
    }

    if (res.status === "approval_required") {
      appendMessage("assistant", "This refund request requires human reviewer approval below.");
      renderApproval(res.approval);
    } else {
      renderApproval(null);
      appendMessage("assistant", res.answer || "Done.");
    }

    await refreshInspector();
  } catch (err) {
    typingRow.remove();
    showError(err.message);
    setBusy(false);
  }
}

async function submitApproval(approved) {
  clearError();
  for (const btn of els.approvalSlot.querySelectorAll("button")) {
    btn.disabled = true;
  }

  try {
    const res = await fetchJson("/api/approve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ thread_id: state.threadId, approved }),
    });
    renderApproval(null);
    appendMessage("assistant", res.answer || "Approval decision recorded.");
    await refreshInspector();
  } catch (err) {
    showError(err.message);
    for (const btn of els.approvalSlot.querySelectorAll("button")) {
      btn.disabled = false;
    }
  }
}

// Event Listeners
els.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(els.chatInput.value);
});

els.chatInput.addEventListener("input", () => {
  els.charCount.textContent = `${els.chatInput.value.length} / 2000`;
  els.chatInput.style.height = "auto";
  els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 140)}px`;
});

els.chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage(els.chatInput.value);
  }
});

els.newChatBtn.addEventListener("click", async () => {
  clearError();
  state.threadId = createThreadId();
  renderApproval(null);
  updateThreadDisplay();
  await Promise.all([loadHistory(), refreshInspector()]);
});

els.errorClose.addEventListener("click", clearError);

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => sendMessage(chip.dataset.prompt || ""));
}

for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => {
    for (const t of document.querySelectorAll(".tab")) {
      t.classList.remove("active");
      t.setAttribute("aria-selected", "false");
    }
    for (const pane of document.querySelectorAll(".tab-pane")) {
      pane.classList.remove("active");
    }
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    document.getElementById(`tab-${tab.dataset.tab}`).classList.add("active");
  });
}

for (const btn of document.querySelectorAll(".refresh-btn")) {
  btn.addEventListener("click", () => {
    const target = btn.dataset.refresh;
    if (target === "orders") loadOrders();
    else if (target === "memory") loadMemoryAndRefunds();
    else if (target === "trace") loadTrace();
    else if (target === "policies") loadPolicies();
  });
}

// Initial boot
updateThreadDisplay();
loadHealth();
loadHistory();
refreshInspector();
loadPolicies();
