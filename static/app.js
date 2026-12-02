let current = null;

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Request failed");
  return data;
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));
}

async function loadRuns() {
  const runs = await api("/api/runs");
  document.getElementById("runs").innerHTML = runs.map(r => `
    <div class="run" onclick="openRun(${r.id})">
      <b>Run ${r.id}</b> <span class="muted">(${r.step_count} steps)</span><br>
      <span class="muted">${esc(r.task)}</span>
      ${r.parent_run_id ? `<br><span class="muted">forked from ${r.parent_run_id} at step ${r.forked_at_step}</span>` : ""}
    </div>`).join("") || '<p class="muted">No runs yet.</p>';
}

async function newRun() {
  const task = document.getElementById("task").value.trim()
    || "What is the total cost of 3 laptops and 2 mice?";
  const status = document.getElementById("status");
  status.textContent = "Running the agent...";
  try {
    const r = await api("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task }),
    });
    status.textContent = "Done: run " + r.run_id;
    await loadRuns();
    openRun(r.run_id);
  } catch (e) {
    status.textContent = "Error: " + e.message;
  }
}

async function openRun(id) {
  const data = await api("/api/runs/" + id);
  current = data;
  const steps = data.steps.map(s => `
    <div class="step kind-${s.kind}" onclick="showStep(${s.idx})" id="step-${s.idx}">
      <b>#${s.idx}</b> ${esc(s.kind)}: ${esc(s.name)}
      ${s.replayed ? '<span class="tag replayed">replayed</span>' : ""}
      ${s.edited ? '<span class="tag edited">edited</span>' : ""}
      <br><span class="muted">${s.latency_ms} ms, ${s.tokens_in + s.tokens_out} tokens</span>
    </div>`).join("");
  document.getElementById("detail").innerHTML = `
    <h2>Run ${id}</h2>
    <p class="muted">${esc(data.run.task)}</p>
    <div id="steps">${steps}</div>
    <div id="stepdetail"></div>`;
}

function showStep(idx) {
  document.querySelectorAll(".step").forEach(e => e.classList.remove("selected"));
  document.getElementById("step-" + idx).classList.add("selected");
  const s = current.steps.find(x => x.idx === idx);
  const outText = typeof s.output === "string"
    ? s.output : JSON.stringify(s.output, null, 2);
  let forkBox = "";
  if (s.kind === "tool") {
    forkBox = `
      <h3>⏪ Rewind to this step</h3>
      <p class="muted">Edit the tool result, then fork. Steps before this one are copied for free; the rest run live.</p>
      <textarea id="forkText">${esc(outText)}</textarea>
      <button onclick="doFork(${s.idx})">Fork from step #${s.idx}</button>
      <p class="muted" id="forkStatus"></p>`;
  }
  document.getElementById("stepdetail").innerHTML = `
    <h3>Step #${s.idx} (${esc(s.kind)})</h3>
    <b>Input</b><pre>${esc(JSON.stringify(s.input, null, 2))}</pre>
    <b>Output</b><pre>${esc(outText)}</pre>
    ${forkBox}`;
}

async function doFork(idx) {
  const status = document.getElementById("forkStatus");
  const output = document.getElementById("forkText").value;
  status.textContent = "Forking... the agent is running live.";
  try {
    const r = await api("/api/runs/" + current.run.id + "/fork", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ step: idx, output }),
    });
    await loadRuns();
    openRun(r.run_id);
  } catch (e) {
    status.textContent = "Error: " + e.message;
  }
}
