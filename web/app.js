"use strict";

const $ = (selector, scope = document) => scope.querySelector(selector);
const form = $("#search");
const input = $("#question");
const engine = $("#engine");
const sheet = $("#sheet");
const about = $("#about");
const desktop = $("#desktop-evidence");
const mobile = matchMedia("(max-width: 760px)");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const motionEase = getComputedStyle(document.documentElement).getPropertyValue("--ease-out").trim();
const guide = $("#guide");
const stepButtons = [...guide.querySelectorAll("[data-step]")];
const guideSteps = [
  {
    description: "O Tema 585 do STJ admite a compensação integral na segunda fase da dosimetria. Leia a primeira parte da tese.",
    sources: [["t585-integral", "Abrir tese"]],
  },
  {
    description: "A segunda parte da tese trata da multirreincidência. Abra o trecho e confira quando a compensação é proporcional.",
    sources: [["t585-parcial", "Abrir trecho destacado"]],
  },
  {
    description: "Veja como a condição muda o resultado. Selecione cada julgado para conferir o fundamento da compensação integral ou parcial.",
    sources: [
      ["resp1947-ementa", "Compensação integral", "Reincidência específica"],
      ["resp2198-voto", "Compensação parcial", "Multirreincidência"],
    ],
  },
];
const keys = ["tribunal", "kind", "from", "to", "fact_date"];
const labels = {
  legislacao: "Legislação", tese: "Tese repetitiva", ementa: "Ementa",
  inteiro_teor: "Inteiro teor · trecho", sumula: "Súmula",
};
const modes = {demo: "Exemplo salvo", extractive: "Acervo local", ollama: "Análise do Ollama", sources: "Busca documental", auto: "Automático"};
const rankingNames = {lexical: "BM25", semantic: "Conceitos", hybrid: "Híbrido", reranked: "Híbrido reordenado"};
let sources = [];
let active = null;
let activity = null;
let opener = null;
let demoData = null;
let guideStep = -1;
let guideTrigger = null;
let currentResult = null;
let scenario = "comparacao";
const conversation = [];
let conversationTopic = "";
const animations = new Map();

function node(tag, value, className) {
  const item = document.createElement(tag);
  if (value !== undefined) item.textContent = value;
  if (className) item.className = className;
  return item;
}

function icon(id) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#i-" + id);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function officialLink(source, label = "Abrir fonte oficial") {
  const link = node("a", label, "official");
  link.href = source.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function displayDate(value) {
  return value.split("-").reverse().join("/");
}

function storageRead(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

const notebookKey = "lastro.notebook.v1";
const reviewsKey = "lastro.reviews.v1";
const notebook = storageRead(notebookKey, []);
const reviews = storageRead(reviewsKey, {});

function persist(key, data) {
  try {
    localStorage.setItem(key, JSON.stringify(data));
    return true;
  } catch {
    $("#announce").textContent = "O navegador não pôde gravar a alteração. Ela está disponível nesta aba.";
    return false;
  }
}

function reviewKey(question, claim) {
  return JSON.stringify([question, claim.text, claim.citations]);
}

function reviewControl(question, claim, index) {
  const details = node("details", undefined, "claim-review");
  details.append(node("summary", "Revisar sustentação"), node("p", "Trecho localizado no acervo. Registre se ele sustenta a afirmação."));
  const rating = node("select");
  rating.setAttribute("aria-label", `Sustentação da afirmação ${index + 1}`);
  for (const text of ["Pendente de revisão", "Sustenta", "Sustenta em parte", "Não sustenta"]) {
    rating.append(node("option", text));
  }
  const note = node("textarea");
  note.setAttribute("aria-label", `Motivo da revisão ${index + 1}`);
  note.placeholder = "Motivo da revisão";
  note.maxLength = 1600;
  const key = reviewKey(question, claim);
  const saved = reviews[key] || {};
  rating.value = saved.rating || "Pendente de revisão";
  note.value = saved.note || "";
  const save = () => {
    reviews[key] = {rating: rating.value, note: note.value};
    persist(reviewsKey, reviews);
  };
  rating.addEventListener("change", save);
  note.addEventListener("input", save);
  details.append(rating, note);
  return details;
}

function renderTrace(data) {
  const details = $("#trace");
  details.hidden = !data.trace;
  if (!data.trace) return;
  const trace = data.trace;
  const list = node("dl", undefined, "trace-grid");
  const timings = [
    ["Busca", data.retrieval_ms], ["Geração", data.generation_ms],
    ["Validação", data.validation_ms], ["Total", data.elapsed_ms],
  ].filter(([, value]) => Number.isFinite(value)).map(([label, value]) => `${label} ${value.toFixed(2)} ms`);
  const activeFilters = Object.entries(trace.filters).filter(([, value]) => value)
    .map(([key, value]) => `${{tribunal: "Tribunal", kind: "Tipo", from: "Início", to: "Fim", fact_date: "Data do fato"}[key]} ${value}`);
  if (trace.fact_date && !trace.filters.fact_date) activeFilters.push(`Data do fato ${trace.fact_date}`);
  const fields = [
    ["Pergunta original", trace.question], ["Ranking", rankingNames[trace.method]],
    ["Consultas auxiliares", trace.alternatives.join(" · ") || "Pergunta original"],
    ["Correções de busca", Object.entries(trace.corrections).map(([before, after]) => `${before} → ${after}`).join(" · ") || "Nenhuma"],
    ["Filtros", activeFilters.join(" · ") || "Todos"],
    ["Motor efetivo", modes[data.generation]],
    ["Afirmações rejeitadas", String(data.rejected)],
    ["Tempo por etapa", timings.join(" · ")],
  ];
  if (trace.contextual_query) fields.splice(1, 0, ["Contexto da conversa usado na busca", trace.contextual_query]);
  if (data.error_type) fields.push(["Estado do motor", data.error_type]);
  if (trace.learned_articles?.length) {
    fields.push(["Sugestões do buscador treinado", trace.learned_articles
      .map(({article, score}) => `Art. ${article} (${score.toFixed(2)})`).join(" · ")]);
  }
  if (trace.model_context) fields.push(["Trechos enviados ao Ollama", trace.model_context.join(" · ")]);
  for (const [label, value] of fields) list.append(node("dt", label), node("dd", value));
  const ranked = node("ol");
  for (const source of trace.ranked) ranked.append(node("li", `${source.title} · ${source.locator}`));
  $("#trace-content").replaceChildren(list, node("h4", "Ordem de recuperação"), ranked);
}

function saveEntry(entry) {
  if (!notebook.some(item => item.id === entry.id)) notebook.unshift({...entry, note: ""});
  if (persist(notebookKey, notebook)) $("#announce").textContent = "Salvo no caderno de pesquisa.";
  renderNotebook();
}

function renderNotebook() {
  const entries = $("#notebook-entries");
  entries.replaceChildren();
  $("#export-notebook").disabled = !notebook.length;
  if (!notebook.length) entries.append(node("p", "Salve uma pesquisa ou um trecho para começar."));
  for (const entry of notebook) {
    const article = node("article", undefined, "notebook-entry");
    article.append(node("h4", entry.title));
    for (const claim of entry.claims || []) article.append(node("p", claim.text));
    for (const source of entry.sources) {
      const row = node("p");
      row.append(officialLink(source, `${source.title} · ${source.locator}`));
      article.append(row);
      if (entry.type === "source") article.append(node("blockquote", source.quote));
    }
    const note = node("textarea");
    note.value = entry.note;
    note.placeholder = "Sua anotação";
    note.maxLength = 4000;
    note.setAttribute("aria-label", `Anotação de ${entry.title}`);
    note.addEventListener("input", () => { entry.note = note.value; persist(notebookKey, notebook); });
    const remove = node("button", "Remover", "quiet");
    remove.type = "button";
    remove.addEventListener("click", () => {
      notebook.splice(notebook.indexOf(entry), 1);
      persist(notebookKey, notebook);
      renderNotebook();
      $("#notebook [data-close]").focus();
    });
    article.append(note, remove);
    entries.append(article);
  }
}

function sourceForNotebook(source) {
  const {id, title, locator, quote, url, date} = source;
  return {id, title, locator, quote, url, date};
}

function researchEntryId(result) {
  return JSON.stringify(["research", result.question, result.trace?.filters, result.claims]);
}

function exportNotebook() {
  const lines = ["# Caderno de pesquisa · Lastro"];
  for (const entry of notebook) {
    lines.push("", `## ${entry.title.replaceAll("\n", " ")}`);
    for (const claim of entry.claims || []) {
      const review = reviews[reviewKey(entry.title, claim)];
      const citations = claim.citations.map(id => {
        const source = entry.sources.find(item => item.id === id);
        return `[${source.locator}](${source.url})`;
      }).join(" · ");
      lines.push("", `- ${claim.text} ${citations}`);
      if (review) lines.push(`  - Revisão: ${review.rating}${review.note ? ` — ${review.note}` : ""}`);
    }
    for (const source of entry.sources) {
      lines.push("", `- [${source.title} · ${source.locator}](${source.url}) · ${displayDate(source.date)}`,
        ...source.quote.split("\n").map(line => `  > ${line}`));
    }
    if (entry.note) lines.push("", "### Anotação", entry.note);
  }
  const url = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], {type: "text/markdown;charset=utf-8"}));
  const link = node("a");
  link.href = url;
  link.download = "lastro-caderno.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function loadCards(url, container, renderItem) {
  container.replaceChildren(node("p", "Carregando…"));
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error();
    const data = await response.json();
    container.replaceChildren(...data.map(renderItem));
  } catch {
    container.replaceChildren(node("p", "Não foi possível abrir os dados locais.", "missing"));
  }
}

function versionCard(source) {
  const card = node("article", undefined, "reference-card");
  const interval = `Desde ${displayDate(source.valid_from)}${source.valid_until ? ` até a véspera de ${displayDate(source.valid_until)}` : ""}`;
  card.append(node("h4", source.version_law), node("p", interval, "document-meta"),
    node("blockquote", source.quote), officialLink(source));
  return card;
}

function comparisonCard(source) {
  const card = node("article", undefined, "reference-card");
  const fields = node("dl", undefined, "comparison-fields");
  for (const [label, value] of [
    ["Fato decisivo", source.comparison.fact], ["Fundamento", source.comparison.reason],
    ["Resultado", source.comparison.outcome],
  ]) fields.append(node("dt", label), node("dd", value));
  card.append(node("h4", source.title), node("p", `${source.body} · ${displayDate(source.date)}`, "document-meta"),
    fields, node("blockquote", source.quote), officialLink(source));
  return card;
}

function readerSections() {
  const vote = sources.find(source => source.kind === "inteiro_teor" && source.process &&
    sources.some(other => other.kind === "ementa" && other.process === source.process));
  if (!vote) return currentResult?.reader_sections ?? [];
  return [
    sources.find(source => source.kind === "ementa" && source.process === vote.process),
    vote,
  ];
}

function coverageCard(topic) {
  const card = node("article", undefined, "reference-card");
  const articles = topic.articles.length > 15
    ? `${topic.articles.length} dispositivos` : topic.articles.map(article => `art. ${article}`).join(", ");
  card.append(node("h4", topic.name), node("p", `${topic.passages} trechos · ${articles}`, "document-meta"),
    node("p", topic.kinds.map(kind => labels[kind]).join(" · ")));
  return card;
}

function reveal(element, pointer, {duration = 180, x = 0, y = 5} = {}) {
  animations.get(element)?.cancel();
  if (!pointer || reducedMotion.matches) return;
  const animation = element.animate(
    [{opacity: .74, transform: `translate(${x}px, ${y}px)`}, {opacity: 1, transform: "translate(0, 0)"}],
    {duration, easing: motionEase},
  );
  animations.set(element, animation);
  animation.finished.catch(() => {}).finally(() => {
    if (animations.get(element) === animation) animations.delete(element);
  });
}

reducedMotion.addEventListener("change", event => {
  if (event.matches) animations.forEach(animation => animation.cancel());
});

function filters() {
  return Object.fromEntries(keys.map(key => [key, $("#" + key).value]));
}

function updateFilters() {
  const count = Object.values(filters()).filter(Boolean).length;
  const badge = $("#filter-count");
  badge.textContent = count;
  badge.hidden = !count;
  $("#to").min = $("#from").value;
  $("#from").max = $("#to").value;
}

function renderPanel(panel) {
  const body = $(".panel-body", panel);
  $(".source-count", panel).textContent = sources.length ? sources.length + (sources.length === 1 ? " trecho" : " trechos") : "";
  if (!sources.length) {
    body.replaceChildren(node("p", "Nenhum trecho recuperado.", "document-meta"));
    return;
  }
  const content = $("#source-template").content.cloneNode(true);
  const tabs = $(".source-tabs", content);
  const save = $(".save-source", content);
  save.addEventListener("click", () => {
    const source = sources.find(item => item.id === active);
    if (!source) return;
    saveEntry({id: `source:${source.id}`, type: "source", title: `${source.title} · ${source.locator}`, sources: [sourceForNotebook(source)]});
    save.setAttribute("aria-pressed", "true");
  });
  for (const [index, source] of sources.entries()) {
    const button = node("button", String(index + 1));
    button.type = "button";
    button.dataset.source = source.id;
    button.setAttribute("aria-label", `Trecho ${index + 1}, ${source.title}, ${source.locator}`);
    button.addEventListener("click", event => selectSource(source.id, {pointer: event.detail > 0}));
    tabs.append(button);
  }
  body.replaceChildren(content);
}

function updateDetail(panel, source) {
  if (!source) return;
  $(".kind", panel).textContent = labels[source.kind];
  $(".date", panel).textContent = source.date_label + " · " + source.date.split("-").reverse().join("/");
  $("h4", panel).textContent = source.title;
  $(".document-meta", panel).textContent = [source.tribunal, source.body, source.process].filter(Boolean).join(" · ");
  const status = $(".source-status", panel);
  status.replaceChildren();
  status.hidden = !source.precedent && !source.valid_from;
  if (source.precedent) {
    const {category, status: state, history, checked_on: checked, url} = source.precedent;
    status.append(node("p", [category, state].filter(Boolean).join(" · ")));
    if (history) status.append(node("p", history));
    if (checked) status.append(officialLink({url}, `Status oficial · consultado em ${displayDate(checked)}`));
  }
  if (source.valid_from) {
    status.append(node("p", `${source.version_law} · vigência a partir de ${displayDate(source.valid_from)}`));
  }
  $(".save-source", panel).setAttribute("aria-pressed", String(notebook.some(item => item.id === `source:${source.id}`)));
  $(".locator", panel).textContent = source.locator;
  const excerpt = $("blockquote", panel);
  const characters = Array.from(source.snapshot);
  excerpt.replaceChildren(node("mark", characters.slice(source.start, source.end).join("")));
  const adjacent = $(".adjacent", panel);
  adjacent.open = false;
  const surrounding = [...characters.slice(0, source.start), ...characters.slice(source.end)].join("").trim();
  adjacent.hidden = !surrounding;
  $("p", adjacent).textContent = surrounding;
  $(".source-detail > .official", panel).href = source.url;
}

function selectSource(id, {trigger, pointer = false} = {}) {
  const changed = id !== active;
  active = id;
  const source = sources.find(item => item.id === active);
  document.querySelectorAll("[data-source]").forEach(button =>
    button.setAttribute("aria-pressed", String(button.dataset.source === active))
  );
  for (const claim of document.querySelectorAll(".claim")) {
    const highlighted = guideStep >= 0 && scenario === "comparacao" && [...claim.querySelectorAll(".cite")].some(button => button.dataset.source === active);
    claim.toggleAttribute("data-guide-focus", highlighted);
  }
  if (changed && source) {
    const visiblePanel = mobile.matches ? sheet : desktop;
    for (const panel of [desktop, sheet]) updateDetail(panel, source);
    reveal($(".source-detail", visiblePanel), pointer && (!mobile.matches || sheet.open), {duration: 150, y: 4});
  }
  if (mobile.matches && trigger) openSheet(trigger);
  if (trigger?.classList.contains("guide-source") && !mobile.matches) {
    const mark = $("mark", desktop);
    if (mark && mark.getBoundingClientRect().bottom > innerHeight - 12) {
      mark.scrollIntoView({block: "nearest", behavior: pointer && !reducedMotion.matches ? "smooth" : "instant"});
    }
  }
  if (sheet.open) {
    const content = $(".panel-body", sheet);
    const mark = $("mark", content);
    if (mark && mark.getBoundingClientRect().bottom > content.getBoundingClientRect().bottom) {
      content.scrollTop += mark.getBoundingClientRect().top - content.getBoundingClientRect().top - 12;
    }
  }
  if (source) $("#announce").textContent = `Trecho selecionado. ${source.title}. ${source.locator}.`;
}

function setGuideStep(index, pointer = false) {
  const previous = guideStep;
  guideStep = index;
  const step = guideSteps[index];
  guide.hidden = false;
  stepButtons.forEach((button, stepIndex) => {
    if (stepIndex === index) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  $("#guide-description").textContent = step.description;
  const options = step.sources
    .filter(([id]) => sources.some(source => source.id === id))
    .map(([id, label, condition]) => {
      const button = node("button", undefined, "guide-source");
      button.type = "button";
      button.dataset.source = id;
      const caption = node("span", label, "guide-source-caption");
      if (condition) {
        button.classList.add("case-choice");
        caption.append(node("small", condition));
      }
      button.append(icon(condition ? "compare" : "quote"), caption);
      button.addEventListener("click", event => selectSource(id, {trigger: button, pointer: event.detail > 0}));
      return button;
    });
  $("#guide-sources").replaceChildren(...options);
  const goingBackFromLast = index === 0 && document.activeElement === $("#guide-back");
  $("#guide-back").disabled = index === 0;
  $("#guide-next span").textContent = index === guideSteps.length - 1 ? "Fazer uma pesquisa" : "Continuar";
  if (goingBackFromLast) stepButtons[0].focus({preventScroll: true});
  selectSource(options[0]?.dataset.source || sources[0]?.id || null, {pointer});
  $("#announce").textContent = `Etapa ${index + 1} de ${guideSteps.length}. ${step.description}`;
  if (index !== previous) reveal($("#guide-scene"), pointer, {duration: 200, x: index >= previous ? 9 : -9, y: 0});
}

function dismissGuide() {
  if (guideStep < 0) return;
  guideStep = -1;
  guide.hidden = true;
  animations.get($("#guide-scene"))?.cancel();
  document.querySelectorAll("[data-guide-focus]").forEach(claim => claim.removeAttribute("data-guide-focus"));
}

async function startGuide(event) {
  const trigger = event.currentTarget;
  const pointer = event.detail > 0;
  showScenario("comparacao");
  if (demoData) {
    activity?.abort();
    activity = null;
    setLoading(false);
    render(demoData, demoData.question);
  } else if (!await fetchResult("/api/demo", {}, "", false)) {
    return;
  }
  guideTrigger = trigger;
  setGuideStep(0, pointer);
  stepButtons[0].focus({preventScroll: true});
  if (guide.getBoundingClientRect().bottom > innerHeight - 230) {
    guide.scrollIntoView({block: "start", behavior: pointer && !reducedMotion.matches ? "smooth" : "instant"});
  }
}

function showScenario(value) {
  scenario = value;
  for (const button of guide.querySelectorAll("[data-scenario]")) {
    button.setAttribute("aria-pressed", String(button.dataset.scenario === value));
  }
  $(".guide-layout").hidden = value !== "comparacao";
  const note = $("#scenario-note");
  note.hidden = value === "comparacao";
  note.textContent = {
    furto: "Confira no art. 155 a definição de furto e a qualificadora.",
    fiscal: "Compare as penas previstas nos arts. 1º e 2º. Depois, pergunte “e a multa?”",
    execucao: "Abra as fontes da Lei de Execução Penal e confira quais dados faltam para estimar a progressão.",
    lacuna: "Confira a lacuna que o acervo identificou para esta pergunta.",
  }[value] ?? "";
}

function openSheet(trigger) {
  if (sheet.open) return;
  opener = trigger;
  sheet.showModal();
}

function renderNextSteps(data, question) {
  const section = $("#research-next");
  const steps = data.suggestions || [];
  section.hidden = !steps.length;
  const list = $("ul", section);
  list.replaceChildren();
  const previous = data.trace?.contextual_query?.slice(0, -(question.length + "\nComplemento: ".length)) || "";
  for (const step of steps) {
    const row = node("li");
    const button = node("button", step.label, "quiet filter-button");
    button.type = "button";
    button.addEventListener("click", event => {
      if (step.action === "coverage") {
        $("#open-about").click();
      } else if (step.action === "date") {
        $("#clarification-date").focus();
      } else if (step.action === "complete" || step.action === "edit") {
        input.value = [previous, question].filter(Boolean).join(" ").slice(0, input.maxLength);
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      } else if (step.action === "sources") {
        const id = active || data.sources[0]?.id;
        if (id) {
          selectSource(id, {trigger: button, pointer: event.detail > 0});
          if (!mobile.matches) $(".source-detail", desktop).scrollIntoView({block: "nearest"});
        }
      } else if (step.action === "clear_filters" || step.action === "local") {
        if (step.action === "clear_filters") {
          for (const key of ["tribunal", "kind", "from", "to"]) $("#" + key).value = "";
          updateFilters();
        } else {
          engine.value = "extractive";
        }
        input.value = question;
        form.elements.intent.value = data.generation === "sources" ? "sources" : "analysis";
        search(event.detail > 0, question, previous);
      }
    });
    row.append(button, node("p", step.detail));
    list.append(row);
  }
}

function render(data, question, focus = false, pointer = false) {
  currentResult = {...data, question};
  const all = new Map(data.sources.map(source => [source.id, source]));
  const cited = [...new Set(data.claims.flatMap(claim => claim.citations))];
  const order = new Set([...cited, ...all.keys()]);
  sources = [...order].map(id => all.get(id));
  const answer = $("#answer-body");
  const run = $("#result-question");
  run.textContent = question;
  $("#answer-label").textContent = data.generation === "sources" ? "BUSCA DOCUMENTAL" : "SÍNTESE COM CITAÇÕES";
  const claims = data.claims.map((claim, claimIndex) => {
    const row = node("div", undefined, "claim");
    const line = node("p", claim.text);
    for (const id of claim.citations) {
      const index = sources.findIndex(source => source.id === id);
      const button = node("button", String(index + 1), "cite");
      button.type = "button";
      button.dataset.source = id;
      button.setAttribute("aria-label", `Abrir citação ${index + 1}, ${sources[index].title}`);
      button.addEventListener("click", event => selectSource(id, {trigger: button, pointer: event.detail > 0}));
      line.append(" ", button);
    }
    row.append(line, reviewControl(question, claim, claimIndex));
    return row;
  });
  answer.replaceChildren(...claims);
  if (data.generation === "sources" && sources.length) {
    const list = node("ol", undefined, "document-results");
    for (const source of sources) {
      const row = node("li");
      const button = node("button", `${source.title} · ${source.locator}`);
      button.type = "button";
      button.dataset.source = source.id;
      button.addEventListener("click", event => selectSource(source.id, {trigger: button, pointer: event.detail > 0}));
      row.append(button, node("small", `${labels[source.kind]} · ${displayDate(source.date)}`));
      list.append(row);
    }
    answer.append(list);
  }
  if (data.missing) answer.append(node("p", data.missing, "missing"));
  const coverage = $("#coverage");
  coverage.hidden = !cited.length;
  let provenance = `${cited.length} ${cited.length === 1 ? "trecho conferido" : "trechos conferidos"} no acervo local.`;
  if (data.generation === "ollama") provenance = "Trechos conferidos no acervo local. Sustentação jurídica a revisar.";
  if (data.fallback) provenance = "Síntese do recorte local. A resposta do Ollama não trouxe afirmações com citações verificáveis.";
  coverage.replaceChildren(icon("check"), node("span", provenance));
  $("#mode-label").textContent = modes[data.mode === "demo" ? "demo" : data.generation || data.mode] || "Pesquisa";
  $("#elapsed").textContent = Number.isFinite(data.elapsed_ms) ?
    (data.elapsed_ms >= 1000 ? `${(data.elapsed_ms / 1000).toFixed(1)} s` : `${Math.max(1, Math.round(data.elapsed_ms))} ms`) : "";
  $("#mobile-count").textContent = sources.length || "";
  $("#open-sources").disabled = !sources.length;
  if (sources.length > cited.length) {
    $(".panel-head h3", desktop).textContent = "Trechos recuperados";
    $("#sheet-title").textContent = "Trechos recuperados";
  } else {
    $(".panel-head h3", desktop).textContent = "Fontes da resposta";
    $("#sheet-title").textContent = "Fontes da resposta";
  }
  for (const panel of [desktop, sheet]) renderPanel(panel);
  $("#clarify").hidden = data.clarification?.field !== "fact_date";
  $("#clarification-date").value = "";
  renderNextSteps(data, question);
  $("#save-research").disabled = false;
  $("#save-research").setAttribute("aria-pressed", String(notebook.some(item => item.id === researchEntryId(currentResult))));
  $("#open-versions").hidden = !sources.some(source => source.version_key === "cp155-animal");
  $("#open-comparison").hidden = sources.filter(source => source.comparison).length < 2;
  $("#open-ranking").hidden = data.scenario !== "fiscal";
  $("#open-reader").hidden = readerSections().length === 0;
  renderTrace(data);
  const conversational = (data.mode !== "demo" || data.scenario === "fiscal") && data.generation !== "sources";
  $("#followup").hidden = !conversational;
  renderConversation(conversational);
  active = null;
  selectSource(sources[0]?.id || null);
  $(".answer").setAttribute("aria-busy", "false");
  $("#announce").textContent = data.missing || `${data.claims.length} afirmações com citações.`;
  if (focus) {
    run.focus({preventScroll: true});
    reveal(answer, pointer, {duration: 180, y: 6});
  }
}

function renderConversation(visible) {
  const previous = conversation.slice(0, -1);
  const history = $("#conversation");
  history.hidden = !visible || !previous.length;
  const turns = previous.map(turn => {
    const item = node("section", undefined, "conversation-turn");
    item.append(node("h4", turn.question));
    for (const claim of turn.claims) {
      const line = node("p", claim.text);
      for (const id of claim.citations) {
        const source = turn.sources.find(entry => entry.id === id);
        if (source) line.append(" ", officialLink(source, `${source.title} · ${source.locator}`));
      }
      item.append(line);
    }
    if (turn.missing) item.append(node("p", turn.missing, "document-meta"));
    return item;
  });
  $("#conversation-turns").replaceChildren(...turns);
}

function setLoading(loading) {
  $(".answer").setAttribute("aria-busy", String(loading));
  $(".searchbox").toggleAttribute("data-loading", loading);
  $(".primary").disabled = loading;
  $(".primary span").textContent = loading ? "Buscando" : "Pesquisar";
  $("#followup button[type='submit']").disabled = loading;
}

async function fetchResult(url, options, question, focus, pointer) {
  activity?.abort();
  const controller = new AbortController();
  activity = controller;
  setLoading(true);
  $("#announce").textContent = "Buscando trechos.";
  try {
    const response = await fetch(url, {...options, signal: controller.signal});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Pesquisa indisponível.");
    if (activity !== controller) return;
    if (data.scenario === "comparacao") demoData = data;
    if (data.demo_only) {
      $("#open-documents").hidden = true;
      engine.value = "extractive";
      engine.closest("label").hidden = true;
    }
    if (data.scenario === "fiscal") {
      conversation.splice(0, conversation.length, {...data, question: data.question});
      conversationTopic = data.question;
    }
    if (url === "/api/research" && data.generation !== "sources") {
      conversation.push({...data, question});
      if (conversation.length > 12) conversation.shift();
      if (!data.trace?.contextual_query) conversationTopic = question;
    }
    render(data, data.question || question, focus, pointer);
    return data;
  } catch (error) {
    if (controller.signal.aborted) return;
    render({sources: [], claims: [], missing: error instanceof TypeError ? "Servidor local indisponível." : error.message,
      mode: engine.value}, question || "Pesquisa indisponível", focus, pointer);
  } finally {
    if (activity === controller) {
      activity = null;
      setLoading(false);
    }
  }
}

function search(pointer, question = input.value, previous = conversationTopic) {
  dismissGuide();
  const intent = form.elements.intent.value;
  return fetchResult("/api/research", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({question, previous: intent === "analysis" ? previous : "",
      filters: filters(), mode: engine.value, intent, method: $("#ranking").value})}, question, true, pointer);
}

form.addEventListener("submit", event => {
  event.preventDefault();
  search(document.body.hasAttribute("data-pointer"));
});

for (const button of document.querySelectorAll("[data-question]")) {
  button.addEventListener("click", event => {
    input.value = button.dataset.question;
    if (form.reportValidity()) search(event.detail > 0, input.value, "");
  });
}
$("#followup").addEventListener("submit", async event => {
  event.preventDefault();
  const field = $("#followup-question");
  const question = field.value.trim();
  if (question.length < 2) return;
  form.elements.intent.value = "analysis";
  const result = await search(document.body.hasAttribute("data-pointer"), question);
  if (result) {
    field.value = "";
    $("#conversation").open = true;
    $("#result-question").scrollIntoView({block: "nearest", behavior: "instant"});
  }
});
$("#new-conversation").addEventListener("click", () => {
  conversation.length = 0;
  conversationTopic = "";
  activity?.abort();
  activity = null;
  setLoading(false);
  $("#followup-question").value = "";
  input.value = "";
  if (demoData) render(demoData, demoData.question);
  input.focus();
});
$("#demo").addEventListener("click", startGuide);
$("#start-guide").addEventListener("click", startGuide);
for (const button of guide.querySelectorAll("[data-scenario]")) {
  button.addEventListener("click", event => {
    const next = button.dataset.scenario;
    if (next === "comparacao") {
      startGuide(event);
      return;
    }
    showScenario(next);
    fetchResult(`/api/demo/${next}`, {}, "", false, event.detail > 0);
  });
}
for (const [index, button] of stepButtons.entries()) {
  button.addEventListener("click", event => setGuideStep(index, event.detail > 0));
}
$("#guide-steps").addEventListener("keydown", event => {
  const offset = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1}[event.key];
  const button = event.target.closest("[data-step]");
  if (offset === undefined || !button) return;
  event.preventDefault();
  const index = Math.max(0, Math.min(stepButtons.length - 1, Number(button.dataset.step) + offset));
  setGuideStep(index);
  stepButtons[index].focus();
});
$("#guide-back").addEventListener("click", event => setGuideStep(guideStep - 1, event.detail > 0));
$("#guide-next").addEventListener("click", event => {
  if (guideStep < guideSteps.length - 1) {
    setGuideStep(guideStep + 1, event.detail > 0);
    return;
  }
  dismissGuide();
  input.focus();
  input.select();
});
$("#guide-dismiss").addEventListener("click", () => {
  dismissGuide();
  guideTrigger?.focus();
});
$("#toggle-filters").addEventListener("click", event => {
  const collapsed = $("#filters").hidden;
  $("#filters").hidden = !collapsed;
  event.currentTarget.setAttribute("aria-expanded", String(collapsed));
});
keys.forEach(key => $("#" + key).addEventListener("change", updateFilters));
$("#clear").addEventListener("click", () => {
  keys.forEach(key => { $("#" + key).value = ""; });
  updateFilters();
});
$("#clarify").addEventListener("submit", event => {
  event.preventDefault();
  $("#fact_date").value = $("#clarification-date").value;
  input.value = currentResult.question;
  form.elements.intent.value = "analysis";
  updateFilters();
  search(document.body.hasAttribute("data-pointer"));
});
$("#open-about").addEventListener("click", () => {
  about.showModal();
  loadCards("/api/coverage", $("#catalog"), coverageCard);
});
$("#open-versions").addEventListener("click", () => {
  $("#versions").showModal();
  loadCards("/api/versions", $("#version-cards"), versionCard);
});
$("#open-comparison").addEventListener("click", () => {
  $("#comparison-cards").replaceChildren(...sources.filter(source => source.comparison).map(comparisonCard));
  $("#comparison").showModal();
});
$("#open-ranking").addEventListener("click", () => {
  $("#ranking-demo").showModal();
  loadCards("/api/demo/ranking", $("#ranking-cards"), ({method, sources: ranked}) => {
    const card = node("article", undefined, "reference-card");
    const list = node("ol");
    for (const source of ranked) {
      const item = node("li");
      item.append(officialLink(source, `${source.title} · ${source.locator}`));
      if (source.expected) item.append(node("span", " · Fonte esperada", "document-meta"));
      list.append(item);
    }
    card.append(node("h4", method === "lexical" ? "Busca textual" : "Busca híbrida com BGE-M3"), list);
    return card;
  });
});
$("#open-reader").addEventListener("click", event => {
  const sections = readerSections();
  if (!sections.length) return;
  const [first] = sections;
  $("#reader-meta").textContent = `${first.title} · ${first.body} · ${displayDate(first.date)}`;
  $("#reader-sections").replaceChildren(...sections.map((source, index) => {
    const card = node("article", undefined, "reference-card");
    card.append(node("h4", index === 0 ? "Trecho da ementa" : "Trecho do voto"),
      node("p", source.locator, "document-meta"),
      node("blockquote", source.quote), officialLink(source));
    return card;
  }));
  $("#reader").showModal();
  reveal($("#reader-sections"), event.detail > 0);
});
$("#save-research").addEventListener("click", () => {
  const {question, claims} = currentResult;
  const cited = new Set(claims.flatMap(claim => claim.citations));
  const references = sources.filter(source => !cited.size || cited.has(source.id)).map(sourceForNotebook);
  const id = researchEntryId(currentResult);
  saveEntry({id, type: "research", title: question, claims, sources: references});
  $("#save-research").setAttribute("aria-pressed", "true");
});
$("#open-notebook").addEventListener("click", () => { renderNotebook(); $("#notebook").showModal(); });
$("#export-notebook").addEventListener("click", exportNotebook);
$("#open-sources").addEventListener("click", event => openSheet(event.currentTarget));
for (const panel of document.querySelectorAll("dialog")) {
  $("[data-close]", panel).addEventListener("click", () => panel.close());
  panel.addEventListener("click", event => {
    if (event.target === panel) {
      const rect = panel.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) panel.close();
    }
  });
}
sheet.addEventListener("close", () => {
  opener?.focus({preventScroll: true});
  opener = null;
});
mobile.addEventListener("change", () => { if (!mobile.matches && sheet.open) sheet.close(); });
document.addEventListener("pointerdown", () => { document.body.dataset.pointer = ""; });
document.addEventListener("keydown", () => { delete document.body.dataset.pointer; });
fetchResult("/api/demo", {}, "", false);
