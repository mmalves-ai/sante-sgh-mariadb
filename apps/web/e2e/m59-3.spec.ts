// E2E @M59.3 (ficha do M59, etapa 3, F3 imutabilidade clínica no banco e segredos), com axe: a aba "Registros
// clínicos" do painel de contas do banco (quem ainda apaga registro clínico, o plano e as operações); a vista
// "Credenciais guardadas no banco" de Parceiros externos (guardar no cofre a credencial nova com a rotação; com a
// contingência ligada a retirada não aparece e o servidor a recusa); a vista "Senhas secundárias" de Usuários (a
// retirada só depois da contingência: recusada pelo servidor). Sessões reais sobre a fonte sintética e as portas EM
// MEMÓRIA (porta-memoria.ts dos segredos, cofre em memória, contas do banco em memória): nada vai à cópia. Contas
// sintéticas SINT.AUDITOR (auditor), SINT.ADMIN (administrador do sistema) e SINT.GESTOR (gestor de acessos); o valor
// guardado é sintético e nunca volta à tela.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';

const SENHA = 'Sintetico#2026';
const SEM_LEGADO = /SPDATA|legado|sistema atual/i;

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Imutabilidade clínica e segredos @M59.3 @fase7', () => {
  test.setTimeout(180_000);

  test('aba Registros clínicos do painel de contas do banco: tabelas, plano e operações; axe', async ({
    page,
  }) => {
    const externas = vigiarExternas(page);
    await entrar(page, 'SINT.AUDITOR');
    await page.goto('/administracao/acesso/contas-banco');
    await expect(
      page.getByRole('heading', { level: 1, name: 'Contas do banco de dados e privilégios' }),
    ).toBeVisible();
    await page.getByTestId('contas-aba-imutabilidade').click();
    const painel = page.getByTestId('painel-imutabilidade');
    await expect(painel).toBeVisible();
    await expect(page.getByTestId('imutabilidade-tabelas')).toBeVisible();
    await expect(page.getByTestId('imutabilidade-concessao')).toBeVisible();
    await expect(page.getByTestId('imutabilidade-plano')).toBeVisible();
    await expect(
      page.getByTestId('imutabilidade-titulares').or(page.getByTestId('imutabilidade-titulares-nenhum')),
    ).toBeVisible();
    await expect(
      page.getByTestId('imutabilidade-operacoes').or(page.getByTestId('imutabilidade-operacoes-nenhuma')),
    ).toBeVisible();
    // Só consulta: nenhuma ação de revogar ou aplicar.
    await expect(painel.getByRole('button', { name: /revogar|aplicar|apagar/i })).toHaveCount(0);
    await expect(page.locator('body')).not.toContainText(SEM_LEGADO);
    await semViolacaoAxe(page, '/administracao/acesso/contas-banco (Registros clínicos, M59.3)');
    // A mesma leitura pelo servidor: o catálogo do Sante não apaga registro clínico.
    const r = await page.request.get('/api/administracao/acesso/contas-banco/imutabilidade');
    expect(r.ok()).toBe(true);
    const corpo = (await r.json()) as {
      operacoesComDelete: unknown[];
      planoComDelete: number;
      tabelasClinicas: { legado: number };
    };
    expect(corpo.operacoesComDelete).toEqual([]);
    expect(corpo.planoComDelete).toBe(0);
    expect(corpo.tabelasClinicas.legado).toBeGreaterThan(0);
    expect(externas).toEqual([]);
  });
});
