// C2-122 (08-SGO linha 103): na ficha do pedido de autorização da operadora, o médico auditor libera a crítica gravada
// com a justificativa e registra a entrega da negativa formal ao beneficiário (RN 395: meio, data e hora). As críticas
// gravadas e a negativa nascem da regra do rol na porta própria (banco); aqui as respostas são simuladas pelo Playwright
// com massa SINTÉTICA (pedido 9122, protocolo de 20 dígitos gerado, beneficiária sintética), para provar a tela: o botão
// de liberar só na crítica não liberada e com o pedido em aberto, o corpo do POST (a justificativa; o meio e o instante
// AAAA-MM-DDTHH:MM), a recusa do servidor no diálogo e a ficha relida depois da gravação. O efeito no banco (a crítica
// com liberada_em, o usuário e a justificativa; a negativa entregue com o meio e a data, cada um com a trilha) está em
// apps/api/src/modulos/operadora/autorizacao.spec.ts (C2-122) e nas portas. axe sem violação séria; nada externo.
import { expect, type Page, type Route, test } from '@playwright/test';
import { semViolacaoAxe, vigiarExternas } from './ajuda.js';
import { escolher } from './combos.js';

const SENHA = 'Sintetico#2026';
const AUDITOR = 'SINT.OPE.AUDITOR';
const ID = 9122;
const PROTOCOLO = '90000520261023000122';
const HOJE = '2026-10-23';

async function entrar(page: Page, login: string): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/entrar');
  await page.getByTestId('campo-login').fill(login);
  await page.getByTestId('campo-senha').fill(SENHA);
  await page.getByTestId('botao-entrar').click();
  await expect(page).toHaveURL(/\/inicio/);
}

const auditor = {
  id: 1,
  operadora: 1,
  login: AUDITOR,
  nome: 'Auditora Sintética',
  categoria: 'medico',
  conselho: 'CRM',
  numero: '900122',
  uf: 'SC',
  inicio: '2026-01-01',
  fim: null,
  situacao: 'ativo',
  motivoEncerramento: null,
  versao: 1,
  emAnalise: 1,
};
const apoio = {
  dominios: {
    tipoGuia: [{ codigo: 4, rotulo: 'SP/SADT' }],
    origem: [{ codigo: 1, rotulo: 'Prestador' }],
    critica: [],
    situacaoGuia: [],
  },
  operadoras: [{ id: 1, nome: 'Operadora Sintética C2-122', registroAns: '900005' }],
  prestadores: [{ id: 1, nome: 'Prestador Sintético', tipo: 1, regime: 1, municipioIbge: 4205407, uf: 'SC' }],
  auditor,
  ligada: true,
  motivo: null,
  podeRegistrar: true,
  podeDecidir: true,
  podeDesignar: false,
  hoje: HOJE,
  parametros: { diasUteisPadrao: 5, diasUteisComplexo: 10, diasValidadeSenha: 30 },
};
const resumo = {
  id: ID,
  protocolo: PROTOCOLO,
  beneficiarioNome: 'Beneficiária Sintética C2-122',
  carteirinha: '0000000000000000',
  prestador: 1,
  prestadorNome: 'Prestador Sintético',
  tipoGuia: 4,
  carater: 'E',
  situacao: 'em-analise',
  solicitadaEm: `${HOJE}T08:00:00`,
  prazoEm: '2026-10-30T08:00:00',
  vencida: false,
  senha: null,
  versao: 3,
};

function ficha(liberada: boolean, entregue: boolean) {
  return {
    id: ID,
    operadora: 1,
    protocolo: PROTOCOLO,
    beneficiario: {
      id: 1,
      nome: resumo.beneficiarioNome,
      carteirinha: resumo.carteirinha,
      nascimento: '1980-05-10',
      sexo: 'F',
      plano: 'Plano sintético',
      segmentacao: 'ambulatorialHospitalar',
    },
    prestador: { id: 1, nome: 'Prestador Sintético' },
    executante: null,
    guiaPrincipal: null,
    tipoGuia: 4,
    carater: 'E',
    altaComplexidade: false,
    origem: 1,
    cid: null,
    cidNome: null,
    indicacaoClinica: 'Indicação clínica sintética',
    profissional: { nome: 'Profissional Sintético', conselho: 'CRM', numero: '900001', uf: 'SC' },
    internacao: null,
    situacao: 'em-analise',
    situacaoGuia: null,
    solicitadaEm: resumo.solicitadaEm,
    prazoTipo: 'padrao',
    prazoEm: resumo.prazoEm,
    vencida: false,
    complementoPedido: null,
    complementoResposta: null,
    junta: null,
    decisao: null,
    senha: null,
    senhaValidade: null,
    motivoCancelamento: null,
    itens: [
      {
        id: 1,
        ordem: 1,
        tabela: 22,
        codigo: '40304361',
        descricao: 'Procedimento sintético',
        quantidadeSolicitada: 1,
        quantidadeAutorizada: null,
        situacao: 'pendente',
      },
    ],
    eventos: [],
    criticas: [],
    comunicado: null,
    versao: 3,
    anexos: [],
    criticasGravadas: [
      {
        sequencia: 1,
        codigo: 'fora-do-rol',
        descricao: 'Procedimento sintético fora do rol',
        forma: 'automatica',
        em: `${HOJE}T08:00:00`,
        liberada,
        liberadaEm: liberada ? `${HOJE}T10:00:00` : null,
        liberadaPor: liberada ? AUDITOR : null,
        justificativa: liberada ? 'Diretriz atendida conforme laudo sintético' : null,
      },
    ],
    negativa: {
      numero: 'NEG-SINT-122',
      fundamento: 'fora_rol',
      clausula: null,
      descricao: 'Negativa sintética',
      situacao: entregue ? 'entregue' : 'emitida',
      emitidaEm: `${HOJE}T09:00:00`,
      prazoEntregaEm: null,
      meioEntrega: entregue ? 'correspondencia' : null,
      entregueEm: entregue ? `${HOJE}T09:30:00` : null,
    },
  };
}

const resultado = (mensagem: string) => ({
  ok: true,
  id: ID,
  versao: 3,
  situacao: 'em-analise',
  protocolo: PROTOCOLO,
  senha: null,
  mensagem,
  avisos: [],
});

test.describe('@C2-122 autorização: liberar a crítica gravada e registrar a entrega da negativa', () => {
  test('o auditor libera a crítica com a justificativa e registra a entrega (meio, data e hora)', async ({
    page,
  }) => {
    const externas = vigiarExternas(page);
    let liberada = false;
    let entregue = false;
    const corpos: { url: string; corpo: unknown }[] = [];
    const json = (route: Route, status: number, body: unknown) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });

    await page.route('**/api/operadora/autorizacoes/apoio', (r) => json(r, 200, apoio));
    await page.route(/\/api\/operadora\/autorizacoes(\?.*)?$/, (r) =>
      r.request().method() === 'GET'
        ? json(r, 200, {
            itens: [resumo],
            proxima: null,
            totais: { emAnalise: 1, pendentes: 0, emJunta: 0, vencidas: 0, decididasHoje: 0 },
          })
        : r.fallback(),
    );
    await page.route(`**/api/operadora/autorizacoes/${ID}`, (r) => json(r, 200, ficha(liberada, entregue)));
    await page.route(`**/api/operadora/autorizacoes/${ID}/criticas/1/liberacao`, (r) => {
      corpos.push({ url: r.request().url(), corpo: r.request().postDataJSON() });
      liberada = true;
      return json(r, 200, resultado('Crítica 1 liberada com a justificativa.'));
    });
    let tentativas = 0;
    await page.route(`**/api/operadora/autorizacoes/${ID}/negativa/entrega`, (r) => {
      corpos.push({ url: r.request().url(), corpo: r.request().postDataJSON() });
      // A primeira tentativa volta com a recusa do servidor (entrega antes da emissão), que aparece no diálogo.
      if (++tentativas === 1)
        return json(r, 409, {
          type: 'about:blank',
          title: 'Operação recusada',
          status: 409,
          detail: 'A entrega não pode ser anterior à emissão da negativa.',
          codigo: 'entrega-antes-da-emissao',
        });
      entregue = true;
      return json(r, 200, resultado('Entrega da negativa NEG-SINT-122 registrada (correspondencia).'));
    });

    await entrar(page, AUDITOR);
    await page.goto('/operadora/autorizacoes');
    await page.getByTestId(`aut-abrir-${ID}`).click({ timeout: 30_000 });
    const f = page.getByTestId('aut-ficha');
    await expect(f.getByTestId('aut-ficha-criticas-gravadas')).toContainText('Não liberada');
    await semViolacaoAxe(page, 'C2-122: ficha com crítica gravada e negativa');

    // Liberar a crítica: a justificativa curta não habilita o botão; a válida grava e a ficha relida mostra a liberação.
    await f.getByTestId('aut-liberar-critica-1').click();
    const d = page.getByTestId('form-dialogo-autorizacao');
    await d.getByLabel('Justificativa da liberação').fill('curta');
    await expect(page.getByTestId('aut-dialogo-confirmar')).toBeDisabled();
    await d.getByLabel('Justificativa da liberação').fill('Diretriz atendida conforme laudo sintético');
    await page.getByTestId('aut-dialogo-confirmar').click();
    await expect(f.getByTestId('aut-ficha-criticas-gravadas')).toContainText(
      `por ${AUDITOR}: Diretriz atendida conforme laudo sintético`,
      { timeout: 30_000 },
    );
    await expect(f.getByTestId('aut-liberar-critica-1')).toHaveCount(0);

    // Registrar a entrega: o meio pela SanteSelecao, a data e a hora; a recusa no diálogo; depois a entrega gravada.
    await f.getByTestId('aut-registrar-entrega').click();
    await escolher(page.getByTestId('aut-entrega-meio'), 'correspondencia');
    await d.getByLabel('Hora da entrega').fill('08:30');
    // A SanteHora confirma a hora ao sair do campo (blur): só então o Gravar habilita.
    await d.getByLabel('Hora da entrega').blur();
    await page.getByTestId('aut-dialogo-confirmar').click();
    await expect(page.getByTestId('aut-dialogo-recusa')).toContainText('anterior à emissão');
    await d.getByLabel('Hora da entrega').fill('09:30');
    await d.getByLabel('Hora da entrega').blur();
    await page.getByTestId('aut-dialogo-confirmar').click();
    await expect(f.getByTestId('aut-ficha-negativa-entrega')).toContainText('correspondência', {
      timeout: 30_000,
    });
    await expect(f.getByTestId('aut-registrar-entrega')).toHaveCount(0);

    expect(corpos).toEqual([
      {
        url: expect.stringContaining('/criticas/1/liberacao'),
        corpo: { justificativa: 'Diretriz atendida conforme laudo sintético' },
      },
      {
        url: expect.stringContaining('/negativa/entrega'),
        corpo: { meio: 'correspondencia', entregueEm: `${HOJE}T08:30` },
      },
      {
        url: expect.stringContaining('/negativa/entrega'),
        corpo: { meio: 'correspondencia', entregueEm: `${HOJE}T09:30` },
      },
    ]);
    expect(externas).toEqual([]);
  });
});
