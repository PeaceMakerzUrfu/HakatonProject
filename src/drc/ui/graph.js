const icons = {
  graph: "M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4",
  layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  stars: "M10 4Q9 12 2 13q7 1 8 9 1-8 8-9-7-1-8-9ZM19 2v6m-3-3h6M5 3v4M3 5h4",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 2.8q-1 .6-1 2M12 17h.01",
  power: "M12 2v10M6 5a9 9 0 1 0 12 0",
  down: "m6 9 6 6 6-6",
  upload: "M4 15v5h16v-5M12 15V3m-6 6 6-6 6 6",
  download: "M4 15v5h16v-5M12 3v12m-6-6 6 6 6-6",
  code: "m7 6-6 6 6 6M17 6l6 6-6 6M14 4l-4 16",
  shield: "M12 2q-4 3-9 3v6q0 7 9 11 9-4 9-11V5q-5 0-9-3M8 12l3 3 5-6",
  expand: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
  plus: "M4 12h16M12 4v16",
  minus: "M4 12h16",
  route:
    "M8 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0h10a3 3 0 0 0 0-6H6a3 3 0 0 1 0-6h10m0 0a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  play: "M6 3l14 9-14 9z",
  stop: "M5 5h14v14H5z",
  box: "M12 2 2 7v10l10 5 10-5V7zM2 7l10 5 10-5M12 22V12M7 4.5l10 5",
  doc: "M5 2h10l4 4v16H5zM14 2v6h5M9 12h6m-6 4h6",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  x: "m6 6 12 12M6 18 18 6",
  laptop: "M4 17V5q0-1 1-1h14q1 0 1 1v12M2 17h20l-1 3H3z",
  check: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
  wallet: "M20 8V6H6a2 2 0 0 1 0-4h12v4M4 4v15q0 2 2 2h14v-5m1-5h-5a2.5 2.5 0 0 0 0 5h5zM16 13.5h.3",
  refund: "M4 4v6h6M4 10a8.5 8.5 0 1 1 2 8M12 7v10m-3-2h6m-6-3h4a2 2 0 1 0 0-4h-1",
  dispute: "M12 3 1.5 21h21zM12 9v5m0 3h.01",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
  undo: "M9 4 3 10l6 6M3 10h11a6 6 0 0 1 0 12",
  reset: "M3 4v6h6M3 10a9 9 0 1 1 1.5 7",
  history: "M3 4v6h6M3 10a9 9 0 1 1 1.5 7M12 7v5l3 2",
  sliders:
    "M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
  send: "M3 10 22 2l-8 19-3-8zM11 13 22 2",
  flag: "M5 22V4q4-3 8 0t8 0v10q-4 3-8 0t-8 0",
};
export const icon = (key) =>
  `<svg class="i" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[key] || icons.doc}"/></svg>`;
export const esc = (text) =>
  String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const names = {
  CREATED: "Создана",
  FUNDED: "Деньги внесены",
  DELIVERED: "Доставлено",
  CONFIRMED: "Подтверждено",
  DISPUTED: "Спор",
  SETTLED: "Выплачено",
  PAID: "Оплачено",
  REFUNDED: "Возврат",
  REVIEWING: "Рассмотрение",
  OPEN: "Открыта",
  DEPOSITED: "Оплачено",
  SUBMITTED: "Сдано",
  REVIEW: "Проверка",
  APPROVED: "Одобрено",
  ACCEPTED: "Принято",
  REJECTED: "Отклонено",
  CANCELLED: "Отменено",
  CANCELED: "Отменено",
  COMPLETED: "Завершено",
  RESERVED: "Резерв",
  ACTIVE: "Аренда",
  INSPECTION: "Осмотр",
  CLAIM: "Претензия",
  HELD: "Удержание",
  REGISTERED: "Регистрация",
  SIGNED: "Подписано",
  REFUND_PENDING: "Ожидание возврата",
  PENDING: "Ожидание",
  QUALIFIED: "Проверено",
  VERIFIED: "Проверено",
  WAITING: "Ожидание",
};
export const stateName = (state) => names[state] || state;
export const events = {
  FUND: ["Внести средства", "wallet", "Взнос"],
  CONFIRM_DELIVERY: ["Подтвердить доставку", "box", "Доставка"],
  CANCEL: ["Отменить сделку", "x", "Отмена"],
  DISPUTE: ["Открыть спор", "dispute", "Спор"],
  PAY: ["Выплатить продавцу", "send", "Выплата"],
  RESOLVE_PAY: ["Решить в пользу продавца", "check", "Выплата"],
  RESOLVE_REFUND: ["Вернуть средства покупателю", "refund", "Возврат"],
  TIMEOUT: ["Сработал таймаут", "clock", "Срок"],
  REVIEW: ["Рассмотреть спор", "doc", "Проверка"],
  REOPEN: ["Возобновить спор", "dispute", "Снова спор"],
  SUBMIT: ["Сдать отчёт", "doc"],
  APPROVE: ["Принять работу", "check"],
  WITHDRAW: ["Отозвать платёж", "refund"],
  HANDOVER: ["Передать ключи", "send"],
  RETURN_KEYS: ["Вернуть ключи", "undo"],
  ACCEPT_RETURN: ["Принять возврат", "check"],
  SIGN: ["Подписать", "doc"],
  REGISTER: ["Зарегистрировать", "doc"],
  ATTEST: ["Подтвердить условие", "check"],
  FAIL_CONDITION: ["Отклонить условие", "x"],
};
export const allEdges = (c) => [
  ...c.transitions,
  ...c.timeouts.map((t) => ({ ...t, event: "TIMEOUT" })),
];
const initials = ["CREATED", "FUNDED", "DELIVERED", "REFUNDED", "DISPUTED", "SETTLED"];
const nodeIcons = {
  FUNDED: "lock",
  DELIVERED: "box",
  REFUNDED: "refund",
  DISPUTED: "dispute",
  SETTLED: "check",
};
const palette = {
  FUNDED: ["#e8effe", "#426fd0"],
  DELIVERED: ["#eeeafd", "#7952c3"],
  DISPUTED: ["#fff1d9", "#c57512"],
  SETTLED: ["#dbf6ed", "#00805f"],
  REFUNDED: ["#e5f1ff", "#296bb3"],
};
function node(state, x, y, contract, machine) {
  const active = machine.state === state,
    past = machine.log.some((r) => r.source === state);
  const terminal = contract.terminals.includes(state);
  const [bg, ink] = palette[state] || ["#e9eff5", "#4a6781"];
  const name = stateName(state);
  const border = active ? "#00796b" : past ? "#65bda7" : "#cdd8e1";
  const fill = active ? "#00796b" : past ? "#e2f8f0" : "white";
  const text = active ? "white" : "#1f3146";
  const short = (str) => (str.length > 17 ? str.slice(0, 16) + "…" : str);
  return `<g transform="translate(${x - 89},${y - 36})" class="node" data-state="${state}" tabindex="0" role="button" aria-label="${state}">
    <title>${state} · ${name}</title>
    ${active ? '<rect x="-5" y="-5" width="188" height="82" rx="18" fill="#b9ece2"/>' : ""}
    <rect x="0" y="3" width="178" height="72" rx="13" fill="#18374a" opacity=".045"/>
    <rect class="frame" width="178" height="72" rx="13" fill="${fill}" stroke="${border}" stroke-width="1.5"/>
    ${terminal ? '<rect x="4" y="4" width="170" height="64" rx="10" stroke="' + border + '" fill="none" opacity=".66"/>' : ""}
    <rect x="13" y="18" width="36" height="36" rx="10" fill="${active ? "#ffffff26" : bg}"/>
    <path d="${icons[nodeIcons[state] || (terminal ? "flag" : "doc")]}" transform="translate(20 25) scale(.92)" fill="none" stroke="${active ? "white" : ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="58" y="32" fill="${text}" font-size="${name.length > 12 ? 12 : 15}" font-weight="600">${short(name)}</text>
    <text x="58" y="51" fill="${active ? "#c3f4ea" : "#64768b"}" font-family="Consolas,monospace" font-size="11.5">${short(state)}</text>
  </g>`;
}

// Геометрия демонстрационной схемы. Сами дуги всегда берутся из AST.
const routes = {
  "0-1": ["M207 80H309", 258, 65],
  "1-2": ["M491 80H593", 542, 65],
  "1-3": ["M372 117V160Q372 172 360 172H128Q116 172 116 184V227", 244, 172],
  "2-4": ["M656 117V160Q656 172 644 172H412Q400 172 400 184V227", 528, 172],
  "2-5": ["M715 117V227", 715, 172],
  "4-3": ["M310 266H207", 258, 251],
  "4-5": ["M490 266H593", 542, 251],
};
function layout(states, groups) {
  if (
    states.length === 7 &&
    states.includes("REVIEWING") &&
    states.every((s) => initials.includes(s) || s === "REVIEWING")
  ) {
    const ids = [...initials, "REVIEWING"];
    const extra = {
      "4-6": ["M368 244V299", 321, 272],
      "6-4": ["M432 299V244", 485, 272],
      "6-3": ["M310 335H128Q116 335 116 323V245", 216, 335],
      "0-1": ["M207 52H309", 258, 37],
      "1-2": ["M491 52H593", 542, 37],
      "1-3": ["M372 89V120Q372 130 362 130H126Q116 130 116 140V170", 244, 130],
      "2-4": ["M656 89V120Q656 130 646 130H410Q400 130 400 140V170", 528, 130],
      "2-5": ["M715 89V170", 715, 130],
      "4-3": ["M310 207H207", 258, 192],
    };
    const key = (a, b) => ids.indexOf(a) + "-" + ids.indexOf(b);
    if (groups.every(([a, b]) => extra[key(a, b)]))
      return {
        w: 800,
        h: 388,
        point: (s) => {
          const i = ids.indexOf(s);
          return i === 6 ? [400, 335] : [116 + (i % 3) * 284, i < 3 ? 52 : 207];
        },
        route: (a, b) => extra[key(a, b)],
      };
  }
  if (
    states.length === 6 &&
    states.every((s) => initials.includes(s)) &&
    groups.every(([a, b]) => routes[initials.indexOf(a) + "-" + initials.indexOf(b)])
  ) {
    return {
      w: 800,
      h: 346,
      point: (s) => {
        const i = initials.indexOf(s);
        return [116 + (i % 3) * 284, i < 3 ? 80 : 266];
      },
      route: (a, b) => routes[initials.indexOf(a) + "-" + initials.indexOf(b)],
    };
  }
  // Для произвольного DSL у каждой связи есть собственная полоса.
  const lanes = [[], []],
    segments = new Map();
  const point = (s) => [400, 63 + states.indexOf(s) * 119];
  for (const [a, b] of groups) {
    const y1 = point(a)[1],
      y2 = point(b)[1],
      low = Math.min(y1, y2),
      high = Math.max(y1, y2);
    const side = y2 > y1 ? 1 : 0,
      dir = side ? 1 : -1;
    let lane = lanes[side].findIndex((end) => end < low);
    if (lane === -1) lane = lanes[side].length;
    lanes[side][lane] = high;
    const x = 400 + dir * (190 + lane * 128),
      start = 400 + dir * 90;
    segments.set(a + "-" + b, [`M${start} ${y1 - 21}H${x}V${y2 + 21}H${start}`, x, (y1 + y2) / 2]);
  }
  const dx = Math.max(0, Math.max(...lanes.map((l) => l.length)) - 2) * 128;
  return {
    w: 800 + dx * 2,
    h: states.length * 119 + 10,
    dx,
    point,
    route: (a, b) => segments.get(a + "-" + b),
  };
}

export function draw(canvas, contract, machine, zoom) {
  const edges = allEdges(contract);
  const states = [
    ...new Set([
      contract.initial,
      ...edges.flatMap((e) => [e.source, e.target]),
      ...contract.terminals,
    ]),
  ];
  const groups = [];
  for (const edge of edges) {
    let pair = groups.find(([a, b]) => a === edge.source && b === edge.target);
    if (!pair) {
      pair = [edge.source, edge.target, []];
      groups.push(pair);
    }
    pair[2].push(edge);
  }
  const { w, h, point, route, dx = 0 } = layout(states, groups);
  const arrows = groups.map(([a, b, items]) => {
    const [path, x, y] = route(a, b);
    const past = machine.log.some((r) => r.source === a && r.target === b);
    const label = items
      .map((e) => (e.days ? e.days + " дн." : events[e.event]?.[2] || e.event))
      .join(" / ");
    const title = items
      .map((e) => (e.days ? "Таймаут " + e.days + " дн." : e.event + " · " + e.actor))
      .join(", ");
    const short = label.length > 18 ? label.slice(0, 17) + "…" : label;
    const width = Math.min(106, short.length * 7 + 12);
    return `<g><title>${title}</title><path d="${path}" class="edge ${past ? "past" : ""}" marker-end="url(#${past ? "done" : "next"})"/>
      <rect x="${x - width / 2}" y="${y - 11}" width="${width}" height="22" rx="6" fill="#fbfcfe"/>
      <text x="${x}" y="${y + 4}" text-anchor="middle" fill="${past ? "#00796b" : "#566b82"}" font-size="13" font-weight="500">${short}</text></g>`;
  });
  const unit = Math.min(canvas.clientWidth / 800, canvas.clientHeight / (h <= 388 ? h : 346));
  canvas.innerHTML = `<svg viewBox="${-(dx || 0)} 0 ${w} ${h}" width="${w * unit * zoom}" height="${h * unit * zoom}" aria-label="Состояния контракта">
    <defs>${["next", "done"].map((id, i) => `<marker id="${id}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M1 1 7 4 1 7" fill="none" stroke="${i ? "#00796b" : "#93a6b7"}" stroke-linecap="round" stroke-width="1.8"/></marker>`).join("")}</defs>
    ${arrows.join("")}${states.map((s) => node(s, ...point(s), contract, machine)).join("")}</svg>`;
  const current = canvas.querySelector('[data-state="' + machine.state + '"]');
  const box = current.getBoundingClientRect(),
    view = canvas.getBoundingClientRect();
  if (box.left < view.left || box.right > view.right)
    canvas.scrollLeft += box.left - view.left + (box.width - view.width) / 2;
  if (box.top < view.top || box.bottom > view.bottom)
    canvas.scrollTop += box.top - view.top + (box.height - view.height) / 2;
}
