const q = (s) => document.querySelector(s),
  esc = (x) =>
    String(x ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const money = (n) =>
  typeof n === "number" && Number.isFinite(n)
    ? new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 }).format(n) +
      " BYN"
    : "—";
let report = null,
  selected = 0,
  tab = 0,
  masks = true,
  busy = false,
  objectUrls = [],
  damageSelection = null,
  damageScope = "photo",
  cabinetSection = "history";
const tabs = ["Осмотр", "Аналоги", "Смета", "Расчёт"];
let importExpanded = false,
  calcPhoto = 0,
  expenses = null,
  expenseEdit = null,
  calcVersion = 0;
// Import configuration: add a source only after its existing import route is supported.
const supportedSources = [
  {
    label: "raw2k",
    name: "RAW2K",
    hosts: ["raw2k.co.uk", "www.raw2k.co.uk"],
    endpoint: "/listings/raw2k/import",
  },
];
q("#supported-sources").textContent =
  "Поддерживаемые площадки: " + supportedSources.map((s) => s.label).join(", ");
function supportedSource(value) {
  try {
    const u = new URL(value);
    return ["http:", "https:"].includes(u.protocol) &&
      !u.username &&
      !u.password &&
      !u.port
      ? supportedSources.find((s) => s.hosts.includes(u.hostname.toLowerCase()))
      : null;
  } catch {
    return null;
  }
}

const names = {
  "lamp broken": "Повреждение оптики",
  dent: "Вмятина",
  scratch: "Царапины / потёртости",
  crack: "Трещина",
  "glass shatter": "Разбитое стекло",
  broken: "Разрушение",
  deformed: "Деформация",
  damaged: "Неуточнённое повреждение",
  leak: "Течь",
  deployed: "Срабатывание",
  corrosion: "Коррозия",
  wear: "Износ",
  "not-running": "Не запускается",
  missing: "Отсутствует",
  "tire flat": "Спущенная шина",
  "front-wheel": "Переднее колесо",
  "back-wheel": "Заднее колесо",
  wheel: "Колесо",
  headlight: "Передняя фара",
  "tail-light": "Задний фонарь",
  "back-bumper": "Задний бампер",
  "front-bumper": "Передний бампер",
  bumper: "Бампер",
  hood: "Капот",
  fender: "Переднее крыло",
  "quarter-panel": "Заднее крыло",
  "front-door": "Передняя дверь",
  "back-door": "Задняя дверь",
  door: "Дверь",
  mirror: "Зеркало",
  roof: "Крыша",
  trunk: "Багажник / крышка багажника",
  windshield: "Лобовое стекло",
  "back-windshield": "Заднее стекло",
  "front-window": "Переднее боковое стекло",
  "back-window": "Заднее боковое стекло",
  window: "Стекло",
  "rocker-panel": "Порог",
  grille: "Решётка радиатора",
  "license-plate": "Номерной знак",
  engine: "Двигатель",
  gearbox: "КПП",
  clutch: "Сцепление",
  suspension: "Подвеска",
  radiator: "Радиатор",
  "cooling-system": "Система охлаждения",
  "ac-radiator": "Радиатор кондиционера",
  airbag: "Подушки безопасности",
  chassis: "Силовая структура",
  brakes: "Тормоза",
  steering: "Рулевое управление",
};
function partName(code) {
  return (
    names[
      String(code || "")
        .toLowerCase()
        .replace(/_/g, "-")
    ] ||
    code ||
    "Не определена"
  );
}
function damageName(code) {
  return names[String(code || "").toLowerCase()] || "Неуточнённое повреждение";
}
function photoPartName(d) {
  const code = String(d.part_name || "")
    .toLowerCase()
    .replace(/[\s_]+/g, "-");
  return typeof d.part_coverage === "number" && d.part_coverage < 0.5
    ? "Деталь не определена"
    : names[code] || "Деталь не определена";
}
function card(title, html) {
  return (
    '<article class="card"><h2>' + esc(title) + "</h2>" + html + "</article>"
  );
}
function photo(p) {
  return (
    p.localUrl ||
    "/inspection-photos/" +
      encodeURIComponent(report.lot) +
      "/" +
      encodeURIComponent(p.filename)
  );
}
function message(text, type = "") {
  const e = q("#message");
  e.textContent = text;
  e.className = type + (text ? "" : " hidden");
  q("#unsupported-manual").classList.add("hidden");
}
function setBusy(value) {
  busy = value;
  for (const e of document.querySelectorAll("#run,#manual-run,#manual-toggle"))
    e.disabled = value;
}
async function request(url, body) {
  const json = !(body instanceof FormData);
  const r = await fetch(url, {
    method: "POST",
    ...(json
      ? {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { body }),
  });
  let d;
  try {
    d = await r.json();
  } catch {
    throw Error("HTTP " + r.status);
  }
  if (!r.ok)
    throw Error(
      typeof d.detail === "string"
        ? d.detail
        : JSON.stringify(d.detail || r.status),
    );
  return d;
}
function setReport(d, urls = []) {
  if (typeof edit !== "undefined") edit = null;
  for (const u of objectUrls) URL.revokeObjectURL(u);
  objectUrls = urls;
  report = {
    ...d,
    photos: d.photos || [],
    receivedAt: d.receivedAt || new Date().toISOString(),
  };
  importExpanded = false;
  calcPhoto = 0;
  expenses = null;
  expenseEdit = null;
  calcVersion++;
  selected = 0;
  tab = 0;
  masks = true;
  damageSelection = null;
  damageScope = "photo";
  q("#manual-form").classList.add("hidden");
  q("#manual-toggle").setAttribute("aria-expanded", "false");
  render();
  startEstimate();
}
function marketLink(url) {
  try {
    let u = new URL(url);
    return u.protocol === "https:" &&
      ["cars.av.by", "auto.kufar.by", "www.kufar.by", "kufar.by"].includes(
        u.hostname,
      ) &&
      !u.username &&
      !u.password &&
      !u.port
      ? u.href
      : "";
  } catch {
    return "";
  }
}
async function analyzeFiles(files) {
  const form = new FormData();
  for (const f of files) form.append("files", f, f.name);
  const data = await request("/predict/batch", form);
  if (!Array.isArray(data.results))
    throw Error("Нет результатов анализа фотографий");
  const urls = [],
    photos = [],
    errors = [];
  for (let i = 0; i < files.length; i++) {
    const result = data.results[i];
    if (!result || result.error) {
      errors.push(files[i].name + ": " + (result?.error || "нет результата"));
      continue;
    }
    const u = URL.createObjectURL(files[i]);
    urls.push(u);
    photos.push({
      ...result,
      width: result.image_width,
      height: result.image_height,
      localUrl: u,
    });
  }
  return { photos, urls, errors };
}
function reportWarning(errors) {
  return errors?.length ? " · Не обработано файлов: " + errors.length : "";
}
q("#form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (busy) return;
  const url = q("#url").value.trim(),
    source = supportedSource(url);
  if (!source) {
    message(
      "Эта площадка пока не поддерживается. Загрузите фото и описание вручную",
      "error",
    );
    q("#unsupported-manual").classList.remove("hidden");
    return;
  }
  setBusy(true);
  message("Импорт объявления, анализ фотографий и поиск аналогов…");
  try {
    const data = await request(source.endpoint, { url });
    if (!Array.isArray(data.photos)) throw Error("Некорректный отчёт");
    setReport({
      ...data,
      source: source.name,
      source_url: data.source_url || url,
    });
    message("Осмотр загружен" + reportWarning(data.errors) + ".", "success");
  } catch (err) {
    message(
      "Не удалось загрузить объявление. Проверьте ссылку или загрузите данные вручную.",
      "error",
    );
  } finally {
    setBusy(false);
  }
});
q("#unsupported-manual").addEventListener("click", () => {
  if (!busy && q("#manual-form").classList.contains("hidden"))
    q("#manual-toggle").click();
  q("#manual-title").focus();
});
q("#manual-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (busy) return;
  const files = Array.from(q("#manual-files").files),
    text = q("#manual-text").value.trim();
  if (files.length > 20 || files.some((f) => f.size > 12_000_000)) {
    message("Не более 20 фото, до 12 МБ каждое.", "error");
    return;
  }
  if (!files.length && !text) {
    message("Добавьте фотографии или описание.", "error");
    return;
  }
  setBusy(true);
  message("Анализ введённых данных…");
  try {
    const data = files.length
      ? await analyzeFiles(files)
      : { photos: [], urls: [], errors: [] };
    if (!data.photos.length && !text)
      throw Error("Не удалось обработать ни одной фотографии");
    setReport(
      {
        title: q("#manual-title").value.trim(),
        lot: "manual-" + Date.now(),
        source: "manual",
        damage_report: text,
        photos: data.photos,
      },
      data.urls,
    );
    message(
      "Ручной осмотр создан" + reportWarning(data.errors) + ".",
      "success",
    );
  } catch (err) {
    message(
      "Не удалось завершить осмотр. Проверьте данные и повторите попытку.",
      "error",
    );
  } finally {
    setBusy(false);
  }
});
function realNumber(v) {
  if (
    v === null ||
    v === undefined ||
    !["number", "string"].includes(typeof v) ||
    (typeof v === "string" && !v.trim())
  )
    return null;
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? n : null;
}
function surface(content) {
  return '<section class="surface">' + content + "</section>";
}
function dateLabel(value) {
  if (!value) return "Не указана";
  const d = new Date(value);
  return Number.isFinite(d.getTime())
    ? d.toLocaleDateString("ru-RU")
    : "Не указана";
}
// Each selectable observation retains its original photo and damage index.
const damageColors = {
  dent: "#fbbf24",
  scratch: "#38bdf8",
  crack: "#fb7185",
  "glass shatter": "#c084fc",
  "lamp broken": "#4ade80",
};
function damageColor(d) {
  return damageColors[d.class_name] || "#e2e8f0";
}
function polygonPoints(d) {
  const p = d.polygon;
  if (
    !Array.isArray(p) ||
    p.length < 3 ||
    p.some(
      (pt) =>
        !Array.isArray(pt) ||
        pt.length < 2 ||
        !Number.isFinite(pt[0]) ||
        !Number.isFinite(pt[1]),
    )
  )
    return "";
  return p.map((pt) => pt[0] + "," + pt[1]).join(" ");
}
function selectedDamage(i, j) {
  return damageSelection?.photo === i && damageSelection?.index === j;
}
function inspection() {
  const p = report.photos[selected],
    ds = Array.isArray(p?.damages) ? p.damages : [];
  if (!p) return surface('<p class="empty">Фотографии не добавлены.</p>');
  const width = realNumber(p.width ?? p.image_width),
    height = realNumber(p.height ?? p.image_height),
    validSize = width > 0 && height > 0;
  const shapes = validSize
    ? ds
        .map((d, i) => ({ d, i }))
        .sort(
          (a, b) =>
            Number(selectedDamage(selected, a.i)) -
            Number(selectedDamage(selected, b.i)),
        )
        .map(({ d, i }) => {
          const points = polygonPoints(d);
          if (!points) return "";
          const active = selectedDamage(selected, i);
          return (
            '<polygon class="damage-shape' +
            (active ? " selected" : "") +
            '" data-damage-index="' +
            i +
            '" points="' +
            points +
            '" fill="' +
            damageColor(d) +
            '" fill-opacity="' +
            (active ? 0.55 : damageSelection?.photo === selected ? 0.1 : 0.25) +
            '" stroke="' +
            damageColor(d) +
            '" stroke-width="' +
            (active ? 5 : 2.5) +
            '" vector-effect="non-scaling-stroke"/>'
          );
        })
        .join("")
    : "";
  const prev = selected === 0 ? "disabled" : "",
    next = selected === report.photos.length - 1 ? "disabled" : "";
  const items = (
    damageScope === "all"
      ? report.photos.map((v, i) => ({ p: v, i }))
      : [{ p, i: selected }]
  ).flatMap(({ p: v, i }) =>
    (Array.isArray(v.damages) ? v.damages : []).map((d, j) => ({ d, i, j })),
  );
  const list = items
    .map(
      ({ d, i, j }) =>
        '<button type="button" class="damage-item" data-damage-photo="' +
        i +
        '" data-damage-index="' +
        j +
        '" aria-pressed="' +
        selectedDamage(i, j) +
        '"><span class="damage-dot" style="--damage-color:' +
        damageColor(d) +
        '" aria-hidden="true"></span><span class="damage-label"><strong>' +
        esc(photoPartName(d)) +
        "</strong><span>" +
        esc(damageName(d.class_name)) +
        "</span>" +
        (damageScope === "all" ? "<small>Фото " + (i + 1) + "</small>" : "") +
        "</span></button>",
    )
    .join("");
  const selectedObservation =
    damageSelection?.photo === selected ? ds[damageSelection.index] : null;
  const missingShape =
    selectedObservation && (!validSize || !polygonPoints(selectedObservation));
  return surface(
    '<div class="inspection-layout"><div class="gallery"><div class="photo-area"><div class="stage"><img class="stage-backdrop" src="' +
      esc(photo(p)) +
      '" alt="" aria-hidden="true">' +
      (validSize
        ? '<svg viewBox="0 0 ' +
          width +
          " " +
          height +
          '" role="img" aria-label="Фото автомобиля"><image width="100%" height="100%" href="' +
          esc(photo(p)) +
          '"/>' +
          (masks ? shapes : "") +
          "</svg>"
        : '<img class="stage-image" src="' +
          esc(photo(p)) +
          '" alt="Фото автомобиля">') +
      '<div class="gallery-controls"><button class="photo-prev" data-step="-1" ' +
      prev +
      ' aria-label="Предыдущее фото">‹</button><span class="photo-counter">Фото ' +
      (selected + 1) +
      " из " +
      report.photos.length +
      '</span><button class="photo-next" data-step="1" ' +
      next +
      ' aria-label="Следующее фото">›</button><label class="mask-toggle"><input id="masks" type="checkbox" ' +
      (masks ? "checked" : "") +
      (!shapes ? " disabled" : "") +
      "> Показать повреждения</label></div></div>" +
      (missingShape
        ? '<p class="photo-note muted">Для этого повреждения отметка на фото недоступна.</p>'
        : "") +
      '</div><div class="thumb-column"><button data-step="-1" ' +
      prev +
      ' aria-label="Предыдущее фото в галерее">↑</button><div class="thumb-list">' +
      report.photos
        .map(
          (v, i) =>
            '<button aria-label="Фото ' +
            (i + 1) +
            '" aria-pressed="' +
            (i === selected) +
            '" data-photo="' +
            i +
            '"><img alt="" src="' +
            esc(photo(v)) +
            '"></button>',
        )
        .join("") +
      '</div><button data-step="1" ' +
      next +
      ' aria-label="Следующее фото в галерее">↓</button></div></div><aside class="damage-panel"><h2>Повреждения</h2><div class="scope-switch" aria-label="Показывать повреждения"><button data-scope="photo" aria-pressed="' +
      (damageScope === "photo") +
      '">На этом фото</button><button data-scope="all" aria-pressed="' +
      (damageScope === "all") +
      '">Все фото</button></div>' +
      (!items.length
        ? '<p class="photo-note">Модель не обнаружила повреждений известных ей типов</p>'
        : "") +
      '<div class="damage-list">' +
      list +
      "</div></aside></div>",
  );
}
function analogs() {
  const m = report.market || {},
    offers = m.offers || [],
    median = realNumber(m.median_byn);
  return surface(
    '<h1>Аналоги</h1><p class="muted">Ориентировочно · медианная цена</p><div class="amount">' +
      money(median) +
      '</div><p class="muted">' +
      (median !== null
        ? "По " +
          esc(m.count ?? offers.length) +
          " объявлениям · Дата получения: " +
          dateLabel(report.receivedAt)
        : "Недостаточно данных для оценки") +
      "</p>" +
      offers
        .map((o) => {
          const url = marketLink(o.url);
          return (
            '<article class="offer"><div><h3>' +
            esc(o.title || m.model || "Объявление") +
            "</h3><p>" +
            esc(o.details || o.comparison || "") +
            "</p>" +
            (url
              ? '<a href="' +
                esc(url) +
                '" target="_blank" rel="noopener">Открыть объявление ↗</a>'
              : "") +
            "</div><b>" +
            money(realNumber(o.price_byn)) +
            "</b></article>"
          );
        })
        .join("") +
      (!offers.length
        ? '<p class="empty">Аналоги не найдены или не загружены.</p>'
        : ""),
  );
}
function cabinet() {
  return surface(
    '<h1>Личный кабинет</h1><section id="profile-section" class="account-section"><h2>Мой профиль</h2><p class="muted">Вход в аккаунт пока не подключён.</p></section><section id="history-section" class="account-section"><h2>История осмотров</h2><div class="table-wrap"><table><thead><tr><th>Дата</th><th>Автомобиль</th><th>Сумма ремонта</th></tr></thead><tbody></tbody></table></div><p class="empty">Сохранение истории пока не подключено.</p><button class="primary" data-tab="0">Начать осмотр</button></section>',
  );
}
// Existing tariff and parts routes; remaining data adapters return null.
// No tariff amounts are invented.
const pricingAPI = {
  async findRepairPrice(part, damage, repair) {
    // Match the existing repair_advisor operation codes, not a broad text search.
    const panels = [
      "hood",
      "fender",
      "quarter-panel",
      "front-door",
      "back-door",
      "door",
      "roof",
      "trunk",
      "rocker-panel",
    ];
    const bumpers = ["front-bumper", "back-bumper", "bumper"];
    const painted = panels.includes(part) || bumpers.includes(part);
    let codes = [];
    if (repair === "replace")
      codes = painted ? ["install", "paint"] : ["install"];
    else if (repair === "repair" && painted) {
      if (damage === "scratch") codes = ["paint"];
      if (damage === "dent" && part !== "rocker-panel")
        codes = bumpers.includes(part)
          ? ["plastic", "paint"]
          : ["body", "paint"];
      if (damage === "crack" && bumpers.includes(part))
        codes = ["plastic", "paint"];
    }
    if (!codes.length) return null;
    const replies = await Promise.all(
      codes.map((code) =>
        request("/repair/tariffs/auto", { part_code: part, code }),
      ),
    );
    // Keep the entire server-provided list, including ambiguous matches.
    const labels = {
      paint: "Подготовка и окраска",
      body: "Кузовной ремонт",
      plastic: "Ремонт пластика",
      install: "Снятие и установка / замена",
    };
    return {
      operations: replies.map((reply, i) => ({
        code: codes[i],
        label: labels[codes[i]],
        tariffs: Array.isArray(reply.tariffs) ? reply.tariffs : [],
        chosen: Number.isInteger(reply.chosen) ? reply.chosen : -1,
      })),
    };
  },
  async findPartPrice(part) {
    const r = part.listing,
      model = String(
        r.market?.model ||
          [r.vehicle?.make || r.make, r.vehicle?.model || r.model]
            .filter(Boolean)
            .join(" "),
      ).trim();
    if (!model || !r.title) return null;
    const year = r.vehicle?.year ?? r.year;
    const title =
      !/\b(?:19|20)\d{2}\b/.test(r.title) &&
      /^(?:19|20)\d{2}$/.test(String(year))
        ? String(year) + " " + r.title
        : r.title;
    const d = await request("/repair/parts/search", {
      model,
      title,
      part_code: part.code,
      side: part.side || null,
    });
    const amount = realNumber(d.median_byn);
    if (
      !["ok", "partial_results"].includes(d.status) ||
      amount === null ||
      amount <= 0
    )
      return null;
    return {
      amount,
      currency: "BYN",
      date: d.checked_at || null,
      source: "Bamper.by",
      partial: d.status === "partial_results",
      offers: Array.isArray(d.offers) ? d.offers : [],
      search_url: d.search_url || null,
    };
  },
  async getListingPrice(listing) {
    const n = realNumber(listing.price_byn ?? listing.vehicle?.price_byn);
    if (n !== null) return { amount: n, currency: "BYN" };
    const p = listing.listing_price ?? listing.price;
    if (
      p &&
      typeof p === "object" &&
      realNumber(p.amount) !== null &&
      ["BYN", "USD", "EUR", "GBP"].includes(p.currency)
    )
      return { amount: realNumber(p.amount), currency: p.currency };
    if (
      realNumber(p) !== null &&
      ["BYN", "USD", "EUR", "GBP"].includes(listing.currency)
    )
      return { amount: realNumber(p), currency: listing.currency };
    return null;
  },
  async getDeliveryDefault(route) {
    return null;
  },
  async calcCustoms(car, customsValue) {
    return null;
  },
  async calcUtilFee(car) {
    return null;
  },
  async getOtherFeesDefault() {
    return null;
  },
  async getExchangeRate(currency, date) {
    return null;
  },
};
const expenseDefs = [
  ["market", "Цена исправной машины в РБ", "аналоги"],
  ["delivery", "Доставка", "справочник"],
  ["customs", "Растаможка", "расчёт"],
  ["util", "Утилизационный сбор", "расчёт"],
  ["other", "Прочие расходы", "справочник"],
];
function listingLink(url) {
  try {
    return supportedSource(url) ? new URL(url).href : "";
  } catch {
    return "";
  }
}
function expenseStorageKey() {
  return (
    "autoinspect.expenses.v1." +
    encodeURIComponent(
      (report.source || "") +
        ":" +
        (report.lot || report.source_url || report.receivedAt),
    )
  );
}
function saveExpenses() {
  if (!expenses || expenses.report !== report) return;
  try {
    localStorage.setItem(
      expenseStorageKey(),
      JSON.stringify(expenses.overrides),
    );
  } catch {}
}
function normalizeQuote(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === "number")
    return realNumber(v) !== null ? { amount: v, currency: "BYN" } : null;
  if (
    typeof v !== "object" ||
    realNumber(v.amount) === null ||
    !["BYN", "USD", "EUR", "GBP"].includes(v.currency || "BYN")
  )
    return null;
  return { ...v, amount: realNumber(v.amount), currency: v.currency || "BYN" };
}
function initExpenses() {
  if (expenses?.report === report) return;
  const state = {
    report,
    auto: {},
    overrides: {},
    rates: {},
    pending: true,
    ratePending: false,
    date: report.receivedAt.slice(0, 10),
    fees: [],
  };
  expenses = state;
  state.auto.market =
    marketMedian() === null
      ? null
      : { amount: marketMedian(), currency: "BYN" };
  const version = calcVersion;
  try {
    const saved = JSON.parse(localStorage.getItem(expenseStorageKey()));
    for (const [k] of expenseDefs)
      if (saved && Object.hasOwn(saved, k) && normalizeQuote(saved[k]))
        state.overrides[k] = normalizeQuote(saved[k]);
  } catch {}
  const car = report.vehicle || report;
  (async () => {
    const safe = (fn) =>
      Promise.resolve()
        .then(fn)
        .catch(() => null);
    const listing = await safe(() => pricingAPI.getListingPrice(state.report));
    const values = await Promise.all([
      Promise.resolve(
        marketMedian() === null
          ? null
          : { amount: marketMedian(), currency: "BYN" },
      ),
      safe(() => pricingAPI.getDeliveryDefault(state.report.route ?? null)),
      safe(() => pricingAPI.calcCustoms(car, listing)),
      safe(() => pricingAPI.calcUtilFee(car)),
      safe(() => pricingAPI.getOtherFeesDefault()),
    ]);
    if (version !== calcVersion || expenses !== state) return;
    const other = values[4];
    if (Array.isArray(other)) {
      const items = other.map((x) => ({
        name: x.name,
        quote: normalizeQuote(x),
      }));
      if (
        items.length &&
        items.every((x) => x.quote && x.quote.currency === "BYN")
      ) {
        state.fees = items;
        values[4] = {
          amount: items.reduce((a, x) => a + x.quote.amount, 0),
          currency: "BYN",
          date: items.every((x) => x.quote.date === items[0].quote.date)
            ? items[0].quote.date
            : null,
        };
      } else values[4] = null;
    }
    expenseDefs.forEach(([k], i) => {
      state.auto[k] = normalizeQuote(values[i]);
    });
    state.pending = false;
    const currencies = [
      ...new Set(
        [...Object.values(state.auto), ...Object.values(state.overrides)]
          .filter((x) => x && x.currency !== "BYN")
          .map((x) => x.currency),
      ),
    ];
    state.ratePending = currencies.length > 0;
    if (tab === 3 && !expenseEdit) render();
    await Promise.all(
      currencies.map(async (c) => {
        const r = await safe(() => pricingAPI.getExchangeRate(c, state.date));
        const rate = realNumber(r?.rate_byn ?? r?.rate);
        if (rate !== null && rate > 0 && r?.date)
          state.rates[c] = { rate, date: r.date };
      }),
    );
    if (version !== calcVersion || expenses !== state) return;
    state.ratePending = false;
    if (tab === 3 && !expenseEdit) render();
  })();
}
function expenseQuote(k) {
  return expenses.overrides[k] ?? expenses.auto[k] ?? null;
}
function expenseValue(k) {
  const v = expenseQuote(k);
  if (!v) return null;
  if (v.currency === "BYN") return v.amount;
  const rate = expenses.rates[v.currency];
  return rate ? Math.round(v.amount * rate.rate * 100) / 100 : null;
}
function marketMedian() {
  return realNumber(report.market?.median_byn);
}
function marketCount() {
  const m = report.market || {};
  return m.count ?? (Array.isArray(m.offers) ? m.offers.length : null);
}
function marketDate() {
  return dateLabel(
    report.market?.checked_at ||
      report.market?.received_at ||
      report.receivedAt,
  );
}
function marketSource() {
  return marketMedian() === null
    ? "Нет данных об аналогах"
    : "по " + (marketCount() ?? "—") + " объявлениям на " + marketDate();
}
function expenseSource(k) {
  if (Object.hasOwn(expenses.overrides, k)) return "введено вами";
  const v = expenses.auto[k];
  if (k === "market") return marketSource();
  if (!v) return "";
  const kind = expenseDefs.find((x) => x[0] === k)[2];
  return kind === "справочник"
    ? kind + ", " + (v.date ? dateLabel(v.date) : "дата не указана")
    : kind;
}
function calculateCosts() {
  const missing = [],
    noRates = [],
    otherMissing = [];
  let other = 0,
    otherKnown = 0;
  const market = expenseValue("market"),
    median = marketMedian();
  if (median === null) missing.push("данные об аналогах");
  if (market === null && median !== null) missing.push("цену исправной машины");
  for (const [k, name] of expenseDefs.slice(1)) {
    const v = expenseValue(k),
      a = expenseQuote(k);
    if (v === null) {
      otherMissing.push(name.toLowerCase());
      if (a && a.currency !== "BYN" && !expenses.rates[a.currency])
        noRates.push(a.currency);
      else missing.push(name.toLowerCase());
    } else {
      other += v;
      otherKnown++;
    }
  }
  const t = estimateState === "ready" ? estimateTotals() : null,
    repairOK = !!(t?.complete && !t.review),
    repair = t?.known ? t.lo : null;
  const messages = [];
  if (expenses.pending) messages.push("Получаем доступные данные");
  if (noRates.length)
    messages.push("Нет курса валют: " + [...new Set(noRates)].join(", "));
  if (missing.length) messages.push("Не хватает: " + missing.join(", "));
  if (!repairOK) messages.push("Завершите смету");
  const value =
    market === null || repair === null ? null : market - repair - other;
  if (!Number.isFinite(other) || (value !== null && !Number.isFinite(value)))
    messages.push("Проверьте суммы расходов");
  return {
    value:
      messages.length || value === null ? null : Math.round(value * 100) / 100,
    market,
    median,
    repair: t,
    repairOK,
    minimum: !!(t?.known && t.hi !== t.lo),
    other: Math.round(other * 100) / 100,
    otherKnown,
    otherMissing,
    note: messages.join(" · "),
    knownCosts: Math.round((other + (repair ?? 0)) * 100) / 100,
    hasKnown: otherKnown > 0 || repair !== null,
  };
}
function expenseRow([k, name]) {
  const v = expenseValue(k),
    a = expenseQuote(k),
    source = expenseSource(k),
    custom = ["customs", "util"].includes(k),
    original =
      a && a.currency !== "BYN"
        ? "<small>Исходная сумма: " +
          esc(a.amount) +
          " " +
          esc(a.currency) +
          "</small>"
        : "";
  let content =
    expenseEdit?.key === k
      ? '<div class="expense-fields"><input class="quick-expense" required data-expense-input="' +
        k +
        '" type="number" min="0" step="0.01" value="' +
        esc(expenseEdit.draft) +
        '" placeholder="Введите сумму" aria-label="Сумма"><select class="expense-currency" aria-label="Валюта">' +
        (k === "market" ? ["BYN"] : ["BYN", "USD", "EUR", "GBP"])
          .map(
            (c) =>
              "<option " +
              (expenseEdit.currency === c ? "selected" : "") +
              ">" +
              c +
              "</option>",
          )
          .join("") +
        "</select></div><small>Enter — сохранить · Esc — отменить</small>"
      : '<button class="cell-value ' +
        (v === null ? "needs-value" : "") +
        '" data-expense="' +
        k +
        '">' +
        (v === null
          ? k === "market"
            ? "Нет данных об аналогах"
            : a
              ? "Нет курса валют"
              : "Введите сумму"
          : money(v)) +
        "</button>";
  return (
    "<tr><td>" +
    esc(name) +
    (custom && v === null
      ? "<small>Рассчитайте по официальному калькулятору таможни Беларуси и введите сумму.</small>"
      : "") +
    (k === "other" && expenses.fees.length
      ? expenses.fees
          .map(
            (x) =>
              "<small>" +
              esc(x.name || "Статья расходов") +
              " · " +
              money(x.quote.amount) +
              "</small>",
          )
          .join("")
      : "") +
    "</td><td>" +
    content +
    original +
    (source &&
    !(
      k === "market" &&
      marketMedian() === null &&
      !Object.hasOwn(expenses.overrides, k)
    )
      ? "<small>" + esc(source) + "</small>"
      : "") +
    (Object.hasOwn(expenses.overrides, k)
      ? '<button class="text-button" data-expense-revert="' +
        k +
        '">' +
        (k === "market"
          ? "вернуть медиану"
          : "вернуть автоматическое значение") +
        "</button>"
      : "") +
    (a && a.currency !== "BYN" && !expenses.rates[a.currency]
      ? '<small class="notice">Нет курса валют</small>'
      : "") +
    "</td></tr>"
  );
}
function rateSummary() {
  const currencies = [
    ...new Set(
      expenseDefs
        .map(([k]) => expenseQuote(k)?.currency)
        .filter((c) => c && c !== "BYN"),
    ),
  ];
  if (!currencies.length) return "Курс НБРБ: не требуется";
  if (currencies.some((c) => !expenses.rates[c]))
    return "Курс НБРБ: нет данных";
  const dates = [
    ...new Set(currencies.map((c) => dateLabel(expenses.rates[c].date))),
  ];
  return "Курс НБРБ: " + dates.join(", ");
}
async function loadExpenseRate(currency, state) {
  if (currency === "BYN" || state.rates[currency]) return;
  try {
    const r = await pricingAPI.getExchangeRate(currency, state.date);
    const rate = realNumber(r?.rate_byn ?? r?.rate);
    if (rate !== null && rate > 0 && r?.date)
      state.rates[currency] = { rate, date: r.date };
  } catch {}
  if (expenses === state && tab === 3 && !expenseEdit) render();
}
function summaryPanel() {
  startEstimate();
  initExpenses();
  const c = calculateCosts(),
    v = report.vehicle || {},
    p = report.photos[calcPhoto] || report.photos[0];
  const link = listingLink(report.source_url),
    data = [
      ["Год выпуска", v.year ?? report.year],
      [
        "Объём двигателя",
        v.engine_capacity ??
          v.engine_cc ??
          v.engine_displacement ??
          report.engine_cc ??
          v.engine,
      ],
      [
        "Площадка",
        report.source === "manual" ? "Ручная загрузка" : report.source,
      ],
      ["Номер лота", report.source === "manual" ? null : report.lot],
      [
        "Дата получения данных",
        report.receivedAt ? dateLabel(report.receivedAt) : null,
      ],
    ].filter(
      ([, x]) =>
        x !== null && x !== undefined && x !== "" && typeof x !== "object",
    );
  const hero =
    '<div class="calc-hero"><div class="calc-gallery">' +
    (p
      ? '<img class="calc-main-photo" src="' +
        esc(photo(p)) +
        '" alt="Фото автомобиля">'
      : '<div class="vehicle-photo-empty">Фото не добавлено</div>') +
    (report.photos.length > 1
      ? '<div class="calc-thumbs">' +
        report.photos
          .map(
            (f, i) =>
              '<button data-calc-photo="' +
              i +
              '" aria-label="Фото ' +
              (i + 1) +
              '" aria-pressed="' +
              (calcPhoto === i) +
              '"><img src="' +
              esc(photo(f)) +
              '" alt=""></button>',
          )
          .join("") +
        "</div>"
      : "") +
    '</div><div class="calc-car"><h2>' +
    esc(report.title || "Автомобиль") +
    '</h2><dl class="calc-data">' +
    data
      .map(
        ([k, x]) => "<div><dt>" + esc(k) + "</dt><dd>" + esc(x) + "</dd></div>",
      )
      .join("") +
    "</dl>" +
    (link
      ? '<a href="' +
        esc(link) +
        '" target="_blank" rel="noopener">Открыть объявление ↗</a>'
      : "") +
    "</div></div>";
  const minNote = c.minimum
    ? "Учтена минимальная стоимость ремонта. Фактические расходы могут быть выше."
    : "";
  const count =
    estimateState === "ready" ? estimateRows.filter(included).length : null;
  const marketText =
    c.median !== null
      ? "Ориентировочно, " + marketSource()
      : "Нет данных об аналогах";
  const manualMarket = Object.hasOwn(expenses.overrides, "market");
  const repairRow =
    '<tr><td>Ремонт <button class="text-button" data-tab="2">Открыть смету</button></td><td>' +
    esc(c.repair ? totalText(c.repair) : "—") +
    (!c.repairOK
      ? '<small class="notice">Завершите смету</small>'
      : c.minimum
        ? "<small>Минимальная стоимость</small>"
        : "<small>Из сметы</small>") +
    "</td></tr>";
  const partial =
    c.value === null && c.hasKnown
      ? "<small>Учтено пока: " +
        money(c.knownCosts) +
        " (без " +
        esc(
          [
            ...c.otherMissing,
            ...(!c.repairOK ? ["неуточнённых работ"] : []),
          ].join(", ") || "пропусков в известных расходах; итог недоступен",
        ) +
        ") </small>"
      : "";
  return surface(
    "<h1>Итоговый расчёт</h1>" +
      hero +
      '<div class="calc-lower"><div class="calc-costs"><h2>Расходы</h2><table class="cost-table"><thead><tr><th>Статья расходов</th><th>Сумма, BYN</th></tr></thead><tbody>' +
      expenseRow(expenseDefs[0]) +
      repairRow +
      expenseDefs.slice(1).map(expenseRow).join("") +
      '</tbody></table><p class="muted">' +
      esc(rateSummary()) +
      '</p></div><div class="calc-results"><article><h3>Цена исправной машины в РБ</h3><div class="amount">' +
      money(c.median) +
      "</div><small>" +
      esc(marketText) +
      "</small>" +
      (c.median !== null && marketCount() !== null && marketCount() < 5
        ? '<small class="notice">Мало объявлений для надёжной оценки</small>'
        : "") +
      (manualMarket
        ? "<small>Для расчёта введено вами: " + money(c.market) + "</small>"
        : "") +
      '</article><article><h3>Стоимость ремонта</h3><div class="amount">' +
      money(c.repair?.known ? c.repair.lo : null) +
      "</div><small>" +
      (!c.repairOK
        ? "Смета не завершена"
        : c.minimum
          ? "Ориентировочно · минимальная стоимость"
          : "Ориентировочно · по текущей смете") +
      '</small></article><article><h3>Прочие расходы</h3><div class="amount">' +
      money(c.otherMissing.length ? null : c.other) +
      "</div><small>Доставка, растаможка, утилизационный сбор и дополнительные расходы</small>" +
      (c.otherMissing.length
        ? '<small class="notice">Не хватает: ' +
          esc(c.otherMissing.join(", ")) +
          "</small>"
        : "") +
      '</article><article class="calc-final"><h3>Ориентировочная стоимость автомобиля с повреждениями</h3><div class="amount">' +
      money(c.value) +
      "</div><small>Исправная − ремонт − прочие расходы</small>" +
      (c.note ? '<small class="notice">' + esc(c.note) + "</small>" : "") +
      partial +
      (minNote ? "<small>" + esc(minNote) + "</small>" : "") +
      '</article><p class="muted">Основа расчёта: Аналоги: ' +
      esc(marketCount() ?? "—") +
      " · Смета: " +
      esc(count ?? "—") +
      " позиций · " +
      esc(rateSummary()) +
      '</p></div></div><div class="calc-footer"><p class="muted">Ориентировочная оценка. Не заменяет осмотр.</p><button disabled title="Скачивание отчёта пока недоступно">Скачать отчёт</button></div>',
  );
}
function finishExpense(save) {
  if (!expenseEdit) return;
  const e = expenseEdit;
  if (save) {
    const n = realNumber(e.draft);
    if (n === null) {
      q(".quick-expense")?.reportValidity();
      return;
    }
    expenses.overrides[e.key] = { amount: n, currency: e.currency };
    saveExpenses();
    loadExpenseRate(e.currency, expenses);
  }
  expenseEdit = null;
  render();
}
document.addEventListener("click", (e) => {
  if (tab !== 3 || !expenses) return;
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.expense) {
    const a = expenseQuote(b.dataset.expense);
    expenseEdit = {
      key: b.dataset.expense,
      draft: a?.amount ?? "",
      currency: a?.currency || "BYN",
    };
    render();
    q(".quick-expense")?.focus();
    q(".quick-expense")?.select();
  }
  if (b.dataset.expenseRevert) {
    delete expenses.overrides[b.dataset.expenseRevert];
    saveExpenses();
    expenseEdit = null;
    render();
  }
});
document.addEventListener("input", (e) => {
  if (e.target.matches(".quick-expense") && expenseEdit)
    expenseEdit.draft = e.target.value;
});
document.addEventListener("change", (e) => {
  if (e.target.matches(".expense-currency") && expenseEdit)
    expenseEdit.currency = e.target.value;
});
document.addEventListener("keydown", (e) => {
  if (!e.target.matches(".quick-expense,.expense-currency")) return;
  if (e.key === "Enter" || e.key === "Escape") {
    e.preventDefault();
    finishExpense(e.key === "Enter");
  }
});

function stepDone(i) {
  if (!report) return false;
  if (i === 0) return true;
  if (i === 1) return marketMedian() !== null;
  if (
    typeof estimateState === "undefined" ||
    estimateState !== "ready" ||
    estimateReport !== report
  )
    return false;
  if (i === 2) {
    const t = estimateTotals();
    return t.complete && !t.review;
  }
  return expenses?.report === report && calculateCosts().value !== null;
}
function render() {
  if (globalThis.DEMO === true && !q("#demo-banner")) {
    const b = document.createElement("div");
    b.id = "demo-banner";
    b.className = "demo-banner";
    b.textContent = "Демо-данные";
    q("main").prepend(b);
  }
  q(".tabs").innerHTML = tabs
    .map((x, i) => {
      const locked = !report && i !== 0;
      return (
        '<button data-tab="' +
        i +
        '" ' +
        (tab === i ? 'aria-current="page" ' : "") +
        (locked
          ? 'disabled aria-disabled="true" title="Сначала загрузите осмотр"'
          : "") +
        '><span class="nav-index">' +
        (i + 1) +
        "</span><span>" +
        x +
        '</span><span class="nav-state">' +
        (locked
          ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>'
          : stepDone(i)
            ? "✓"
            : "") +
        "</span></button>"
      );
    })
    .join("");
  q("#current-title").textContent = report?.title || "Новый осмотр";
  q("#current-title").title = report?.title || "Новый осмотр";
  q("#import-compact").classList.toggle(
    "hidden",
    tab !== 0 || !report || importExpanded,
  );
  if (report) {
    const url = listingLink(report.source_url);
    q("#import-source").innerHTML =
      "<b>" +
      esc(
        report.source === "manual" ? "Ручная загрузка" : report.source || "",
      ) +
      "</b>" +
      (url
        ? ' <a href="' +
          esc(url) +
          '" target="_blank" rel="noopener">' +
          esc(url) +
          "</a>"
        : "");
  }
  q("#import-card").classList.toggle(
    "hidden",
    tab !== 0 || (!!report && !importExpanded),
  );
  q("#import-card").classList.toggle("home-card", !report);
  q("#home-steps").classList.toggle("hidden", !!report);
  q("#intro-text").classList.toggle("hidden", !!report);
  q("#import-title").textContent = report
    ? "Новый осмотр"
    : "Оцените автомобиль перед покупкой";
  if (tab === 4) {
    q("#body").innerHTML = cabinet();
    return;
  }
  if (!report) {
    q("#body").innerHTML =
      tab === 0
        ? ""
        : surface(
            '<div class="empty-state"><h1>' +
              esc(tabs[tab]) +
              "</h1><p>Начните осмотр, чтобы получить " +
              ({
                1: "аналогичные объявления",
                2: "смету ремонта",
                3: "оценку автомобиля",
              }[tab] || "результаты") +
              '.</p><button class="primary" data-tab="0">Начать осмотр</button></div>',
          );
    return;
  }
  q("#body").innerHTML =
    tab === 0
      ? inspection()
      : tab === 1
        ? analogs()
        : tab === 2
          ? estimatePanel()
          : summaryPanel();
  if (tab === 2 && edit) updateEditor();
  if (tab === 0) {
    const container = q(".thumb-list"),
      active = container?.querySelector("[aria-pressed=true]");
    if (active) {
      const top = active.offsetTop,
        bottom = top + active.offsetHeight;
      if (top < container.scrollTop) container.scrollTop = top;
      else if (bottom > container.scrollTop + container.clientHeight)
        container.scrollTop = bottom - container.clientHeight;
    }
  }
}
const themeIcons = {
  dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19"/></svg>',
  light:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true"><path d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z"/></svg>',
};
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const b = q("#theme-toggle"),
    label = theme === "dark" ? "Включить светлую тему" : "Включить тёмную тему";
  b.innerHTML = themeIcons[theme];
  b.setAttribute("aria-label", label);
  b.title = label;
  try {
    localStorage.setItem("autoinspect.theme", theme);
  } catch {}
}
let initialTheme = "dark";
try {
  if (localStorage.getItem("autoinspect.theme") === "light")
    initialTheme = "light";
} catch {}
setTheme(initialTheme);
function closeAccount() {
  q("#account-menu").classList.add("hidden");
  q("#account-toggle").setAttribute("aria-expanded", "false");
}
function goToTab(i) {
  if (!report && i > 0 && i < 4) return;
  if (i < 0 || i > 4) return;
  if (i !== tab && expenseEdit && !confirm("Закрыть несохранённую сумму?"))
    return;
  if (i !== 2 && typeof quickPrice !== "undefined" && quickPrice) {
    if (!confirm("Закрыть несохранённую цену?")) return;
    quickPrice = null;
  }
  if (i !== 2 && typeof edit !== "undefined" && edit) {
    if (!confirm("Закрыть несохранённую позицию?")) return;
    edit = null;
  }
  expenseEdit = null;
  tab = i;
  closeAccount();
  render();
  window.scrollTo(0, 0);
}
q(".brand").addEventListener("click", (e) => {
  e.preventDefault();
  goToTab(0);
});
function choosePhoto(i) {
  selected = Math.max(0, Math.min(report.photos.length - 1, i));
  damageSelection = null;
  render();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!e.target.closest(".account-wrap")) closeAccount();
  if (!b) return;
  if (b.id === "theme-toggle") {
    setTheme(
      document.documentElement.dataset.theme === "dark" ? "light" : "dark",
    );
    return;
  }
  if (b.id === "account-toggle") {
    const open = q("#account-menu").classList.toggle("hidden") === false;
    b.setAttribute("aria-expanded", String(open));
    return;
  }
  if (b.dataset.cabinet) {
    cabinetSection = b.dataset.cabinet;
    goToTab(4);
    q(
      "#" + (cabinetSection === "profile" ? "profile" : "history") + "-section",
    )?.scrollIntoView({ block: "nearest" });
    return;
  }
  if (b.id === "manual-toggle") {
    const f = q("#manual-form");
    f.classList.toggle("hidden");
    b.setAttribute("aria-expanded", String(!f.classList.contains("hidden")));
    if (!f.classList.contains("hidden")) q("#manual-title").focus();
    return;
  }
  if (b.dataset.tab !== undefined) {
    goToTab(Number(b.dataset.tab));
    return;
  }
  if (!report) return;
  if (b.id === "new-inspection") {
    importExpanded = true;
    q("#url").value = "";
    message("");
    render();
    q("#url").focus();
    return;
  }
  if (b.dataset.calcPhoto !== undefined) {
    calcPhoto = Number(b.dataset.calcPhoto);
    render();
    return;
  }
  if (b.dataset.damagePhoto !== undefined) {
    const i = Number(b.dataset.damagePhoto),
      j = Number(b.dataset.damageIndex);
    if (!report.photos[i]?.damages?.[j]) return;
    selected = i;
    damageSelection = { photo: i, index: j };
    masks = true;
    render();
    const active = q(".damage-item[aria-pressed=true]");
    if (active) {
      active.focus({ preventScroll: true });
      const list = q(".damage-list");
      const top = active.offsetTop,
        bottom = top + active.offsetHeight;
      if (top < list.scrollTop) list.scrollTop = top;
      else if (bottom > list.scrollTop + list.clientHeight)
        list.scrollTop = bottom - list.clientHeight;
    }
    return;
  }
  if (b.dataset.scope) {
    damageScope = b.dataset.scope;
    render();
    q('[data-scope="' + damageScope + '"]')?.focus({ preventScroll: true });
    return;
  }
  if (b.dataset.photo !== undefined) {
    choosePhoto(Number(b.dataset.photo));
    return;
  }
  if (b.dataset.step !== undefined) {
    choosePhoto(selected + Number(b.dataset.step));
    return;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !q("#account-menu").classList.contains("hidden")) {
    closeAccount();
    q("#account-toggle").focus();
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "masks") {
    masks = e.target.checked;
    if (!masks) damageSelection = null;
    render();
    q("#masks")?.focus({ preventScroll: true });
  }
});
render();
