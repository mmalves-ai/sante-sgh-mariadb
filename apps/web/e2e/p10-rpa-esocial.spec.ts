// E2E @P10-P02 (06-FAT L45, F3.7): na tela do RPA (/repasse/rpa), quem pode gerar o eSocial manda o S-1200 e o S-1210
// do autônomo à fila por RPA: o S-1200 vai à fila, o S-1210 fica pendente enquanto o RPA não está pago, a situação
// passa a "Informado ao eSocial"; repetir não duplica (o S-1200 em andamento volta com a pendência). axe sem violação
// séria. Fonte sintética (RPA e autônomo fictícios); nada sai da VM.
// Como no @P10-P04, a resposta da API é simulada pelo contrato de esocial.controller.ts (POST
// /api/pessoas/esocial/rpa/:id/eventos) e de repasse (GET /api/repasse/rpas); as regras do banco ficam no contrato de
// efeito rpa-eventos.int.spec.ts e no servico-rpa-esocial.spec.ts. Entra o SINT.REP.ESOCIAL (lê o RPA e gera o eSocial).
import { expect, test, type Page, type Route } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';

const SENHA = 'Sintetico#2026';
const RPA = 41;

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

const evento = (
  tipo: 'S-1200' | 'S-1210',
  id: number | null,
  pendencias: { codigo: string; mensagem: string }[],
) => ({
  evento: tipo,
  operacao: null,
  origem: 'rpa',
  referencia: RPA,
  dataReferencia: tipo === 'S-1200' ? '2026-10' : '2026-11',
  pendencias,
  valido: pendencias.length === 0,
  errosXsd: [],
  xml: pendencias.length === 0 ? '<eSocial/>' : null,
  id,
});

async function simularApi(page: Page): Promise<{ geracoes: Record<string, unknown>[] }> {
  const geracoes: Record<string, unknown>[] = [];
  const rpa = {
    id: RPA,
    serie: 'TST',
    numero: 41,
    inicio: '2026-10-01',
    fim: '2026-10-31',
    emissao: '2026-11-05',
    tipo: 'autonomo',
    prestador: 7001,
    situacao: 'emitido',
    lancamentos: 2,
    valor: 5000,
    titulo: 901,
  };
  await page.route(/\/api\/repasse\/rpas(\?|$)/, (rota) =>
    rota.request().method() === 'GET' ? json(rota, [rpa]) : rota.fallback(),
  );
  await page.route(/\/api\/pessoas\/esocial\/rpa\/\d+\/eventos$/, async (rota) => {
    const req = rota.request();
    if (req.method() !== 'POST') return rota.fallback();
    geracoes.push((req.postDataJSON() as Record<string, unknown> | null) ?? {});
    const naoPago = {
      codigo: 'rpa-nao-pago',
      mensagem: 'O RPA ainda não foi pago: o S-1210 sai com a data do pagamento.',
    };
    if (geracoes.length === 1) {
      rpa.situacao = 'enviado_esocial';
      return json(rota, {
        gravado: true,
        eventos: [evento('S-1200', 9001, []), evento('S-1210', null, [naoPago])],
      });
    }
    return json(rota, {
      gravado: true,
      eventos: [
        evento('S-1200', null, [
          { codigo: 'evento-em-andamento', mensagem: 'O S-1200 deste RPA (evento 9001) está em andamento.' },
        ]),
        evento('S-1210', null, [naoPago]),
      ],
    });
  });
  return { geracoes };
}

async function entrar(page: Page, login: string): Promise<void> {
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

test.describe('Eventos do eSocial do RPA @P10-P02', () => {
  test('gera o S-1200 e o S-1210 do RPA; o RPA fica informado; repetir não duplica', async ({ page }) => {
    const externas = vigiarExternas(page);
    const api = await simularApi(page);
    await entrar(page, 'SINT.REP.ESOCIAL');
    await page.goto('/repasse/rpa');
    await expect(page.getByTestId('rp-lista')).toBeVisible();
    await expect(page.getByTestId(`rp-situacao-${RPA}`)).toHaveText('Emitido');

    await page.getByTestId(`rp-esocial-${RPA}`).click();
    const msg = page.getByTestId('rp-mensagem');
    await expect(msg).toContainText('1 evento(s) do eSocial na fila; 1 com pendência');
    await expect(msg).toContainText('S-1210: O RPA ainda não foi pago');
    await expect(page.getByTestId(`rp-situacao-${RPA}`)).toHaveText('Informado ao eSocial');

    await page.getByTestId(`rp-esocial-${RPA}`).click();
    await expect(msg).toContainText('0 evento(s) do eSocial na fila; 2 com pendência');
    await expect(msg).toContainText('S-1200: O S-1200 deste RPA (evento 9001) está em andamento.');
    expect(api.geracoes).toEqual([{ gravar: true }, { gravar: true }]);

    await semViolacaoAxe(page, '/repasse/rpa (eSocial do RPA)');
    expect(externas).toEqual([]);
  });
});
