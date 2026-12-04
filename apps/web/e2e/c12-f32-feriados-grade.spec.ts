// F3.2 (02-AGE linha 41, completar-12): a prévia da geração da grade lista os feriados e dias não úteis que ficaram
// de fora e, para quem consulta o calendário, leva à manutenção (cadastro único em /cadastros/estrutura/calendario).
// Dados SINTÉTICOS (porta em memória: feriados nacionais fixos, com o nome de negócio, como na porta sintética do ponto).
// O período vai do feriado ao dia útil seguinte: um período só de feriado não tem horário a criar e a geração o
// recusa ('sem-horario', regra do domínio), então a prévia precisa de ao menos um dia com expediente.
import { expect, test, type Page } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
const FIXOS: Record<string, string> = {
  '04-21': 'Tiradentes',
  '09-07': 'Independência',
  '11-15': 'Proclamação da República',
};

/** Dia seguinte (AAAA-MM-DD). */
const seguinte = (iso: string): string =>
  new Date(new Date(`${iso}T12:00:00Z`).getTime() + 86_400_000).toISOString().slice(0, 10);

/**
 * Próximo feriado nacional fixo em dia de semana seguido de um dia útil, a partir de daqui a 45 dias (relógio de São
 * Paulo): a porta em memória já traz a grade dos próximos 21 dias úteis, e o dia útil do período não pode tê-la.
 */
function proximoFeriadoUtil(): { feriado: string; util: string } {
  const hoje = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date());
  const d = new Date(`${hoje}T12:00:00Z`);
  for (let i = 45; i < 800; i++) {
    const x = new Date(d.getTime() + i * 86_400_000);
    const iso = x.toISOString().slice(0, 10);
    const sem = x.getUTCDay();
    // Segunda a quinta: o dia seguinte também é dia de semana (nenhum feriado fixo da lista cai em dias seguidos).
    if (sem >= 1 && sem <= 4 && FIXOS[iso.slice(5)]) return { feriado: iso, util: seguinte(iso) };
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
    const { feriado, util } = proximoFeriadoUtil();
    await entrar(page, 'SINT.AGENDA');
    await page.goto('/agenda/consultas/gerar');
    await expect(page.getByTestId('tela-gerar')).toBeVisible();
    await escolher(page.getByTestId('tela-gerar').getByLabel('Agenda'), '901');
    await page.getByTestId('gerar-de').fill(feriado);
    await page.getByTestId('gerar-ate').fill(util);
    await page.getByRole('button', { name: 'Ver a prévia' }).click();
    await expect(page.getByTestId('previa-grade')).toBeVisible();
    const item = page.getByTestId(`previa-feriado-${feriado}`);
    await expect(item).toContainText(FIXOS[feriado.slice(5)] ?? '');
    await expect(page.getByTestId(`previa-dia-${feriado}`)).toHaveCount(0);
    await expect(page.getByTestId(`previa-dia-${util}`)).toBeVisible();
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
