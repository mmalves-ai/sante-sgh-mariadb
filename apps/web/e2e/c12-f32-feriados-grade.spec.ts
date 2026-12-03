// F3.2 (02-AGE linha 41, completar-12): a prévia da geração da grade lista os feriados e dias não úteis que ficaram
// de fora e, para quem consulta o calendário, leva à manutenção (cadastro único em /cadastros/estrutura/calendario).
// Dados SINTÉTICOS (porta em memória: feriados nacionais fixos). E2E escrito, não rodado (completar-12, 01/12).
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
const FIXOS: Record<string, string> = {
  '04-21': 'Tiradentes',
  '09-07': 'Independência',
  '11-15': 'República',
};

/** Próximo feriado nacional fixo em dia de semana, a partir de daqui a 2 dias (relógio de São Paulo). */
function proximoFeriadoUtil(): string {
  const hoje = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date());
  const d = new Date(`${hoje}T12:00:00Z`);
  for (let i = 2; i < 800; i++) {
    const x = new Date(d.getTime() + i * 86_400_000);
    const iso = x.toISOString().slice(0, 10);
    const sem = x.getUTCDay();
    if (sem !== 0 && sem !== 6 && FIXOS[iso.slice(5)]) return iso;
  }
  throw new Error('sem feriado em dia de semana');
}

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Geração da grade com feriados @F3.2 @c12', () => {
  test.setTimeout(90_000);
  test('prévia lista o feriado pulado e o atalho leva ao calendário; axe', async ({ page }) => {
    const externas = vigiarExternas(page);
    const feriado = proximoFeriadoUtil();
    await entrar(page, 'SINT.AGENDA');
    await page.goto('/agenda/consultas/gerar');
    await expect(page.getByTestId('tela-gerar')).toBeVisible();
    await escolher(page.getByTestId('tela-gerar').getByLabel('Agenda'), '901');
    await page.getByTestId('gerar-de').fill(feriado);
    await page.getByTestId('gerar-ate').fill(feriado);
    await page.getByRole('button', { name: 'Ver a prévia' }).click();
    await expect(page.getByTestId('previa-grade')).toBeVisible();
    const item = page.getByTestId(`previa-feriado-${feriado}`);
    await expect(item).toContainText(FIXOS[feriado.slice(5)] ?? '');
    await expect(page.getByTestId(`previa-dia-${feriado}`)).toHaveCount(0);
    await semViolacaoAxe(page, 'gerar-feriados');

    // O atalho só aparece para quem consulta o calendário (organizacao.estrutura.ler).
    const atalho = page.getByTestId('gerar-calendario').getByRole('link');
    if (await atalho.count()) {
      await atalho.click();
      await expect(page).toHaveURL(/\/cadastros\/estrutura\/calendario/);
      await expect(page.getByTestId('cal-ano')).toBeVisible();
    }
    expect(externas).toEqual([]);
  });
});
