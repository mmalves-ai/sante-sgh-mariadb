// E2E @W1-01 com o banco próprio (núcleo): o PIN da troca rápida (definir, trocar, retirar; minhas sessões encerra as
// outras) e a troca rápida na tela bloqueada, com o gestor retirando o PIN pela ficha. A troca rápida só existe com o
// núcleo: este arquivo roda SÓ com `tools/obra/e2e-vm.sh --banco -- w1-01-troca-rapida-banco.spec.ts` (cliente
// descartável) e FALHA sem ele (GET /api/sessao/pin responde 501 na fonte sintética). Fora do --grep "@M00|@jornada"
// do ci.yml. Dados SINTÉTICOS.
import { expect, test } from '@playwright/test';
import { chamar, entrar, gravarNaFicha, SENHA } from './acesso-ajuda.js';

test.describe('W1-01: troca rápida por PIN com o núcleo (--banco) @W1-01', () => {
  test('segurança: PIN da troca rápida definido, trocado e retirado; minhas sessões encerra as outras', async ({
    page,
    browser,
  }) => {
    // Uma segunda sessão do mesmo usuário (outro navegador) para "encerrar as outras".
    const outro = await browser.newContext();
    const p2 = await outro.newPage();
    await entrar(p2, 'SINT.USUARIO');
    await entrar(page, 'SINT.USUARIO');
    await page.goto('/preferencias/seguranca');
    const sondaPin = await chamar(page, 'GET', '/api/sessao/pin');
    // Sem o núcleo (fonte sintética) a rota responde 501: este arquivo FALHA aí, de propósito (rodar com --banco).
    expect(
      sondaPin.status,
      'Troca rápida só com o banco próprio (núcleo): tools/obra/e2e-vm.sh --banco.',
    ).toBe(200);
    const sessoes = page.getByTestId('minhas-sessoes');
    await expect(sessoes.locator('[data-testid^="sessao-encerrar-"]').first()).toBeVisible({
      timeout: 15_000,
    });
    await page.getByTestId('sessoes-encerrar-outras').click();
    const confirmar = page.getByRole('dialog').last();
    if (await confirmar.isVisible().catch(() => false)) await confirmar.getByRole('button').last().click();
    await expect(page.getByTestId('sessoes-aviso')).toBeVisible({ timeout: 15_000 });
    await p2.reload();
    await expect(p2).toHaveURL(/\/entrar/, { timeout: 15_000 });
    await outro.close();

    // PIN: incluir, alterar e retirar.
    const pin = page.getByTestId('meu-pin');
    for (const valor of ['384716', '519384']) {
      await pin.getByTestId('pin-definir').click();
      await page.getByTestId('pin-novo').fill(valor);
      await page.getByTestId('pin-confirmacao').fill(valor);
      await page.getByTestId('pin-senha-definir').fill(SENHA);
      await page.getByTestId('pin-gravar').click();
      await expect(page.getByTestId('pin-aviso')).toBeVisible({ timeout: 15_000 });
    }
    await pin.getByTestId('pin-retirar').click();
    await page.getByTestId('pin-senha-retirar').fill(SENHA);
    await page.getByTestId('pin-confirmar-retirar').click();
    await expect(page.getByTestId('pin-aviso')).toBeVisible({ timeout: 15_000 });
    await expect(pin.getByTestId('pin-retirar')).toHaveCount(0);
  });

  test('troca rápida: na tela bloqueada outra pessoa entra com o PIN; o gestor retira o PIN pela ficha', async ({
    page,
  }) => {
    // B define o PIN depois de entrar com a senha neste posto (mesmo navegador = mesmo cookie do posto).
    await entrar(page, 'SINT.USUARIO', SENHA, true);
    await page.goto('/preferencias/seguranca');
    const sondaPin = await chamar(page, 'GET', '/api/sessao/pin');
    // Sem o núcleo (fonte sintética) a rota responde 501: este arquivo FALHA aí, de propósito (rodar com --banco).
    expect(
      sondaPin.status,
      'Troca rápida só com o banco próprio (núcleo): tools/obra/e2e-vm.sh --banco.',
    ).toBe(200);
    const pin = page.getByTestId('meu-pin');
    await pin.getByTestId('pin-definir').click();
    await page.getByTestId('pin-novo').fill('627194');
    await page.getByTestId('pin-confirmacao').fill('627194');
    await page.getByTestId('pin-senha-definir').fill(SENHA);
    await page.getByTestId('pin-gravar').click();
    await expect(page.getByTestId('pin-aviso')).toBeVisible({ timeout: 15_000 });

    // A entra no mesmo posto e bloqueia a tela; B troca de usuário pelo PIN (recusa genérica com PIN errado).
    await entrar(page, 'SINT.GESTOR', SENHA, true);
    await page.getByTestId('menu-usuario').click();
    await page.getByTestId('bloquear').click();
    await expect(page.getByTestId('camada-bloqueio')).toBeVisible();
    await page.getByTestId('abrir-troca-pin').click();
    await page.getByTestId('login-troca-pin').fill('SINT.USUARIO');
    await page.getByTestId('pin-troca').fill('111111');
    await page.getByTestId('confirmar-troca-pin').click();
    await expect(page.getByTestId('erro-troca-pin')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId('camada-bloqueio')).toBeVisible();
    await page.getByTestId('login-troca-pin').fill('SINT.USUARIO');
    await page.getByTestId('pin-troca').fill('627194');
    await page.getByTestId('confirmar-troca-pin').click();
    await expect(page.getByTestId('camada-bloqueio')).toHaveCount(0, { timeout: 15_000 });
    const sessao = await chamar(page, 'GET', '/api/sessao');
    expect(sessao.status).toBe(200);
    expect(JSON.stringify(sessao.corpo)).toContain('SINT.USUARIO');

    // O gestor vê o PIN na ficha (aba Sessões) e o retira com motivo e senha.
    await entrar(page, 'SINT.GESTOR');
    await page.goto('/administracao/acesso/usuarios');
    await page.getByTestId('usuarios-busca').fill('SINT.USUARIO');
    await page.getByTestId('abrir-usuario-SINT.USUARIO').click();
    await page.getByTestId('ficha-aba-sessoes').click();
    const cartao = page.getByTestId('ficha-pin');
    await expect(cartao.getByTestId('ficha-pin-retirar')).toBeVisible({ timeout: 15_000 });
    await cartao.getByTestId('ficha-pin-retirar').click();
    await gravarNaFicha(page, 'PIN anotado em papel na estação');
    await expect(cartao.getByTestId('ficha-pin-retirar')).toHaveCount(0, { timeout: 15_000 });
    await expect(cartao.getByTestId('ficha-pin-situacao')).toBeVisible();
  });
});
