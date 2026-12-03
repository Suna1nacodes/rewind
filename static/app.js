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

  let statsHtml = "";
  try {
    const st = await api(`/api/runs/${id}/stats`);
    statsHtml = `
      <div class="stats">
        <div><b>${st.steps}</b><span>steps</span></div>
        <div><b>${st.replayed}</b><span>replayed free</span></div>
        <div><b>${st.llm_calls}</b><span>live model calls</span></div>
        <div><b>${st.tokens}</b><span>tokens</span></div>
        <div><b>${(st.latency_ms / 1000).toFixed(1)}s</b><span>time</span></div>
      </div>`;
  } catch (e) {
    statsHtml = "";
  }

  const parent = data.run.parent_run_id;
  const compareBtn = parent
    ? `<button onclick="showDiff(${parent}, ${id})">Compare with run ${parent}</button>`
    : "";

  document.getElementById("detail").innerHTML = `
    <h2>Run ${id}</h2>
    <p class="muted">${esc(data.run.task)}</p>
    ${compareBtn}
    ${statsHtml}
    <p><a href="/api/runs/${id}/export" target="_blank" style="color:#60a5fa">Export run as JSON</a></p>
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

function stepRow(s, isFirstDiff) {
  if (!s) return '<div class="step muted">(no step)</div>';
  const out = typeof s.output === "string"
    ? s.output : JSON.stringify(s.output);
  return `
    <div class="step kind-${s.kind} ${isFirstDiff ? "diff" : ""}">
      <b>#${s.idx}</b> ${esc(s.kind)}: ${esc(s.name)}
      ${s.replayed ? '<span class="tag replayed">replayed</span>' : ""}
      ${s.edited ? '<span class="tag edited">edited</span>' : ""}
      <br><span class="muted">${esc(out.slice(0, 110))}</span>
    </div>`;
}

async function showDiff(a, b) {
  const [d, ra, rb] = await Promise.all([
    api(`/api/diff/${a}/${b}`),
    api("/api/runs/" + a),
    api("/api/runs/" + b),
  ]);
  const n = Math.max(ra.steps.length, rb.steps.length);
  let rowsA = "", rowsB = "";
  for (let i = 0; i < n; i++) {
    const hit = i === d.first_diff;
    rowsA += stepRow(ra.steps[i], hit);
    rowsB += stepRow(rb.steps[i], hit);
  }
  document.getElementById("detail").innerHTML = `
    <h2>Run ${a} vs Run ${b}</h2>
    <p class="muted">The runs first split at step #${d.first_diff}. Highlighted rows are where they differ.</p>
    <div class="cols">
      <div><h3>Run ${a} (original)</h3>${rowsA}
        <div class="final bad"><b>Final answer</b><br>${esc(d.a_final)}</div></div>
      <div><h3>Run ${b} (fork)</h3>${rowsB}
        <div class="final good"><b>Final answer</b><br>${esc(d.b_final)}</div></div>
    </div>
    <button onclick="openRun(${b})">Back to run ${b}</button>`;
}

loadRuns();s