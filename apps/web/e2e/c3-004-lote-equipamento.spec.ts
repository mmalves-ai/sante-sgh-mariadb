// E2E @F3.5-07 / C3-004 (F3.5, 05-SADT linha 13): o lote da bancada vai ao equipamento do laboratório pelo caminho da
// tela /sadt/mapa-trabalho. O analista abre o lote, escolhe a interface (só as ativas que enviam lista de trabalho
// aparecem) e envia; a tela chama POST /api/sadt/interfaces-equipamento/:id/pedidos com os exames a processar e mostra
// quantos seguiram e o exame que ficou fora por falta de código no equipamento. É um E2E SÓ DE TELA: as rotas exigem o
// banco próprio e o E2E roda com a fonte sintética (sem núcleo), então as respostas são simuladas pelo Playwright com
// massa SINTÉTICA. O efeito no banco (uma mensagem por amostra na fila de saída com os códigos do de-para, recusas de
// interface inativa, de mão única e sem de-para) está em
// apps/api/src/modulos/sadt/aplicacao/interface-equipamento.int.spec.ts.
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

const BANCADA = 71;
const itemLote = (exame: number, nome: string, sequencia: number, situacao: string) => ({
  id: 900 + sequencia,
  exame,
  sequencia,
  posicaoSuporte: String(sequencia).padStart(3, '0'),
  situacao,
  motivo: null,
  exameNome: nome,
  paciente: 'PACIENTE SINTETICO',
  amostra: `AM-${exame}`,
  urgente: false,
});
const LOTE = {
  id: 61,
  numero: 'LT-8',
  bancada: BANCADA,
  bancadaNome: 'BANCADA SINTETICA',
  data: '2026-03-15',
  situacao: 'aberto',
  analista: 5,
  analistaNome: 'ANALISTA SINTETICO',
  abertoEm: '2026-03-15T12:00:00.000Z',
  fechadoEm: null,
  impressoEm: null,
  itens: [
    itemLote(11, 'POTASSIO SINTETICO', 1, 'pendente'),
    itemLote(12, 'SODIO SINTETICO', 2, 'pendente'),
    itemLote(13, 'UREIA SINTETICA', 3, 'processado'),
  ],
};
const interfaceSintetica = (id: number, extra: Record<string, unknown> = {}) => ({
  id,
  versao: 1,
  codigo: `INT-${id}`,
  descricao: `INTERFACE SINTETICA ${id}`,
  modelo: 11,
  modeloNome: 'MODELO SINTETICO ASTM',
  protocolo: 'astm',
  sentido: 'bidirecional',
  host: '10.0.0.9',
  porta: 5000,
  caminhoEnvio: null,
  caminhoRetorno: null,
  enviaListaTrabalho: true,
  recebeResultado: true,
  importaComoLiberado: false,
  revisaAutomaticamente: false,
  assinaAutomaticamente: false,
  bloqueiaLaudo: false,
  ativo: true,
  temCredencial: false,
  equipamento: null,
  examesComCodigo: 1,
  analitosComCodigo: 0,
  pedidosNaFila: 0,
  resultadosComErro: 0,
  ultimoResultadoEm: null,
  ...extra,
});

test.describe('Lote da bancada enviado ao equipamento @F3.5-07 @fase3', () => {
  test.setTimeout(180_000);
  test('escolhe a interface que envia lista de trabalho e envia os exames a processar; axe', async ({
    page,
  }) => {
    const envios: { caminho: string; corpo: Record<string, unknown> }[] = [];
    await page.route('**/api/sadt/mapa-trabalho**', (rota) =>
      json(rota, {
        setor: 'laboratorio',
        bancadas: [
          {
            codigo: BANCADA,
            nome: 'BANCADA SINTETICA',
            urgentes: 0,
            limite: 3,
            lotes: 1,
            exames: [],
            retidos: [],
          },
        ],
        cortada: false,
      }),
    );
    await page.route('**/api/sadt/lotes-trabalho**', (rota) =>
      json(rota, { lotes: [LOTE], fila: [{ bancada: BANCADA, foraDeLote: 0 }] }),
    );
    await page.route('**/api/sadt/interfaces-equipamento**', (rota) => {
      const req = rota.request();
      const caminho = new URL(req.url()).pathname;
      if (req.method() === 'GET')
        return json(rota, [
          interfaceSintetica(5),
          interfaceSintetica(6, { ativo: false }),
          interfaceSintetica(7, { enviaListaTrabalho: false, sentido: 'recebe' }),
        ]);
      envios.push({ caminho, corpo: (req.postDataJSON() ?? {}) as Record<string, unknown> });
      return json(rota, { mensagens: [701], enviados: 1, semDePara: [12] });
    });

    // O analista da bancada (sadt.amostra.ler para o mapa e sadt.interface.ler para as interfaces); o SINT.LABORATORIO só cadastra.
    await entrar(page, 'SINT.BIOMEDICO');
    await page.goto('/sadt/mapa-trabalho');
    await expect(page.getByTestId('tela-sadt-coleta')).toBeVisible();
    const lote = page.getByTestId('lote').filter({ hasText: 'LT-8' });
    const bloco = lote.getByTestId('lote-equipamento');
    await expect(bloco).toBeVisible();
    await expect(bloco.getByTestId('lote-equipamento-enviar')).toBeDisabled();
    await semViolacaoAxe(page, '/sadt/mapa-trabalho (envio ao equipamento)');

    // Só a interface ativa que envia lista de trabalho é oferecida.
    await escolher(bloco.getByTestId('lote-equipamento-interface'), '5');
    await expect(bloco.getByTestId('lote-equipamento-enviar')).toBeEnabled();
    await bloco.getByTestId('lote-equipamento-enviar').click();
    await expect(bloco.getByTestId('lote-equipamento-mensagem')).toContainText('LT-8');
    await expect(bloco.getByTestId('lote-equipamento-aviso')).toContainText('SODIO SINTETICO');
    expect(envios).toEqual([
      { caminho: '/api/sadt/interfaces-equipamento/5/pedidos', corpo: { itens: [11, 12] } },
    ]);
  });
});
