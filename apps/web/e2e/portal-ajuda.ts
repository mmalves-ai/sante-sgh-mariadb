// Portal do paciente no E2E: cada etapa ativa a própria conta da paciente sintética. Se outra etapa já ativou uma no
// mesmo servidor, quem cuida da privacidade a encerra pela ficha (o caminho do hospital) antes do convite novo.
import { type Browser, expect, type Page } from '@playwright/test';

/** Na ficha do paciente aberta pela recepção: devolve com o botão de convidar disponível. */
export async function liberarConvitePortal(page: Page, browser: Browser, senha: string): Promise<void> {
  await expect(page.getByTestId('conta-portal')).toBeVisible();
  const convidar = page.getByTestId('conta-portal-convidar');
  const lida = await page.request.get(
    `/api/portal-paciente/pacientes/${/(\d+)\/?$/.exec(page.url())?.[1]}/conta`,
  );
  expect(lida.status(), await lida.text()).toBe(200);
  const { conta } = (await lida.json()) as { conta: { conta: string | null } | null };
  if (!conta?.conta) {
    await expect(convidar).toBeVisible();
    return;
  }
  const contexto = await browser.newContext();
  const p = await contexto.newPage();
  await p.goto('/entrar');
  await p.getByTestId('campo-login').fill('SINT.PRIVACIDADE');
  await p.getByTestId('campo-senha').fill(senha);
  await p.getByTestId('botao-entrar').click();
  await expect(p).toHaveURL(/\/inicio/);
  const csrf = (await contexto.cookies()).find((c) => c.name === 'sgh_csrf')?.value ?? '';
  const r = await p.request.post(`/api/portal-paciente/contas/${conta.conta}/encerramento`, {
    headers: { 'x-csrf': csrf, 'idempotency-key': `e2e-portal-encerrar-${Date.now()}` },
    data: {
      motivo: 'pedido-do-titular',
      justificativa: 'Conta de outra etapa do E2E encerrada para o convite novo',
      senha,
    },
  });
  expect(r.status(), await r.text()).toBeLessThan(300);
  await contexto.close();
  await page.reload();
  await expect(convidar).toBeVisible();
}
