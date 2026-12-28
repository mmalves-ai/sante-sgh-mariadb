// E2E dos cadastros comerciais (F3.7): o hospital novo cria o item faturável, a tabela de preço com a primeira edição e
// o preço do item, e registra o contrato com o convênio, tudo pela tela. O modo sem banco responde 503 nestas rotas:
// aqui a API é simulada, com estado (o gravado aparece na releitura); o efeito no banco é o teste de integração da API.
import { expect, test, type Page, type Route } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
type Corpo = Record<string, unknown>;

async function entrar(page: Page): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill('SINT.FATURAMENTO');
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

async function simular(page: Page): Promise<Corpo[]> {
  const enviados: Corpo[] = [];
  const itens: Corpo[] = [];
  const tabelas: Corpo[] = [];
  const precos: Corpo[] = [];
  const contratos: Corpo[] = [];
  const json = (rota: Route, corpo: unknown, status = 200) =>
    rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });
  const responder = async (rota: Route) => {
    const req = rota.request();
    const caminho = new URL(req.url()).pathname;
    if (req.method() === 'GET') {
      if (caminho.endsWith('/acordos'))
        return json(rota, {
          contratos,
          planos: [],
          tabelas: [{ id: 1, nome: 'TABELA SINTETICA', doConvenio: true }],
          acomodacoes: [],
        });
      if (caminho.endsWith('/precos')) return json(rota, { total: precos.length, itens: precos });
      if (caminho.endsWith('/itens')) return json(rota, { total: itens.length, itens });
      return json(rota, {
        tabelas,
        convenios: [{ id: 305, nome: 'OPERADORA ALFA SINTETICA' }],
        grupos: [{ id: 7, nome: 'EXAMES', tipo: 'sadt' }],
      });
    }
    const c = req.postDataJSON() as Corpo;
    enviados.push(c);
    if (caminho.endsWith('/itens'))
      itens.push({ id: 1, versao: 1, grupo: 'EXAMES', motivoInativacao: null, ...c });
    else if (caminho.endsWith('/precos')) {
      const valores = c['valores'] as Record<string, number>;
      const total = Object.values(valores).reduce((a, b) => a + b, 0);
      precos.push({
        id: 1,
        versao: 1,
        itemId: 1,
        codigo: c['codigoItem'],
        descricao: 'EXAME SINTETICO',
        tipoItem: 'procedimento',
        porIndice: false,
        ativo: true,
        vigencias: [{ inicio: c['inicio'], valores, total }],
      });
    } else if (caminho.endsWith('/tabelas')) {
      const { primeiraEdicao, ...dados } = c;
      tabelas.push({
        id: 1,
        versao: 1,
        convenio: 'OPERADORA ALFA SINTETICA',
        daRede: false,
        itens: 0,
        edicoes: [{ id: 1, versao: 1, ...(primeiraEdicao as Corpo) }],
        ...dados,
      });
    } else contratos.push({ id: 1, versao: 1, tabelas: [], ...c });
    return json(rota, { id: 1 }, 201);
  };
  await page.route('**/api/precos/cadastro/**', responder);
  await page.route('**/api/cadastros/convenios/305/acordos**', responder);
  return enviados;
}

const semRolagemLateral = async (page: Page) =>
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth),
  ).toBeLessThanOrEqual(0);

test.describe('Cadastros comerciais do hospital @fase3', () => {
  test('item, tabela com edição e preço do item; axe e telas estreitas', async ({ page }) => {
    const externas = vigiarExternas(page);
    const enviados = await simular(page);
    await entrar(page);

    await page.goto('/precos/itens');
    await page.getByTestId('item-novo').click();
    await page.getByTestId('item-salvar').click();
    await expect(page.getByTestId('item-erro-codigo')).toBeVisible();
    expect(enviados).toHaveLength(0);
    await page.getByTestId('item-codigo').fill('99000111');
    await page.getByTestId('item-descricao').fill('EXAME SINTETICO');
    await escolher(page.getByTestId('item-grupoId'), { rotulo: 'EXAMES' });
    await page.getByTestId('item-salvar').click();
    await expect(page.getByTestId('lista-itens')).toContainText('EXAME SINTETICO');

    await page.goto('/precos/cadastro');
    await expect(page.getByTestId('tabelas-vazio')).toBeVisible();
    await page.getByTestId('tabela-nova').click();
    await page.getByTestId('tab-codigo').fill('T1');
    await page.getByTestId('tab-descricao').fill('TABELA SINTETICA');
    await escolher(page.getByTestId('tab-convenioId'), { rotulo: 'OPERADORA ALFA SINTETICA' });
    await page.getByTestId('tab-edicao').fill('2026');
    await page.getByTestId('tab-inicio').fill('2026-01-01');
    await page.getByTestId('tab-fim').fill('2025-12-31');
    await page.getByTestId('tab-salvar').click();
    await expect(page.getByTestId('tab-erro-fim')).toBeVisible();
    await page.getByTestId('tab-fim').fill('');
    await page.getByTestId('tab-salvar').click();
    await expect(page.getByTestId('lista-edicoes')).toContainText('2026');

    await page.getByTestId('preco-incluir').click();
    await page.getByTestId('tab-codigoItem').fill('99000111');
    await page.getByTestId('tab-inicio').fill('2026-01-01');
    await page.getByTestId('tab-honorario').fill('1.200,50');
    await page.getByTestId('tab-filme').fill('10');
    await expect(page.getByTestId('tab-total')).toContainText('1.210,50');
    await page.getByTestId('tab-salvar').click();
    await expect(page.getByTestId('lista-precos')).toContainText('1.210,50');
    expect(enviados).toMatchObject([
      { codigo: '99000111', grupoId: 7 },
      { codigo: 'T1', convenioId: 305, primeiraEdicao: { edicao: '2026', inicio: '2026-01-01', fim: null } },
      { codigoItem: '99000111', valores: { honorario: 1200.5, filme: 10, outros: 0 } },
    ]);

    await semViolacaoAxe(page, 'cadastro comercial');
    for (const width of [768, 390]) {
      await page.setViewportSize({ width, height: 844 });
      await semRolagemLateral(page);
    }
    expect(externas).toEqual([]);
  });

  test('contrato novo pela tela do convênio', async ({ page }) => {
    const enviados = await simular(page);
    await entrar(page);
    await page.goto('/cadastros/convenios');
    await page.getByTestId('convenios-busca').fill('operadora alfa');
    await page.getByTestId('abrir-convenio-305').click();
    await expect(page.getByTestId('acordos-vazio')).toBeVisible();
    await page.getByTestId('acordo-novo').click();
    await page.getByTestId('acordo-numero').fill('C-1');
    await page.getByTestId('acordo-descricao').fill('CONTRATO SINTETICO');
    await page.getByTestId('acordo-inicio').fill('2026-01-01');
    await page.getByTestId('acordo-prazoPagamentoDias').fill('30');
    await page.getByTestId('acordo-salvar').click();
    await expect(page.getByTestId('lista-acordos')).toContainText('C-1');
    expect(enviados).toMatchObject([{ numero: 'C-1', prazoPagamentoDias: 30, fim: null, planoId: null }]);
    await semViolacaoAxe(page, 'cadastro comercial');
  });
});
