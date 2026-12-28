// C1-135 (F3, 06-FAT linha 38): a tela de aprovações da alçada do faturamento (/faturamento/alcada). Quem precisa
// reabrir a competência com contas apresentadas, aceitar a glosa sem recurso ou cancelar a conta pede aqui (combo do
// documento, referência, valor e motivo); outro usuário aprova, ou recusa com motivo. Toda gravação leva
// Idempotency-Key.
// Fonte SINTÉTICA: GET/POST /api/faturamento/alcada/pedidos e POST .../:id/decisao são respondidos pelo próprio teste
// (page.route), porque o E2E roda sem banco próprio; quem pede não aprova, a faixa da alçada por valor e cargo e o
// consumo único da aprovação (reabertura, aceite da glosa e cancelamento da conta) são provados pelo domínio
// (parametros-faturamento.spec.ts) e pelo contrato de efeito parametros-faturamento.int.spec.ts. Axe.
import { expect, type Page, test } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher, esperarSemSelectNativo, esperarValor, rotulosDoCombo } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

interface Pedido {
  id: number;
  documento: string;
  referencia: number;
  valor: number;
  motivo: string;
  situacao: 'pendente' | 'aprovado' | 'recusado' | 'usado';
  solicitante: number;
  solicitanteNome: string | null;
  solicitadoEm: string;
  decisor: number | null;
  decisorNome: string | null;
  decididoEm: string | null;
  nivel: number | null;
  motivoDecisao: string | null;
}

type Gravacao = { rota: string; corpo: unknown; chave: string | null };

/** Pedidos sintéticos: o pedido novo entra pendente; a decisão muda a situação e devolve o nível da alçada. */
async function alcadaSintetica(page: Page, gravacoes: Gravacao[]): Promise<void> {
  const pedidos: Pedido[] = [];
  let proximo = 7001;
  await page.route('**/api/faturamento/alcada/pedidos', async (rota) => {
    if (rota.request().method() === 'GET')
      return rota.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(pedidos) });
    const corpo = rota.request().postDataJSON() as {
      documento: string;
      referencia: number;
      valor: number;
      motivo: string;
    };
    gravacoes.push({ rota: 'pedir', corpo, chave: rota.request().headers()['idempotency-key'] ?? null });
    const id = proximo++;
    pedidos.unshift({
      id,
      ...corpo,
      situacao: 'pendente',
      solicitante: 1,
      solicitanteNome: 'Faturista sintético',
      solicitadoEm: '2026-12-01T10:00:00Z',
      decisor: null,
      decisorNome: null,
      decididoEm: null,
      nivel: null,
      motivoDecisao: null,
    });
    return rota.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ pedido: id, situacao: 'pendente' }),
    });
  });
  await page.route('**/api/faturamento/alcada/pedidos/*/decisao', async (rota) => {
    const id = Number(/pedidos\/(\d+)\/decisao/.exec(rota.request().url())![1]);
    const corpo = rota.request().postDataJSON() as { aprovar: boolean; motivo?: string };
    gravacoes.push({
      rota: `decidir-${id}`,
      corpo,
      chave: rota.request().headers()['idempotency-key'] ?? null,
    });
    const p = pedidos.find((x) => x.id === id)!;
    p.situacao = corpo.aprovar ? 'aprovado' : 'recusado';
    p.decisor = 2;
    p.decisorNome = 'Supervisor sintético';
    p.decididoEm = '2026-12-01T10:05:00Z';
    p.nivel = corpo.aprovar ? 1 : null;
    p.motivoDecisao = corpo.motivo ?? null;
    return rota.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ pedido: id, situacao: p.situacao }),
    });
  });
}

test.describe('faturamento: aprovações da alçada @C1-135', () => {
  test.setTimeout(120_000);

  test('pede pelo combo do documento, aprova um pedido e recusa outro com motivo; axe', async ({ page }) => {
    const externas = vigiarExternas(page);
    const gravacoes: Gravacao[] = [];
    await alcadaSintetica(page, gravacoes);
    // Só pede a aprovação quem executa o documento: o cancelamento da conta é de quem fecha contas.
    await entrar(page, 'SINT.CONTAS');
    await page.goto('/faturamento/alcada');
    const tela = page.getByTestId('tela-alcada-faturamento');
    await expect(tela).toBeVisible();
    await esperarSemSelectNativo(tela);
    await expect(page.getByTestId('alcada-vazio')).toBeVisible();

    // Sem referência, valor e motivo o pedido não sai.
    const pedir = page.getByTestId('alcada-pedir');
    await expect(pedir).toBeDisabled();

    // 1) Cancelamento da conta: o aceite da glosa, que é de quem a decide, não é oferecido.
    expect(await rotulosDoCombo(page.getByTestId('alcada-documento'))).toEqual([
      'Reabertura da competência com contas apresentadas',
      'Cancelamento da conta do paciente',
    ]);
    await escolher(page.getByTestId('alcada-documento'), { rotulo: 'Cancelamento da conta do paciente' });
    await esperarValor(page.getByTestId('alcada-documento'), 'fat_cancelamento_conta');
    await page.getByTestId('alcada-referencia').fill('9301');
    await page.getByTestId('alcada-valor').fill('1250.40');
    await page.getByTestId('alcada-motivo').fill('Conta aberta em duplicidade');
    await expect(pedir).toBeEnabled();
    await semViolacaoAxe(page, '/faturamento/alcada');
    await pedir.click();
    await expect(page.getByTestId('alcada-aviso')).toBeVisible();
    await expect(page.getByTestId('alcada-situacao-7001')).toHaveText('Pendente');

    // 2) Aceite da glosa sem recurso: pede quem decide a glosa.
    await entrar(page, 'SINT.TISS');
    await page.goto('/faturamento/alcada');
    await expect(page.getByTestId('alcada-situacao-7001')).toHaveText('Pendente');
    await escolher(page.getByTestId('alcada-documento'), { rotulo: 'Aceite da glosa sem recurso' });
    await esperarValor(page.getByTestId('alcada-documento'), 'fat_aceite_glosa');
    await page.getByTestId('alcada-referencia').fill('55');
    await page.getByTestId('alcada-valor').fill('150');
    await page.getByTestId('alcada-motivo').fill('Glosa procedente');
    await pedir.click();
    await expect(page.getByTestId('alcada-situacao-7002')).toHaveText('Pendente');

    // Aprovar o primeiro.
    await page.getByTestId('alcada-aprovar-7001').click();
    await expect(page.getByTestId('alcada-situacao-7001')).toHaveText('Aprovado');
    await expect(page.getByTestId('alcada-pedido-7001')).toContainText('nível 1');

    // Recusar exige motivo (3 caracteres).
    const recusar = page.getByTestId('alcada-recusar-7002');
    await expect(recusar).toBeDisabled();
    await page.getByTestId('alcada-motivo-7002').fill('Cabe recurso');
    await expect(recusar).toBeEnabled();
    await recusar.click();
    await expect(page.getByTestId('alcada-situacao-7002')).toHaveText('Recusado');
    await semViolacaoAxe(page, '/faturamento/alcada');

    expect(gravacoes.map((g) => g.rota)).toEqual(['pedir', 'pedir', 'decidir-7001', 'decidir-7002']);
    expect(gravacoes.every((g) => !!g.chave)).toBe(true);
    expect(gravacoes[0]!.corpo).toEqual({
      documento: 'fat_cancelamento_conta',
      referencia: 9301,
      valor: 1250.4,
      motivo: 'Conta aberta em duplicidade',
    });
    expect(gravacoes[3]!.corpo).toEqual({ aprovar: false, motivo: 'Cabe recurso' });
    expect(externas).toEqual([]);
  });
});
