// P10 P02 (F3.7, 06-FAT linha 45): os eventos do eSocial do autônomo pago por RPA do repasse sobre as portas EM MEMÓRIA
// (dados SINTÉTICOS; nada conecta a banco): o S-1200 da competência do RPA e o S-1210 só com o RPA pago, conferidos no
// XSD; as rubricas pelos parâmetros (vazias, pendência); a prévia não grava; a gravação marca o RPA informado ao
// eSocial na mesma transação; o RPA cancelado recusa; o de outro estabelecimento é 404.
import type { ValorParametro } from '@sgh/contratos';
import { describe, expect, it } from 'vitest';
import { RegistradorTrilhaMemoria } from '../../../autorizacao/trilha.js';
import { ErroProblema } from '../../../problema.filter.js';
import type { SessaoCadastro } from '../../cadastro/comum.js';
import {
  type ChaveLiberacao,
  fonteConfiguracaoMemoria,
  type PrerequisitoRecurso,
} from '../../config/public-api.js';
import { CifraCpf } from '../cifra-cpf.js';
import { PortaCalculoFolhaMemoria } from '../folha/porta-calculo-memoria.js';
import { PortaFolhaMemoria } from '../folha/porta-folha-memoria.js';
import { PESSOAS_SINTETICAS_M52, PortaPessoasMemoria } from '../porta-memoria.js';
import type { PortaRubricas } from '../rubricas/porta-rubricas.js';
import type { RpaDoEsocial } from './porta-esocial.js';
import { PortaEsocialMemoria } from './porta-esocial-memoria.js';
import { ServicoEsocial } from './servico-esocial.js';
import { ORIGEM_RPA, ServicoPeriodicosEsocial } from './servico-periodicos.js';

const C = PESSOAS_SINTETICAS_M52;
const CTX = {
  cliente: 'sintetico',
  estabelecimento: 1,
  usuario: 1,
  correlacao: 'teste-esocial',
  rede: 'rede-sintetica',
  hospital: 'pc',
};
const chave = (c: string): ChaveLiberacao => ({
  id: c,
  tipo: 'recurso',
  chave: c,
  escopo: 'hospital',
  valor: '*',
  ligada: true,
  ligadaAntes: null,
  lote: null,
  justificativa: 'teste sintético',
  alteradoPor: 'SINT.ADMIN',
  alteradoEm: '2026-10-25T10:00:00',
});
const cumprido = (recurso: string): PrerequisitoRecurso => ({
  recurso,
  tipo: 'aprovacao',
  situacao: 'cumprido',
  validade: null,
  evidencia: 'conferência sintética',
  alteradoPor: 'SINT.ADMIN',
  alteradoEm: '2026-10-25T10:00:00',
});
const cifra = new CifraCpf(Buffer.alloc(32, 9));
let k = 0;
function sessao(pode: (p: string) => boolean = () => true): SessaoCadastro {
  return {
    req: {
      headers: { 'idempotency-key': `p10-p02-rpa-${++k}` },
      ip: '127.0.0.1',
      sgh: { sessao: { unidadeAtiva: null } },
    } as never,
    hospital: 'pc',
    rede: 'rede-sintetica',
    login: 'SINT.DP.FOLHA',
    porta: CTX,
    pode,
  };
}
async function codigo(p: Promise<unknown>): Promise<unknown> {
  const e = await p.then(
    () => null,
    (x: unknown) => x,
  );
  expect(e).toBeInstanceOf(ErroProblema);
  return (e as ErroProblema).extras['codigo'] ?? (e as ErroProblema).tipo;
}

const PARAMETROS = {
  empresa: 1,
  inicio: '2026-01',
  transmissor: 'sante' as const,
  leiaute: 'v_S_01_03_00' as const,
  classTrib: '99',
  indCoop: null,
  indConstr: null,
  indDesFolha: 0,
  indOptRegEletron: 0,
  cnaePrep: '8610101',
  aliqRat: 3,
  fap: 10_000,
  codLotacao: 'LOT01',
  fpas: '515',
  codTercs: '0115',
  ideTabRubr: 'SGH',
  cnpjSindicato: '33444555000106',
  motivosAfastamento: { '3': '01' },
};

const RPA: RpaDoEsocial = {
  id: 41,
  empresa: 1,
  situacao: 'emitido',
  competencia: '2026-10',
  bruto: 500_000,
  inss: 55_000,
  irrf: 30_000,
  liquido: 415_000,
  pagoEm: null,
  enviadoEsocialEm: null,
  cpf: C.nova.cpf,
  nome: 'AUTONOMO SINTETICO',
  nascimento: '1985-03-02',
  versao: 1,
};

const rubrica = (chave: string, valor: string): ValorParametro => ({
  id: chave,
  chave,
  nivel: 'rede',
  alvo: 'rede-sintetica',
  valor,
  vigenteDesde: '2026-01-01',
  vigenteAte: null,
  justificativa: 'teste sintético',
  autor: 'SINT.ADMIN',
});

async function montar(comRubricas = true) {
  const pessoas = new PortaPessoasMemoria();
  pessoas.hojeFixo = '2026-10-28';
  const trilha = new RegistradorTrilhaMemoria();
  const recursos = ['pessoas.colaborador', 'pessoas.folha'];
  const config = fonteConfiguracaoMemoria(trilha, {
    chavesIniciais: () => recursos.map(chave),
    prerequisitosIniciais: () => recursos.map(cumprido),
    parametrosIniciais: () =>
      comRubricas
        ? [
            rubrica('repasse.rpaRubricaRemuneracao', 'RPA001'),
            rubrica('repasse.rpaRubricaInss', 'RPA002'),
            rubrica('repasse.rpaRubricaIrrf', 'RPA003'),
          ]
        : [],
  });
  const folha = new PortaFolhaMemoria(pessoas);
  folha.agoraFixo = '2026-10-28T10:15:30';
  const calculo = new PortaCalculoFolhaMemoria(pessoas);
  calculo.agoraFixo = '2026-10-28T10:15:30';
  const porta = new PortaEsocialMemoria();
  porta.recibosSinteticos = 0;
  porta.rpasSinteticos.set(RPA.id, RPA);
  const rubricas = { rubricas: async () => [] } as unknown as PortaRubricas;
  const esocial = new ServicoEsocial(
    porta,
    folha,
    calculo,
    rubricas,
    pessoas,
    cifra,
    trilha,
    config,
    null,
    'ci',
  );
  const periodicos = new ServicoPeriodicosEsocial(esocial);
  const s = sessao();
  await esocial.registrarEmpregador(s, PARAMETROS);
  return { porta, periodicos, esocial, s };
}

/** O evento num lote enviado ao coletor, com o retorno aceito (recibo sintético) ou rejeitado. */
async function retorno(
  m: Awaited<ReturnType<typeof montar>>,
  evento: number,
  aceito: boolean,
): Promise<void> {
  const l = await m.esocial.montarLote(m.s, { empresa: RPA.empresa, eventos: [evento] });
  const e = await m.esocial.enviarLote(m.s, l.lote.id, { versao: l.lote.versao });
  await m.esocial.registrarRetorno(m.s, l.lote.id, {
    versao: e.lote.versao,
    protocolo: null,
    eventos: [
      {
        evento,
        aceito,
        recibo: aceito ? `1.1.${String(evento).padStart(19, '0')}` : null,
        codigo: aceito ? '201' : '1010',
        descricao: aceito ? 'Sucesso' : 'Rejeição sintética',
      },
    ],
  });
}

describe('P10 P02: eventos do eSocial do RPA do autônomo', () => {
  it('prévia: S-1200 válido no XSD e S-1210 pendente sem o pagamento; nada gravado nem marcado', async () => {
    const m = await montar();
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, {
      gravar: false,
      eventos: ['S-1200', 'S-1210'],
    });
    expect(r.gravado).toBe(false);
    const [s1200, s1210] = r.eventos;
    expect(s1200).toMatchObject({
      evento: 'S-1200',
      origem: ORIGEM_RPA,
      referencia: RPA.id,
      dataReferencia: '2026-10',
    });
    expect(s1200!.pendencias).toEqual([]);
    expect(s1200!.errosXsd).toEqual([]);
    expect(s1200!.valido).toBe(true);
    expect(s1210!.pendencias.map((p) => p.codigo)).toEqual(['rpa-nao-pago']);
    expect(m.porta.rpasSinteticos.get(RPA.id)!.situacao).toBe('emitido');
  });

  it('gravação: o S-1200 na fila e o RPA informado ao eSocial na mesma transação; repetir fica de fora', async () => {
    const m = await montar();
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1200'] });
    expect(r.eventos[0]!.id).toBeGreaterThan(0);
    const marcado = m.porta.rpasSinteticos.get(RPA.id)!;
    expect(marcado.situacao).toBe('enviado_esocial');
    expect(marcado.enviadoEsocialEm).not.toBeNull();
    const fila = await m.porta.eventos(m.s.porta, { origem: ORIGEM_RPA, referencia: RPA.id });
    expect(fila.map((e) => e.evento)).toEqual(['S-1200']);
    const de_novo = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: false, eventos: ['S-1200'] });
    expect(de_novo.eventos[0]!.pendencias.map((p) => p.codigo)).toEqual(['evento-em-andamento']);
  });

  it('RPA pago: o S-1210 sai no mês do pagamento e a situação pago não volta atrás', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, {
      gravar: true,
      eventos: ['S-1200', 'S-1210'],
    });
    expect(r.eventos.map((e) => [e.evento, e.dataReferencia, e.pendencias.length])).toEqual([
      ['S-1200', '2026-10', 0],
      ['S-1210', '2026-11', 0],
    ]);
    expect(m.porta.rpasSinteticos.get(RPA.id)!.situacao).toBe('pago');
  });

  it('sem as rubricas nos parâmetros: pendência, nada presumido nem marcado', async () => {
    const m = await montar(false);
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1200'] });
    expect(r.eventos[0]!.pendencias.map((p) => p.codigo)).toContain('rubrica-ausente');
    expect(r.eventos[0]!.id).toBeNull();
    expect(m.porta.rpasSinteticos.get(RPA.id)!.situacao).toBe('emitido');
  });

  it('RPA cancelado recusa; RPA de outro estabelecimento é 404', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'cancelado' });
    expect(
      await codigo(m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: false, eventos: ['S-1200'] })),
    ).toBe('rpa-cancelado');
    m.porta.rpasSinteticos.set(77, { ...RPA, id: 77, empresa: 2 });
    const e = await m.periodicos
      .gerarEventosRpa(m.s, 77, { gravar: false, eventos: ['S-1200'] })
      .catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ErroProblema);
    expect((e as ErroProblema).getStatus()).toBe(404);
  });

  it('P10-resto: o S-1210 do RPA desfeito sem novo pagamento resolve a pendência (descarte e exclusão S-3000)', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const s1210 = r.eventos[0]!.id!;
    // O título reaberto com o S-1210 gerado e não enviado: a pendência é descartar (rpaAoReabrirTitulo).
    const reaberto = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, {
      ...reaberto,
      situacao: 'enviado_esocial',
      pagoEm: null,
      pendenciaEsocial: 'descartar_s1210',
    });
    const [ev] = await m.porta.eventos(m.s.porta, { origem: ORIGEM_RPA, referencia: RPA.id });
    await m.esocial.descartar(m.s, s1210, {
      versao: ev!.versao,
      motivo: 'Pagamento do RPA desfeito no financeiro',
    });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBeNull();

    // O S-1210 já aceito: a pendência é retificar; a exclusão (S-3000) gravada a resolve; a prévia não.
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r2 = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const aceito = r2.eventos[0]!.id!;
    const [doRpa] = (await m.porta.eventos(m.s.porta, { origem: ORIGEM_RPA, referencia: RPA.id })).filter(
      (e) => e.id === aceito,
    );
    await m.porta.gravarSgh(m.s.porta, { tabela: 'evento_esocial', id: String(aceito) }, (g) =>
      g.mudarSituacaoEvento({
        id: aceito,
        versao: doRpa!.versao,
        situacao: 'aceito',
        recibo: '1.1.0000000000000000001',
        por: 'SINT.TESTE',
      }),
    );
    const pago = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, {
      ...pago,
      situacao: 'enviado_esocial',
      pagoEm: null,
      pendenciaEsocial: 'retificar_s1210',
    });
    const alvo = (await m.porta.evento(m.s.porta, aceito))!.evento;
    const motivo = 'RPA não será pago de novo';
    await m.esocial.excluir(m.s, aceito, { versao: alvo.versao, motivo, gravar: false });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('retificar_s1210');
    const ex = await m.esocial.excluir(m.s, aceito, { versao: alvo.versao, motivo, gravar: true });
    expect(ex.eventos.map((e) => [e.evento, e.pendencias.length, e.xml])).toEqual([['S-3000', 0, null]]);
    // P10-resto-corr: o S-3000 só gerado não resolve: a pendência aguarda o aceite dele.
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('aguardando_exclusao');
    await retorno(m, ex.eventos[0]!.id!, true);
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBeNull();
  });

  it('P10-resto-corr: S-3000 do S-1210 rejeitado ou descartado devolve a pendência a retificar', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const id = r.eventos[0]!.id!;
    await retorno(m, id, true);
    const pago = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, {
      ...pago,
      situacao: 'enviado_esocial',
      pagoEm: null,
      pendenciaEsocial: 'retificar_s1210',
    });
    const motivo = 'RPA não será pago de novo';
    const excluir = async () => {
      const alvo = (await m.porta.evento(m.s.porta, id))!.evento;
      const ex = await m.esocial.excluir(m.s, id, { versao: alvo.versao, motivo, gravar: true });
      expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('aguardando_exclusao');
      return ex.eventos[0]!.id!;
    };
    // Rejeitado: o S-1210 continua valendo no eSocial.
    const rejeitado = await excluir();
    await retorno(m, rejeitado, false);
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('retificar_s1210');
    // Descartar o S-3000 rejeitado não muda a pendência (já voltou a retificar).
    const rej = (await m.porta.evento(m.s.porta, rejeitado))!.evento;
    await m.esocial.descartar(m.s, rejeitado, { versao: rej.versao, motivo: 'Rejeitado pelo eSocial' });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('retificar_s1210');
    // Gerado e descartado antes de sair: volta a retificar.
    const gerado = await excluir();
    const g = (await m.porta.evento(m.s.porta, gerado))!.evento;
    await m.esocial.descartar(m.s, gerado, { versao: g.versao, motivo: 'Exclusão desistida' });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('retificar_s1210');
  });

  it('P10-resto-ajuste: S-1210 excluído (S-3000 aceito) com o RPA pago de novo pede um S-1210 NOVO', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const id = r.eventos[0]!.id!;
    await retorno(m, id, true);
    const pago = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, {
      ...pago,
      situacao: 'enviado_esocial',
      pagoEm: null,
      pendenciaEsocial: 'retificar_s1210',
    });
    const alvo = (await m.porta.evento(m.s.porta, id))!.evento;
    const ex = await m.esocial.excluir(m.s, id, {
      versao: alvo.versao,
      motivo: 'Pagamento desfeito',
      gravar: true,
    });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('aguardando_exclusao');
    // Pago de novo enquanto o S-3000 corria; o aceite exclui o S-1210 antigo no eSocial.
    const reaberto = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, { ...reaberto, situacao: 'pago', pagoEm: '2026-11-20' });
    await retorno(m, ex.eventos[0]!.id!, true);
    expect((await m.porta.evento(m.s.porta, id))!.evento.situacao).toBe('excluido');
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('enviar_s1210');
    // O S-1210 novo (sem retificar o excluído) resolve a pendência.
    const novo = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const ultimo = (await m.porta.evento(m.s.porta, novo.eventos[0]!.id!))!.evento;
    expect(ultimo.eventoAnterior).toBeNull();
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBeNull();
  });

  it('P10-resto: RPA pago de novo: a exclusão do S-1210 antigo não resolve (falta o S-1210 novo)', async () => {
    const m = await montar();
    m.porta.rpasSinteticos.set(RPA.id, { ...RPA, situacao: 'pago', pagoEm: '2026-11-05' });
    const r = await m.periodicos.gerarEventosRpa(m.s, RPA.id, { gravar: true, eventos: ['S-1210'] });
    const id = r.eventos[0]!.id!;
    const [ev] = await m.porta.eventos(m.s.porta, { origem: ORIGEM_RPA, referencia: RPA.id });
    await m.porta.gravarSgh(m.s.porta, { tabela: 'evento_esocial', id: String(id) }, (g) =>
      g.mudarSituacaoEvento({
        id,
        versao: ev!.versao,
        situacao: 'aceito',
        recibo: '1.1.0000000000000000002',
        por: 'SINT.TESTE',
      }),
    );
    const atual = m.porta.rpasSinteticos.get(RPA.id)!;
    m.porta.rpasSinteticos.set(RPA.id, { ...atual, pendenciaEsocial: 'retificar_s1210' });
    const alvo = (await m.porta.evento(m.s.porta, id))!.evento;
    await m.esocial.excluir(m.s, id, { versao: alvo.versao, motivo: 'Exclusão sintética', gravar: true });
    expect(m.porta.rpasSinteticos.get(RPA.id)!.pendenciaEsocial).toBe('retificar_s1210');
  });
});
