// E2E @C2-093 (07-FIN linha 124; ADR 0003): os módulos publicam o fato contábil na transação do documento e a
// contabilidade gera o lançamento automático pela regra publicada. O contador abre Controladoria › Contabilidade ›
// Plano de contas e plano referencial pelo menu → a regra do repasse (origem Repasse médico, tipos Repasse ao
// profissional e Desconto no repasse) está no catálogo → Lançamentos automáticos dos módulos e razão → na aba dos
// fatos, o resumo por origem traz as fontes publicadas pelos módulos (contas dos pacientes, depreciação, impairment,
// folha e repasse) com o rótulo de produto e nunca o nome da tabela → a conferência do reprocessamento (idêntico) e a
// gravação com a senha → a aba Lançamentos com a tabela. Axe sem violação séria em cada estado. Sessão, fatos e regras
// SINTÉTICOS (nenhuma pessoa).
import { expect, type Page, test } from '@playwright/test';
import { itemDoMenu, semViolacaoAxe, vigiarExternas } from './ajuda.js';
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

async function chave(page: Page, recurso: string, motivo: string): Promise<void> {
  await page.getByTestId(`abrir-${recurso}`).click();
  const form = page.getByTestId('form-liberacao');
  await form.getByTestId('opcao-ligar').check();
  await form.getByLabel('Justificativa').fill(motivo);
  await form.getByTestId('liberacao-senha').fill(SENHA);
  await form.getByTestId('liberacao-aplicar').click();
  await expect(page.getByTestId('mensagem-liberacao')).toContainText('chave(s) alterada(s)', {
    timeout: 30_000,
  });
}
/** A contabilidade é pré-requisito do lançamento automático: o administrador registra a conferência e liga a chave
 * `contabil` (se outro cenário já a ligou, segue). */
async function ligar(page: Page, recurso: string, evidencia: string): Promise<void> {
  await expect(page.getByTestId(`recurso-${recurso}`)).toBeVisible({ timeout: 30_000 });
  const cartao = await page.getByTestId(`recurso-${recurso}`).innerText();
  if (cartao.includes('Ligada')) return;
  if (cartao.includes('Sem pré-requisito externo')) return chave(page, recurso, evidencia);
  await page.getByTestId(`abrir-${recurso}`).click();
  const pre = page.getByTestId('form-prerequisito');
  await pre.getByLabel('Evidência (protocolo ou número; nunca o certificado ou a senha)').fill(evidencia);
  await pre.locator('#prereq-senha').fill(SENHA);
  await pre.getByRole('button', { name: 'Registrar pré-requisito' }).click();
  await expect(page.getByTestId('mensagem-liberacao')).toBeVisible({ timeout: 30_000 });
  await chave(page, recurso, evidencia);
}

/** A regra da receita da conta fechada (origem Convênio), publicada pelo editor com a senha. */
async function publicarRegraDaReceita(page: Page): Promise<void> {
  await page.getByTestId('regras-nova').click();
  const editor = page.getByTestId('regra-editor');
  await editor.getByTestId('regra-nome').locator('input').fill('Receita de convênios (E2E C2-093)');
  const inicio = editor.getByTestId('regra-inicio').locator('input').first();
  await inicio.fill('01/09/2026');
  await inicio.press('Tab');
  await escolher(editor.getByTestId('regra-partida-conta-0'), { rotulo: /Convênios a receber/ });
  await editor
    .getByTestId('regra-partida-0')
    .getByLabel(/Histórico/)
    .fill('Conta {documento}');
  await escolher(editor.getByTestId('regra-partida-conta-1'), { rotulo: /Receita de convênios/ });
  await editor
    .getByTestId('regra-partida-1')
    .getByLabel(/Histórico/)
    .fill('Receita {competencia}');
  await expect(editor.getByTestId('regra-problemas')).toHaveCount(0);
  await editor
    .getByTestId('regra-justificativa')
    .locator('textarea')
    .fill('Regra da receita para o lançamento automático (E2E C2-093).');
  await editor.getByTestId('regra-senha').fill(SENHA);
  await editor.getByTestId('regra-publicar').click();
  await expect(page.getByTestId('regras-aviso')).toContainText('publicada', { timeout: 30_000 });
}

test.describe('contabilidade: lançamento automático dos fatos publicados pelos módulos @C2-093', () => {
  test.setTimeout(240_000);

  test('regra do repasse no catálogo → fontes publicadas no resumo → reprocessamento gravado → lançamentos; axe', async ({
    page,
  }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.ADMIN');
    await page.goto('/administracao/liberacao');
    await ligar(page, 'contabil', 'Competência sintética conferida com o escritório (E2E C2-093)');
    await entrar(page, 'SINT.CONTADOR');

    // O catálogo das regras já traz a origem do repasse médico e os dois tipos de fato do repasse.
    await (await itemDoMenu(page, 'Plano de contas e plano referencial')).click();
    await expect(page).toHaveURL(/\/contabil\/plano$/);
    await page.getByTestId('plano-aba-regras').click();
    await escolher(page.getByTestId('regras-origem'), { rotulo: 'Repasse médico' });
    await escolher(page.getByTestId('regras-tipo-fato'), { rotulo: 'Repasse ao profissional' });
    await expect(page.getByTestId('regras-nenhuma').or(page.getByTestId('tabela-regras'))).toBeVisible({
      timeout: 30_000,
    });
    await escolher(page.getByTestId('regras-tipo-fato'), { rotulo: 'Desconto no repasse do profissional' });
    await semViolacaoAxe(page, '/contabil/plano (regras do repasse)');

    // O lançamento automático precisa de uma regra publicada para os fatos sintéticos (receita da conta, 10/2026): o
    // contador a publica aqui (se outro cenário já a publicou, segue), sem depender da ordem dos cenários.
    await escolher(page.getByTestId('regras-origem'), { rotulo: 'Convênio' });
    await escolher(page.getByTestId('regras-tipo-fato'), { rotulo: 'Receita da conta fechada' });
    await expect(page.getByTestId('regras-nenhuma').or(page.getByTestId('tabela-regras'))).toBeVisible({
      timeout: 30_000,
    });
    if (!(await page.getByTestId('tabela-regras').isVisible())) await publicarRegraDaReceita(page);

    // Os fatos dos módulos: as fontes publicadas na transação do documento aparecem pelo rótulo de produto.
    await (await itemDoMenu(page, 'Lançamentos automáticos dos módulos e razão')).click();
    await expect(page).toHaveURL(/\/contabil\/lancamentos$/);
    await page.getByTestId('lancamentos-aba-fatos').click();
    const resumo = page.getByTestId('tabela-resumo-fatos');
    await expect(resumo).toBeVisible({ timeout: 30_000 });
    for (const rotulo of [
      'Contas dos pacientes (receita)',
      'Folha de pagamento (custo de pessoal)',
      'Depreciação dos bens patrimoniais',
      'Perda por impairment dos bens patrimoniais',
      'Repasse aos profissionais',
    ])
      await expect(resumo).toContainText(rotulo);
    for (const tabela of ['lancamento_repasse', 'cota_depreciacao', 'ajuste_valor_bem', 'conta_hospitalar'])
      await expect(resumo).not.toContainText(tabela);
    await semViolacaoAxe(page, '/contabil/lancamentos (fatos publicados pelos módulos)');

    // Os fatos de 10/2026 viram lançamentos automáticos pela regra publicada.
    const cont = page.getByTestId('fatos-contabilizar');
    await expect(cont).toBeVisible({ timeout: 30_000 });
    await escolher(cont.getByTestId('contabilizar-competencia'), { rotulo: '10/2026' });
    await cont.getByTestId('contabilizar-acionar').click();
    await expect(page.getByTestId('contabilizar-resultado')).toBeVisible({ timeout: 30_000 });

    // O reprocessamento: conferido (as duas aplicações iguais) e gravado com a senha.
    await page.getByTestId('reprocessar-conferir').click();
    await expect(page.getByTestId('reprocessar-resultado')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId('reprocessar-identico')).toBeVisible();
    await page.getByTestId('reprocessar-senha').fill(SENHA);
    await page.getByTestId('reprocessar-gravar').click();
    await expect(page.getByTestId('reprocessar-resultado')).toBeVisible({ timeout: 30_000 });
    await semViolacaoAxe(page, '/contabil/lancamentos (reprocessamento gravado)');

    // O lançamento automático na aba Lançamentos.
    await page.getByTestId('lancamentos-aba-lancamentos').click();
    await expect(page.getByTestId('tabela-lancamentos')).toBeVisible({ timeout: 30_000 });
    await expect(
      page.locator('[data-testid^="lancamento-"]').filter({ hasText: 'R$ 1.250,00' }).first(),
    ).toBeVisible();
    await semViolacaoAxe(page, '/contabil/lancamentos (lançamentos automáticos)');

    expect(externas).toEqual([]);
  });
});
