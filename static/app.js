const $ = (id) => document.getElementById(id);

function showError(msg) {
  const banner = $("error-banner");
  if (!msg) {
    banner.classList.add("hidden");
    banner.textContent = "";
    return;
  }
  banner.textContent = msg;
  banner.classList.remove("hidden");
}

// Tab switching
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((t) => t.classList.remove("active"));
    btn.classList.add("active");
    $(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "audit") loadAudit();
  });
});

// Preset chips for Billing Agent
document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    $("billing-input").value = chip.dataset.q;
  });
});

async function loadStatus() {
  const res = await fetch("/api/status");
  const data = await res.json();

  const gem = $("gemini-status");
  gem.textContent = data.gemini_connected ? "Connected" : "Missing Key";
  gem.className = `pill ${data.gemini_connected ? "pill-green" : "pill-red"}`;

  const meko = $("meko-status");
  meko.textContent = data.meko_live ? "Live Meko MCP" : "Local Fallback";
  meko.className = `pill ${data.meko_live ? "pill-green" : "pill-amber"}`;

  $("dp-clinical").textContent = data.datapack_ids.clinical;
  $("dp-pharmacy").textContent = data.datapack_ids.pharmacy;
  $("dp-billing").textContent = data.datapack_ids.billing;
  $("trace-counter").textContent = `${data.trace_count} Traces`;
}

function renderAudit(sharedMemory, traces) {
  $("memory-json").textContent = JSON.stringify(sharedMemory || {}, null, 2);
  $("trace-counter").textContent = `${traces.length} Traces`;

  const tbody = $("traces-tbody");
  if (!traces.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="muted">No traces recorded yet.</td></tr>';
    return;
  }
  tbody.innerHTML = traces
    .map(
      (t) => `
      <tr>
        <td><code>${t.trace_id}</code><br><small class="muted">${t.timestamp}</small></td>
        <td>${t.agent_name}</td>
        <td><span class="pill pill-blue">${t.action}</span></td>
        <td><code>${t.datapack_id}</code></td>
        <td>${t.detail}${t.sources?.length ? `<br><small class="muted">Sources: ${t.sources.join(", ")}</small>` : ""}</td>
      </tr>`
    )
    .join("");
}

async function loadAudit() {
  const res = await fetch("/api/audit");
  const data = await res.json();
  renderAudit(data.shared_memory, data.traces);
}

$("run-workflow-btn").addEventListener("click", async () => {
  showError(null);
  $("run-workflow-btn").disabled = true;
  $("pipeline-loading").classList.remove("hidden");
  try {
    const res = await fetch("/api/workflow/run", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Workflow failed");

    $("out-discharge").textContent = data.results.discharge;
    $("out-discharge").classList.remove("muted");
    $("out-pharmacy").textContent = data.results.pharmacy;
    $("out-pharmacy").classList.remove("muted");
    $("out-coordinator").textContent = data.results.coordinator;
    $("out-coordinator").classList.remove("muted");

    renderAudit(data.shared_memory, data.traces);
  } catch (err) {
    showError(err.message);
  } finally {
    $("run-workflow-btn").disabled = false;
    $("pipeline-loading").classList.add("hidden");
  }
});

$("ask-billing-btn").addEventListener("click", async () => {
  showError(null);
  const question = $("billing-input").value.trim();
  if (!question) return;

  $("ask-billing-btn").disabled = true;
  $("billing-loading").classList.remove("hidden");
  try {
    const res = await fetch("/api/billing/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Billing query failed");

    $("billing-output").textContent = data.answer;
    $("billing-output").classList.remove("muted");
    renderAudit(null, data.traces);
  } catch (err) {
    showError(err.message);
  } finally {
    $("ask-billing-btn").disabled = false;
    $("billing-loading").classList.add("hidden");
  }
});

$("refresh-audit-btn").addEventListener("click", loadAudit);

$("reset-btn").addEventListener("click", async () => {
  await fetch("/api/reset", { method: "POST" });
  $("out-discharge").textContent = 'Click "Run Care-Transition Workflow" to execute.';
  $("out-discharge").classList.add("muted");
  $("out-pharmacy").textContent = "Awaiting Discharge Summariser memory flags...";
  $("out-pharmacy").classList.add("muted");
  $("out-coordinator").textContent = "Awaiting conflict & missing-order alerts...";
  $("out-coordinator").classList.add("muted");
  $("billing-output").textContent = "Submit a query above to verify datapack isolation.";
  $("billing-output").classList.add("muted");
  await loadStatus();
  await loadAudit();
});

loadStatus();
loadAudit();
