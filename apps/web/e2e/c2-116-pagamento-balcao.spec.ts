// E2E @C2-116 (F7, 08-SGO L98): pagamento no balcão e franquia na tela da cobrança (/operadora/cobranca, aba de
// lançamentos). O atendente busca o beneficiário, escolhe "Franquia de um evento" com a data do atendimento e lança na
// cobrança (POST /api/operadora/cobrancas/franquia, com vencimento); depois escolhe a coparticipação "no balcão": o
// vencimento some, o aviso aparece e o botão vira "Lançar e receber no balcão" (POST /api/operadora/cobrancas/balcao,
// sem vencimento: a API vence e baixa hoje). As rotas são simuladas pelo Playwright com massa SINTÉTICA, no contrato
// da API; o efeito está em apps/api/src/modulos/operadora/cobranca.spec.ts (balcão pela HTTP, na fonte sintética).
// E2E escrito, não rodado (completar-12, 01/12).
import { expect, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

test.describe('Pagamento no balcão e franquia na cobrança @C2-116 @fase7', () => {
  test.setTimeout(180_000);
  test('franquia na cobrança e coparticipação recebida no balcão; axe', async ({ page }) => {
    const pedidos: { caminho: string; corpo: Record<string, unknown> }[] = [];
    await page.route('**/api/operadora/cobranca/tela', (r) =>
      json(r, {
        liberacao: { ligada: true, motivo: null },
        acoes: { gerar: true, motivo: null },
        operadoras: [{ id: 7, razaoSocial: 'OPERADORA SINTETICA', registroAns: '410361' }],
        hoje: '2026-12-01',
        mensagens: { enviar: false, motivo: 'fora de produção' },
        parametros: {
          multaPercentual: 2,
          jurosPercentualMes: 1,
          diasLimiteNotificacao: 50,
          diasInadimplencia: 60,
          diasPrazoNotificacao: 10,
          parcelasMaximas: 12,
        },
      }),
    );
    await page.route('**/api/operadora/beneficiarios?**', (r) =>
      json(r, {
        itens: [
          {
            id: 41,
            contrato: 9,
            contratoNumero: 'CT-SINT-9',
            produtoNome: 'PLANO SINTETICO',
            titular: null,
            vinculo: 1,
            nome: 'BENEFICIARIA SINTETICA DO BALCAO',
            nomeSocial: null,
            carteirinha: '0001000000041',
            via: 1,
            situacao: 'ativo',
            cpf: null,
          },
        ],
        proxima: null,
      }),
    );
    for (const rota of ['franquia', 'balcao'] as const)
      await page.route(`**/api/operadora/cobrancas/${rota}`, async (r) => {
        const corpo = (r.request().postDataJSON() ?? {}) as Record<string, unknown>;
        pedidos.push({ caminho: rota, corpo });
        return json(
          r,
          {
            ok: true,
            id: rota === 'franquia' ? 501 : 502,
            versao: rota === 'franquia' ? 0 : 1,
            mensagem: rota === 'franquia' ? 'Franquia lançada.' : 'Coparticipação lançada e paga no balcão.',
            avisos: rota === 'franquia' ? ['Falta R$ 120.00 para o limite da franquia na janela.'] : [],
          },
          201,
        );
      });

    await entrar(page, 'SINT.OPERADORA');
    await page.goto('/operadora/cobranca');
    await page.getByTestId('aba-cobranca-lancamentos').click();
    const lc = page.getByTestId('operadora-lancamentos');
    await lc.getByLabel('Beneficiário (carteirinha, CPF ou início do nome)').fill('BENEFICIARIA SINT');
    await page.getByTestId('lancamento-buscar').click();
    await escolher(page.getByTestId('lancamento-beneficiario'), {
      rotulo: /BENEFICIARIA SINTETICA DO BALCAO/,
    });

    // Franquia na cobrança: data do atendimento e vencimento.
    await lc.getByLabel('Franquia de um evento').check();
    const fl = page.getByTestId('form-lancamento');
    await expect(page.getByTestId('lancamento-data-evento')).toBeVisible();
    await fl.getByLabel('Competência', { exact: true }).fill('2026-12');
    await fl.getByLabel('Vencimento').fill('10/12/2026');
    await fl.getByLabel('Vencimento').press('Tab');
    await fl.getByLabel('Valor do evento (R$)').fill('80');
    await fl.getByLabel('Descrição').fill('Consulta sintética com franquia');
    await semViolacaoAxe(page, 'lançamento da franquia');
    await page.getByTestId('lancamento-gravar').click();
    await expect(page.getByTestId('mensagem-lancamento')).toContainText('Franquia lançada');
    await expect(page.getByTestId('aviso-lancamento')).toContainText('limite da franquia');
    expect(pedidos[0]).toMatchObject({
      caminho: 'franquia',
      corpo: { beneficiario: 41, competencia: '2026-12', dataEvento: '2026-12-01', vencimento: '2026-12-10' },
    });

    // Coparticipação no balcão: sem vencimento, com o aviso; lança e baixa hoje.
    await lc.getByLabel('Coparticipação de um evento').check();
    await lc.getByLabel('No balcão, agora (lança e dá baixa hoje)').check();
    await expect(page.getByTestId('lancamento-balcao-aviso')).toBeVisible();
    await expect(page.getByTestId('lancamento-vencimento')).toHaveCount(0);
    await expect(page.getByTestId('lancamento-data-evento')).toHaveCount(0);
    await fl.getByLabel('Valor do evento (R$)').fill('100');
    await fl.getByLabel('Descrição').fill('Consulta sintética paga no balcão');
    await semViolacaoAxe(page, 'pagamento no balcão');
    await expect(page.getByTestId('lancamento-gravar')).toHaveText(/Lançar e receber no balcão/);
    await page.getByTestId('lancamento-gravar').click();
    await expect(page.getByTestId('mensagem-lancamento')).toContainText('paga no balcão');
    expect(pedidos[1]?.caminho).toBe('balcao');
    expect(pedidos[1]?.corpo).toMatchObject({ tipo: 'coparticipacao', beneficiario: 41, valorEvento: 100 });
    expect(pedidos[1]?.corpo).not.toHaveProperty('vencimento');
    expect(pedidos[1]?.corpo).not.toHaveProperty('dataEvento');
  });
});
