import { icon, esc, draw, allEdges, events, stateName } from "./graph.js";

const $ = (id) => document.getElementById(id);
const each = (selector, fn) => document.querySelectorAll(selector).forEach(fn);
each("[data-i]", (el) => (el.outerHTML = icon(el.dataset.i)));
const pretty = (data) => JSON.stringify(data, null, 2);
const states = { work: "Эмулятор сделки", suite: "Сценарии", ai: "AI-конструктор" };
let catalog,
  source = "",
  result,
  machine,
  commands = [],
  spec = null,
  notes = [];
let zoom = 1,
  tab = "map",
  page = "work",
  timer,
  running = false,
  working = false;
let report,
  interview = null,
  toastID;
const variants = {
  delivery_wrong_arbiter: "Ловушка · решение без арбитра",
  service_no_dispute_timer: "Ловушка · спор без таймаута",
  escrow_timer_loop: "Ловушка · цикл таймаутов",
  escrow_dead_end: "Ловушка · тупик при регистрации",
};
const sale = () => result?.contract;
const party = (id) =>
  sale().parties.find((p) => p.name === id)?.label || (id === "system" ? "Система" : id);
const outcome = (ok) => (ok ? "Принят" : "Отклонён");
const money = (amount) => BigInt(amount).toLocaleString("ru-RU") + " ₽";

async function api(action, data = {}) {
  let res;
  try {
    res = await fetch("/api/" + action, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    throw Error("Нет связи с эмулятором. Снова откройте start_ui.pyw.");
  }
  const value = await res.json();
  if (!res.ok) throw Error(value.error || "Запрос не выполнен");
  return value;
}
function notify(text) {
  clearTimeout(toastID);
  $("toast").textContent = text;
  $("toast").hidden = false;
  toastID = setTimeout(() => ($("toast").hidden = true), 5500);
}
function modal(title, body) {
  $("modalTitle").textContent = title;
  $("body").innerHTML = body;
  $("dialog").showModal();
}
$("close").onclick = () => $("dialog").close();
$("dialog").onclick = (e) => {
  if (e.target !== $("dialog")) return;
  const rect = $("dialog").getBoundingClientRect();
  if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom)
    $("dialog").close();
};
function download(name, data) {
  const blob = new Blob([typeof data === "string" ? data : pretty(data)], {
    type: typeof data === "string" ? "text/plain" : "application/json",
  });
  const el = document.createElement("a");
  el.href = URL.createObjectURL(blob);
  el.download = name;
  el.click();
  setTimeout(() => URL.revokeObjectURL(el.href), 5000);
}
function openPage(id) {
  pause();
  page = id;
  Object.keys(states).forEach((key) => ($(key).hidden = key !== id));
  each("[data-page]", (b) => b.classList.toggle("selected", b.dataset.page === id));
  document.title = "DRC · " + states[id];
  if (id === "suite" && !report) runReport();
  if (id === "work") graph();
  window.scrollTo(0, 0);
}
function openTab(id) {
  if (!sale() && id === "map") return;
  if (id !== "map") pause();
  tab = id;
  for (const name of ["map", "code", "audit"]) $(name).hidden = name !== id;
  each("[data-tab]", (b) => b.classList.toggle("selected", b.dataset.tab === id));
  graph();
}
each("[data-page]", (b) => (b.onclick = () => openPage(b.dataset.page)));
each("[data-tab]", (b) => (b.onclick = () => openTab(b.dataset.tab)));
$("reason").onclick = $("verdict").onclick = () => openTab("audit");
$("expand").onclick = () => {
  const full = document.querySelector(".deal").classList.toggle("full");
  $("expand").innerHTML = icon(full ? "x" : "expand");
  $("expand").title = full ? "Свернуть" : "Развернуть";
  $("expand").setAttribute("aria-label", $("expand").title);
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("dialog").open && document.querySelector(".full")) $("expand").click();
});
function graph() {
  if (sale() && page === "work" && tab === "map") {
    draw($("canvas"), sale(), machine, zoom);
    $("fit").textContent = Math.round(zoom * 100) + "%";
  }
}
const observer = new ResizeObserver(graph);
observer.observe($("canvas"));
$("minus").onclick = () => {
  zoom = Math.max(0.5, zoom - 0.25);
  graph();
};
$("plus").onclick = () => {
  zoom = Math.min(3, zoom + 0.25);
  graph();
};
$("fit").onclick = () => {
  zoom = 1;
  graph();
};
function describe(e) {
  const node = e.target.closest("[data-state]");
  if (!node) return;
  const state = node.dataset.state;
  const edges = allEdges(sale()).filter((t) => t.source === state);
  modal(
    stateName(state) + " · " + state,
    sale().terminals.includes(state)
      ? "<p>Финальное состояние. Дальнейшие переходы заблокированы.</p>"
      : (edges.length ? "<p>Переходы, объявленные в DSL</p>" : "<p>Нет исходящих переходов.</p>") +
          edges
            .map(
              (t) =>
                `<div class="note"><b>${t.days ? "Таймаут через " + t.days + " дн." : t.event + " · " + esc(party(t.actor))}</b> → ${t.target}</div>`,
            )
            .join("") || "",
  );
}
$("canvas").onclick = describe;
$("canvas").onkeydown = (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    describe(e);
  }
};
const routeNames = {
  SETTLED: "Успешная выплата",
  REFUNDED: "Возврат средств",
  CANCEL: "Отмена сделки",
  DISPUTE: "Открытие спора",
  RESOLVE_PAY: "Арбитраж · выплата",
  RESOLVE_REFUND: "Арбитраж · возврат",
};
function routeName(p) {
  const key = p.name.split("@")[0];
  const from = p.name.split("@")[1]?.split("(")[0];
  return key === "TIMEOUT" && from ? "Таймаут · " + stateName(from) : routeNames[key] || p.name;
}
function dirty() {
  $("dirty").hidden = $("editor").value === source;
  $("check").disabled = !$("editor").value.trim();
}
function allowReplace() {
  return $("dirty").hidden || confirm("Заменить несохранённый код DSL?");
}
async function load(text, newSpec = null, warnings = []) {
  if (working) return;
  pause();
  working = true;
  $("control").inert = true;
  $("editor").readOnly = true;
  try {
    text = text.replace(/\r\n?/g, "\n");
    const data = await api("inspect", { source: text, spec: newSpec });
    pause();
    result = data;
    source = text;
    spec = newSpec;
    notes = warnings;
    commands = [];
    machine = result.machine;
    zoom = 1;
    $("editor").value = source;
    dirty();
    $("parseError").hidden = !!sale();
    if (!sale()) $("parseError").textContent = result.verdict.findings[0].message;
    const c = sale(),
      v = result.verdict;
    $("summary").innerHTML = c
      ? `<div class="tile">${icon(c.title.toLowerCase().includes("ноутбук") ? "laptop" : "doc")}</div>
      <div><h2>${esc(c.title)}</h2><p>${c.parties
        .slice(0, 2)
        .map((p) => esc(p.label))
        .join(icon("arrow"))}</p></div>
      <div class="price">${money(c.amount)}<span>Сумма сделки</span></div>`
      : '<div class="tile">' + icon("code") + "</div><h2>Ошибка разбора DSL</h2>";
    $("verdict").hidden = false;
    $("verdict").className = v.accepted ? "" : "bad";
    $("verdict").innerHTML =
      icon(v.accepted ? "shield" : "dispute") + "Контракт " + outcome(v.accepted).toLowerCase();
    const problem = v.findings.find((f) => f.severity === "critical");
    $("reason").hidden = !problem;
    if (problem)
      $("reason").innerHTML =
        "<span>" +
        esc(problem.code) +
        " · " +
        esc(problem.message.split("\n")[0]) +
        "</span>" +
        icon("arrow");
    $("issues").hidden = !v.findings.length;
    $("issues").textContent = v.findings.length;
    document.querySelector('[data-tab="map"]').disabled = !c;
    $("routes").replaceChildren(
      ...(result.paths || []).map((p, i) => {
        const opt = new Option(routeName(p) + (p.events ? "" : " · недоступно"), i);
        opt.disabled = !p.events;
        return opt;
      }),
    );
    $("play").disabled = !result.paths?.some((p) => p.events);
    renderAudit();
    openPage("work");
    openTab(c ? "map" : "code");
    renderMachine();
    if (!c && result.line) {
      const offset = source
        .split("\n")
        .slice(0, result.line - 1)
        .reduce((n, line) => n + line.length + 1, 0);
      $("editor").focus();
      $("editor").setSelectionRange(offset, offset + source.split("\n")[result.line - 1].length);
      $("editor").scrollTop = Math.max(0, offset ? (result.line - 4) * 21 : 0);
    }
  } catch (e) {
    notify(e.message);
  } finally {
    working = false;
    $("control").inert = false;
    $("editor").readOnly = false;
  }
}
$("editor").oninput = dirty;
$("check").onclick = () => load($("editor").value, spec);
$("saveDsl").onclick = () => download("contract.dsl", $("editor").value);
$("samples").onchange = (e) => {
  const id = e.target.value;
  e.target.value = "";
  if (id && allowReplace()) load(catalog.samples[id]);
};
$("upload").onclick = () => $("file").click();
$("file").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file || !allowReplace()) return;
  if (file.size > 250000) return notify("Файл больше 250 КБ.");
  try {
    await load(await file.text());
  } catch {
    notify("Не удалось прочитать файл.");
  }
};
function findings(list) {
  return list
    .map(
      (f) =>
        `<div class="note ${f.severity}"><b>${esc(f.code)}</b> · ${esc(f.source)}\n${esc(f.message)}</div>`,
    )
    .join("");
}
function renderAudit() {
  const v = result.verdict;
  const stages = sale() ? ["verifier", "critic", "emulator"] : ["parser"];
  const labels = {
    verifier: "Верификатор · V001–V006",
    critic: "Критик",
    emulator: "Эмулятор",
    parser: "Парсер",
  };
  $("audit").innerHTML =
    `<div class="row"><h2>Результат проверки</h2><button class="btn" id="json">${icon("download")}JSON</button></div>
    ${notes.map((n) => "<p>" + esc(n) + "</p>").join("")}
    ${stages
      .map((key) => {
        const list = v.findings.filter((f) => f.source === key);
        return `<details ${list.length ? "open" : ""}><summary>${labels[key]} · ${list.length ? "замечаний: " + list.length : "без замечаний"}</summary>
        ${findings(list)}
        ${key === "verifier" ? "<p>" + (spec ? "V006 сравнивает с анкетой сделки." : "Анкета не задана. Сверка V006 с DealSpec пропущена.") + "</p>" : ""}
        ${key === "emulator" ? result.paths.map((p) => `<p><b>${esc(routeName(p))}</b> · ${esc(p.events?.map(([ev]) => ev).join(" → ") || "Нет шагов")}</p>`).join("") : ""}
      </details>`;
      })
      .join("")}
    ${spec ? "<details><summary>Анкета DealSpec</summary><pre>" + esc(pretty(spec)) + "</pre></details>" : ""}
    <p>Вердикт учитывает критические ошибки и результат автоматических прогонов. Ручная симуляция показана отдельно.</p>`;
  $("json").onclick = () => download("verdict.json", v);
}
function renderMachine() {
  graph();
  if (!sale()) {
    $("control").innerHTML =
      "<h2>Симуляция недоступна</h2><p>Исправьте код DSL и проверьте его снова.</p>";
    $("journal").innerHTML = "";
    $("journal").hidden = true;
    return;
  }
  $("journal").hidden = false;
  const m = machine,
    active = running || m.terminal || m.limit;
  const locked = active ? "disabled" : "";
  const skip = m.due !== null;
  const finished = m.terminal || m.limit;
  let actions = m.actions
    .map((a, i) => {
      const [label, key] = events[a.event] || [a.event, "arrow"];
      return `<button class="action" data-index="${i}" title="${a.event} → ${a.target}" ${locked}>
      ${icon(key)}<span>${label}<em>${esc(party(a.actor))} · ${a.event}</em></span>${icon("arrow")}</button>`;
    })
    .join("");
  if (finished)
    actions = `<div class="note ${m.terminal ? "" : "critical"}"><b>${m.terminal ? stateName(m.state) : "Лимит шагов"}</b> · ${m.state}\n${m.terminal ? "Симуляция завершена." : "Дальнейшее исполнение остановлено."}</div>
    <button id="restart" class="btn">${icon("reset")}Начать заново</button>`;
  else if (!actions)
    actions = skip
      ? "<p>Дождитесь таймаута.</p>"
      : '<div class="note critical">Нет доступных переходов.</div>';
  $("control").innerHTML = `<div class="head"><h2>${icon("sliders")}Управление</h2>
      <button class="icon" title="Отменить шаг" aria-label="Отменить шаг" id="undo" ${!commands.length || running ? "disabled" : ""}>${icon("undo")}</button>
      <button class="icon" id="reset" title="Сбросить" aria-label="Сбросить">${icon("reset")}</button></div>
    <div class="clock">${icon("clock")}<strong>День ${m.day}</strong>
      <button id="day" ${locked}>+1 день</button>${skip ? `<button id="skip" ${locked}>До дня ${m.due}</button>` : ""}</div>
    ${skip ? '<p class="muted" style="margin-top:8px">Таймаут через ' + (m.due - m.day) + " дн.</p>" : ""}
    <div class="eyebrow">${finished ? "Итог прогона" : "Доступные действия"}</div><div>${actions}</div>`;
  $("reset").onclick = () => {
    pause();
    step([]);
  };
  if ($("restart")) $("restart").onclick = $("reset").onclick;
  $("undo").onclick = () => step(commands.slice(0, -1));
  $("day").onclick = () => step([...commands, { day: m.day + 1 }]);
  if (skip) $("skip").onclick = () => step([...commands, { day: m.due }]);
  each(
    "[data-index]",
    (b) =>
      (b.onclick = () => {
        const { event, actor } = m.actions[b.dataset.index];
        step([...commands, { event, actor }]);
      }),
  );
  const rows = [{ day: 0, target: sale().initial }, ...m.log].reverse();
  $("journal").innerHTML =
    `<div class="head"><h2>${icon("history")}Журнал событий <small>${rows.length}</small></h2>
    <button class="icon" id="log" title="Скачать журнал" aria-label="Скачать журнал">${icon("download")}</button></div>
    <div class="logs" aria-live="polite">${rows
      .map(
        (r) => `<div class="evt"><span class="symbol">${icon(events[r.event]?.[1] || "doc")}</span>
      <div><strong>${r.event ? stateName(r.target) : "Сделка создана"}</strong>
      <p>${r.event ? esc(r.event) + " · " + esc(party(r.actor) || "Система") : esc(r.target)}</p></div><time>День ${r.day}</time></div>`,
      )
      .join("")}</div>`;
  $("log").onclick = () => download("simulation.json", { source, commands, machine });
}
let revision = 0;
async function step(next) {
  const id = ++revision;
  try {
    const state = next.length ? await api("step", { source, commands: next }) : result.machine;
    if (id !== revision) return false;
    commands = next;
    machine = state;
    renderMachine();
    return true;
  } catch (e) {
    if (id === revision) notify(e.message);
    return false;
  }
}
function pause() {
  ++revision;
  clearTimeout(timer);
  $("routes").disabled = false;
  $("play").innerHTML = icon("play") + "Запустить";
  if (running) {
    running = false;
    renderMachine();
  }
}
$("play").onclick = () => {
  if (running) return pause();
  if (working) return;
  const path = result.paths[$("routes").value];
  if (!path?.events) return;
  running = true;
  $("routes").disabled = true;
  $("play").innerHTML = icon("stop") + "Стоп";
  let i = 0;
  async function advance() {
    if (i === path.events.length) return pause();
    const [event, actor] = path.events[i++];
    const command = event === "TIMEOUT" ? { day: machine.due } : { event, actor };
    if ((await step([...commands, command])) && running) timer = setTimeout(advance, 850);
    else if (running) pause();
  }
  step([]);
  timer = setTimeout(advance, 450);
};
async function runReport() {
  if ($("run").disabled) return;
  $("run").disabled = true;
  $("run").textContent = "Проверяем…";
  try {
    report = await api("report");
    $("export").disabled = false;
    const totals = {
      Совпало: report.passed + " / " + report.total,
      Принято: report.accepted,
      Отклонено: report.total - report.accepted,
      Расхождения: report.total - report.passed,
    };
    $("stats").innerHTML = Object.entries(totals)
      .map(([k, v]) => `<div class="panel"><p>${k}</p><strong>${v}</strong></div>`)
      .join("");
    filterReport();
  } catch (e) {
    notify(e.message);
  } finally {
    $("run").disabled = false;
    $("run").innerHTML = icon("play") + "Прогнать все";
  }
}
function filterReport() {
  if (!report) return;
  const query = $("query").value.toLowerCase(),
    filter = $("filter").value;
  $("results").innerHTML =
    report.results
      .map((r, i) => {
        const ok = r.actual.accepted;
        if (
          !(r.id + " " + r.name).toLowerCase().includes(query) ||
          (filter === "yes" && !ok) ||
          (filter === "no" && ok) ||
          (filter === "diff" && !r.differences.length)
        )
          return "";
        return `<tr><td><button data-row="${i}">${esc(r.name)}</button><p>${esc(r.id)}</p></td>
      <td>${outcome(r.expected.accepted)}</td><td><span class="tag ${ok ? "" : "bad"}">${outcome(ok)}</span></td>
      <td>${esc(r.actual.final_state)}</td><td>${r.differences.length ? '<b class="bad">Расхождение</b>' : '<b class="ok">Совпало</b>'}</td></tr>`;
      })
      .join("") || '<tr><td colspan="5">Нет подходящих сценариев</td></tr>';
  each(
    "[data-row]",
    (b) =>
      (b.onclick = () => {
        const r = report.results[b.dataset.row];
        modal(
          r.name,
          `<p>${esc(r.id)} · ${esc(r.differences.join(", ") || "Результат совпал с ожиданием")}</p>
      <h3>Ожидание и результат</h3>
      <pre>${esc(pretty({ expected: r.expected, actual: r.actual }))}</pre>
      <h3>События</h3>
      ${r.events.map(([d, e, a]) => `<p>День ${d} · ${esc(e)} · ${esc(a)}</p>`).join("")}
      ${r.until_day != null ? "<p>Ждать до дня " + r.until_day + "</p>" : ""}
      <pre>${esc(r.verdict.simulation?.trace.join("\n") || "Переходов нет")}</pre>
      ${findings(r.verdict.findings)}
      <p>В эмуляторе откроется исходный контракт с начала, без условий отдельного теста.</p>
      <button class="btn primary" id="testDsl">Открыть контракт</button>`,
        );
        $("testDsl").onclick = () => {
          if (allowReplace()) {
            $("dialog").close();
            load(catalog.samples[r.contract]);
          }
        };
      }),
  );
}
$("filter").onchange = filterReport;
$("query").oninput = filterReport;
$("run").onclick = runReport;
$("export").onclick = () => download("escrow_scenarios.json", report);
function renderInterview() {
  const s = interview?.spec;
  $("description").readOnly = !!interview;
  $("ask").disabled = !catalog.ai;
  $("ask").textContent = interview ? "Отправить уточнение" : "Отправить в GigaChat";
  $("compose").disabled = !s || !!interview.question;
  $("spec").innerHTML = s
    ? `<p>${esc(s.deal_class)} · ${esc(s.amount ?? "—")} ${esc(s.currency)} · ${esc(s.deadline_days ?? "—")} дн.</p>
    ${s.parties.map((p) => `<p>${esc(p.name)} · ${esc(p.role)}</p>`).join("")}
    ${s.clauses.map((c) => `<div class="note">${esc(c.trigger)} → ${esc(c.action)}</div>`).join("")}
    <button class="btn" id="saveSpec">Скачать DealSpec</button>`
    : "<p>Здесь появятся данные, которые извлечёт интервьюер. Перед генерацией проверьте сумму, сроки и условия.</p>";
  if (s) $("saveSpec").onclick = () => download("deal.json", s);
  $("follow").innerHTML = interview
    ? `<p>${esc(interview.question || "Если в анкете есть ошибки, уточните условия. Если всё верно, нажмите «Создать и проверить DSL».")}</p>
    <textarea id="answer" placeholder="Напишите уточнение"></textarea>`
    : "";
  $("notice").textContent = catalog.ai
    ? "При отправке описания, уточнений и создании DSL данные передаются в GigaChat. Используйте вымышленные реквизиты."
    : "Для генерации укажите GIGACHAT_API_KEY в файле .env в корне проекта и заново запустите start_ui.pyw. Примеры и проверка DSL доступны без ключа.";
}
$("new").onclick = () => {
  interview = null;
  $("description").value = "";
  renderInterview();
};
async function aiRequest(compose) {
  const btn = compose ? $("compose") : $("ask");
  const label = btn.innerHTML;
  const controls = Array.from($("ai").querySelectorAll("button,textarea")).filter((b) => !b.disabled);
  controls.forEach((b) => (b.disabled = true));
  btn.textContent = "Ожидаем GigaChat…";
  try {
    if (compose) {
      if (!allowReplace()) return;
      const before = $("editor").value;
      const response = await api("compose", { spec: interview.spec });
      if (before !== $("editor").value && !allowReplace()) return;
      await load(response.source, response.spec, response.notes);
    } else {
      const data = { text: $("description").value, previous: interview, answer: $("answer")?.value };
      interview = await api("interview", data);
      renderInterview();
    }
  } catch (e) {
    notify(e.message);
  } finally {
    controls.forEach((b) => (b.disabled = false));
    if (!compose && interview) {
      $("compose").disabled = !interview.spec || !!interview.question;
      btn.textContent = "Отправить уточнение";
    } else btn.innerHTML = label;
  }
}
$("ask").onclick = () => aiRequest(false);
$("compose").onclick = () => aiRequest(true);
$("help").onclick = () =>
  modal(
    "Как показать эмулятор",
    `
  <h3>1. Успешная сделка</h3><p>Внесите средства, подтвердите доставку и выберите выплату. Нажмите на узел графа, чтобы увидеть его переходы. Для автоматического показа выберите маршрут под графом и нажмите «Запустить».</p>
  <h3>2. Таймаут и арбитраж</h3><p>Сбросьте прогон. Внесите средства, подтвердите доставку и откройте спор. Выберите решение арбитра или перейдите к дню таймаута. Таймаут имеет приоритет в день истечения срока.</p>
  <h3>3. Ловушка</h3><p>В примерах выберите спор без выхода и откройте «Проверка». В графе можно пройти даже отклонённую сделку. Это безопасная симуляция.</p>
  <h3>4. Свой контракт</h3><p>Откройте файл DSL или измените код во вкладке «Код DSL» и нажмите «Проверить». Здесь работает и критик, поэтому вердикт может отличаться от CLI check.</p>
  <p>Сценарии проверяют отдельный фиксированный набор. Для завершения работы используйте кнопку питания справа вверху.</p>`,
  );
$("stop").onclick = async () => {
  if (!confirm("Остановить эмулятор для всех вкладок?")) return;
  pause();
  clearInterval(pulse);
  try {
    await api("stop");
  } catch (e) {
    notify(e.message);
    return;
  }
  observer.disconnect();
  clearTimeout(toastID);
  document.body.innerHTML =
    '<main class="wrap"><div class="headline"><h1>Эмулятор остановлен</h1></div><p>Вкладку можно закрыть. Для повторного запуска откройте start_ui.pyw.</p></main>';
};
const pulse = setInterval(
  () =>
    api("ping").catch((e) => {
      $("local").textContent = "Нет связи";
      notify(e.message);
      clearInterval(pulse);
    }),
  45000,
);
async function start() {
  catalog = await api("catalog");
  $("count").textContent = catalog.count;
  $("description").value =
    "Иван покупает ноутбук в магазине за 45 000 рублей. Магазин получает оплату после подтверждения доставки Иваном. Если за 7 дней доставки нет, деньги возвращаются Ивану.";
  renderInterview();
  $("samples").add(new Option("Выберите пример", "", true, true));
  $("samples").options[0].disabled = true;
  for (const [id, dsl] of Object.entries(catalog.samples)) {
    const label = dsl.match(/^deal\s+"([^"]+)"/m)?.[1] || id;
    $("samples").add(new Option(variants[id] || label, id));
  }
  await load(catalog.samples.delivery || Object.values(catalog.samples)[0]);
}
start().catch((e) => notify(e.message));
