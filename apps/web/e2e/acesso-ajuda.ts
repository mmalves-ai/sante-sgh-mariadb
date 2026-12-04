// Ajudas dos E2E do acesso (W1-01 e a troca rápida com o banco): entrar pela tela, preencher, chamar a API pela
// sessão do navegador e gravar no diálogo da ficha. Dados SINTÉTICOS.
import { expect, type Locator, type Page } from '@playwright/test';

export const SENHA = 'Sintetico#2026';

/**
 * Entra pela tela com a senha. `noPosto`: mantém o cookie do posto (a mesma máquina; troca rápida por PIN exige que a
 * pessoa tenha entrado com a senha hoje NESTE posto) e descarta só a sessão anterior.
 */
export async function entrar(page: Page, login: string, senha = SENHA, noPosto = false): Promise<void> {
  const ctx = page.context();
  const posto = noPosto ? (await ctx.cookies()).filter((c) => c.name.endsWith('sgh_posto')) : [];
  await ctx.clearCookies();
  if (posto.length) await ctx.addCookies(posto);
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(senha);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
  const entendi = page.getByTestId('aviso-entendi');
  await entendi.waitFor({ state: 'visible', timeout: 4_000 }).catch(() => undefined);
  if (await entendi.isVisible()) {
    await entendi.click();
    await expect(entendi).toHaveCount(0);
  }
}

/** O campo de digitar sob o data-testid (no próprio input ou no invólucro do SanteCampoTexto). */
export async function campo(page: Page | Locator, id: string): Promise<Locator> {
  const el = page.getByTestId(id).first();
  await expect(el).toBeVisible();
  const tag = await el.evaluate((e) => e.tagName);
  return tag === 'INPUT' || tag === 'TEXTAREA' ? el : el.locator('input, textarea').first();
}

export async function preencher(page: Page | Locator, id: string, valor: string): Promise<void> {
  await (await campo(page, id)).fill(valor);
}

/** Requisição pela sessão do navegador (CSRF do cookie e uma Idempotency-Key). */
export async function chamar(
  page: Page,
  metodo: 'GET' | 'POST',
  url: string,
  corpo?: unknown,
): Promise<{ status: number; corpo: Record<string, unknown> & unknown[] }> {
  return page.evaluate(
    async ([m, u, c]) => {
      const csrf = /(?:^|;\s*)sgh_csrf=([^;]+)/.exec(document.cookie)?.[1] ?? '';
      const resp = await fetch(u as string, {
        method: m as string,
        headers: {
          accept: 'application/json',
          ...(m === 'POST'
            ? {
                'content-type': 'application/json',
                'x-csrf': csrf,
                'idempotency-key': `e2e.w101.${Math.random().toString(36).slice(2)}`,
              }
            : {}),
        },
        ...(m === 'POST' ? { body: JSON.stringify(c) } : {}),
      });
      return { status: resp.status, corpo: await resp.json().catch(() => ({})) };
    },
    [metodo, url, corpo] as const,
  );
}

/** O diálogo único da gravação da ficha: motivo (quando pedido) e a senha de novo. */
export async function gravarNaFicha(page: Page, motivo = 'ajuste pedido pelo setor'): Promise<void> {
  await expect(page.getByTestId('form-reautenticar')).toBeVisible();
  const m = page.getByTestId('dialogo-motivo');
  if (await m.isVisible()) await preencher(page, 'dialogo-motivo', motivo);
  await page.getByTestId('ficha-senha').fill(SENHA);
  await page.getByTestId('reautenticar-confirmar').click();
  await expect(page.getByTestId('form-reautenticar')).toHaveCount(0, { timeout: 15_000 });
}
