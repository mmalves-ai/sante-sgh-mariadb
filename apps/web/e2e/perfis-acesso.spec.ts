// E2E dos perfis de acesso (criar, escolher as ações, renomear, inativar, reativar) e do endereço digitado quando o CEP
// não está no cadastro de CEPs. Sessão real sobre as portas em memória; dados SINTÉTICOS.
import { expect, test, type Page } from '@playwright/test';
import { entrar, preencher, SENHA } from './acesso-ajuda.js';
import { escolher } from './combos.js';

const marca = Date.now().toString(36).slice(-5).toUpperCase();

async function confirmar(page: Page, motivo?: string): Promise<void> {
  await expect(page.getByTestId('form-gravacao')).toBeVisible();
  if (motivo) await preencher(page, 'dialogo-motivo', motivo);
  await page.getByTestId('form-gravacao').locator('input[type=password]').fill(SENHA);
  await page.getByTestId('form-gravacao').locator('button[type=submit]').click();
  await expect(page.getByTestId('form-gravacao')).toBeHidden();
}
const semRolagemLateral = (page: Page) =>
  expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth),
    )
    .toBeLessThanOrEqual(0);

test.describe('perfis de acesso', () => {
  test('cria com ações, renomeia, retira ação, inativa e reativa', async ({ page }) => {
    await entrar(page, 'SINT.GESTOR');
    await page.goto('/administracao/acesso/permissoes');
    await page.getByTestId('atalho-perfis-acesso').click();
    await expect(page).toHaveURL(/\/administracao\/acesso\/perfis-acesso$/);
    await expect(page.getByTestId('perfis-acesso-tabela')).toBeVisible();

    await page.getByTestId('perfis-acesso-novo').click();
    await preencher(page, 'perfis-acesso-nome', `Perfil ${marca}`);
    const modulo = page.getByTestId('perfis-acesso-modulo');
    await escolher(modulo, 'acesso');
    const acoes = page.locator('[data-testid^="perfis-acesso-acao-"]:not([disabled])');
    await expect(acoes.first()).toBeVisible();
    await acoes.nth(0).check();
    await acoes.nth(1).check();
    await expect(page.getByTestId('perfis-acesso-resumo')).toContainText('2 ações no perfil');
    for (const [w, h] of [
      [1440, 900],
      [768, 1024],
      [390, 844],
    ] as const) {
      await page.setViewportSize({ width: w, height: h });
      await semRolagemLateral(page);
      await page.screenshot({ path: test.info().outputPath(`form-${w}.png`), fullPage: true });
    }
    await page.getByTestId('perfis-acesso-gravar').click();
    await confirmar(page);
    await expect(page.getByTestId('perfis-acesso-aviso')).toContainText('criado');
    const linha = page.getByTestId(`perfil-acesso-PERFIL ${marca}`);
    await expect(linha).toContainText('Ativo');
    await semRolagemLateral(page);
    await page.screenshot({ path: test.info().outputPath('lista-390.png'), fullPage: true });
    await page.setViewportSize({ width: 1440, height: 900 });

    await page.getByTestId(`perfil-acesso-alterar-PERFIL ${marca}`).click();
    await preencher(page, 'perfis-acesso-nome', `Renomeado ${marca}`);
    await escolher(modulo, 'acesso');
    await page.locator('[data-testid^="perfis-acesso-acao-"]:checked').first().uncheck();
    await expect(page.getByTestId('perfis-acesso-resumo')).toContainText('1 a retirar');
    await page.getByTestId('perfis-acesso-gravar').click();
    await confirmar(page, 'ajuste do perfil sintético');
    await expect(linha).toContainText(`Renomeado ${marca}`);

    await page.getByTestId(`perfil-acesso-situacao-PERFIL ${marca}`).click();
    await confirmar(page, 'perfil sintético fora de uso');
    await expect(linha).toContainText('Inativo');
    await page.getByTestId(`perfil-acesso-situacao-PERFIL ${marca}`).click();
    await confirmar(page, 'perfil sintético de volta');
    await expect(linha).not.toContainText('Inativo');
  });

  test('quem não gere os acessos não abre a tela', async ({ page }) => {
    await entrar(page, 'SINT.RECEPCAO');
    const r = await page.request.get('/api/administracao/acesso/perfis-acesso');
    expect(r.status()).toBe(403);
    await page.goto('/administracao/acesso/perfis-acesso');
    await expect(page.getByTestId('perfis-acesso-novo')).toHaveCount(0);
  });

  test('CEP fora do cadastro: a ficha pede a rua e o município', async ({ page }) => {
    await entrar(page, 'SINT.RECEPCAO');
    // A lista de municípios vem do banco (503 na memória): aqui responde a rota; o banco está no teste de integração.
    await page.route('**/api/cadastros/ficha-complementar/municipios?*', (r) =>
      r.fulfill({ json: [{ id: 1, nome: 'BELO HORIZONTE', uf: 'MG' }] }),
    );
    await page.goto('/cadastros/pacientes/novo');
    await page.getByTestId('campo-cep').fill('99999-999');
    await page.getByTestId('campo-cep').blur();
    await expect(page.getByTestId('endereco-sem-cep')).toBeVisible();
    await preencher(page, 'sem-cep-municipio-busca', 'belo');
    await escolher(page.getByTestId('sem-cep-municipio'), { rotulo: /BELO HORIZONTE/i });
    await expect(page.getByTestId('sem-cep-municipio')).toContainText(/BELO HORIZONTE/i);
    await page.setViewportSize({ width: 390, height: 844 });
    await semRolagemLateral(page);
  });
});
