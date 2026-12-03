// E2E @C2-074 (08-SGO L113): o envio do documento exigido pelo portal do prestador, com respostas simuladas (fonte
// sintética; a gravação em arquivo_enviado_prestador e na porta de arquivos é do servidor). O prestador vê o documento
// obrigatório pendente; o arquivo acima do tamanho da regra é recusado na tela, sem envio; o arquivo certo vai em base64
// com a regra e o nome, e a lista passa a mostrar o envio aguardando análise. Nenhuma saída externa.
import { expect, test } from '@playwright/test';

const sessao = {
  nome: 'Responsável sintético',
  prestador: 7,
  prestadorNome: 'Clínica Sintética',
  operadora: 1,
  funcoes: [1, 3, 7],
  expiraEm: '2099-01-01T00:00:00',
};
const regra = {
  id: 5,
  descricao: 'Alvará sanitário',
  obrigatorio: true,
  extensoes: 'pdf',
  tamanhoMaximoKb: 1,
};

test('@C2-074 envio do documento exigido pelo portal do prestador', async ({ page }) => {
  let enviado: Record<string, unknown> | null = null;
  const corpos: Record<string, unknown>[] = [];
  await page.route('**/api/portal-prestador/sessao', (r) => r.fulfill({ json: sessao }));
  await page.route('**/api/portal-prestador/avisos', (r) => r.fulfill({ json: { itens: [] } }));
  await page.route('**/api/portal-prestador/pedidos-cadastro', (r) => r.fulfill({ json: { itens: [] } }));
  await page.route('**/api/portal-prestador/documentos-exigidos', (r) =>
    r.fulfill({
      json: { itens: [{ ...regra, enviado }], pendentes: enviado ? [] : [regra.id] },
    }),
  );
  await page.route('**/api/portal-prestador/documentos', async (r) => {
    corpos.push(r.request().postDataJSON() as Record<string, unknown>);
    enviado = {
      id: 31,
      nome: 'alvara.pdf',
      situacao: 'recebido',
      recebidoEm: '2026-12-01T10:00:00',
      mensagem: null,
    };
    await r.fulfill({
      json: { id: 31, versao: 1, mensagem: 'Documento "Alvará sanitário" recebido.' },
    });
  });

  await page.goto('/prestador/cadastro');
  const tela = page.getByTestId('portal-prestador-cadastro');
  await expect(tela.getByTestId('pp-doc-pendente-5')).toBeVisible();

  // Acima de 1 KB: recusado na tela, nada vai ao servidor.
  await tela.getByTestId('pp-doc-arquivo-5').setInputFiles({
    name: 'grande.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.alloc(2048, 65),
  });
  await expect(tela.getByTestId('pp-cad-recusa')).toContainText('1 KB');
  expect(corpos).toHaveLength(0);

  const conteudo = Buffer.from('%PDF-1.4 sintético');
  await tela.getByTestId('pp-doc-arquivo-5').setInputFiles({
    name: 'alvara.pdf',
    mimeType: 'application/pdf',
    buffer: conteudo,
  });
  await expect(tela.getByTestId('pp-cad-mensagem')).toContainText('Alvará sanitário');
  await expect(tela.getByTestId('pp-doc-enviado-5')).toContainText('alvara.pdf');
  await expect(tela.getByTestId('pp-doc-enviado-5')).toContainText('aguardando análise');
  expect(corpos).toEqual([{ regra: 5, nome: 'alvara.pdf', arquivo: conteudo.toString('base64') }]);
});
