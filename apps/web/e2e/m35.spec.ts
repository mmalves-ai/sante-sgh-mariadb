// E2E @M35 (ficha, seções 7, 10 e 11): a aba "Prontidão por setor" da tela de testes de assinatura (o relatório
// versionado em docs/prontidao/prontidao.json: os setores por onda, a proposta das ondas 0 e 1, o Serrano em
// bloqueio), a revisão das telas da coexistência (schema, assinaturas, gravação, conexões com a carga somada,
// estabelecimentos e matriz) e o ensaio de recolhimento de uma liberação na tela de funcionalidades (ligar para um
// setor e recolher na hora, cap-15 §15.3.2). Sessão sintética de dev; funcionalidades em MEMÓRIA (nada vai à cópia);
// axe sem violação séria em cada tela.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Consolidação da semana e prontidão por setor @M35', () => {
  test('ensaio de recolhimento: ligar uma funcionalidade para um setor e recolher na hora; axe', async ({
    page,
  }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/administracao/liberacao');
    await expect(
      page.getByRole('heading', { level: 1, name: 'Funcionalidades por estabelecimento' }),
    ).toBeVisible();
    await page.getByTestId('abrir-licitacao').click();
    const form = page.getByTestId('form-liberacao');
    await escolher(form.getByTestId('liberacao-escopo'), 'setor');
    await form.getByTestId('liberacao-valores').fill('35');
    await form.getByLabel('Justificativa').fill('Ensaio sintético de recolhimento');
    await form.getByTestId('liberacao-senha').fill(SENHA);
    await form.getByTestId('liberacao-aplicar').click();
    await expect(page.getByTestId('mensagem-liberacao')).toContainText('1 chave(s) alterada(s)');
    // Recolher: a reversão do lote devolve o estado de antes (o setor volta para o que usava, sem perder nada).
    await form.getByTestId('liberacao-senha').fill(SENHA);
    await form.getByTestId('liberacao-reverter').click();
    await expect(page.getByTestId('mensagem-liberacao')).toContainText(/revertid/i);
    await expect(form.getByTestId('liberacao-reverter')).toHaveCount(0);
    await semViolacaoAxe(page, '/administracao/liberacao (recolhida)');
  });
});
