// E2E @M14 (ficha, seção 10): o administrador acha um domínio no catálogo, inclui e inativa um item num domínio
// editável e não consegue num travado nem num oficial; o laboratório abre um exame e o histórico de referência; o
// auditor abre a trilha com filtro de período e exporta consulta com dado de pessoa (justificativa); o usuário de RH vê a consulta de colaboradores com o aviso de fase;
// o painel da matriz. Sessão real sobre a fonte sintética de dev (usuários sintéticos), domínios e consultas em
// MEMÓRIA (nada vai à cópia); axe sem violação séria em cada tela.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { chamar } from './acesso-ajuda.js';
import { escolher, rotulosDoCombo } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('domínios em massa, consultas e matriz @M14', () => {
  test('catálogo: acha o domínio, inclui e inativa; o do sistema sem edição; axe', async ({ page }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/cadastros/dominios');
    await page.getByTestId('busca-catalogo').fill('caráter da cirurgia');
    await expect(page.getByTestId('dominio-cirurgia.caraterCirurgia')).toBeVisible();
    await expect(page.getByTestId('marcador-cirurgia.caraterCirurgia')).toHaveText('editável');
    await semViolacaoAxe(page, '/cadastros/dominios (catálogo)');
    await page.getByTestId('dominio-cirurgia.caraterCirurgia').click();
    await expect(page.getByRole('heading', { level: 1, name: /^Caráter da cirurgia/ })).toBeVisible();
    await page.getByTestId('botao-incluir').click();
    const form = page.getByTestId('form-dominio');
    await form.getByLabel('Código').fill('E2E');
    await form.getByLabel('Descrição').fill('Caráter sintético E2E');
    await escolher(form.getByTestId('campo-natureza'), { rotulo: 'Eletiva' });
    await form.getByTestId('botao-salvar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Incluído com o código');
    const linha = page
      .getByTestId('tabela-dominio')
      .locator('tbody tr', { hasText: 'Caráter sintético E2E' });
    const codigo = (await linha.locator('td').first().innerText()).trim();
    await page.getByTestId(`inativar-${codigo}`).click();
    // Revisão do W0-02: a inativação pede o motivo (diálogo de gravação).
    await page
      .getByTestId('form-gravacao')
      .getByTestId('dialogo-motivo')
      .fill('Não é mais usado (teste E2E)');
    await page.getByTestId('form-gravacao').getByTestId('dialogo-confirmar').click();
    await expect(page.getByTestId('mensagem-dominio')).toContainText('Inativado');
    await semViolacaoAxe(page, '/cadastros/dominios/cirurgia/caraterCirurgia');
    // Catálogo do próprio sistema (regras 4 e 6): só consulta, com o motivo; a API também recusa a inclusão.
    await page.goto('/cadastros/dominios');
    await escolher(page.getByTestId('filtro-natureza'), 'sistema');
    await expect(page.getByTestId('dominio-cirurgia.caraterCirurgia')).toHaveCount(0);
    await page.getByTestId('dominio-administracao.acaoSistema').click();
    await expect(page.getByRole('heading', { level: 1, name: 'Ações do sistema' })).toBeVisible();
    await expect(page.getByText(/Só consulta: Catálogo de ações do sistema/)).toBeVisible();
    await expect(page.getByTestId('tabela-dominio').locator('tbody tr')).toHaveCount(1);
    await expect(page.getByTestId('botao-incluir')).toHaveCount(0);
    await expect(page.locator('[data-testid^="alterar-"], [data-testid^="inativar-"]')).toHaveCount(0);
    const recusada = await chamar(page, 'POST', '/api/cadastros/dominios/administracao/acaoSistema/itens', {
      valores: { codigo: 'E2E', descricao: 'Não pode' },
    });
    expect(recusada.status).toBe(403);
    await semViolacaoAxe(page, 'domínio do sistema');
    expect(externas).toEqual([]);
  });

  test('laboratório: catálogo de exames e histórico de referência filtrado; axe', async ({ page }) => {
    await entrar(page, 'SINT.LABORATORIO');
    await page.goto('/cadastros/exames');
    await expect(page.getByTestId('grupo-dominios-exames')).toBeVisible();
    await semViolacaoAxe(page, '/cadastros/exames');
    // O exame, as faixas, as fórmulas e as opções são cadastrados no catálogo de exames, a um clique daqui.
    await page.getByTestId('grupo-atalho').click();
    await expect(page).toHaveURL(/\/sadt\/catalogo/);
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Catálogo de exames');
    await page.goto('/cadastros/exames');
    // Histórico de valores de referência (consulta somente leitura do item).
    await escolher(page.getByTestId('grupo-escolha'), { rotulo: /faixas de referência por exame/i });
    const historico = page.getByTestId('tela-consulta-sadt.versaoFaixasReferenciaExame');
    const linhas = historico.getByTestId('tabela-consulta').locator('tbody tr');
    await expect(linhas.first()).toBeVisible();
    // O histórico se filtra pelo registro escolhido: sobra só ele.
    expect(await linhas.count()).toBeGreaterThan(1);
    const id = (await linhas.nth(1).locator('td').first().innerText()).trim();
    await historico.getByTestId('filtro-id').fill(id);
    await historico.getByTestId('consultar').click();
    await expect(linhas).toHaveCount(1);
    await expect(linhas.first().locator('td').first()).toHaveText(id);
    await semViolacaoAxe(page, 'histórico de referência');
  });

  test('auditor: trilha grande só com período; axe', async ({ page }) => {
    await entrar(page, 'SINT.AUDITOR');
    await page.goto('/consultas/auditoria/trilha');
    await expect(page.getByTestId('aviso-exige-filtro')).toBeVisible();
    await expect(page.getByTestId('tabela-consulta')).toHaveCount(0);
    await page.getByTestId('de-criadoEm').fill('2026-07-01');
    await page.getByTestId('ate-criadoEm').fill('2026-07-31');
    await page.getByTestId('consultar').click();
    await expect(page.getByTestId('tabela-consulta')).toBeVisible();
    await expect(page.getByTestId('contagem')).toContainText('registro');
    await expect(page.getByTestId('anterior')).toBeVisible();
    await semViolacaoAxe(page, '/consultas/auditoria/trilha');
    // Correção do M14: o auditor exporta consulta de conteúdo clínico escolhendo a justificativa (rota das consultas;
    // ele não lê o domínio das justificativas).
    await page.goto('/consultas/pep/extratoHorario');
    await expect(page.getByTestId('aviso-exige-filtro')).toBeVisible();
    await page.getByTestId('de-criadoEm').fill('2026-07-01');
    await page.getByTestId('ate-criadoEm').fill('2026-07-31');
    await page.getByTestId('consultar').click();
    await expect(page.getByTestId('tabela-consulta')).toBeVisible();
    await expect(page.getByTestId('sem-justificativas')).toHaveCount(0);
    // A opção 0 é "escolha" (vazia); a 1 é a primeira justificativa.
    const justificativa = page.getByTestId('justificativa');
    await expect.poll(async () => (await rotulosDoCombo(justificativa)).length).toBeGreaterThan(1);
    await escolher(justificativa, { indice: 1 });
    await page.getByTestId('exportar').click();
    await expect(page.getByText('Exportação registrada na trilha de auditoria.')).toBeVisible();
    await semViolacaoAxe(page, 'exportação de consulta clínica pelo auditor');
  });

  // M52.1: o cadastro de colaboradores ganhou a tela própria; M52.4: o ponto também; a consulta do item é de apoio e leva a ela.
  test('RH: consulta de apoio do ponto eletrônico leva à tela do ponto; axe', async ({ page }) => {
    await entrar(page, 'SINT.RH');
    await page.goto('/consultas/item/gestao-de-pessoas.ponto-eletronico-marcacoes-justificativas');
    await expect(page.getByTestId('aviso-fase')).toHaveCount(0);
    const apoio = page.getByTestId('aviso-apoio');
    await expect(apoio).toContainText('somente leitura');
    await expect(apoio.getByRole('link')).toHaveAttribute('href', '/pessoas/ponto');
    await expect(page.getByTestId('tabela-consulta')).toBeVisible();
    await semViolacaoAxe(page, 'consulta de apoio do ponto eletrônico');
    await apoio.getByRole('link').click();
    await expect(page).toHaveURL(/\/pessoas\/ponto/);
  });
});
