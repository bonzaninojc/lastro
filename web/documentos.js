"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const sheet = $("#doc-source-sheet");
const mobile = matchMedia("(max-width: 760px)");
const workspace = $("#doc-workspace");
const results = $("#doc-results");
const desktopSource = $("#desktop-doc-source .source-content");
const mobileSource = $(".source-content", sheet);
const state = {before: null, after: null, demo: false, view: "question", notes: new Map()};
let activeRequest = 0;
let activeSource = 0;
let imageURL = null;
let focusReturn = null;
let capabilities = {};

function element(tag, content, className) {
  const el = document.createElement(tag);
  if (content !== undefined) el.textContent = content;
  if (className) el.className = className;
  return el;
}

function status(message, error = false) {
  const target = $("#docs-status");
  target.textContent = message;
  target.toggleAttribute("data-error", error);
}

async function request(action, data, file = null) {
  const body = file ?? JSON.stringify(data);
  const headers = file
    ? {"Content-Type": "application/octet-stream", "X-Lastro-Filename": encodeURIComponent(file.name)}
    : {"Content-Type": "application/json"};
  const response = await fetch("/api/documents/" + action, {method: "POST", headers, body});
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(problem.error || "O servidor local não concluiu a operação.");
  }
  return action === "page" ? response.blob() : response.json();
}

function drop(tokens) {
  const keys = tokens.filter(Boolean);
  if (keys.length) request("clear", {tokens: keys}).catch(() => {});
}

function clearSource(message = "As páginas e os trechos aparecem ao abrir uma citação.") {
  activeSource += 1;
  if (imageURL) URL.revokeObjectURL(imageURL);
  imageURL = null;
  if (sheet.open) sheet.close();
  for (const box of [desktopSource, mobileSource]) box.replaceChildren(element("p", message, "muted"));
}

function reset() {
  activeRequest += 1;
  drop([state.before?.token, state.after?.token]);
  state.before = state.after = null;
  state.demo = false;
  state.notes.clear();
  clearSource();
  renderNotes();
  workspace.hidden = true;
  results.replaceChildren();
  status("Sessão encerrada.");
}

async function openDocument({file = null, example = null, side = "before"}) {
  const call = ++activeRequest;
  if (side === "after" && !state.before) return;
  status(example === "scan" ? "Reconhecendo as páginas digitalizadas…" : "Lendo o documento…");
  try {
    const opened = file ? await request("upload", null, file) : await request("demo", {example});
    if (call !== activeRequest) {
      drop([opened.token]);
      return;
    }
    if (side === "after") {
      drop([state.after?.token]);
      state.after = opened;
      status("Segunda versão aberta.");
      await selectView("compare");
      return;
    }
    drop([state.before?.token, state.after?.token]);
    state.before = opened;
    state.after = null;
    state.demo = Boolean(example);
    state.notes.clear();
    renderNotes();
    $("#doc-question").value = "";
    $("#active-name").textContent = opened.name;
    const details = [opened.page_count ? `${opened.page_count} pág.` : "DOCX",
      `${opened.blocks} trechos`, ...opened.methods];
    $("#active-meta").textContent = details.join(" · ");
    $("#doc-warnings").textContent = opened.warnings.join(" ");
    $("#doc-warnings").hidden = !opened.warnings.length;
    $("#revised-demo").hidden = !state.demo;
    $('[aria-label="Sugestões de perguntas"]').hidden = !state.demo;
    workspace.hidden = false;
    status("Documento aberto.");
    await selectView("question");
  } catch (error) {
    if (call === activeRequest) status(error.message, true);
  }
}

function citation(source) {
  const button = element("button", source.locator, "doc-cite");
  button.type = "button";
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => showSource(source, button));
  return button;
}

function renderClaim(claim) {
  const card = element("article", undefined, "doc-result-card");
  card.append(element("h4", claim.title), element("p", claim.text), ...claim.sources.map(citation));
  return card;
}

function appendNextSteps(data) {
  if (!["partial", "insufficient", "passages"].includes(data.status)) return;
  const steps = {
    annex: ["Abrir o anexo ou a versão completa", "Selecione o anexo em um arquivo separado ou o documento que já inclui o anexo. A nova consulta usará o arquivo aberto.", () => $("#choose-file").click()],
    table: ["Conferir as linhas da tabela", "Veja os valores extraídos e use na pergunta o nome exato do item ou plano.", () => selectView("review")],
    unread: ["Abrir uma versão legível", "Se houver outra versão, use o PDF pesquisável ou o DOCX para conferir o texto.", () => $("#choose-file").click()],
    review: ["Conferir as cláusulas extraídas", "Abra a revisão para ver as seções e tabelas que podem orientar uma pergunta mais precisa.", () => selectView("review")],
  };
  const section = element("section", undefined, "next-steps");
  const list = element("ul");
  const row = element("li");
  if (data.next_step === "legal") {
    const link = element("a", "Pesquisar na legislação e jurisprudência", "quiet module-link");
    link.href = "/";
    link.target = "_blank";
    link.rel = "noopener";
    row.append(link, element("p", "Descreva o assunto e indique a lei ou o tema jurídico, se souber. A pesquisa jurídica abre em outra aba."));
  } else {
    const step = steps[data.next_step] || (state.before.blocks ? steps.review : steps.unread);
    const [label, detail, act] = step;
    const button = element("button", label, "quiet filter-button");
    button.type = "button";
    button.addEventListener("click", act);
    row.append(button, element("p", detail));
  }
  list.append(row);
  section.append(element("h4", "Como avançar"), list);
  results.append(section);
}

async function ask(question) {
  if (!state.before || question.trim().length < 2) return;
  const call = ++activeRequest;
  clearSource();
  results.replaceChildren();
  status("Buscando evidência no documento…");
  try {
    const data = await request("question", {token: state.before.token, question});
    if (call !== activeRequest) return;
    const title = {answered: "Localizado no documento", passages: "Trechos relacionados",
      partial: "Evidência parcial", insufficient: "Evidência insuficiente"};
    results.append(element("h3", title[data.status] || "Resultado"), ...data.claims.map(renderClaim));
    if (data.missing) results.append(element("p", data.missing, "doc-gap"));
    appendNextSteps(data);
    status(`${data.claims.length} ${data.claims.length === 1 ? "resultado" : "resultados"}`);
  } catch (error) {
    if (call === activeRequest) status(error.message, true);
  }
}

function renderReview(data) {
  results.append(element("h3", "Cláusulas para revisão"));
  for (const field of data.fields) {
    if (field.findings.length) results.append(...field.findings.map(renderClaim));
    else {
      const pending = element("article", undefined, "doc-result-card");
      pending.append(element("h4", field.title), element("p", "Não localizado na extração.", "muted"));
      results.append(pending);
    }
  }
  if (data.tables.length) {
    results.append(element("h3", "Linhas de tabela"), ...data.tables.map(renderClaim));
  }
  for (const missing of data.missing_annexes) {
    const notice = element("article", undefined, "doc-result-card");
    notice.append(element("p", `${missing.title} mencionado sem conteúdo localizado no arquivo.`, "doc-gap"),
      ...missing.sources.map(citation));
    results.append(notice);
  }
}

function renderCompare(data) {
  results.append(element("h3", `Comparação com ${state.after.name}`));
  if (!data.comparable) {
    results.append(element("p", "Não foram identificadas cláusulas numeradas ou linhas de tabela comparáveis.", "doc-gap"));
    return;
  }
  results.append(element("p", `${data.matched_units} unidades alinhadas por número ou rótulo.`, "muted"));
  if (!data.changes.length) results.append(element("p", "Nenhuma mudança localizada nas unidades comparáveis.", "muted"));
  for (const change of data.changes) {
    const row = element("article", undefined, "comparison-doc");
    row.append(element("h4", `${change.title} · ${change.change}`));
    const pair = element("div", undefined, "doc-version-pair");
    for (const [key, label] of [["before", "Original"], ["after", "Revisada"]]) {
      const side = element("section");
      side.append(element("h5", label), element("p", change[key].text || "Sem trecho correspondente."),
        ...change[key].sources.map(citation));
      pair.append(side);
    }
    row.append(pair);
    results.append(row);
  }
  if (data.limited) results.append(element("p", "A comparação foi limitada às primeiras 40 mudanças.", "doc-gap"));
}

async function selectView(view) {
  if (!state.before) return;
  state.view = view;
  const call = ++activeRequest;
  results.replaceChildren();
  clearSource();
  for (const tab of document.querySelectorAll("[data-view]")) {
    tab.setAttribute("aria-pressed", String(tab.dataset.view === view));
  }
  $("#question-tools").hidden = view !== "question";
  $("#compare-tools").hidden = view !== "compare";
  if (view === "question" || (view === "compare" && !state.after)) return;
  status(view === "review" ? "Localizando cláusulas do documento…" : "Alinhando as duas versões…");
  try {
    const data = await request(view, {token: state.before.token, revised: state.after?.token});
    if (call !== activeRequest) return;
    if (view === "review") renderReview(data);
    else renderCompare(data);
    status("Análise concluída.");
  } catch (error) {
    if (call === activeRequest) status(error.message, true);
  }
}

async function showSource(source, trigger) {
  const doc = source.side === "after" ? state.after : state.before;
  if (!doc) return;
  const index = ++activeSource;
  if (imageURL) URL.revokeObjectURL(imageURL);
  imageURL = null;
  for (const previous of document.querySelectorAll(".doc-cite[aria-pressed='true']")) {
    previous.setAttribute("aria-pressed", "false");
  }
  trigger.setAttribute("aria-pressed", "true");
  const box = mobile.matches ? mobileSource : desktopSource;
  const preview = element("div", undefined, "doc-pdf-scroll");
  const label = [doc.name, source.locator, source.method];
  if (source.confidence !== undefined) label.push(`OCR ${Math.round(source.confidence * 100)}%`);
  const save = element("button", "Guardar no caderno", "quiet");
  save.type = "button";
  save.addEventListener("click", () => {
    const id = `${doc.token}:${source.id}`;
    if (!state.notes.has(id)) state.notes.set(id, {doc: doc.name, source, note: ""});
    renderNotes();
    save.textContent = "Trecho guardado";
    status("Trecho guardado no caderno desta sessão.");
  });
  box.replaceChildren(element("p", label.join(" · "), "doc-citation-meta"),
    element("blockquote", source.text), save);
  if (mobile.matches && !sheet.open) {
    focusReturn = trigger;
    sheet.showModal();
  }
  if (!source.page) return;
  preview.append(element("p", "Abrindo a página…", "muted"));
  box.append(preview);
  try {
    const blob = await request("page", {token: doc.token, page: source.page});
    if (index !== activeSource) return;
    const frame = element("div", undefined, "doc-page");
    const img = element("img");
    img.alt = `Página ${source.page} de ${doc.name}`;
    imageURL = URL.createObjectURL(blob);
    img.src = imageURL;
    frame.append(img);
    for (const [x0, y0, x1, y1] of source.boxes) {
      const mark = element("span", undefined, "doc-mark");
      mark.setAttribute("aria-hidden", "true");
      Object.assign(mark.style, {left: `${100*x0}%`, top: `${100*y0}%`,
        width: `${100*(x1-x0)}%`, height: `${100*(y1-y0)}%`});
      frame.append(mark);
    }
    img.addEventListener("load", () => {
      if (source.boxes.length) preview.scrollTop = Math.max(0, frame.offsetHeight * source.boxes[0][1] - 55);
    }, {once: true});
    preview.replaceChildren(frame);
  } catch (error) {
    if (index === activeSource) preview.replaceChildren(element("p", error.message, "doc-gap"));
  }
}

function renderNotes() {
  const area = $("#doc-notes-list");
  area.replaceChildren();
  $("#note-count").textContent = state.notes.size ? `(${state.notes.size})` : "";
  $("#notes-empty").hidden = state.notes.size > 0;
  $("#export-doc-notes").hidden = state.notes.size === 0;
  for (const entry of state.notes.values()) {
    const card = element("article", undefined, "doc-note");
    const note = element("textarea");
    note.placeholder = "Sua anotação";
    note.setAttribute("aria-label", `Anotação de ${entry.source.locator}`);
    note.value = entry.note;
    note.maxLength = 4000;
    note.addEventListener("input", () => { entry.note = note.value; });
    card.append(element("p", `${entry.doc} · ${entry.source.locator}`), element("p", entry.source.text), note);
    area.append(card);
  }
}

function exportNotes() {
  const lines = ["# Caderno documental · Lastro"];
  for (const {doc, source, note} of state.notes.values()) {
    lines.push("", `## ${doc}`, "", `- ${source.locator} · ${source.method}`,
      `> ${source.text.replaceAll("\n", "\n> ")}`);
    if (note.trim()) lines.push("", "### Anotação", note.trim());
  }
  const url = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], {type: "text/markdown;charset=utf-8"}));
  const link = element("a");
  link.href = url;
  link.download = "lastro-caderno-documental.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

$("#choose-file").addEventListener("click", () => $("#main-file").click());
$("#choose-revised").addEventListener("click", () => $("#revised-file").click());
for (const [id, side] of [["main-file", "before"], ["revised-file", "after"]]) {
  $("#" + id).addEventListener("change", event => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file && file.size > 8*1024*1024) status("Use um arquivo de até 8 MB.", true);
    else if (file) openDocument({file, side});
  });
}
for (const button of document.querySelectorAll("[data-demo]")) {
  button.addEventListener("click", () => openDocument({example: button.dataset.demo}));
}
for (const button of document.querySelectorAll("[data-view]")) {
  button.addEventListener("click", () => selectView(button.dataset.view));
}
for (const button of document.querySelectorAll("[data-question]")) {
  button.addEventListener("click", () => {
    $("#doc-question").value = button.dataset.question;
    ask(button.dataset.question);
  });
}
$("#doc-question-form").addEventListener("submit", event => {
  event.preventDefault();
  ask($("#doc-question").value);
});
$("#revised-demo").addEventListener("click", () => openDocument({example: "revised", side: "after"}));
$("#end-session").addEventListener("click", reset);
$("#export-doc-notes").addEventListener("click", exportNotes);
$("#close-doc-source").addEventListener("click", () => sheet.close());
sheet.addEventListener("close", () => focusReturn?.focus());
mobile.addEventListener("change", () => clearSource());
window.addEventListener("pagehide", event => {
  if (!event.persisted && (state.before || state.after)) {
    const tokens = [state.before?.token, state.after?.token].filter(Boolean);
    navigator.sendBeacon("/api/documents/clear", new Blob([JSON.stringify({tokens})], {type: "application/json"}));
  }
});

fetch("/api/documents/capabilities").then(response => {
  if (!response.ok) throw new Error("Análise documental indisponível.");
  return response.json();
}).then(data => {
  capabilities = data;
  if (!capabilities.pdf && !capabilities.docx) {
    status("Instale as dependências de documentos e reinicie o Lastro com o Python desse ambiente.", true);
  } else if (!capabilities.paddle) {
    $("#scan-demo").disabled = true;
    $("#scan-demo").title = "Instale o PaddleOCR e os modelos locais para ler páginas digitalizadas.";
  }
}).catch(error => status(error.message, true));
