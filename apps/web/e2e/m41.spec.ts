// E2E @M41 (ficha, seções 7, 8 e 10; regras 1 e 3 da onda): a aba "Onda 3" do
// painel de migração (a regra 1 por local, os quatro setores na ordem, o registro de um item da onda); e a tela de
// chaves alertando ao ligar a dispensação sem a prescrição eletrônica em uso, e ligando com a confirmação e o motivo. Sessão real sobre a fonte
// sintética de dev e as portas em MEMÓRIA (nada vai à cópia). A recusa por mês fechado na tela de saídas: a porta em
// memória não fecha o mês corrente (o fechamento só aceita mês terminado), então o aviso da competência e a recusa do
// servidor são simulados pela rota com o texto da regra; a recusa no banco real é o cenário `mes-fechado` da assinatura
// de `registrarSaida`. Da jornada do campo 10, o @M28 cobre a nota com lote → saldo e custo, a saída a internado → o
// lote no atendimento, a devolução → o aviso do estorno; o @M29, a fila → dispensação por horário → aceite → devolução.
// O item na conta depois da DISPENSAÇÃO não tem E2E: a conta não é lida em tela pela porta em memória e, no banco real,
// é lançada pela consolidação do outro sistema (D-MOTOR-28). axe em cada tela.
import { expect, type Page, test } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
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

test.describe('Onda 3: critério por setor e regra 1 @M41 @fase4', () => {
  test.setTimeout(240_000);

  test('chaves: a dispensação alerta antes de ligar sem a prescrição em uso e liga com a confirmação e o motivo (regra 1); axe', async ({
    page,
  }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/administracao/liberacao');
    const linha = page.getByTestId('operacao-suprimentos.dispensarHorario');
    await expect(linha.getByTestId('alerta-operacao')).toContainText('prescrição eletrônica em uso');
    await linha.getByRole('button').click();
    const form = page.getByTestId('form-liberacao');
    await form.getByTestId('opcao-ligar').check();
    await escolher(form.getByTestId('liberacao-escopo'), 'setor');
    await form.getByTestId('liberacao-valores').fill('ENFNOVA');
    await form.getByLabel('Justificativa').fill('Começo sintético da dispensação');
    await form.getByTestId('liberacao-senha').fill(SENHA);
    await form.getByTestId('alerta-motivo').locator('input').fill('Equipe treinada, começa hoje');
    await form.getByTestId('liberacao-aplicar').click();
    // Sem marcar a confirmação, nada é enviado.
    await expect(form.getByTestId('recusa-liberacao')).toContainText('Marque a confirmação');
    await form.getByTestId('alerta-confirmar').check();
    await semViolacaoAxe(page, '/administracao/liberacao (regra 1)');
    await form.getByTestId('liberacao-aplicar').click();
    await expect(page.getByTestId('mensagem-liberacao')).toContainText('1 chave');
  });

  test('saída em mês fechado: o aviso da competência e a recusa em português, nada registrado; axe', async ({
    page,
  }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.ALMOXARIFE');
    // A outra estação fechou a competência corrente (a porta em memória não fecha o mês corrente): o apoio e a
    // gravação respondem como o servidor responde com o mês fechado (código e texto da regra 9).
    let competencia = '';
    let gravou = 0;
    await page.route('**/api/suprimentos/apoio', async (route) => {
      const r = await route.fetch();
      const corpo = (await r.json()) as { competencia: { ano: number; mes: number } };
      competencia = `${String(corpo.competencia.mes).padStart(2, '0')}/${corpo.competencia.ano}`;
      await route.fulfill({ response: r, json: { ...corpo, mesFechado: true } });
    });
    await page.route('**/api/suprimentos/saidas', async (route) => {
      if (route.request().method() !== 'POST') return route.fallback();
      gravou += 1;
      return route.fulfill({
        status: 422,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'about:blank',
          title: 'Lançamento recusado',
          status: 422,
          codigo: 'mes-fechado',
          detail: `O mês ${competencia} já foi fechado no estoque: o lançamento não é aceito.`,
        }),
      });
    });
    await page.goto('/suprimentos/saidas');
    await expect(page.getByText('O mês do estoque está fechado')).toBeVisible();
    await escolher(page.getByTestId('saida-destino'), '2');
    await escolher(page.getByTestId('saida-local'), '10');
    await escolher(page.getByTestId('saida-cc'), '101');
    await page.getByTestId('saida-itens-busca-termo').fill('5001');
    await page.getByTestId('saida-itens-busca-buscar').click();
    await page.getByTestId('saida-itens-busca-opcao-5001').click();
    await page.getByTestId('saida-itens-qtde-5001').fill('1');
    await page.getByTestId('saida-gravar').click();
    await expect(page.getByTestId('recusa-suprimentos')).toContainText(
      `O mês ${competencia} já foi fechado no estoque`,
    );
    await expect(page.getByTestId('saida-mensagem')).toHaveCount(0);
    expect(gravou).toBe(1);
    await semViolacaoAxe(page, '/suprimentos/saidas (mês fechado)');
    await expect(page.locator('body')).not.toContainText(/SPDATA|legado|sistema atual/i);
    expect(externas).toEqual([]);
  });
});
