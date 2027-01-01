"use strict";
const el = (id) => document.getElementById(id);
const node = (tag, text, cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
async function api(url, options) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok)
    throw Error(
      Array.isArray(data.detail)
        ? data.detail.map((d) => d.msg).join(", ")
        : data.detail || "Request failed",
    );
  return data;
}
const send = (url, body, method = "POST") =>
  api(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
let authState;
let config,
  report,
  historyList = [],
  current,
  editors = [],
  progressState,
  busy = false,
  rememberedPractice = null;
const starter = "def solve(x):\n    pass";
const template = {
  name: "Sum positive numbers",
  prompt: "Return the sum of positive numbers in a list.",
  cases: [
    ["Mixed", [-2, 3, 4], 7],
    ["Negative", [-1], 0],
    ["Empty", [], 0],
  ],
};
const customSamples = [
  "def solve(nums):\n    return sum(nums)",
  "def solve(nums):\n    return sum(x for x in nums if x > 0)",
];
const dimensions = [
  ["correctness", "Correctness"],
  ["readability", "Readability"],
  ["efficiency", "Efficiency"],
  ["adherence", "Instruction adherence"],
  ["edge_cases", "Edge-case handling"],
  ["quality", "Code quality"],
];
function reset() {
  el("report").hidden = true;
  el("review").hidden = true;
  el("error").textContent = "";
  editors.forEach((e) => (e.score.textContent = ""));
}
function updatePractice(selected) {
  el("practice").replaceChildren(new Option("Compare only", ""));
  editors.forEach((e, i) =>
    el("practice").add(
      new Option(
        e.name.value || "Solution " + String.fromCharCode(65 + i),
        String(i),
      ),
    ),
  );
  el("practice").value =
    selected !== null && selected !== undefined && selected < editors.length
      ? String(selected)
      : "";
  el("add").disabled = busy || editors.length >= 6;
  editors.forEach((e) => (e.remove.disabled = busy || editors.length <= 1));
}
function addEditor(name, code) {
  if (editors.length >= 6) return;
  const article = node("article"),
    head = node("div", undefined, "pad row");
  const input = node("input");
  input.className = "editor-title";
  input.setAttribute("aria-label", "Candidate name");
  input.maxLength = 40;
  input.value = name;
  input.readOnly = !config.docker;
  const remove = node("button", "×", "remove");
  remove.title = "Remove candidate";
  remove.hidden = !config.docker;
  const score = node("strong");
  head.append(input, remove, score);
  article.append(head);
  const area = node("textarea");
  article.append(area);
  el("editors").append(article);
  const cm = CodeMirror.fromTextArea(area, {
    theme: "material-darker",
    mode: "python",
    lineNumbers: true,
    lineWrapping: true,
    indentUnit: 4,
    readOnly: !config.docker,
    extraKeys: { Tab: (e) => e.execCommand("insertSoftTab") },
  });
  cm.setValue(code);
  const item = { article, name: input, cm, remove, score };
  editors.push(item);
  cm.on("change", reset);
  input.oninput = () => {
    reset();
    updatePractice(
      el("practice").value === "" ? null : Number(el("practice").value),
    );
  };
  remove.onclick = () => {
    const selected =
      el("practice").value === "" ? null : Number(el("practice").value);
    const idx = editors.indexOf(item);
    editors.splice(idx, 1);
    article.remove();
    updatePractice(
      selected === idx
        ? null
        : selected !== null && selected > idx
          ? selected - 1
          : selected,
    );
    reset();
  };
  updatePractice(
    el("practice").value === "" ? null : Number(el("practice").value),
  );
  return item;
}
function renderList() {
  if (!config) return;
  const box = el("list");
  box.replaceChildren();
  const solved = new Set(progressState?.solved_ids || []),
    attempted = new Set(progressState?.attempted_ids || []);
  config.suites.forEach((s, i) => {
    if (
      (el("topic").value && el("topic").value !== s.topic) ||
      (el("level").value && el("level").value !== s.level) ||
      ![s.name, s.prompt]
        .join(" ")
        .toLowerCase()
        .includes(el("search").value.toLowerCase()) ||
      (el("progress-filter").value === "solved" && !solved.has(i)) ||
      (el("progress-filter").value === "unsolved" && solved.has(i))
    )
      return;
    const b = node(
      "button",
      (solved.has(i) ? "✓ " : attempted.has(i) ? "◐ " : "") + s.name,
    );
    b.append(node("small", s.topic + " · " + s.level));
    if (el("suite").selectedIndex === i) b.className = "active";
    b.onclick = () => {
      el("suite").selectedIndex = i;
      loadSuite();
    };
    box.append(b);
  });
  el("count").textContent = box.childElementCount + " tasks";
}
function fillCustom(p) {
  el("title").value = p.name;
  el("task").value = p.prompt;
  el("cases").value = JSON.stringify(p.cases, null, 2);
}
function problemInput() {
  return {
    name: el("title").value,
    prompt: el("task").value,
    cases: JSON.parse(el("cases").value),
  };
}
function loadSuite() {
  reset();
  current = config.suites[el("suite").selectedIndex];
  window.syncLab?.(current);
  el("custom").hidden = !!current && !current.saved_id;
  if (!el("custom").hidden) fillCustom(current || template);
  el("heading").textContent = current?.name || "New problem";
  el("tag").textContent = current
    ? current.topic + " · " + current.level
    : "Personal";
  el("prompt").textContent =
    current?.prompt || "Create a problem and define expected outputs.";
  el("limits").textContent = current?.constraint || "";
  el("examples").textContent = (current?.cases || [])
    .slice(1, 3)
    .map((c) => JSON.stringify(c[1]) + "  →  " + JSON.stringify(c[2]))
    .join("\n");
  el("cost").textContent = "";
  el("reveal").hidden = !current?.samples;
  el("reveal").textContent = config.docker
    ? "Add reference"
    : "Reveal reference";
  el("editors").replaceChildren();
  editors = [];
  if (!config.docker) {
    addEditor("Solution A", current.samples[0]);
    addEditor("Solution B", "# Run comparison or reveal reference");
  } else if (current?.saved_id) {
    addEditor("My solution", starter);
  } else if (current) {
    addEditor("My solution", starter);
  } else {
    addEditor("Solution A", customSamples[0]);
    addEditor("Solution B", customSamples[1]);
  }
  updatePractice(config.docker && current ? 0 : null);
  el("note").textContent = config.docker
    ? "Run your own solution or compare up to six candidates. Review code before execution."
    : "Use Python lab to edit both solutions and test your own cases.";
  renderList();
}
function refreshOptions(index = 0) {
  el("suite").replaceChildren();
  config.suites.forEach((s) => el("suite").add(new Option(s.name)));
  if (config.docker) el("suite").add(new Option("+ Custom problem"));
  el("suite").selectedIndex = index;
  for (const key of ["topic", "level"]) {
    const old = el(key).value;
    el(key).replaceChildren(
      new Option(key === "topic" ? "All topics" : "All difficulties", ""),
    );
    for (const v of new Set(config.suites.map((s) => s[key])))
      el(key).add(new Option(v));
    el(key).value = old;
  }
}
function formatMetric(x, unit) {
  return x == null
    ? "—"
    : Number(x).toLocaleString(undefined, { maximumFractionDigits: 3 }) + unit;
}
function labelFor(r, i) {
  return r.labels?.[i] || "Solution " + String.fromCharCode(65 + i);
}
function show(r) {
  report = r;
  el("report").hidden = false;
  el("review").hidden = r.run_id == null;
  const best = Math.max(...r.scores),
    leaders = r.scores
      .map((s, i) => (s === best ? i : -1))
      .filter((i) => i >= 0);
  el("summary").textContent =
    r.scores.length === 1
      ? `${labelFor(r, 0)} · ${best}/${r.total} passed`
      : leaders.length > 1
        ? "Tie · " +
          leaders.map((i) => labelFor(r, i)).join(", ") +
          " · " +
          best +
          "/" +
          r.total
        : labelFor(r, leaders[0]) + " leads · " + best + "/" + r.total;
  if (r.mode === "browser")
    el("summary").textContent =
      "Browser · self-reported · " +
      r.suite +
      " · " +
      el("summary").textContent;
  const profiles = el("profiles");
  profiles.replaceChildren();
  r.scores.forEach((s, i) => {
    const p = r.profiles?.[i] || {},
      card = node("div", undefined, "metric");
    card.append(
      node("small", labelFor(r, i)),
      node("b", s + "/" + r.total),
      node("p", "Median solve: " + formatMetric(p.median_solve_ms, " ms")),
      node(
        "p",
        "Peak Python: " +
          formatMetric(
            p.peak_python_bytes == null ? null : p.peak_python_bytes / 1024,
            " KiB",
          ),
      ),
      node("p", "Runner total: " + formatMetric(p.total_wall_ms, " ms")),
    );
    profiles.append(card);
  });
  el("findings").textContent = r.failures
    .map(
      (f, i) =>
        labelFor(r, i) + " missed " + (f.length ? f.join(", ") : "no cases"),
    )
    .join(" · ");
  const header = el("result-head");
  header.replaceChildren(
    ...[
      "Case",
      "Input",
      "Expected",
      ...r.scores.map((_, i) => labelFor(r, i)),
    ].map((t) => node("th", t)),
  );
  const body = document.querySelector("#report tbody");
  body.replaceChildren();
  for (const c of r.cases) {
    const row = body.insertRow();
    [c.label, JSON.stringify(c.input), JSON.stringify(c.expected)].forEach(
      (x) => (row.insertCell().textContent = x),
    );
    c.results.forEach((v) => {
      const cell = row.insertCell();
      cell.className = v.passed ? "pass" : "fail";
      cell.textContent =
        (v.passed ? "✓ " : "✗ ") + (v.error ?? JSON.stringify(v.value));
      if (v.solve_ms != null)
        cell.append(node("small", " " + formatMetric(v.solve_ms, " ms")));
    });
  }
  if (r.sources) {
    const details = node("details");
    details.append(node("summary", "View submitted solutions"));
    r.sources.forEach((code, i) =>
      details.append(node("b", r.labels[i]), node("pre", code)),
    );
    profiles.append(details);
  }
  if (r.run_id != null) renderReview(r);
}
function renderReview(r) {
  const t = el("rubric");
  t.replaceChildren();
  const head = t.insertRow();
  head.append(
    ...["Criterion", ...r.scores.map((_, i) => labelFor(r, i))].map((x) =>
      node("th", x),
    ),
  );
  dimensions.forEach(([key, label]) => {
    const row = t.insertRow();
    row.insertCell().textContent = label;
    r.scores.forEach((_, i) => {
      const select = node("select");
      select.id = "rating-" + i + "-" + key;
      select.setAttribute("aria-label", label + " — " + labelFor(r, i));
      select.add(new Option("Rate…", ""));
      for (let j = 1; j <= 5; j++) select.add(new Option(String(j)));
      select.value = r.review?.ratings[i]?.[key] ?? "";
      row.insertCell().append(select);
    });
  });
  el("preferred").replaceChildren(new Option("No preference", ""));
  r.scores.forEach((_, i) =>
    el("preferred").add(new Option(labelFor(r, i), String(i))),
  );
  el("preferred").value = r.review?.preferred ?? "";
  el("rationale").value = r.review?.rationale ?? "";
  el("review-status").textContent = r.review
    ? "Saved review · " + new Date(r.review.updated).toLocaleString()
    : "";
}
function saveFile(data) {
  const a = node("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = "casebench-report.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function refresh() {
  [historyList, progressState] = await Promise.all([
    api("/api/history"),
    api("/api/progress"),
  ]);
  el("recent").replaceChildren(new Option("Select a run…", ""));
  historyList.forEach((h) =>
    el("recent").add(
      new Option(
        new Date(h.created).toLocaleString() +
          " · " +
          (h.mode === "browser" ? "Browser · " : "") +
          h.suite +
          " · " +
          h.scores.join(" / "),
        String(h.run_id),
      ),
    ),
  );
  renderList();
  renderProgress();
}
function renderProgress() {
  if (!progressState) return;
  const p = progressState;
  el("stats").replaceChildren();
  for (const [label, value, desc] of [
    ["Library solved", p.solved + " / " + p.total, "Unique built-in tasks"],
    ["Attempted", p.attempted, "Unique built-in tasks"],
    [
      "Practice runs",
      p.attempt_count,
      p.full_passes + " full passes including custom",
    ],
    ["Current streak", p.streak + " days", "Consecutive activity days"],
  ]) {
    const card = node("div", undefined, "metric");
    card.append(node("small", label), node("b", value), node("small", desc));
    el("stats").append(card);
  }
  const week = el("week");
  week.replaceChildren();
  const max = Math.max(1, ...p.week.map((d) => d.attempts));
  p.week.forEach((d) => {
    const card = node("div", undefined, "day"),
      bar = node("div", undefined, "bars"),
      ink = node("i");
    ink.style.height = (d.attempts / max) * 100 + "%";
    bar.append(ink);
    card.append(
      node("b", String(d.attempts)),
      bar,
      node("small", d.date.slice(5)),
      node("small", d.full_passes + " passed"),
    );
    week.append(card);
  });
  const mastery = el("mastery");
  mastery.replaceChildren();
  Object.entries(p.topics).forEach(([topic, v]) => {
    const row = node("div", undefined, "topic-row"),
      track = node("div", undefined, "track"),
      fill = node("div", undefined, "fill");
    fill.style.width = (v.solved / v.total) * 100 + "%";
    track.append(fill);
    row.append(
      node("span", topic),
      track,
      node("small", v.solved + "/" + v.total + " solved"),
    );
    mastery.append(row);
  });
  const attempts = el("attempts");
  attempts.replaceChildren();
  if (!p.recent.length)
    attempts.append(
      node(
        "p",
        "No practice attempts yet. Enable C in Python lab and run your solution.",
      ),
    );
  p.recent.forEach((r) => {
    const row = node("div", undefined, "attempt row"),
      b = node("button", r.name);
    b.onclick = () => openReport(r.run_id);
    row.append(
      b,
      node(
        "span",
        r.passed +
          "/" +
          r.total +
          " · " +
          new Date(r.created).toLocaleDateString(),
      ),
    );
    attempts.append(row);
  });
}
function showPage(progress) {
  el("work").hidden = progress;
  el("sidebar").hidden = progress;
  el("progress").hidden = !progress;
  window.scrollTo(0, 0);
  if (!progress) editors.forEach((e) => e.cm.refresh());
}
async function openReport(id) {
  try {
    const r = await api("/api/runs/" + id);
    showPage(false);
    reset();
    show(r);
    el("report").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    el("error").textContent = e.message;
  }
}
async function run() {
  if (busy) return;
  reset();
  if (!config.docker) editors[1].cm.setValue(current.samples[1]);
  busy = true;
  const selected = el("practice").value;
  const controls = [
    ...document.querySelectorAll(
      "#work button,#work select,#work input,#custom textarea,#sidebar button,#sidebar input,#sidebar select,#progress-nav",
    ),
  ];
  controls.forEach((x) => (x.disabled = true));
  editors.forEach((e) => e.cm.setOption("readOnly", true));
  el("go").textContent = "Evaluating…";
  try {
    const payload = { suite: el("suite").selectedIndex };
    if (config.docker) {
      if (!el("custom").hidden) {
        delete payload.suite;
        payload.problem = problemInput();
      }
      payload.sources = editors.map((e) => e.cm.getValue());
      payload.labels = editors.map((e) => e.name.value);
      if (selected !== "") payload.practice = Number(selected);
    }
    const r = await send("/api/compare", payload);
    show(r);
    r.scores.forEach(
      (v, i) => (editors[i].score.textContent = v + "/" + r.total + " passed"),
    );
    await refresh();
  } catch (e) {
    el("error").textContent = e.message;
  } finally {
    busy = false;
    controls.forEach((x) => (x.disabled = false));
    editors.forEach((e) => e.cm.setOption("readOnly", !config.docker));
    el("go").textContent = "▶ Run comparison";
    updatePractice(selected === "" ? null : Number(selected));
  }
}
async function setupAccount() {
  authState = await api("/api/auth/status");
  if (!authState.hosted) return;
  el("docs-link").hidden = true;
  el("progress-nav").hidden = !authState.username;
  el("account").hidden = !authState.accounts;
  el("account").textContent = authState.username
    ? "Sign out · " + authState.username
    : "Sign in";
  el("cloud-banner").hidden = false;
  el("cloud-banner").textContent = authState.username
    ? "Private workspace · Reports and reviews belong only to " +
      authState.username +
      ". Hosted evaluation uses built-in examples. Enable C in Python lab to track practice."
    : authState.accounts
      ? "Public demo · Explore bundled examples. Sign in to save private reports and reviews. Custom code runs locally."
      : "Public demo · Explore bundled examples without an account. Private workspaces are not configured on this deployment.";
  let registering = false;
  function mode(value) {
    registering = value;
    el("auth-title").textContent = value
      ? "Create private account"
      : "Sign in to Casebench";
    el("auth-submit").textContent = value ? "Create account" : "Sign in";
    el("auth-toggle").textContent = value
      ? "Already have an account?"
      : "Create account";
    el("invite-label").hidden = !value;
    el("auth-invite").required = value;
    el("auth-password").autocomplete = value
      ? "new-password"
      : "current-password";
    el("auth-error").textContent = "";
  }
  el("account").onclick = async () => {
    if (authState.username) {
      try {
        await send("/api/auth/logout", {});
        location.reload();
      } catch (e) {
        el("error").textContent = e.message;
      }
    } else {
      mode(false);
      el("auth-toggle").hidden = !authState.registration;
      el("auth-dialog").showModal();
    }
  };
  el("auth-toggle").onclick = () => mode(!registering);
  el("auth-close").onclick = () => el("auth-dialog").close();
  el("auth-dialog").addEventListener("close", () => {
    el("auth-password").value = "";
    el("auth-invite").value = "";
  });
  el("auth-form").onsubmit = async (e) => {
    e.preventDefault();
    el("auth-submit").disabled = true;
    const data = {
      username: el("auth-user").value,
      password: el("auth-password").value,
    };
    if (registering) data.invite = el("auth-invite").value;
    try {
      await send(registering ? "/api/auth/register" : "/api/auth/login", data);
      location.reload();
    } catch (err) {
      el("auth-error").textContent = err.message;
    } finally {
      el("auth-submit").disabled = false;
    }
  };
}
async function init() {
  await setupAccount();
  config = await api("/api/suites");
  if (!config.docker) config.suites = config.suites.filter((s) => !s.saved_id);
  el("status").textContent = config.docker
    ? "Docker · Python 3.12"
    : authState.hosted
      ? "Cloud · V5.3"
      : "Local · V5.3";
  ["practice", "add", "blank"].forEach(
    (id) => (el(id).hidden = !config.docker),
  );
  if (!config.docker) el("practice").parentElement.hidden = true;
  refreshOptions();
  await refresh();
  loadSuite();
  el("newProblem").hidden = !config.docker;
  el("newProblem").onclick = () => {
    el("suite").selectedIndex = config.suites.length;
    loadSuite();
  };
  el("suite").onchange = loadSuite;
  ["topic", "level", "progress-filter"].forEach(
    (id) => (el(id).onchange = renderList),
  );
  el("search").oninput = renderList;
  el("custom").oninput = reset;
  el("go").onclick = () => (el("lab").open ? el("execute").click() : run());
  el("add").onclick = () => {
    let i = editors.length + 1;
    while (editors.some((e) => e.name.value === "Solution " + i)) i++;
    addEditor("Solution " + i, starter);
    reset();
  };
  el("blank").onclick = () => {
    if (confirm("Clear the code in all candidate editors?"))
      editors.forEach((e) => e.cm.setValue(starter));
  };
  el("reveal").onclick = () => {
    if (!current?.samples) return;
    if (!config.docker) editors[1].cm.setValue(current.samples[1]);
    else if (editors.length < 6) {
      let i = 1;
      while (
        editors.some(
          (e) => e.name.value === (i === 1 ? "Reference" : "Reference " + i),
        )
      )
        i++;
      addEditor(i === 1 ? "Reference" : "Reference " + i, current.samples[1]);
      reset();
    } else {
      el("error").textContent = "Remove a candidate to add the reference.";
      return;
    }
    el("cost").textContent = "Reference time complexity · " + current.cost;
  };
  el("persist").onclick = async () => {
    try {
      const data = problemInput(),
        res = await send("/api/problems", data),
        selected = el("practice").value;
      config.suites.push({
        ...data,
        topic: "Personal",
        level: "Custom",
        constraint: "User-defined",
        saved_id: res.id,
      });
      refreshOptions(config.suites.length - 1);
      current = config.suites.at(-1);
      renderList();
      el("heading").textContent = data.name + " · Saved";
      updatePractice(selected === "" ? null : Number(selected));
    } catch (e) {
      el("error").textContent = e.message;
    }
  };
  el("recent").onchange = () => {
    if (el("recent").value) openReport(el("recent").value);
  };
  el("download").onclick = () => saveFile(report);
  if (authState.hosted && !authState.username)
    el("recent").closest("section").hidden = true;
  el("progress-nav").onclick = async () => {
    showPage(true);
    await refresh();
  };
  el("back").onclick = () => showPage(false);
  el("save-review").onclick = async () => {
    const button = el("save-review");
    button.disabled = true;
    try {
      const r = report,
        ratings = r.scores.map((_, i) =>
          Object.fromEntries(
            dimensions.map(([key]) => [
              key,
              Number(el("rating-" + i + "-" + key).value),
            ]),
          ),
        );
      const value = await send(
        "/api/runs/" + r.run_id + "/review",
        {
          ratings,
          preferred:
            el("preferred").value === "" ? null : Number(el("preferred").value),
          rationale: el("rationale").value,
        },
        "PUT",
      );
      r.review = value;
      if (report === r)
        el("review-status").textContent =
          "Review saved. Export includes your ratings.";
    } catch (e) {
      el("review-status").textContent = e.message;
    } finally {
      button.disabled = false;
    }
  };
}
init().catch((e) => (el("error").textContent = e.message));
