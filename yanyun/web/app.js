const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let MODE = "a";
let RUN_ID = null;

const CONF_LABEL = {
  confirmed: "confirmed · 可引用",
  probable: "probable · 值得追",
  speculative: "speculative · 只是提问",
  rejected: "rejected · 已被反证",
};

/* ---------------- 初始化 ---------------- */
async function boot() {
  bindMode();
  bindRun();
  await Promise.all([loadTopics(), loadSources()]);
}

function bindMode() {
  document.querySelectorAll(".mode-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll(".mode-card").forEach((c) => c.classList.remove("is-active"));
      card.classList.add("is-active");
      MODE = card.dataset.mode;
      $("#thresholds").classList.toggle("show", MODE === "b");
    });
  });
  // 默认 A 模式，门槛面板收起
  $("#thresholds").classList.remove("show");
}

async function loadTopics() {
  try {
    const res = await fetch("/api/topics");
    const data = await res.json();
    const sel = $("#topic");
    for (const t of data.topics) {
      const opt = document.createElement("option");
      opt.value = t.file;
      opt.textContent = `${t.name} · ${t.actions.length} 类动作`;
      if (t.file.includes("台海")) opt.selected = true;
      sel.appendChild(opt);
    }
  } catch (e) {
    console.warn("topics", e);
  }
}

async function loadSources() {
  try {
    const res = await fetch("/api/sources");
    const data = await res.json();
    const feeds = data.sources.filter((s) => s.feed).length;
    $("#srcCount").textContent = `${feeds} 个可抓信源 · ${data.sources.length} 家登记`;
    $("#srcCount").title = data.sources.map((s) => `${s.tier} ${s.name}`).join("\n");
  } catch (e) {
    $("#srcCount").textContent = "信源载入失败";
  }
}

/* ---------------- 运行 ---------------- */
function bindRun() {
  $("#run").addEventListener("click", async () => {
    const payload = {
      mode: MODE,
      inputs: $("#inputs").value,
      topic: $("#topic").value,
      max_hypotheses: Number($("#maxh").value || 6),
      use_sources: $("#useSources").checked,
      thresholds: {
        min_groups: Number($("#minGroups").value || 2),
        min_authoritative: Number($("#minAuth").value || 1),
        max_rounds: Number($("#maxRounds").value || 3),
        max_sources: Number($("#maxSources").value || 12),
        require_refutation: $("#requireRefute").checked,
      },
    };
    $("#run").disabled = true;
    $("#results").innerHTML = "";
    $("#progressPanel").classList.remove("hidden");
    $("#progress").innerHTML = "";
    setBadge("running", "运行中");

    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const { run_id } = await res.json();
      RUN_ID = run_id;
      poll(run_id);
    } catch (e) {
      setBadge("error", "启动失败");
      pushLog("启动失败：" + e.message);
      $("#run").disabled = false;
    }
  });
}

function setBadge(cls, text) {
  const b = $("#statusBadge");
  b.className = "badge " + cls;
  b.textContent = text;
}

function pushLog(msg, t) {
  const li = document.createElement("li");
  li.innerHTML = `<span class="t">${t || new Date().toLocaleTimeString("zh-CN", { hour12: false })}</span><span>${esc(msg)}</span>`;
  $("#progress").appendChild(li);
  $("#progress").scrollTop = $("#progress").scrollHeight;
}

async function poll(runId) {
  const res = await fetch(`/api/run/${runId}`);
  const data = await res.json();

  $("#progress").innerHTML = "";
  (data.progress || []).forEach((p) => pushLog(p.m, p.t));

  if (data.status === "running") {
    setTimeout(() => poll(runId), 900);
    return;
  }

  $("#run").disabled = false;
  if (data.status === "error") {
    setBadge("error", "出错");
    pushLog(data.error || "未知错误");
    return;
  }
  setBadge("done", "完成");
  render(data.payload);
}

/* ---------------- 渲染 ---------------- */
function render(p) {
  if (!p) return;
  const s = p.summary;
  const parts = [];

  parts.push(`
    <div class="summary">
      <div class="stat"><b>${s.articles}</b><span>材料</span></div>
      <div class="stat"><b>${s.clues}</b><span>线索</span></div>
      <div class="stat"><b>${s.signals}</b><span>硬信号</span></div>
      <div class="stat"><b>${s.hypotheses}</b><span>假设</span></div>
      <div class="stat"><b>${s.groups}</b><span>独立信源组</span></div>
    </div>
    <div class="quota ${p.quota.met ? "ok" : "warn"}">
      <b>证伪配额</b>：${esc(p.quota.note)}
    </div>
    <div class="muted">模式 ${p.mode === "b" ? "B · 单文起推（含检索求证）" : "A · 多文归约"}　·　后端 ${esc(p.backend)}　·　${esc(p.generated_at)}</div>
  `);

  if ((p.warnings || []).length) {
    parts.push(`<div class="card speculative"><div class="card-top"><span class="vbadge speculative">提示</span></div>${p.warnings.map((w) => `<div class="clue">${esc(w)}</div>`).join("")}</div>`);
  }

  /* 结论 */
  parts.push(`<div class="section-title"><h2>结论</h2><div class="line"></div></div>`);
  if (!p.verdicts.length) parts.push(`<div class="empty">本轮没有产出结论。</div>`);
  p.verdicts.forEach((v) => parts.push(verdictCard(v)));

  /* 检索求证 */
  if ((p.retrievals || []).length) {
    parts.push(`<div class="section-title"><h2>检索求证</h2><div class="line"></div></div>`);
    p.retrievals.forEach((r) => parts.push(retrievalCard(r)));
  }

  /* 纵向链 */
  if (p.chain) {
    parts.push(`<div class="section-title"><h2>纵向链</h2><div class="line"></div></div>`);
    parts.push(chainBlock(p.chain));
  }

  /* 硬信号 */
  if ((p.signals || []).length) {
    parts.push(`<div class="section-title"><h2>硬信号</h2><div class="line"></div></div>`);
    const rows = p.signals.map((s) => `<tr><td>${kindLabel(s.kind)}</td><td class="mono">${esc(s.a)}</td><td class="mono">${esc(s.b)}</td><td>${esc(s.detail)}</td></tr>`).join("");
    parts.push(`<div class="card"><table><thead><tr><th>类型</th><th>线索 A</th><th>线索 B</th><th>说明</th></tr></thead><tbody>${rows}</tbody></table></div>`);
  }

  /* 信源 */
  const groups = Object.entries(p.groups || {});
  if (groups.length) {
    parts.push(`<div class="section-title"><h2>信源独立性</h2><div class="line"></div></div>`);
    parts.push(`<div class="card"><div class="source-chips">${groups.map(([g, ds]) => `<span class="chip">${esc(g)} · ${esc(ds.join(", "))}</span>`).join("")}</div><div class="muted" style="margin-top:10px">同一组内的报道不算交叉验证，哪怕域名不同。</div></div>`);
  }

  $("#results").innerHTML = parts.join("");
}

function kindLabel(k) {
  return { numeric: "数值不一致", temporal: "时间冲突", negation: "否认 vs 记录", duplicate: "转载链" }[k] || k;
}

function verdictCard(v) {
  const conf = v.confidence;
  const clues = (arr, emptyText) =>
    arr.length
      ? arr
          .map(
            (c) => `<div class="clue"><span class="cid">${esc(c.id)}</span>
        <span class="tag">${esc(c.kind)}</span> ${esc(c.content)}
        <blockquote>${esc(c.excerpt)}<br><span class="muted">来源 ${esc(c.source)} · 组 ${esc(c.group)} · ${esc(c.tier || "?")} 级</span></blockquote></div>`
          )
          .join("")
      : `<div class="clue muted">${emptyText}</div>`;

  return `
  <div class="card ${conf}">
    <div class="card-top">
      <span class="vbadge ${conf}">${esc(CONF_LABEL[conf] || conf)}</span>
      <span class="tag">${esc(v.type)}</span>
      <span class="tag">${esc(v.falsification)}</span>
      <span class="tag">独立性 ${esc(v.independence)}</span>
      ${v.claim_fact_confusion ? `<span class="tag">主张当事实</span>` : ""}
      ${(v.overrides || []).length ? `<span class="tag">守门覆写 ${v.overrides.length}</span>` : ""}
    </div>
    <h3>${esc(v.hypothesis)}</h3>
    <dl class="kv">
      <dt>可证伪预测</dt><dd>${esc(v.prediction)}</dd>
      <dt>证据缺口</dt><dd>${esc(v.gap || "—")}</dd>
      <dt>裁定理据</dt><dd>${esc(v.reason)}</dd>
    </dl>
    <details>
      <summary>支撑 ${v.support.length} 条 · 反证 ${v.contradict.length} 条</summary>
      ${clues(v.support, "没有支撑线索")}
      ${v.contradict.length ? `<div class="muted" style="margin-top:8px">反证</div>${clues(v.contradict, "")}` : ""}
    </details>
  </div>`;
}

function retrievalCard(r) {
  const rounds = (r.rounds || [])
    .map(
      (x) => `<div class="round">
        <b>第 ${x.round} 轮</b> · 命中 ${x.hits} · 抓到 ${x.fetched.length}
        ${x.note ? ` · <span class="muted">${esc(x.note)}</span>` : ""}
        <div class="q">${(x.queries || []).map((q) => `<code>${esc(q)}</code>`).join("")}</div>
        ${x.fetched.length ? `<div class="q muted">${x.fetched.slice(0, 6).map((u) => esc(u)).join("<br>")}</div>` : ""}
      </div>`
    )
    .join("");
  return `
  <div class="card ${r.met ? "confirmed" : "speculative"}">
    <div class="card-top">
      <span class="vbadge ${r.met ? "confirmed" : "speculative"}">${r.met ? "达到门槛" : "未达门槛"}</span>
      <span class="tag">${r.groups} 组信源 · ${r.authoritative} 个 A 级</span>
    </div>
    <h3>${esc(r.hypothesis)}</h3>
    <div class="muted">${esc(r.reason)}</div>
    <details ${r.met ? "" : "open"}><summary>检索过程</summary>${rounds || '<div class="clue muted">没有发起检索</div>'}</details>
  </div>`;
}

function chainBlock(chain) {
  const ev = (chain.events || [])
    .map((e) => `<tr><td class="mono">${esc(e.id)}</td><td>${esc(e.entity)}</td><td>${esc(e.action)}</td><td class="mono">${esc(e.date)}</td><td>${esc(e.tier)}</td></tr>`)
    .join("");
  const ch = (chain.chains || [])
    .map((c) => `<div class="clue"><b>${esc(c.id)} · ${esc(c.entity)} · ${esc(c.action)}</b>（强度 ${esc(c.strength)}）<br>${c.links.map((l) => `<span class="mono">${esc(l.from)} → ${esc(l.to)}</span> ${esc(l.reason)}`).join("<br>")}</div>`)
    .join("");
  const cand = (chain.candidates || [])
    .map((c) => `<div class="hidden-event"><span class="kind">${esc(c.kind)} · 强度 ${esc(c.strength)}</span><p>${esc(c.statement)}</p><small>证据缺口：${esc(c.gap)}</small></div>`)
    .join("");
  return `<div class="card">
    <div class="muted">题材包 ${esc(chain.topic)} · 事件 ${(chain.events || []).length} 个 · 链 ${(chain.chains || []).length} 条 · 候选 ${(chain.candidates || []).length} 个</div>
    ${(chain.notes || []).map((n) => `<div class="clue">⚠️ ${esc(n)}</div>`).join("")}
    <details open><summary>事件序列</summary>
      <table><thead><tr><th>事件</th><th>主体</th><th>动作</th><th>日期</th><th>权重</th></tr></thead><tbody>${ev}</tbody></table>
    </details>
    <details><summary>链</summary>${ch || '<div class="clue muted">无</div>'}</details>
    <div style="margin-top:12px">${cand || '<div class="clue muted">无隐藏事件候选</div>'}</div>
  </div>`;
}

boot();
