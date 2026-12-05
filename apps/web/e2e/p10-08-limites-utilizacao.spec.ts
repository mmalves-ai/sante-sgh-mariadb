// E2E @P10-08 (F7, 08-SGO L98): limite de utilização por período pela tela /operadora/limites-utilizacao. O analista
// escolhe a operadora e o produto, vê o limite mensal vigente, monta um novo e a validação na hora aponta o máximo e o
// alvo que faltam; corrigido, cadastra o limite, encerra o mensal pela vigência (o limite nunca é apagado) e consulta o
// saldo de um beneficiário na data (janela, consumido e o que resta). As rotas /api/operadora/limites-utilizacao*
// exigem o banco próprio e o E2E roda com a fonte sintética: as respostas são simuladas pelo Playwright com massa
// SINTÉTICA, no contrato da API. O efeito no banco está em
// apps/api/src/modulos/operadora/limites-utilizacao-propria.int.spec.ts.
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
const campo = (page: Page, testid: string) => page.getByTestId(testid).locator('input');

const limite = (x: Record<string, unknown>): Record<string, unknown> => ({
  id: 1,
  versao: 1,
  abrangencia: 'grupo_procedimento',
  procedimento: null,
  grupo: 4,
  especialidade: null,
  grupoCarencia: null,
  plano: 5,
  contrato: null,
  prestador: null,
  tipo: 'quantidade',
  quantidadeMaxima: 4,
  valorMaximo: null,
  periodoQuantidade: 1,
  periodoUnidade: 'mes',
  consideraMesAtendimento: true,
  reiniciaAniversarioContrato: false,
  consideraPrestador: false,
  acaoExcedente: 'bloquear',
  inicio: '2026-01-01',
  fim: null,
  nivelAcumulo: null,
  nivelAcumuloDescricao: null,
  alvoDescricao: 'GRUPO SINTETICO CONSULTAS',
  vigente: true,
  ...x,
});

test.describe('Limite de utilização por período @P10-08 @fase7', () => {
  test.setTimeout(180_000);
  test('limite com validação na hora, cadastro, encerramento e saldo do beneficiário; axe', async ({
    page,
  }) => {
    const pedidos: { caminho: string; corpo: Record<string, unknown> }[] = [];
    let limites: Record<string, unknown>[] = [limite({})];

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
    await page.route('**/api/operadora/limites-utilizacao-saldo/**', (r) =>
      json(r, [
        {
          limite: 1,
          descricao: 'grupo_procedimento — GRUPO SINTETICO CONSULTAS',
          tipo: 'quantidade',
          maximo: 4,
          janela: { inicio: '2026-12-01', fim: '2026-12-31' },
          consumido: 3,
          restante: 1,
          acaoExcedente: 'bloquear',
          motivoNaoApurado: null,
        },
      ]),
    );
    await page.route('**/api/operadora/beneficiarios?**', (r) =>
      json(r, {
        itens: [
          {
            id: 31,
            contrato: 2,
            contratoNumero: 'K-SINT-1',
            produtoNome: 'PLANO SINTETICO',
            titular: null,
            vinculo: 'titular',
            nome: 'BENEFICIARIO SINTETICO',
            nomeSocial: null,
            carteirinha: '000000001',
            via: 1,
            situacao: 'ativo',
            cpf: null,
          },
        ],
        proxima: null,
      }),
    );
    await page.route('**/api/operadora/limites-utilizacao/**', async (r) => {
      const req = r.request();
      const caminho = new URL(req.url()).pathname;
      if (req.method() === 'GET' && caminho.endsWith('/opcoes'))
        return json(r, {
          produtos: [{ id: 5, rotulo: 'P-SINT — PLANO SINTETICO' }],
          contratos: [],
          prestadores: [],
          grupos: [{ id: 4, rotulo: 'G1 — GRUPO SINTETICO CONSULTAS' }],
          especialidades: [{ id: 9, rotulo: 'E1 — ESPECIALIDADE SINTETICA' }],
          gruposCarencia: [],
        });
      if (req.method() === 'GET') return json(r, limites);
      const corpo = (req.postDataJSON() ?? {}) as Record<string, unknown>;
      pedidos.push({ caminho, corpo });
      if (caminho.endsWith('/encerrar')) {
        limites = limites.map((x) =>
          x.id === 1 ? { ...x, versao: 2, fim: String(corpo.fim), vigente: false } : x,
        );
        return json(r, { id: 1, versao: 2 });
      }
      limites = [
        ...limites,
        limite({ ...corpo, id: 2, plano: corpo.produto, alvoDescricao: 'ESPECIALIDADE SINTETICA' }),
      ];
      return json(r, { id: 2, versao: 1 }, 201);
    });

    await entrar(page, 'SINT.OPERADORA');
    await page.goto('/operadora/limites-utilizacao');
    await expect(page.getByTestId('tela-limites-utilizacao')).toBeVisible();
    await escolher(page.getByTestId('lim-alvo'), { rotulo: /PLANO SINTETICO/ });
    await expect(page.getByTestId('lim-limite-1')).toContainText('GRUPO SINTETICO CONSULTAS');
    await expect(page.getByTestId('lim-limite-1')).toContainText('Bloquear');

    // Nada presumido: os combos obrigatórios começam vazios e bloqueiam o salvar.
    await expect(page.getByTestId('lim-falta')).toContainText('a abrangência');
    await expect(page.getByTestId('lim-falta')).toContainText('o tipo do limite');
    await expect(page.getByTestId('lim-falta')).toContainText('a unidade da janela');
    await expect(page.getByTestId('lim-falta')).toContainText('a ação do excedente');
    await expect(page.getByTestId('lim-salvar')).toBeDisabled();

    // Validação na hora: sem alvo e sem máximo.
    await escolher(page.getByTestId('lim-abrangencia'), { rotulo: 'Especialidade' });
    await escolher(page.getByTestId('lim-tipo'), { rotulo: 'Quantidade' });
    await escolher(page.getByTestId('lim-unidade'), { rotulo: 'mês(es)' });
    await data(page, 'lim-inicio', '01/01/2027');
    await expect(page.getByTestId('lim-falta')).toContainText('o alvo do limite');
    await expect(page.getByTestId('lim-falta')).toContainText('o máximo maior que zero');
    await expect(page.getByTestId('lim-salvar')).toBeDisabled();

    await escolher(page.getByTestId('lim-especialidade'), { rotulo: /ESPECIALIDADE SINTETICA/ });
    await campo(page, 'lim-maximo').fill('6');
    await escolher(page.getByTestId('lim-acao'), { rotulo: 'Mandar para a auditoria' });
    await expect(page.getByTestId('lim-falta')).toHaveCount(0);
    await page.getByTestId('lim-salvar').click();
    await expect(page.getByTestId('lim-aviso')).toContainText('Limite cadastrado.');
    expect(pedidos[0]?.corpo).toMatchObject({
      abrangencia: 'especialidade',
      especialidade: 9,
      produto: 5,
      tipo: 'quantidade',
      quantidadeMaxima: 6,
      acaoExcedente: 'auditar',
      inicio: '2027-01-01',
    });

    await page.getByTestId('lim-encerrar-1').click();
    await data(page, 'lim-fim-encerrar', '31/12/2026');
    await page.getByTestId('lim-confirmar-encerrar').click();
    await expect(page.getByTestId('lim-aviso')).toContainText('Limite encerrado.');
    expect(pedidos[1]).toMatchObject({ corpo: { versao: 1, fim: '2026-12-31' } });

    // Saldo do beneficiário.
    await campo(page, 'lim-busca-beneficiario').fill('SINTETICO');
    await page.getByTestId('lim-buscar-beneficiario').click();
    await escolher(page.getByTestId('lim-beneficiario'), { rotulo: /BENEFICIARIO SINTETICO/ });
    await page.getByTestId('lim-ver-saldo').click();
    await expect(page.getByTestId('lim-saldo-1')).toContainText('3');
    await expect(page.getByTestId('lim-saldo-1')).toContainText('01/12/2026 a 31/12/2026');

    await semViolacaoAxe(page, 'limites de utilização');
  });
});
