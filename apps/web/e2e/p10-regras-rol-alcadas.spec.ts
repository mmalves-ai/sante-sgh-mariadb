// 08-SGO L103 (P10): tela das regras de cobertura do rol e das alçadas do autorizador. O gestor da operadora
// (SINT.OPERADORA) cadastra a regra do rol de um procedimento buscado no servidor, com a validação na hora (a mesma do
// domínio: idade máxima abaixo da mínima trava o botão), encerra a regra pela vigência, cadastra a alçada de um usuário
// e liga a alçada ao auditor com o limite próprio; a recusa do servidor (limite acima da alçada) aparece no alerta. As
// respostas são simuladas pelo Playwright com massa SINTÉTICA; o efeito no banco está em
// apps/api/src/modulos/operadora/regras-rol-alcadas-propria.int.spec.ts. axe sem violação séria. Escrito em 05/12, não
// rodado (fora da janela).
import { expect, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe } from './ajuda.js';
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

const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, contentType: 'application/json', body: JSON.stringify(corpo) });

async function data(page: Page, testid: string, texto: string): Promise<void> {
  const campo = page.getByTestId(testid).locator('input');
  await campo.fill(texto);
  await campo.press('Tab');
}

const regra = (x: Record<string, unknown>) => ({
  id: 1,
  versao: 1,
  procedimento: 31,
  procedimentoRotulo: '40301010 — EXAME SINTETICO',
  ativo: true,
  exigeAutorizacao: true,
  exigeAuditoria: false,
  exigePericia: false,
  exigeJunta: false,
  nivelAutorizacao: null,
  sexoPermitido: null,
  idadeMinima: null,
  idadeMaxima: null,
  quantidadeMaximaSolicitacao: 1,
  quantidadeMaximaDia: null,
  quantidadeMaximaMes: null,
  quantidadeMaximaAno: null,
  intervaloMinimoDias: null,
  inicio: '2026-01-01',
  fim: null,
  ...x,
});
const alcada = {
  id: 11,
  versao: 1,
  usuario: 3,
  usuarioRotulo: 'SINT.OPE.AUDITOR — AUDITORA SINTETICA',
  superiorRotulo: null,
  ativo: true,
  nivel: 1,
  tipoAutorizador: 'medico',
  superior: null,
  valorLimite: 500,
  autorizaGuia: true,
  autorizaProcedimento: false,
  autorizaProrrogacao: false,
  negaItem: true,
  inicio: '2026-01-01',
  fim: null,
};

test.describe('Regras do rol e alçadas @P10 @08-SGO-L103 @fase7', () => {
  test.setTimeout(180_000);
  test('regra do rol com validação na hora, encerramento, alçada e ligação ao auditor; axe', async ({
    page,
  }) => {
    const pedidos: { caminho: string; corpo: Record<string, unknown> }[] = [];
    let regras: Record<string, unknown>[] = [regra({})];
    await page.route('**/api/operadora/cobranca/tela', (r) =>
      json(r, {
        liberacao: { ligada: true, motivo: null },
        acoes: { gerar: true, motivo: null },
        operadoras: [{ id: 7, razaoSocial: 'OPERADORA SINTETICA', registroAns: '410361' }],
        hoje: '2026-12-05',
        mensagens: { enviar: false, motivo: 'fora de produção' },
        parametros: {
          multaPercentual: 2,
          jurosPercentualMes: 1,
          diasLimiteNotificacao: 50,
          diasInadimplencia: 60,
          diasPrazoNotificacao: 10,
          parcelasMaximas: 12,
        },
      }),
    );
    await page.route('**/api/operadora/regras-rol/procedimentos**', (r) =>
      json(r, [{ id: 32, rotulo: '40301020 — OUTRO EXAME SINTETICO' }]),
    );
    await page.route('**/api/operadora/alcadas/usuarios**', (r) =>
      json(r, [{ id: 4, rotulo: 'SINT.OPE.ATENDE — ATENDENTE SINTETICA' }]),
    );
    await page.route(/\/api\/operadora\/regras-rol\/(7|regra\/\d+\/encerrar)$/, async (r) => {
      const req = r.request();
      const caminho = new URL(req.url()).pathname;
      if (req.method() === 'GET') return json(r, regras);
      const corpo = (req.postDataJSON() ?? {}) as Record<string, unknown>;
      pedidos.push({ caminho, corpo });
      if (caminho.endsWith('/encerrar')) {
        regras = regras.map((x) => (x.id === 1 ? { ...x, versao: 2, fim: String(corpo.fim) } : x));
        return json(r, { id: 1, versao: 2 });
      }
      regras = [
        ...regras,
        regra({ ...corpo, id: 2, procedimentoRotulo: '40301020 — OUTRO EXAME SINTETICO' }),
      ];
      return json(r, { id: 2, versao: 1 }, 201);
    });
    await page.route(
      /\/api\/operadora\/alcadas\/(7|auditor\/\d+\/ligacao|alcada\/\d+\/encerrar)$/,
      async (r) => {
        const req = r.request();
        const caminho = new URL(req.url()).pathname;
        if (req.method() === 'GET')
          return json(r, {
            alcadas: [alcada],
            auditores: [
              {
                id: 21,
                versao: 1,
                nome: 'AUDITORA SINTETICA',
                categoria: 'medico',
                alcada: null,
                limite: null,
              },
            ],
          });
        const corpo = (req.postDataJSON() ?? {}) as Record<string, unknown>;
        pedidos.push({ caminho, corpo });
        if (caminho.endsWith('/ligacao') && Number(corpo.limite) > 500)
          return r.fulfill({
            status: 409,
            contentType: 'application/problem+json',
            body: JSON.stringify({
              type: 'about:blank',
              title: 'Operação recusada',
              status: 409,
              codigo: 'limite-acima-da-alcada',
              detail: 'O limite do auditor não pode passar do valor limite da alçada.',
            }),
          });
        return json(r, { id: 21, versao: 2 });
      },
    );

    await entrar(page, 'SINT.OPERADORA');
    await page.goto('/operadora/regras-rol');
    await expect(page.getByTestId('tela-regras-rol')).toBeVisible();
    await expect(page.getByTestId('rol-regra-1')).toContainText('40301010');

    // Regra nova: validação na hora (idade máxima abaixo da mínima trava o botão).
    // Combo com busca no servidor: a lista só tem opções depois do termo digitado na busca.
    await escolher(page.getByTestId('rol-procedimento'), { rotulo: '40301020 — OUTRO EXAME SINTETICO' });
    await page.getByTestId('rol-idadeMinima').locator('input').fill('40');
    await page.getByTestId('rol-idadeMaxima').locator('input').fill('18');
    await data(page, 'rol-inicio', '01/01/2027');
    await expect(page.getByTestId('rol-falta')).toContainText('idade máxima menor que a mínima');
    await expect(page.getByTestId('rol-salvar-regra')).toBeDisabled();
    await page.getByTestId('rol-idadeMaxima').locator('input').fill('65');
    await expect(page.getByTestId('rol-falta')).toHaveCount(0);
    await page.getByTestId('rol-salvar-regra').click();
    await expect(page.getByTestId('rol-aviso')).toBeVisible();
    expect(pedidos.at(-1)).toMatchObject({
      caminho: '/api/operadora/regras-rol/7',
      corpo: { procedimento: 32, idadeMinima: 40, idadeMaxima: 65, inicio: '2027-01-01', fim: null },
    });
    await expect(page.getByTestId('rol-regra-2')).toBeVisible();

    // Encerra a regra 1 pela vigência.
    await page.getByTestId('rol-encerrar-regra-1').click();
    await data(page, 'rol-fim-encerrar', '31/12/2026');
    await page.getByTestId('rol-confirmar-encerrar').click();
    expect(pedidos.at(-1)).toMatchObject({
      caminho: '/api/operadora/regras-rol/regra/1/encerrar',
      corpo: { versao: 1, fim: '2026-12-31' },
    });
    await semViolacaoAxe(page, '/operadora/regras-rol (regra encerrada)');

    // Alçadas: a ligação ao auditor acima do limite é recusada pelo servidor; dentro do limite, gravada.
    await escolher(page.getByTestId('rol-aba'), 'alcadas');
    await expect(page.getByTestId('alc-alcada-11')).toContainText('SINT.OPE.AUDITOR');
    await escolher(page.getByTestId('alc-ligar-alcada-21'), { indice: 1 });
    await page.getByTestId('alc-ligar-limite-21').locator('input').fill('900');
    await page.getByTestId('alc-ligar-21').click();
    await expect(page.getByTestId('rol-erro')).toContainText('limite');
    await page.getByTestId('alc-ligar-limite-21').locator('input').fill('300');
    await page.getByTestId('alc-ligar-21').click();
    await expect(page.getByTestId('rol-aviso')).toBeVisible();
    expect(pedidos.at(-1)).toMatchObject({
      caminho: '/api/operadora/alcadas/auditor/21/ligacao',
      corpo: { versao: 1, alcada: 11, limite: 300 },
    });

    // Nova alçada: sem nada liberado o botão trava.
    await escolher(page.getByTestId('alc-usuario'), { rotulo: 'SINT.OPE.ATENDE — ATENDENTE SINTETICA' });
    // Sem tipo presumido: o operador escolhe o tipo do autorizador.
    await escolher(page.getByTestId('alc-tipo'), 'medico');
    await page.getByTestId('alc-autorizaGuia').uncheck();
    await data(page, 'alc-inicio', '01/01/2027');
    await expect(page.getByTestId('alc-falta')).toContainText('o que a alçada libera');
    await page.getByTestId('alc-negaItem').check();
    await expect(page.getByTestId('alc-falta')).toHaveCount(0);
    await semViolacaoAxe(page, '/operadora/regras-rol (alçada com ligação ao auditor)');
  });
});
