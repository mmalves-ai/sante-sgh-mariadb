// E2E @W0-02 (motor do CRUD genérico): na DominioTela, a reativação pela situação do cadastro pede o motivo (diálogo de
// gravação) e grava; a inativação segue com a confirmação; a coluna de referência do formulário é o SanteSelecao (com a
// busca embutida). Sessão real sobre a fonte sintética de dev (SINT.ADMIN) e o banco de domínios em MEMÓRIA (nada vai
// à cópia); nenhum dado real. Rodada 2: item de domínio não se apaga (a tela não oferece e a API recusa); o usado por
// outro cadastro pede confirmação para inativar; o texto longo (orientação de preparo) se edita na inclusão e na
// alteração, com as quebras de linha.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { chamar } from './acesso-ajuda.js';
import { abrirCombo } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('motor do CRUD genérico: reativar com motivo e combos de referência @W0-02', () => {
  test('item em uso: nada se exclui; inativar avisa o uso, pede confirmação e guarda o motivo; axe', async ({
    page,
  }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/hotelaria/criticidadeArea');
    await expect(
      page.getByRole('heading', { level: 1, name: /^Classificação de risco da área/ }),
    ).toBeVisible();
    await expect(page.getByTestId('item-CRITICA')).toHaveCount(1);
    // Item de domínio não se apaga: a tela não oferece e a API recusa, dizendo o que fazer.
    await expect(page.locator('[data-testid^="excluir-"]')).toHaveCount(0);
    const r = await chamar(
      page,
      'POST',
      '/api/cadastros/dominios/hotelaria/criticidadeArea/itens/CRITICA/excluir',
      { versao: '1', motivo: 'Cadastrado em duplicidade (teste E2E)', senha: SENHA },
    );
    expect(r.status).toBe(409);
    expect(r.corpo['codigo']).toBe('exclusao-nao-permitida');
    expect(String(r.corpo['detail'])).toContain('inative o item');
    await page.reload();
    await expect(page.getByTestId('item-CRITICA')).toHaveCount(1);
    // CRITICA é usada pela limpeza terminal: inativar avisa e só vai com a confirmação.
    const dialogo = page.getByTestId('form-gravacao');
    await page.getByTestId('inativar-CRITICA').click();
    await expect(dialogo.getByTestId('dialogo-confirmar')).toBeDisabled();
    await dialogo.getByTestId('dialogo-motivo').fill('Inativado no lugar da exclusão (teste E2E)');
    await semViolacaoAxe(page, 'diálogo da inativação');
    await dialogo.getByTestId('dialogo-confirmar').click();
    await expect(page.getByTestId('confirmar-em-uso')).toBeVisible();
    await expect(page.getByTestId('item-CRITICA')).toHaveCount(1);
    await semViolacaoAxe(page, 'aviso de item em uso');
    await page.getByTestId('confirmar-em-uso').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Inativado');
    await expect(page.getByTestId('item-CRITICA')).toHaveCount(0);
    expect(externas).toEqual([]);
  });

  test('o texto longo se edita na alteração e guarda as quebras de linha', async ({ page }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/sadt/orientacaoPreparo');
    const texto = page.getByTestId('form-dominio').getByLabel('Texto entregue ao paciente');
    await page.getByTestId('alterar-JEJUM').click();
    await expect(texto).toHaveValue('Jejum de 8 horas.');
    await texto.fill('Jejum de 8 horas.\nÁgua à vontade.\nÀs vezes — conforme a orientação');
    await page.getByTestId('form-dominio').getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Alterado');
    // Abrir e salvar sem mexer no texto também não o altera.
    await page.reload();
    await page.getByTestId('alterar-JEJUM').click();
    await expect(texto).toHaveValue('Jejum de 8 horas.\nÁgua à vontade.\nÀs vezes — conforme a orientação');
    await page.getByTestId('form-dominio').getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Alterado');
    await page.getByTestId('alterar-JEJUM').click();
    await expect(texto).toHaveValue(/horas\.\nÁgua/);
  });

  test('o texto longo também na inclusão', async ({ page }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/sadt/orientacaoPreparo');
    await page.getByTestId('botao-incluir').click();
    const form = page.getByTestId('form-dominio');
    await form.getByLabel('Código').fill('E2E');
    await form.getByLabel('Descrição').fill('PREPARO E2E');
    await form.getByLabel('Texto entregue ao paciente').fill('Líquida\nPastosa');
    await form.getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Incluído com o código E2E');
    await page.getByTestId('alterar-E2E').click();
    await expect(form.getByLabel('Texto entregue ao paciente')).toHaveValue('Líquida\nPastosa');
  });

  test('inativar e reativar (motivo obrigatório) pela situação do cadastro; axe', async ({ page }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/hotelaria/modalidadeLimpeza');
    await expect(page.getByRole('heading', { level: 1, name: /^Tipo de limpeza/ })).toBeVisible();
    await page.getByTestId('inativar-CONC').click();
    // Revisão do W0-02: a inativação pede o motivo (diálogo de gravação).
    await page
      .getByTestId('form-gravacao')
      .getByTestId('dialogo-motivo')
      .fill('Não é mais usado (teste E2E)');
    await page.getByTestId('form-gravacao').getByTestId('dialogo-confirmar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Inativado');
    await page.getByTestId('mostrar-inativos').check();
    await page.getByTestId('reativar-CONC').click();
    const dialogo = page.getByTestId('form-gravacao');
    await expect(dialogo).toBeVisible();
    // Sem motivo (ou curto demais), não confirma.
    await expect(dialogo.getByTestId('dialogo-confirmar')).toBeDisabled();
    await dialogo.getByTestId('dialogo-motivo').fill('Voltou a ser usado no setor (teste E2E)');
    await semViolacaoAxe(page, 'diálogo da reativação');
    await dialogo.getByTestId('dialogo-confirmar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Item reativado.');
    await expect(page.getByTestId('item-CONC')).toContainText('Ativo');
    expect(externas).toEqual([]);
  });

  test('a referência do formulário é o SanteSelecao com busca (sem select cru)', async ({ page }) => {
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios/hotelaria/modalidadeLimpeza');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await page.getByTestId('botao-incluir').click();
    const form = page.getByTestId('form-dominio');
    const campo = form.getByTestId('campo-criticidadeAreaId');
    await expect(campo).toBeVisible();
    const lista = await abrirCombo(campo);
    await expect(lista.getByRole('option', { name: 'Área não crítica (sintética)' })).toBeVisible();
    expect(
      await page.evaluate(() => document.querySelectorAll('[data-testid="form-dominio"] select').length),
    ).toBe(0);
  });
});
