const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");
const url = (process.env.LASTRO_URL || "http://127.0.0.1:8000") + "/documentos";

async function checkSource(page, selector, text) {
  await page.locator(selector).locator("blockquote").filter({hasText: text}).waitFor();
  await page.waitForFunction(selector => {
    const panel = document.querySelector(selector);
    return panel?.querySelector("img")?.naturalWidth > 0 && panel.querySelector(".doc-mark");
  }, selector);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    args: ["--no-sandbox"], headless: true,
  });
  const errors = [];
  function track(page) {
    page.setDefaultTimeout(45000);
    page.on("pageerror", error => errors.push(error.message));
    return page;
  }
  try {
    const desktop = track(await browser.newPage({viewport:{width:1440,height:960}}));
    const desktopSource = desktop.locator("#desktop-doc-source");
    const result = desktop.locator("#doc-results");
    await desktop.goto(url);
    await desktop.getByRole("button",{name:"Testar contrato fictício"}).click();
    await desktop.getByRole("heading",{name:"contrato.pdf",exact:true}).waitFor();
    await desktop.getByRole("button",{name:"Preço do Essencial"}).click();
    await result.getByText(/Preço mensal: R. 1.200,00/).waitFor();
    await result.getByRole("button",{name:/Página 2/}).click();
    await checkSource(desktop, "#desktop-doc-source", "1.200,00");
    await desktopSource.getByRole("button",{name:"Guardar no caderno"}).click();
    await desktop.locator(".doc-notes summary").click();
    await desktop.getByRole("textbox",{name:"Anotação de Página 2 · linha 2 da tabela"}).fill("Conferir orçamento.");
    const exported = desktop.waitForEvent("download");
    await desktop.getByRole("button",{name:"Exportar ficha em Markdown"}).click();
    assert.match(await fs.readFile(await (await exported).path(),"utf8"), /Conferir orçamento/);
    await desktop.getByRole("button",{name:"Prazo de atendimento"}).click();
    await result.getByText(/Falta o conteúdo do Anexo II/).waitFor();
    await desktop.getByRole("button",{name:"Revisar cláusulas"}).click();
    await result.getByText(/Anexo II mencionado/).waitFor();
    await desktop.getByRole("button",{name:"Comparar versões"}).click();
    await desktop.getByRole("button",{name:"Usar versão fictícia revisada"}).click();
    await result.getByText(/60 dias corridos/).waitFor();
    await result.getByText(/30 dias corridos/).waitFor();
    await result.getByText(/1.450,00/).waitFor();
    await result.getByText(/1.200,00/).waitFor();
    const updated = result.locator("section").filter({hasText:/1.450,00/});
    await updated.getByRole("button",{name:/Página 2/}).click();
    await checkSource(desktop, "#desktop-doc-source", "1.450,00");
    await desktopSource.getByText(/contrato-revisado.pdf/).waitFor();
    const clearing = desktop.waitForResponse(res => res.url().endsWith("/clear"));
    await desktop.getByRole("button",{name:"Encerrar sessão"}).click();
    const cleared = await clearing;
    assert(cleared.ok());
    const keys = cleared.request().postDataJSON().tokens;
    const expired = await desktop.request.post(url.replace("/documentos","/api/documents/question"),{
      data:{token:keys[0], question:"Prazo?"}
    });
    assert.equal(expired.status(),400);
    await desktop.locator("#main-file").setInputFiles("data/documentos/contrato.docx");
    await desktop.getByRole("heading",{name:"contrato.docx",exact:true}).waitFor();
    await desktop.locator("#doc-question").fill("Quanto custa o plano Essencial?");
    await desktop.locator("#doc-question").press("Enter");
    await result.getByText(/1.200,00/).waitFor();
    await result.getByRole("button",{name:/linha 2/}).click();
    await desktopSource.locator("blockquote").filter({hasText:"1.200,00"}).waitFor();
    assert.equal(await desktopSource.locator("img").count(),0);
    const mobile = track(await browser.newPage({
      viewport:{width:390,height:844},isMobile:true,hasTouch:true,reducedMotion:"reduce",
    }));
    await mobile.goto(url);
    await mobile.getByRole("button",{name:"Testar digitalizado"}).click();
    await mobile.getByRole("heading",{name:"contrato-digitalizado.pdf",exact:true}).waitFor();
    await mobile.getByRole("button",{name:"Aviso prévio"}).click();
    const mobileResult = mobile.locator("#doc-results");
    await mobileResult.getByText(/30 dias corridos/).waitFor();
    const citation = mobileResult.getByRole("button",{name:/Página 1.*cláusula 5/});
    await citation.click();
    const dialog = mobile.getByRole("dialog",{name:"Evidência no documento"});
    await checkSource(mobile,"#doc-source-sheet","30 dias corridos");
    await dialog.getByText(/PaddleOCR/).waitFor();
    await dialog.getByRole("button",{name:"Fechar"}).click();
    await mobile.waitForFunction(() => document.activeElement?.matches(".doc-cite"));
    assert(await citation.evaluate(button => button === document.activeElement));
    assert(await mobile.evaluate(() => document.documentElement.scrollWidth === window.innerWidth));
    assert.deepEqual(errors,[]);
    console.log("Documentos OK: PDF, DOCX, digitalizado, citação visual, lacuna, revisão, comparação, exportação, limpeza e celular.");
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
