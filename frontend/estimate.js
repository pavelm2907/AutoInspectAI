// Existing recommendations are imported from the server. New price searches
// are routed through pricingAPI (app.js); no synthetic prices or new routes.
let estimateRows = [],
  estimateReport = null,
  estimateState = "idle",
  estimateError = "",
  estimateKey = "",
  estimateSignature = "",
  estimateVersion = 0,
  edit = null,
  quickPrice = null;
const REVIEW_CONFIDENCE = 0.5;
const partTerms = {
  hood: "капот",
  fender: "крыл",
  "quarter-panel": "крыл",
  "front-bumper": "бампер",
  "back-bumper": "бампер",
  bumper: "бампер",
  "front-door": "двер",
  "back-door": "двер",
  door: "двер",
  headlight: "фар",
  "tail-light": "фонар",
  mirror: "зеркал",
  windshield: "стекл",
  "back-windshield": "стекл",
  "front-window": "стекл",
  "back-window": "стекл",
  window: "стекл",
  roof: "крыш",
  trunk: "багаж",
  grille: "решет",
  "rocker-panel": "порог",
  "license-plate": "номер",
  "front-wheel": "колес",
  "back-wheel": "колес",
  wheel: "колес",
  engine: "двигател",
  gearbox: "коробк",
  clutch: "сцеплен",
  suspension: "подвеск",
  radiator: "радиатор",
  "cooling-system": "охлажден",
  "ac-radiator": "кондиционер",
  airbag: "подушк",
  chassis: "кузов",
  brakes: "тормоз",
  steering: "рулев",
  interior: "салон",
};
const pairedParts = new Set([
  "headlight",
  "tail-light",
  "fender",
  "quarter-panel",
  "front-door",
  "back-door",
  "front-window",
  "back-window",
  "mirror",
  "rocker-panel",
  "front-wheel",
  "back-wheel",
  "door",
  "window",
  "wheel",
]);
const bodyParts = new Set([
  "hood",
  "fender",
  "quarter-panel",
  "front-bumper",
  "back-bumper",
  "bumper",
  "front-door",
  "back-door",
  "door",
  "headlight",
  "tail-light",
  "mirror",
  "windshield",
  "back-windshield",
  "front-window",
  "back-window",
  "window",
  "roof",
  "trunk",
  "grille",
  "rocker-panel",
  "license-plate",
]);
const clone = (x) => JSON.parse(JSON.stringify(x));
function normCode(v) {
  return String(v || "")
    .toLowerCase()
    .replace(/[^\w]+/g, "-")
    .replace(/^-|-$/g, "");
}
function partSide(r) {
  if (r.partSide !== undefined)
    return ["left", "right"].includes(r.partSide) ? r.partSide : "";
  if (["left", "right"].includes(r.side)) return r.side;
  const name = String(r.name || "").toLowerCase();
  return /\bслева\b/u.test(name) ||
    /(?:^|\s)(?:левый|левая|левое|левые|слева)(?:\s|$)/u.test(name)
    ? "left"
    : /(?:^|\s)(?:правый|правая|правое|правые|справа)(?:\s|$)/u.test(name)
      ? "right"
      : "";
}
function persist() {
  try {
    localStorage.setItem(
      estimateKey,
      JSON.stringify({
        schema: 3,
        signature: estimateSignature,
        rows: estimateRows,
      }),
    );
  } catch {}
}
function redrawEstimate() {
  if (tab === 2 || (tab === 3 && !expenseEdit)) render();
}
function riskyRow(r, current) {
  if (
    !r.part_code ||
    !Object.hasOwn(partTerms, r.part_code) ||
    !["repair", "replace"].includes(r.action) ||
    r.requires_confirmation ||
    r.unresolved_repair ||
    (r.sources || []).includes("NLP")
  )
    return true;
  if (!(r.sources || []).includes("YOLO")) return true;
  const indices = (r.evidence || [])
    .map((s) => /^Фото (\d+):/.exec(s))
    .filter(Boolean)
    .map((m) => Number(m[1]) - 1);
  if (!indices.length) return true;
  let found = false;
  for (const i of new Set(indices)) {
    const ds = (current.photos[i]?.damages || []).filter(
      (d) =>
        normCode(d.part_name) === normCode(r.part_code) &&
        (r.damage_types || []).includes(d.class_name),
    );
    if (!ds.length) return true;
    found = true;
    if (
      ds.some(
        (d) =>
          typeof d.confidence !== "number" ||
          !Number.isFinite(d.confidence) ||
          d.confidence < REVIEW_CONFIDENCE ||
          (typeof d.part_coverage === "number" && d.part_coverage < 0.5),
      )
    )
      return true;
  }
  return !found;
}
function descriptionQuotes(r) {
  const text = String(report?.damage_report || "");
  return [
    ...new Set(
      (r.evidence || [])
        .filter((s) => typeof s === "string" && s.startsWith("Описание: "))
        .map((s) => s.slice("Описание: ".length).trim())
        .filter((s) => s && text.includes(s)),
    ),
  ];
}
function quoteHTML(r) {
  if (!(r.sources || []).includes("NLP")) return "";
  const quotes = descriptionQuotes(r);
  return quotes.length
    ? '<blockquote class="description-quote"><small>Из описания</small><span>' +
        quotes.map((s) => "«" + esc(s) + "»").join(" · ") +
        "</span></blockquote>"
    : '<small class="quote-missing">Из описания: фрагмент недоступен</small>';
}
function tariffRange(op) {
  const t = op.tariffs?.[Number(op.chosen)];
  if (!t || t.currency !== "BYN") return null;
  const lo = realNumber(t.price_min);
  if (lo === null) return null;
  const base = {
    lo,
    date: t.checked_on || null,
    provider: String(t.provider || "").trim(),
  };
  if (t.price_kind === "from") return { ...base, hi: null };
  if (t.price_kind === "range") {
    const hi = realNumber(t.price_max);
    return hi !== null && hi >= lo ? { ...base, hi } : null;
  }
  if (t.price_kind === "listed") return { ...base, hi: lo };
  return null;
}
function emptySlot() {
  return { auto: null, manual: null };
}
function autoLabor(r) {
  const ops = r.operations || [];
  if (!ops.length) return null;
  const ranges = ops.map(tariffRange);
  if (ranges.some((x) => !x)) return null;
  const value = ranges.reduce((a, x) => a + x.lo, 0),
    dates = [...new Set(ranges.map((x) => x.date))],
    providers = [...new Set(ranges.map((x) => x.provider || "СТО не указана"))];
  return {
    value,
    minimum: ranges.some((x) => x.hi !== x.lo),
    date: dates.length === 1 ? dates[0] : null,
    source: providers.join(" + "),
    providers,
  };
}
function laborChoicesHTML(r) {
  const ops = r.laborOffers;
  if (!Array.isArray(ops) || !ops.length) return "";
  return (
    '<div id="labor-offers" class="labor-offers"><strong>Предложения СТО</strong>' +
    ops
      .map((op, i) => {
        const choices = (op.tariffs || [])
          .map((t, j) => ({ t, j, range: tariffRange({ ...op, chosen: j }) }))
          .filter((x) => x.range);
        const valid = choices.some((x) => x.j === op.chosen);
        return (
          '<div class="labor-offer"><label for="labor-choice-' +
          i +
          '">' +
          esc(op.label || "Работы") +
          "</label>" +
          (choices.length
            ? '<select id="labor-choice-' +
              i +
              '" data-labor-choice="' +
              i +
              '" aria-label="' +
              esc("СТО: " + (op.label || "Работы")) +
              '" ' +
              (edit.pending.labor ? "disabled" : "") +
              '><option value="" disabled ' +
              (!valid ? "selected" : "") +
              ">Выберите СТО</option>" +
              choices
                .map(
                  ({ t, j, range }) =>
                    '<option value="' +
                    j +
                    '" ' +
                    (j === op.chosen ? "selected" : "") +
                    ">" +
                    esc(
                      (range.provider || "СТО не указана") +
                        " — " +
                        (range.hi !== range.lo ? "от " : "") +
                        money(range.lo) +
                        (range.date ? " · " + dateLabel(range.date) : ""),
                    ) +
                    "</option>",
                )
                .join("") +
              "</select>"
            : '<small class="notice">Подходящих тарифов нет</small>') +
          (valid
            ? "<small>" +
              esc(
                "СТО: " +
                  (tariffRange(op).provider || "не указана") +
                  " · " +
                  (tariffRange(op).date
                    ? dateLabel(tariffRange(op).date)
                    : "дата не указана"),
              ) +
              "</small>"
            : "") +
          "</div>"
        );
      })
      .join("") +
    (!autoLabor({ operations: ops })
      ? '<small class="notice">Выберите тариф для каждой работы или укажите полную цену вручную.</small>'
      : "") +
    "</div>"
  );
}
function normalizeRow(r) {
  r = clone(r);
  r.damage_types = Array.isArray(r.damage_types)
    ? r.damage_types.filter((x) => x && x !== "damaged")
    : [];
  if (
    ["Неуточнённое повреждение", "Не уточнено", "Укажите повреждение"].includes(
      r.customDamage,
    )
  )
    r.customDamage = "";
  if (!r.damage_types.length && r.customDamage) {
    const known = {
      Царапина: "scratch",
      "Царапины / потёртости": "scratch",
      Вмятина: "dent",
      Трещина: "crack",
    };
    const words = r.customDamage.split(",").map((x) => x.trim());
    if (words.every((x) => known[x])) {
      r.damage_types = words.map((x) => known[x]);
      r.customDamage = "";
    }
  }
  r.partSide = partSide(r);
  r.action = ["repair", "replace", "skip"].includes(r.action) ? r.action : "";
  r.manualWork =
    r.manualWork ||
    (r.operations || [])
      .map((o) => o.label)
      .filter(Boolean)
      .join(", ");
  if (!r.priceData) {
    const original = r.autoSnapshot || r;
    r.laborOffers = clone(original.operations || []);
    const labor = autoLabor(original),
      manual = realNumber(r.manualLabor),
      cost = realNumber(r.cost);
    r.priceData = {
      labor: {
        auto: labor,
        manual: manual !== null && !r.manualLaborSource ? manual : null,
      },
      part: emptySlot(),
    };
    if (manual !== null && r.manualLaborSource)
      r.priceData.labor.auto = { value: manual, date: null, minimum: false };
    if (cost !== null) {
      if (r.partPriceSource)
        r.priceData.part.auto = {
          value: cost,
          date: r.partResult?.checked_at || null,
          minimum: false,
          source: "Bamper.by",
          offers: r.partResult?.offers || [],
          search_url: r.partResult?.search_url || null,
        };
      else r.priceData.part.manual = cost;
    }
  }
  for (const field of ["labor", "part"]) {
    r.priceData[field] ??= emptySlot();
    const s = r.priceData[field];
    s.manual = realNumber(s.manual);
    if (realNumber(s.auto?.value) === null) s.auto = null;
    else s.auto.value = realNumber(s.auto.value);
  }
  // Existing manual prices are kept even if the old editor had other metadata.
  return r;
}
function splitRow(r) {
  const types = [...new Set(r.damage_types)];
  if (types.length <= 1) return [r];
  return types.map((type, i) => {
    const a = clone(r);
    a.damage_types = [type];
    a.customDamage = "";
    a.confirmed = false;
    a.userConfirmed = false;
    a.splitReview = true;
    // A grouped recommendation has one work package, not one price per damage.
    // Retain original prices once, on the first row, for explicit review.
    if (i > 0) {
      a.priceData = { labor: emptySlot(), part: emptySlot() };
      a.manualWork = "";
      a.operations = [];
      a.laborOffers = [];
    }
    return a;
  });
}
function startEstimate(force = false) {
  if (!report || (!force && estimateReport === report)) return;
  const current = report,
    version = ++estimateVersion;
  edit = null;
  quickPrice = null;
  estimateReport = current;
  estimateRows = [];
  estimateState = "loading";
  estimateError = "";
  const payload = {
    damage_report: current.damage_report || null,
    photos: current.photos.map((p) => ({
      damages: (p.damages || []).map((d) => ({
        class_name: d.class_name,
        part_name: d.part_name,
        part_coverage: d.part_coverage,
        damage_ratio: d.damage_ratio,
        part_instance: d.part_instance,
      })),
    })),
  };
  estimateKey =
    "estimate.simple.v1." + (current.source || "raw2k") + "." + current.lot;
  estimateSignature = JSON.stringify({
    payload,
    confidence: current.photos.map((p) =>
      (p.damages || []).map((d) => d.confidence ?? null),
    ),
  });
  if (!force)
    try {
      const saved = JSON.parse(localStorage.getItem(estimateKey));
      if (saved?.signature === estimateSignature && Array.isArray(saved.rows)) {
        estimateRows = saved.rows.flatMap((r) => splitRow(normalizeRow(r)));
        estimateState = "ready";
        persist();
        return;
      }
    } catch {}
  request("/repair/recommend", payload)
    .then((data) => {
      if (version !== estimateVersion || report !== current) return;
      if (!Array.isArray(data.rows)) throw Error("Invalid response");
      estimateRows = data.rows.flatMap((r) =>
        splitRow(normalizeRow({ ...r, confirmed: !riskyRow(r, current) })),
      );
      estimateState = "ready";
      persist();
      redrawEstimate();
    })
    .catch(() => {
      if (version !== estimateVersion || report !== current) return;
      estimateState = "error";
      redrawEstimate();
    });
}
function displayPart(r) {
  return (
    r.customPart ||
    (r.part_code ? r.name || partName(r.part_code) : "Деталь не определена")
  );
}
function displayDamage(r) {
  return (
    r.customDamage ||
    (r.damage_types || []).map((x) =>
      x === "other" ? "Другое" : x === "scratch" ? "Царапина" : damageName(x),
    )[0] ||
    "Укажите повреждение"
  );
}
function damageChoice(r) {
  const d = r.damage_types?.[0];
  return ["scratch", "dent", "crack"].includes(d)
    ? d
    : d || r.customDamage
      ? "other"
      : "";
}
function included(r) {
  return (
    r.confirmed === true &&
    !!(r.part_code || r.customPart?.trim()) &&
    !!damageChoice(r) &&
    (!pairedParts.has(r.part_code) || !!partSide(r)) &&
    ["repair", "replace"].includes(r.action)
  );
}
function priceValue(r, k) {
  const s = r.priceData[k];
  return s.cleared ? null : (realNumber(s.manual) ?? realNumber(s.auto?.value));
}
function slotMinimum(r, k) {
  const s = r.priceData[k];
  return s.manual === null && !!s.auto?.minimum;
}
function rowRange(r) {
  const l = priceValue(r, "labor"),
    p = r.action === "replace" ? priceValue(r, "part") : 0,
    lo = (l ?? 0) + (p ?? 0),
    known = Number(l !== null) + Number(r.action === "replace" && p !== null),
    complete = l !== null && p !== null && !r.unresolved_repair;
  return {
    lo,
    hi:
      slotMinimum(r, "labor") ||
      (r.action === "replace" && slotMinimum(r, "part"))
        ? null
        : lo,
    complete,
    known,
  };
}
function estimateTotals(preview = false) {
  const rows = estimateRows
    .map((r, i) =>
      preview && edit?.index === i && included(r)
        ? { ...edit.row, confirmed: true }
        : r,
    )
    .filter(included);
  let lo = 0,
    hi = 0,
    complete = rows.length > 0,
    known = 0;
  for (const r of rows) {
    const t = rowRange(r);
    lo += t.lo;
    hi = hi === null || t.hi === null ? null : hi + t.hi;
    complete &&= t.complete;
    known += t.known;
  }
  return {
    lo,
    hi,
    complete,
    known,
    review: estimateRows.filter((r) => !included(r) && r.action !== "skip")
      .length,
  };
}
function totalText(t) {
  return t?.known ? money(t.lo) : "—";
}
function minLabel(t) {
  return t?.known
    ? t.hi === null
      ? "Ориентировочно · учтена минимальная цена"
      : !t.complete
        ? "Учтены известные цены"
        : "Ориентировочно"
    : "";
}
function slotMeta(r, k) {
  const s = r.priceData[k];
  if (s.manual !== null || s.cleared) return "изменено вами";
  if (s.auto)
    return (
      (s.auto.source || "из базы") +
      ", " +
      (s.auto.date ? dateLabel(s.auto.date) : "дата не указана") +
      (s.auto.minimum ? " · минимальная цена" : "") +
      (s.auto.partial ? " · поиск завершён не полностью" : "")
    );
  return "";
}
function sourceLabel(r) {
  if (r.manual) return "Добавлено вами";
  const s = r.sources || [];
  return s.includes("YOLO") && s.includes("NLP")
    ? "На фото и в описании"
    : s.includes("YOLO")
      ? "Найдено на фото"
      : "";
}
function iconPencil() {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 20l4-1 12-12-3-3L5 16zM15 6l3 3"/></svg>';
}
function iconTrash() {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5"/></svg>';
}
function bamperURL(value) {
  try {
    const u = new URL(value);
    return u.protocol === "https:" &&
      ["bamper.by", "www.bamper.by"].includes(u.hostname) &&
      !u.username &&
      !u.password &&
      !u.port
      ? u.href
      : "";
  } catch {
    return "";
  }
}
function partLinksHTML(r) {
  const a = r.priceData?.part?.auto;
  if (r.action !== "replace" || !a) return "";
  const offers = (Array.isArray(a.offers) ? a.offers : []).filter((o) =>
    bamperURL(o?.url),
  );
  const search = bamperURL(a.search_url);
  if (!offers.length && !search)
    return a.source === "Bamper.by"
      ? "<small>Ссылки на предложения не получены. Повторите поиск.</small>"
      : "";
  return (
    '<div class="part-links">' +
    (offers.length
      ? "<small>" +
        esc("Предложения Bamper.by · медианная цена " + money(a.value)) +
        "</small>" +
        offers
          .map(
            (o) =>
              '<div class="part-offer"><a href="' +
              esc(bamperURL(o.url)) +
              '" target="_blank" rel="noopener noreferrer">' +
              esc(o.title || "Открыть деталь на Bamper.by") +
              "</a>" +
              (realNumber(o.price_byn) !== null
                ? "<small>" + esc(money(realNumber(o.price_byn))) + "</small>"
                : "") +
              "</div>",
          )
          .join("")
      : "") +
    (search
      ? '<a href="' +
        esc(search) +
        '" target="_blank" rel="noopener noreferrer">Все результаты на Bamper.by ↗</a>'
      : "") +
    "</div>"
  );
}
function sideHTML(r) {
  return pairedParts.has(r.part_code)
    ? '<label class="side-label">Сторона детали</label>' +
        segment(
          "side",
          [
            ["left", "Левая"],
            ["right", "Правая"],
          ],
          partSide(r),
        )
    : "";
}
function priceCell(r, i, k) {
  if (k === "part" && r.action !== "replace") return "";
  const n = priceValue(r, k),
    s = r.priceData[k];
  return (
    (quickPrice?.i === i && quickPrice.k === k
      ? '<div class="currency-field"><input class="quick-price" required aria-label="' +
        (k === "labor" ? "Цена ремонта" : "Цена детали") +
        '" type="number" min="0" step="0.01" value="' +
        esc(quickPrice.draft) +
        '"><span>BYN</span></div>'
      : '<button class="cell-value ' +
        (n === null ? "needs-value" : "") +
        '" data-price-row="' +
        i +
        '" data-price-kind="' +
        k +
        '">' +
        (n === null ? "Введите цену" : money(n)) +
        "</button>") +
    (slotMeta(r, k) ? "<small>" + esc(slotMeta(r, k)) + "</small>" : "") +
    (k === "part" ? partLinksHTML(r) : "") +
    ((s.manual !== null || s.cleared) && s.auto
      ? '<button class="text-button" data-revert-row="' +
        i +
        '" data-revert-kind="' +
        k +
        '">вернуть из базы</button>'
      : "")
  );
}
function drawLine({ r, i }) {
  if (edit?.index === i)
    return (
      '<tr class="editing-row"><td colspan="7" id="position-editor">' +
      editorHTML() +
      "</td></tr>"
    );
  return (
    '<tr data-line="' +
    i +
    '"><td><b>' +
    esc(displayPart(r)) +
    "</b>" +
    (sourceLabel(r) ? "<small>" + esc(sourceLabel(r)) + "</small>" : "") +
    quoteHTML(r) +
    "</td><td>" +
    esc(displayDamage(r)) +
    "</td><td>" +
    esc(r.action === "replace" ? "Замена" : "Ремонт") +
    (r.manualWork ? "<small>" + esc(r.manualWork) + "</small>" : "") +
    "</td><td>" +
    priceCell(r, i, "labor") +
    '</td><td class="part-price-cell">' +
    priceCell(r, i, "part") +
    "</td><td><b>" +
    esc(totalText(rowRange(r))) +
    "</b>" +
    (!rowRange(r).complete
      ? '<small class="notice">Не все цены указаны</small>'
      : "<small>" + esc(minLabel(rowRange(r))) + "</small>") +
    '</td><td><div class="row-actions"><button class="row-icon" data-edit="' +
    i +
    '" aria-label="Редактировать" title="Редактировать">' +
    iconPencil() +
    '</button><button class="row-icon danger" data-delete="' +
    i +
    '" aria-label="Удалить" title="Удалить">' +
    iconTrash() +
    "</button></div></td></tr>"
  );
}
function estimatePanel() {
  startEstimate();
  if (estimateState === "loading")
    return surface("<h1>Смета ремонта</h1><p>Подбираем работы и цены…</p>");
  if (estimateState === "error")
    return surface(
      '<h1>Смета ремонта</h1><p>Не удалось получить смету.</p><button id="retry-estimate">Повторить</button>',
    );
  const t = estimateTotals(true),
    rows = estimateRows.map((r, i) => ({ r, i })),
    main = rows.filter((x) => included(x.r)),
    review = rows.filter((x) => !included(x.r) && x.r.action !== "skip");
  return surface(
    '<div class="section-head"><h1>Смета ремонта</h1><button class="primary" id="extra-work">+ Добавить позицию</button></div><div class="table-wrap"><table class="estimate-table"><thead><tr><th>Деталь</th><th>Повреждение</th><th>Необходимый ремонт</th><th>Цена ремонта</th><th>Цена детали</th><th>Итого</th><th>Действия</th></tr></thead><tbody>' +
      main.map(drawLine).join("") +
      (edit?.index === null
        ? '<tr class="editing-row"><td colspan="7" id="position-editor">' +
          editorHTML() +
          "</td></tr>"
        : "") +
      "</tbody></table></div>" +
      (!main.length && !edit
        ? '<p class="empty">Подтверждённых позиций пока нет.</p>'
        : "") +
      '<div class="total"><h2 id="total-label">' +
      (t.complete ? "Итого за ремонт" : "Известная стоимость ремонта") +
      '</h2><div><div class="amount" id="estimate-total">' +
      esc(totalText(t)) +
      '</div><small id="estimate-note">' +
      esc(minLabel(t)) +
      "</small></div></div>" +
      (review.length
        ? '<section class="review"><h2>Проверьте: возможные повреждения</h2>' +
          review
            .map(({ r, i }) =>
              edit?.index === i
                ? '<div class="review-row" id="position-editor">' +
                  editorHTML() +
                  "</div>"
                : '<div class="review-row"><div class="section-head"><div><b>' +
                  esc(displayPart(r)) +
                  "</b><p>" +
                  esc(displayDamage(r)) +
                  "</p>" +
                  quoteHTML(r) +
                  (r.splitReview
                    ? "<small>Несколько повреждений одной детали. Проверьте стоимость, чтобы не учесть одну работу дважды.</small>"
                    : "") +
                  '</div><div class="actions"><button data-edit="' +
                  i +
                  '" class="primary">Добавить в смету</button><button data-delete="' +
                  i +
                  '" class="danger">Убрать</button></div></div></div>',
            )
            .join("") +
          "</section>"
        : "") +
      '<div class="actions"><button id="reset-estimate">Обновить рекомендации</button></div>',
  );
}
const sideNames = {
  fender: ["Переднее левое крыло", "Переднее правое крыло"],
  "quarter-panel": ["Заднее левое крыло", "Заднее правое крыло"],
  "front-door": ["Передняя левая дверь", "Передняя правая дверь"],
  "back-door": ["Задняя левая дверь", "Задняя правая дверь"],
  headlight: ["Левая передняя фара", "Правая передняя фара"],
  "tail-light": ["Левый задний фонарь", "Правый задний фонарь"],
  "front-wheel": ["Переднее левое колесо", "Переднее правое колесо"],
  "back-wheel": ["Заднее левое колесо", "Заднее правое колесо"],
  mirror: ["Левое зеркало", "Правое зеркало"],
};
function partOptions() {
  return Object.keys(partTerms)
    .flatMap((code) =>
      pairedParts.has(code)
        ? ["left", "right"].map((side, i) => ({
            code,
            side,
            name:
              sideNames[code]?.[i] ||
              partName(code) + " · " + (side === "left" ? "слева" : "справа"),
          }))
        : [
            {
              code,
              side: "",
              name: code === "interior" ? "Салон" : partName(code),
            },
          ],
    )
    .sort((a, b) => a.name.localeCompare(b.name, "ru"));
}
function nameFor(r) {
  return (
    r.customPart ||
    (r.part_code
      ? partOptions().find(
          (x) => x.code === r.part_code && x.side === partSide(r),
        )?.name || partName(r.part_code)
      : "")
  );
}
function openEditor(i) {
  if (edit && !confirm("Закрыть несохранённую позицию?")) return;
  quickPrice = null;
  const r = Number.isInteger(i)
    ? clone(estimateRows[i])
    : normalizeRow({
        name: "",
        part_code: null,
        damage_types: [],
        action: "",
        operations: [],
        manual: true,
        confirmed: false,
        sources: [],
      });
  edit = {
    index: i,
    row: r,
    partText: nameFor(r),
    pending: {},
    notices: {},
    report,
  };
  redrawEstimate();
  q("#position-editor")?.scrollIntoView({ block: "nearest" });
}
function segment(key, opts, selected) {
  return (
    '<div class="segment" role="group">' +
    opts
      .map(
        ([value, name]) =>
          '<button type="button" data-' +
          key +
          '="' +
          value +
          '" aria-pressed="' +
          (value === selected) +
          '">' +
          name +
          "</button>",
      )
      .join("") +
    "</div>"
  );
}
function priceAllowed(r, k) {
  if (!r.part_code && !r.customPart) return "Укажите деталь";
  if (pairedParts.has(r.part_code) && !partSide(r))
    return "Укажите сторону детали";
  if (!bodyParts.has(r.part_code))
    return "Для этой позиции цена не определяется, введите вручную";
  const missing = [];
  if (k === "labor") {
    if (!damageChoice(r)) missing.push("повреждение");
    if (!r.action) missing.push("вид ремонта");
  } else if (r.action !== "replace") missing.push("замену");
  return missing.length ? "Укажите " + missing.join(" и ") : "";
}
function canSave(r) {
  return (
    !!(r.part_code || r.customPart?.trim()) &&
    !!damageChoice(r) &&
    ["repair", "replace"].includes(r.action) &&
    priceValue(r, "labor") !== null &&
    (r.action !== "replace" || priceValue(r, "part") !== null) &&
    !Object.values(edit.pending).some(Boolean)
  );
}
function editorPrice(r, k) {
  const n = priceValue(r, k),
    s = r.priceData[k];
  return (
    '<div class="price-entry"><div class="currency-field"><input id="' +
    (k === "labor" ? "edit-labor" : "edit-part-cost") +
    '" type="number" min="0" step="0.01" value="' +
    esc(n ?? "") +
    '" placeholder="Введите цену" aria-label="' +
    (k === "labor" ? "Цена ремонта" : "Цена детали") +
    '"><span>BYN</span></div><button type="button" class="price-search" data-find-price="' +
    k +
    '">' +
    (edit.pending[k]
      ? "Поиск…"
      : k === "labor"
        ? "Найти цену ремонта"
        : "Найти цену детали") +
    '</button></div><small id="price-status-' +
    k +
    '"></small><button type="button" class="text-button ' +
    ((s.manual !== null || s.cleared) && s.auto ? "" : "hidden") +
    '" data-editor-revert="' +
    k +
    '">вернуть из базы</button>'
  );
}
function editorHTML() {
  const r = edit.row;
  return (
    '<div class="inline-editor"><div class="editor-fields"><div class="edit-field"><label for="edit-part">Деталь</label><input id="edit-part" autocomplete="off" value="' +
    esc(edit.partText) +
    '" placeholder="Введите название"><div id="part-results" class="part-results hidden"></div><div id="part-side">' +
    sideHTML(r) +
    '</div><small id="part-hint"></small></div><div class="edit-field"><label>Повреждение</label>' +
    segment(
      "damage",
      [
        ["scratch", "Царапина"],
        ["dent", "Вмятина"],
        ["crack", "Трещина"],
        ["other", "Другое"],
      ],
      damageChoice(r),
    ) +
    '<small id="damage-hint"></small>' +
    (damageChoice(r) === "other" && displayDamage(r) !== "Другое"
      ? "<small>" + esc(displayDamage(r)) + "</small>"
      : "") +
    '</div><div class="edit-field"><label>Необходимый ремонт</label>' +
    segment(
      "action",
      [
        ["repair", "Ремонт"],
        ["replace", "Замена"],
      ],
      r.action,
    ) +
    '<input id="edit-work" value="' +
    esc(r.manualWork || "") +
    '" placeholder="Уточнить работу"><small id="repair-hint"></small></div><div class="edit-field"><label>Цена ремонта</label>' +
    editorPrice(r, "labor") +
    laborChoicesHTML(r) +
    "</div>" +
    (r.action === "replace"
      ? '<div class="edit-field"><label>Цена детали</label>' +
        editorPrice(r, "part") +
        partLinksHTML(r) +
        "</div>"
      : "") +
    '<div class="edit-field"><label>Итого по строке</label><b class="editor-line-total" id="editor-line-total">' +
    esc(totalText(rowRange(r))) +
    '</b><small id="editor-total-note"></small></div></div>' +
    quoteHTML(r) +
    (r.splitReview
      ? '<small class="notice">Не учитывайте повторно одну и ту же работу или запчасть.</small>'
      : "") +
    '<div class="editor-actions"><button id="cancel-editor">Отмена</button><button id="save-editor" class="primary">' +
    (edit.index !== null && included(estimateRows[edit.index] || {})
      ? "Сохранить"
      : "Добавить в смету") +
    "</button></div></div>"
  );
}
function refreshEditor() {
  const el = q("#position-editor");
  if (!edit || !el) return;
  el.innerHTML = editorHTML();
  updateEditor();
}
function updateEditor() {
  if (!edit) return;
  const r = edit.row;
  const hint = (id, text) => {
    const e = q(id);
    if (e) {
      e.textContent = text;
      e.classList.toggle("notice", !!text);
    }
  };
  hint(
    "#part-hint",
    !r.part_code && !r.customPart
      ? "Укажите деталь"
      : pairedParts.has(r.part_code) && !partSide(r)
        ? "Укажите сторону детали"
        : "",
  );
  hint("#damage-hint", damageChoice(r) ? "" : "Укажите повреждение");
  hint("#repair-hint", r.action ? "" : "Укажите вид ремонта");
  for (const k of ["labor", "part"]) {
    const field = q(k === "labor" ? "#edit-labor" : "#edit-part-cost");
    if (!field) continue;
    const err = priceAllowed(r, k),
      n = priceValue(r, k),
      b = q('[data-find-price="' + k + '"]'),
      st = q("#price-status-" + k);
    b.disabled = !!err || !!edit.pending[k];
    b.textContent = edit.pending[k]
      ? "Поиск…"
      : k === "labor"
        ? "Найти цену ремонта"
        : "Найти цену детали";
    st.textContent =
      err ||
      edit.notices[k] ||
      slotMeta(r, k) ||
      (n === null ? "Укажите цену" : "");
    st.classList.toggle("notice", !!err || n === null || !!edit.notices[k]);
    field.classList.toggle("needs-value", n === null);
    q('[data-editor-revert="' + k + '"]')?.classList.toggle(
      "hidden",
      !(
        (r.priceData[k].manual !== null || r.priceData[k].cleared) &&
        r.priceData[k].auto
      ),
    );
  }
  document
    .querySelectorAll("[data-labor-choice]")
    .forEach((x) => (x.disabled = !!edit.pending.labor));
  q("#save-editor").disabled =
    !canSave(r) || (pairedParts.has(r.part_code) && !partSide(r));
  q("#editor-line-total").textContent = totalText(rowRange(r));
  q("#editor-total-note").textContent = minLabel(rowRange(r));
  const t = estimateTotals(true);
  if (q("#estimate-total")) q("#estimate-total").textContent = totalText(t);
  if (q("#estimate-note")) q("#estimate-note").textContent = minLabel(t);
}
function invalidateAuto(r, keys) {
  if (keys.includes("labor")) {
    r.laborOffers = [];
    const panel = q("#labor-offers");
    if (panel) panel.remove();
  }
  if (keys.includes("part")) q("#position-editor .part-links")?.remove();
  for (const k of keys) {
    r.priceData[k].auto = null;
    edit.notices[k] = "";
  }
  edit.generation = (edit.generation || 0) + 1;
  edit.pending = {};
}
function setPartDraft(value, chosen = null) {
  const r = edit.row;
  const match =
    chosen ||
    partOptions().find(
      (x) => x.name.toLowerCase() === value.trim().toLowerCase(),
    ) ||
    Object.keys(partTerms)
      .filter((c) => pairedParts.has(c))
      .map((code) => ({ code, side: "", name: partName(code) }))
      .find((x) => x.name.toLowerCase() === value.trim().toLowerCase());
  const code = match?.code || null,
    side = match?.side || "",
    custom = match ? "" : value.trim();
  if (
    code !== r.part_code ||
    side !== partSide(r) ||
    custom !== (r.customPart || "")
  ) {
    invalidateAuto(r, ["labor", "part"]);
    r.part_code = code;
    r.partSide = side;
    r.customPart = custom;
    r.name = match?.name || custom;
  }
  edit.partText = value;
}
function showSuggestions(value) {
  const el = q("#part-results");
  if (!el) return;
  const options =
    value.trim().length >= 2
      ? partOptions()
          .filter((x) =>
            x.name.toLowerCase().includes(value.trim().toLowerCase()),
          )
          .slice(0, 12)
      : [];
  el.innerHTML = options
    .map(
      (x) =>
        '<button type="button" data-suggest-code="' +
        esc(x.code) +
        '" data-suggest-side="' +
        esc(x.side) +
        '">' +
        esc(x.name) +
        "</button>",
    )
    .join("");
  el.classList.toggle("hidden", !options.length);
}
async function searchPrice(k) {
  if (!edit || edit.pending[k] || priceAllowed(edit.row, k)) return;
  const current = edit,
    gen = edit.generation || 0,
    r = edit.row;
  edit.pending[k] = true;
  edit.notices[k] = "";
  updateEditor();
  await new Promise((resolve) =>
    requestAnimationFrame(() => requestAnimationFrame(resolve)),
  );
  if (edit !== current || gen !== (edit.generation || 0)) return;
  let result = null,
    failed = false;
  try {
    result = await (k === "labor"
      ? pricingAPI.findRepairPrice(
          r.part_code,
          r.damage_types[0] || r.customDamage,
          r.action,
        )
      : pricingAPI.findPartPrice({
          code: r.part_code,
          side: partSide(r),
          listing: report,
        }));
  } catch {
    failed = true;
  }
  if (edit !== current || gen !== (edit.generation || 0)) return;
  edit.pending[k] = false;
  if (k === "labor" && Array.isArray(result?.operations)) {
    r.laborOffers = clone(result.operations);
    const auto = autoLabor({ operations: r.laborOffers });
    if (!auto) {
      r.priceData.labor.auto = null;
      edit.notices.labor = r.laborOffers.some((op) =>
        (op.tariffs || []).some((t, j) => tariffRange({ ...op, chosen: j })),
      )
        ? "Выберите СТО для каждой работы"
        : "Цена не найдена, введите вручную";
      refreshEditor();
      if (!r.laborOffers.some((op) => (op.tariffs || []).length))
        q("#edit-labor")?.focus();
      return;
    }
    result = {
      amount: auto.value,
      currency: "BYN",
      date: auto.date,
      minimum: auto.minimum,
      source: auto.source,
      providers: auto.providers,
    };
  }
  const quote = normalizeQuote(result);
  if (!quote || quote.currency !== "BYN") {
    edit.notices[k] = failed
      ? "Не удалось получить цену. Повторите поиск или введите вручную"
      : "Цена не найдена, введите вручную";
    updateEditor();
    q(k === "labor" ? "#edit-labor" : "#edit-part-cost")?.focus();
    return;
  }
  const s = r.priceData[k];
  s.auto = {
    value: quote.amount,
    date: quote.date || null,
    minimum: !!quote.minimum,
    source: quote.source || null,
    providers: quote.providers || [],
    partial: !!quote.partial,
    offers: quote.offers || [],
    search_url: quote.search_url || null,
  };
  if (
    s.manual !== null &&
    s.manual !== quote.amount &&
    !confirm("Заменить вашу цену на найденную?")
  ) {
    edit.notices[k] = "Сохранена ваша цена";
    refreshEditor();
    return;
  }
  s.manual = null;
  s.cleared = false;
  refreshEditor();
}
function duplicateWork(r) {
  return estimateRows.some(
    (x, i) =>
      i !== edit.index &&
      included(x) &&
      x.action === r.action &&
      ((r.part_code &&
        x.part_code === r.part_code &&
        partSide(x) === partSide(r)) ||
        (!r.part_code &&
          displayPart(x).toLowerCase() === displayPart(r).toLowerCase())) &&
      priceValue(x, "labor") !== null &&
      (priceValue(r, "labor") > 0 ||
        (r.action === "replace" && priceValue(r, "part") > 0)),
  );
}
function saveEdit() {
  const r = edit.row;
  if (!canSave(r) || (pairedParts.has(r.part_code) && !partSide(r))) return;
  if (
    duplicateWork(r) &&
    !confirm(
      "Для этой детали уже есть такая работа. Подтвердите, что новая цена относится к отдельным работам или запчастям, а не дублирует прежнюю.",
    )
  )
    return;
  r.confirmed = true;
  r.userConfirmed = true;
  r.unresolved_repair = false;
  r.name = nameFor(r);
  r.splitReview = false;
  if (edit.index === null) estimateRows.push(r);
  else estimateRows[edit.index] = r;
  edit = null;
  persist();
  redrawEstimate();
}
function finishQuick(save) {
  if (!quickPrice) return;
  const { i, k, draft } = quickPrice;
  if (save) {
    const n = realNumber(draft);
    if (n === null) {
      q(".quick-price")?.reportValidity();
      return;
    }
    estimateRows[i].priceData[k].manual = n;
    estimateRows[i].priceData[k].cleared = false;
    persist();
  }
  quickPrice = null;
  redrawEstimate();
}
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.matches(".quick-price") && quickPrice) {
    quickPrice.draft = t.value;
    return;
  }
  if (!edit || !t.closest("#position-editor")) return;
  const r = edit.row;
  if (t.id === "edit-part") {
    setPartDraft(t.value);
    q("#part-side").innerHTML = sideHTML(r);
    showSuggestions(t.value);
    for (const k of ["labor", "part"])
      if (q(k === "labor" ? "#edit-labor" : "#edit-part-cost"))
        q(k === "labor" ? "#edit-labor" : "#edit-part-cost").value =
          priceValue(r, k) ?? "";
  }
  if (t.id === "edit-work") r.manualWork = t.value;
  if (t.id === "edit-labor" || t.id === "edit-part-cost") {
    const k = t.id === "edit-labor" ? "labor" : "part";
    const s = r.priceData[k];
    s.manual = realNumber(t.value);
    s.cleared = s.manual === null;
    edit.notices[k] = "";
  }
  updateEditor();
});
document.addEventListener("change", (e) => {
  const el = e.target;
  if (!el.matches("[data-labor-choice]") || !edit || edit.pending.labor) return;
  const r = edit.row,
    i = Number(el.dataset.laborChoice),
    j = Number(el.value),
    op = r.laborOffers?.[i];
  if (!op || !Number.isInteger(j) || !tariffRange({ ...op, chosen: j })) return;
  op.chosen = j;
  const s = r.priceData.labor,
    auto = autoLabor({ operations: r.laborOffers });
  s.auto = auto;
  edit.notices.labor = "";
  if (!auto) {
    edit.notices.labor = "Выберите СТО для каждой работы";
    refreshEditor();
    return;
  }
  if (
    s.manual !== null &&
    s.manual !== auto.value &&
    !confirm("Заменить вашу цену на найденную?")
  ) {
    edit.notices.labor = "Сохранена ваша цена";
    refreshEditor();
    return;
  }
  s.manual = null;
  s.cleared = false;
  refreshEditor();
});
document.addEventListener("keydown", (e) => {
  if (e.target.matches(".quick-price") && ["Enter", "Escape"].includes(e.key)) {
    e.preventDefault();
    finishQuick(e.key === "Enter");
  }
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || tab !== 2 || !report) return;
  if (b.closest("#position-editor") && edit) {
    const r = edit.row;
    if (b.id === "cancel-editor") {
      edit = null;
      redrawEstimate();
      return;
    }
    if (b.dataset.suggestCode) {
      const option = partOptions().find(
        (x) =>
          x.code === b.dataset.suggestCode && x.side === b.dataset.suggestSide,
      );
      if (option) {
        setPartDraft(option.name, option);
        refreshEditor();
      }
      return;
    }
    if (b.dataset.side) {
      if (
        pairedParts.has(r.part_code) &&
        ["left", "right"].includes(b.dataset.side) &&
        partSide(r) !== b.dataset.side
      ) {
        invalidateAuto(r, ["labor", "part"]);
        r.partSide = b.dataset.side;
        r.name = nameFor(r);
        edit.partText = r.name;
        refreshEditor();
      }
      return;
    }
    if (b.dataset.damage) {
      if (damageChoice(r) !== b.dataset.damage) {
        r.damage_types = [b.dataset.damage];
        r.customDamage = "";
        invalidateAuto(r, ["labor"]);
        refreshEditor();
      }
      return;
    }
    if (b.dataset.action) {
      if (r.action !== b.dataset.action) {
        r.action = b.dataset.action;
        invalidateAuto(r, ["labor", "part"]);
        refreshEditor();
      }
      return;
    }
    if (b.dataset.findPrice) {
      searchPrice(b.dataset.findPrice);
      return;
    }
    if (b.dataset.editorRevert) {
      r.priceData[b.dataset.editorRevert].manual = null;
      r.priceData[b.dataset.editorRevert].cleared = false;
      edit.notices[b.dataset.editorRevert] = "";
      refreshEditor();
      return;
    }
    if (b.id === "save-editor") {
      saveEdit();
      return;
    }
    return;
  }
  if (b.id === "retry-estimate") {
    startEstimate(true);
    redrawEstimate();
    return;
  }
  if (b.id === "reset-estimate") {
    if (
      confirm(
        "Обновить рекомендации? Ручные изменения текущей сметы будут потеряны.",
      )
    ) {
      startEstimate(true);
      redrawEstimate();
    }
    return;
  }
  if (estimateState !== "ready" || estimateReport !== report) return;
  if (b.id === "extra-work") {
    openEditor(null);
    return;
  }
  if (b.dataset.edit !== undefined) {
    openEditor(Number(b.dataset.edit));
    return;
  }
  if (b.dataset.delete !== undefined) {
    if (edit && !confirm("Закрыть несохранённую позицию?")) return;
    edit = null;
    quickPrice = null;
    estimateRows.splice(Number(b.dataset.delete), 1);
    persist();
    redrawEstimate();
    return;
  }
  if (b.dataset.priceRow !== undefined) {
    if (edit && !confirm("Закрыть несохранённую позицию?")) return;
    edit = null;
    const i = Number(b.dataset.priceRow),
      k = b.dataset.priceKind;
    quickPrice = { i, k, draft: priceValue(estimateRows[i], k) ?? "" };
    redrawEstimate();
    q(".quick-price")?.focus();
    q(".quick-price")?.select();
    return;
  }
  if (b.dataset.revertRow !== undefined) {
    const r = estimateRows[Number(b.dataset.revertRow)];
    r.priceData[b.dataset.revertKind].manual = null;
    r.priceData[b.dataset.revertKind].cleared = false;
    persist();
    redrawEstimate();
  }
});
