// E2E @M06: permissões do legado na tela, com a sessão real (fonte sintética em dev: usuários sintéticos com
// concessões sintéticas, nenhum login real). Menu filtrado por dois perfis (Gestor de acessos × recepção),
// telas de consulta (grupos e mapa, lidas ao vivo da cópia: só metadado e contagens), quebra de vidro com o
// alerta ao Auditor na fila de e-mail e axe sem violação séria.
import { expect, test, type Page } from '@playwright/test';
import { itemDoMenu, semViolacaoAxe } from './ajuda.js';
import { escolher, rotulosDoCombo } from './combos.js';

const SENHA = 'Sintetico#2026';

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('permissões do legado e quebra de vidro @M06', () => {
  test('menu filtrado por dois perfis: o Gestor de acessos vê o acesso; a recepção não vê nem abre', async ({
    page,
  }) => {
    await entrar(page, 'SINT.GESTOR');
    const menu = page.getByRole('navigation', { name: 'Menu principal' });
    await expect(await itemDoMenu(page, 'Permissões, menus e papéis SBIS')).toBeVisible();
    await expect(await itemDoMenu(page, 'Grupos de usuários e perfis')).toBeVisible();
    await menu.getByRole('link', { name: /Grupos de usuários e perfis/ }).click();
    await expect(page.getByRole('heading', { level: 1, name: 'Grupos de usuários e perfis' })).toBeVisible();
    const linhas = page.getByTestId('tabela-grupos').locator('tbody tr');
    // Todos os grupos que a API devolve, um por linha (a contagem é a da API, nunca fixa: o cadastro cresce).
    const { grupos } = (await (await page.request.get('/api/acesso/grupos')).json()) as {
      grupos: { grupo: string }[];
    };
    expect(grupos.length).toBeGreaterThanOrEqual(42);
    await expect(linhas).toHaveCount(grupos.length);
    for (const g of ['SAME', 'MEDICOS']) expect(grupos.map((x) => x.grupo)).toContain(g);
    await expect(page.getByTestId('tabela-grupos')).toContainText('Caso a caso');
    await semViolacaoAxe(page, 'grupos');

    await page.getByTestId('menu-usuario').click();
    await page.getByTestId('sair').click();
    await expect(page).toHaveURL(/\/entrar/);

    await entrar(page, 'SINT.RECEPCAO');
    await expect(await itemDoMenu(page, 'Grupos de usuários e perfis')).toHaveCount(0);
    await expect(await itemDoMenu(page, 'Permissões, menus e papéis SBIS')).toHaveCount(0);
    await page.goto('/administracao/acesso/grupos');
    await expect(page).toHaveURL(/sem-permissao/);
    // A tela é conveniência: o servidor recusa também.
    const r = await page.request.get('/api/acesso/grupos');
    expect(r.status()).toBe(403);
  });

  test('mapa: as ações de um módulo com a permissão de cada uma', async ({ page }) => {
    await entrar(page, 'SINT.GESTOR');
    await page.goto('/administracao/acesso/mapa');
    await expect(
      page.getByRole('heading', { level: 1, name: 'Permissões, menus e papéis SBIS' }),
    ).toBeVisible();
    const seletor = page.getByLabel('Módulo');
    await expect.poll(async () => (await rotulosDoCombo(seletor)).length).toBeGreaterThan(1);
    await escolher(seletor, { rotulo: /^Prontuário do paciente \(/ });
    const arvore = page.getByTestId('arvore-mapa');
    await expect(arvore).toContainText('pep.modulo.acessar');
    const { modulos } = (await (await page.request.get('/api/acesso/mapa')).json()) as {
      modulos: { nome: string; opcoes: number }[];
    };
    await expect(arvore.locator('li')).toHaveCount(modulos.find((m) => m.nome === 'pep')!.opcoes);
    await semViolacaoAxe(page, 'mapa');
  });

  test('quebra de vidro no prontuário: oferta, motivo, justificativa, senha de novo e alerta ao Auditor na fila', async ({
    page,
  }) => {
    await entrar(page, 'SINT.MEDICO');
    // A fonte sintética não restringe paciente: a recusa do cabeçalho é a do servidor (mesmo problema) até a abertura
    // REAL ser aceita; a abertura, a senha, o alerta e a leitura depois dela são da API.
    let id: string | null = null;
    let alerta: string | null = null;
    await page.route(/\/api\/pep\/.*1001/, async (r) => {
      if (id !== null) return r.fallback();
      await r.fulfill({
        status: 403,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'urn:sgh:problema:sem-vinculo',
          title: 'Sem vínculo assistencial com o paciente',
          status: 403,
          quebraDeVidro: true,
        }),
      });
    });
    await page.route('**/api/acesso/emergencias', async (r) => {
      const resposta = await r.fetch();
      if (resposta.status() === 201)
        ({ id, alerta } = (await resposta.json()) as { id: string; alerta: string });
      await r.fulfill({ response: resposta });
    });
    await page.goto('/pep/paciente/1001');
    await expect(page.getByTestId('oferta-acesso-emergencia')).toHaveCount(1);
    await page.getByTestId('abrir-acesso-emergencia').click();
    const dialogo = page.getByTestId('dialogo-quebra-vidro');
    await expect(dialogo).toBeVisible();
    await expect(dialogo).toContainText('excepcional e auditado');
    await semViolacaoAxe(page, 'diálogo de quebra de vidro');
    await escolher(dialogo.getByLabel('Motivo'), 'parada-cardiorrespiratoria');
    await dialogo
      .getByLabel('Justificativa (obrigatória)')
      .fill('Parada no corredor do setor; atendimento imediato.');
    await dialogo.getByLabel('Sua senha (confirmação)').fill('errada');
    await dialogo.getByRole('button', { name: 'Abrir com quebra de vidro' }).click();
    await expect(dialogo.getByTestId('mensagem-erro')).toBeVisible();
    await dialogo.getByLabel('Sua senha (confirmação)').fill(SENHA);
    await dialogo.getByRole('button', { name: 'Abrir com quebra de vidro' }).click();
    await expect(dialogo).toBeHidden();
    await expect.poll(() => id).toMatch(/^\d+$/);
    await expect(
      page.getByTestId('novo-registro').or(page.getByTestId('aba-linha-do-tempo')).first(),
    ).toBeVisible();
    await expect(page.getByTestId('oferta-acesso-emergencia')).toHaveCount(0);

    // O alerta ao Auditor entrou na fila de e-mail (a entrega pelo worker é por cliente cadastrado, que a fonte em
    // memória não tem: o texto e o envio são provados nos testes do worker).
    expect(alerta).toBe('enfileirado');
  });
});
