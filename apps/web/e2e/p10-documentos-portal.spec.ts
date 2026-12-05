// E2E @P10 (08-SGO L113, F7): a fila dos documentos exigidos que o prestador envia pelo portal, vista pela operadora em
// /operadora/portal-prestador. As rotas /api/operadora/portal-prestador/documentos exigem o banco próprio e o E2E roda
// com a fonte sintética: as respostas são simuladas pelo Playwright com massa SINTÉTICA. O gestor da operadora
// (SINT.OPERADORA, rede credenciada: operadora.prestador.ler/editar) abre o arquivo, aceita um documento, tenta recusar
// outro sem motivo (botão desabilitado), recusa com o motivo e vê o recusado no filtro; axe sem violação. O efeito no
// banco (situação, quem e quando, trilha) é da porta própria, no int.spec dela. Nenhuma saída externa.
import { expect, type Page, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
async function entrar(page: Page): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill('SINT.OPERADORA');
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

const documento = (id: number, situacao: string, versao = 1, mensagem: string | null = null) => ({
  id,
  regra: 5,
  regraDescricao: id === 21 ? 'Alvará sanitário' : 'Certidão sintética',
  nome: `documento-sintetico-${id}.pdf`,
  hash: String(id).repeat(64).slice(0, 64),
  situacao,
  recebidoEm: '2026-12-01T10:00:00',
  mensagem,
  prestador: 7,
  prestadorNome: 'Clínica Sintética',
  analisadoEm: situacao === 'recebido' ? null : '2026-12-02T09:00:00',
  versao,
});

test('@P10 fila dos documentos do portal: abrir, aceitar e recusar com motivo; axe', async ({ page }) => {
  test.setTimeout(120_000);
  let documentos = [documento(21, 'recebido'), documento(22, 'recebido')];
  const corpos: Record<string, unknown> = {};
  const B = '**/api/operadora/portal-prestador';

  await page.route('**/api/operadora/portal/acessos', (r) =>
    r.fulfill({
      json: {
        itens: [],
        ligada: true,
        motivo: null,
        podeEditar: true,
        funcoes: [],
        tiposAtendimento: [],
        prestadores: [],
        operadoras: [{ id: 1, nome: 'OPERADORA SINTETICA', registroAns: '999999' }],
      },
    }),
  );
  await page.route(`${B}/pedidos**`, (r) => r.fulfill({ json: { itens: [] } }));
  await page.route(`${B}/avisos**`, (r) => r.fulfill({ json: { itens: [] } }));
  await page.route(`${B}/regras-arquivo**`, (r) => r.fulfill({ json: { itens: [] } }));
  await page.route(`${B}/documentos**`, async (r) => {
    const u = new URL(r.request().url());
    const arquivo = /documentos\/(\d+)\/arquivo$/.exec(u.pathname);
    if (arquivo)
      return r.fulfill({
        json: {
          nome: `documento-sintetico-${arquivo[1]}.pdf`,
          tipoMime: 'application/pdf',
          base64: Buffer.from('%PDF-1.4 sintetico').toString('base64'),
        },
      });
    const analise = /documentos\/(\d+)\/analise$/.exec(u.pathname);
    if (analise && r.request().method() === 'POST') {
      const id = Number(analise[1]);
      const b = r.request().postDataJSON() as { acao: string; motivo: string | null; versao: number };
      corpos[`analise-${id}`] = b;
      const sit = b.acao === 'aceitar' ? 'aceito' : 'rejeitado';
      documentos = documentos.map((d) => (d.id === id ? documento(id, sit, d.versao + 1, b.motivo) : d));
      return r.fulfill({ json: { id, versao: 2, situacao: sit } });
    }
    const s = u.searchParams.get('situacao');
    return r.fulfill({ json: { itens: documentos.filter((d) => !s || d.situacao === s) } });
  });

  await entrar(page);
  await page.goto('/operadora/portal-prestador');
  const fila = page.getByTestId('pp-op-documentos');
  await expect(fila.getByTestId('pp-op-lista-documentos')).toContainText('Alvará sanitário', {
    timeout: 30_000,
  });
  await expect(fila.getByTestId('pp-op-doc-22')).toContainText('Clínica Sintética');
  await semViolacaoAxe(page, 'fila dos documentos do portal');

  // Abrir o arquivo (endereço local do navegador; a nova aba não importa ao teste).
  const arquivo = page.waitForRequest((q) => q.url().endsWith('/documentos/21/arquivo'));
  await fila.getByTestId('pp-op-doc-abrir-21').click();
  await arquivo;
  await expect(fila.getByTestId('pp-op-doc-link-21')).toHaveAttribute('href', /^blob:/);

  // Aceitar o 21 sem motivo.
  await fila.getByTestId('pp-op-doc-aceitar-21').click();
  await expect(fila.getByTestId('pp-op-doc-mensagem')).toContainText('documento-sintetico-21.pdf');
  expect(corpos['analise-21']).toMatchObject({ acao: 'aceitar', versao: 1, motivo: null });

  // Recusar o 22: sem motivo não confirma; com motivo, recusa.
  await fila.getByTestId('pp-op-doc-recusar-22').click();
  await expect(fila.getByTestId('pp-op-doc-confirmar-recusa')).toBeDisabled();
  await page.locator('#pp-op-doc-motivo').fill('Documento ilegível, envie de novo');
  await fila.getByTestId('pp-op-doc-confirmar-recusa').click();
  await expect(fila.getByTestId('pp-op-doc-mensagem')).toContainText('recusado');
  expect(corpos['analise-22']).toMatchObject({
    acao: 'recusar',
    motivo: 'Documento ilegível, envie de novo',
  });
  await expect(fila.getByText('Nenhum documento nesta situação.')).toBeVisible();

  // No filtro "Recusado" o 22 aparece com o motivo e sem a decisão (decidido não volta).
  await escolher(fila.getByTestId('pp-op-doc-filtro'), { rotulo: /Recusado/ });
  // A lista do combo (anexada ao body) sai de vez antes do axe: o painel em saída ainda traz as sentinelas de foco.
  await expect(page.locator('[data-pc-section="overlay"]')).toHaveCount(0);
  await expect(fila.getByTestId('pp-op-doc-22')).toContainText('Documento ilegível, envie de novo');
  await expect(fila.getByTestId('pp-op-doc-aceitar-22')).toHaveCount(0);
  await semViolacaoAxe(page, 'fila dos documentos com o recusado');
});
