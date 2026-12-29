// Porta da prescrição eletrônica sobre o banco PRÓPRIO do cliente (MariaDB, pelo @sgh/nucleo), só leitura nesta etapa:
// o ciclo de consulta da tela (atendimentos do paciente, atendimento, lista de prescrições do atendimento, cabeçalho,
// itens com os horários, marcas, decisões de alerta, prescritor da sessão, dados clínicos e o relógio do banco). O
// rascunho não liberado fica fora de toda leitura; a cancelada chega encerrada (como suspensa, com o evento de
// cancelamento); o item suspenso ou cancelado leva a marca `suspenso`. Tabelas: prescricao, prescricao_item,
// prescricao_item_medicamento, tipo_item_prescricao, item_prescritivel, frequencia_administracao, via_de_uso,
// unidade_prescricao, horario_administracao, situacao_checagem, decisao_alerta, ocupacao_cbo, profissional,
// usuario_profissional, usuario, profissional_ocupacao, prescricao_evento, regra_alerta, afericao, afericao_valor,
// parametro_vital, paciente, pessoa_fisica e sexo; atendimento e estabelecimento pela porta própria do registro.
//
// O que ainda não tem adaptador próprio recusa com 501 `pendente-modelo-proprio` (falha fechada, nada lido nem gravado),
// e a gravação fica desligada em `podeGravar` (a tela abre em consulta, com o motivo):
//   - gravações (prescrever, copiar, renovar, incluir item, suspender, coassinar, regras, futuras, reconciliação,
//     fichas, grades): os tipos de gravação ainda trazem a forma antiga (retratos, códigos de plano, documento
//     assinado com cadeia de hash); o redesenho sobre prescricao_evento e documento_assinado é da onda do PEP;
//   - cadastros da tela de prescrever (regras de horário, relativos, domínios, produtos, índice, kits, protocolos,
//     alertas, interações, fichas antigas, grades, documento): pedem o mapa do cadastro próprio da prescrição.
// Melhoria: filtro por estabelecimento e por exclusão lógica em toda leitura, SQL parametrizado, datas e horas no fuso
// do estabelecimento (o banco guarda instantes em UTC) e cliente vindo da configuração.
import { ErroOperacao, type Leitor } from '@sgh/nucleo';
import { PLANO_DO_TIPO } from '@sgh/contratos';
import type { ContextoPrescricao, PortaPrescricao } from './prescricao-porta.js';
import { dataHora, fusoValido, PortaRegistroPropria } from './registro-porta-propria.js';
import { alergiasDaPrescricao } from './alergias-propria.js';
import { FarmacovigilanciaPropria } from './farmacovigilancia-propria.js';
import { CatalogoPrescricaoPropria } from './prescricao-propria-catalogo.js';
import { BASE_PLANO_PROPRIO, GravacaoPrescricaoPropria } from './prescricao-propria-gravacao.js';
import { ImpressaoPrescricaoPropria } from './prescricao-propria-impressao.js';
import { RegrasPrescricaoPropria2 } from './prescricao-propria-regras-2.js';
import { lerRestricoesAlertas } from './prescricao-propria-restricoes.js';
import type { NucleoRegistroGravacao } from './registro-propria-gravacao.js';
import {
  type AtendimentoDaPrescricao,
  type AtendimentoLido,
  atendimentoEmCurso,
  type DadosClinicosLidos,
  type DetalheLido,
  type SeNecessarioLido,
  type HorarioPadraoLido,
  type ItemPrescricaoLido,
  type PrescricaoCabecalhoLida,
  type PrescritorLido,
  type RetratosAtuais,
} from './tipos-pep.js';

export const MOTIVO_PRESCRICAO_PENDENTE =
  'A prescrição no banco próprio ainda não grava: a tela fica em consulta até o adaptador de gravação.';

/**
 * Código de plano dos tipos de item sem equivalente na lista de tipos oferecidos (cuidado, exame, material...): fora
 * da faixa dos códigos da lista (até 14), para não se confundir com um tipo oferecido; a tela mostra o nome do tipo.
 * Definido uma vez só na gravação (o catálogo o importa de lá, sem import circular com esta porta).
 */
export { BASE_PLANO_PROPRIO };

/** Categoria do tipo de item (CHECK de tipo_item_prescricao) → código de plano da lista de tipos oferecidos. */
const PLANO_DA_CATEGORIA: Readonly<Record<string, number>> = {
  medicamento: PLANO_DO_TIPO.medicamento,
  solucao: PLANO_DO_TIPO.solucao,
  dieta: PLANO_DO_TIPO['dieta-oral'],
  hemocomponente: PLANO_DO_TIPO.hemoterapia,
  procedimento: PLANO_DO_TIPO.procedimento,
};

/**
 * O plano do item lido: na dieta, a classe da modalidade diz se é jejum ou enteral, e a oral sem quantidade é a livre;
 * o procedimento com faixas de glicemia é a glicemia com escala.
 */
function planoDoItem(categoria: string, x: Record<string, unknown>, comFaixas: boolean): number | undefined {
  if (categoria === 'dieta') {
    if (x['dieta_classe'] === 'jejum') return PLANO_DO_TIPO.jejum;
    if (x['via_dieta_id'] !== null && x['via_dieta_id'] !== undefined) return PLANO_DO_TIPO['dieta-enteral'];
    return x['dieta_volume'] === null ? PLANO_DO_TIPO['dieta-livre'] : PLANO_DO_TIPO['dieta-oral'];
  }
  if (comFaixas) return PLANO_DO_TIPO.glicemia;
  return PLANO_DA_CATEGORIA[categoria];
}

/** Situação do horário (categoria de situacao_checagem) → código que a tela da prescrição lê (P, p, S). */
const CHECAGEM_DA_CATEGORIA: Readonly<Record<string, string>> = {
  pendente: 'P',
  atrasado: 'P',
  adiado: 'P',
  administrado_parcial: 'p',
  suspenso: 'S',
};

const num = (v: unknown): number => Number(v);
const numOuNull = (v: unknown): number | null => (v === null || v === undefined ? null : Number(v));
const textoOuNull = (v: unknown): string | null => (v === null || v === undefined ? null : String(v));
const verdadeiro = (v: unknown): boolean =>
  v === true || v === 1 || v === '1' || (Buffer.isBuffer(v) && v[0] === 1);
/** Código CBO (texto de dígitos) como número; sem ocupação ou fora do formato, 0. */
const cboDe = (v: unknown): number => {
  const t = textoOuNull(v)?.replace(/\D/g, '') ?? '';
  return t ? Number(t) : 0;
};
/** Data civil formatada no SQL (DATE_FORMAT, AAAA-MM-DD), sem passar por fuso. */
const dataDe = (v: unknown): string | null => {
  const t = textoOuNull(v);
  return t !== null && /^\d{4}-\d{2}-\d{2}$/.test(t) ? t : null;
};
const instanteDe = (v: unknown): number | null => {
  if (v === null || v === undefined) return null;
  const d = v instanceof Date ? v : new Date(String(v));
  return Number.isNaN(d.getTime()) ? null : d.getTime();
};

export function recusaPendentePrescricao(metodo: string): ErroOperacao {
  return new ErroOperacao(
    501,
    'pendente-modelo-proprio',
    'Ainda não disponível no banco próprio',
    `A leitura ou gravação "${metodo}" da prescrição ainda não tem adaptador no banco próprio.`,
  );
}

/** Login do usuário ligado ao profissional (o vínculo vigente primeiro); sem vínculo, o nome de exibição. */
const loginDoProfissional = (coluna: string) => `COALESCE(
  (SELECT u.login FROM usuario_profissional up JOIN usuario u ON u.id = up.usuario_id
    WHERE up.profissional_id = ${coluna} AND up.excluido_em IS NULL
    ORDER BY up.vigencia_fim IS NULL DESC, up.vigencia_inicio DESC, up.id DESC LIMIT 1),
  (SELECT pf.nome_exibicao FROM profissional pf WHERE pf.id = ${coluna}))`;

/**
 * Prescrição visível na consulta: do estabelecimento, não excluída e já fora do rascunho (o rascunho ainda não foi
 * liberado: não aparece na lista nem abre, para ninguém, até a liberação).
 */
const VISIVEL = (a: string) =>
  `${a}.estabelecimento_id = ? AND ${a}.excluido_em IS NULL AND ${a}.situacao <> 'rascunho'`;

const SQL_CABECALHO = `SELECT p.id, p.atendimento_id, p.paciente_id, p.prescrito_em, p.vigencia_inicio_em,
        p.vigencia_fim_em, p.criado_em, p.alterado_em, p.situacao, p.suspensa_em, p.motivo_suspensao, o.codigo_cbo,
        ${loginDoProfissional('p.prescritor_profissional_id')} AS prescritor,
        ${loginDoProfissional('p.suspensao_profissional_id')} AS suspensao_por,
        ev.ocorrido_em AS cancelada_em, ev.motivo AS motivo_cancelamento,
        ${loginDoProfissional('ev.profissional_id')} AS cancelada_por,
        (SELECT COUNT(*) FROM prescricao_item i WHERE i.prescricao_id = p.id AND i.excluido_em IS NULL) AS itens
   FROM prescricao p
   LEFT JOIN ocupacao_cbo o ON o.id = p.ocupacao_cbo_id
   LEFT JOIN prescricao_evento ev ON ev.id = (
        SELECT e2.id FROM prescricao_evento e2
         WHERE e2.prescricao_id = p.id AND e2.prescricao_item_id IS NULL AND e2.evento = 'cancelamento'
         ORDER BY e2.ocorrido_em DESC, e2.id DESC LIMIT 1)
  WHERE ${VISIVEL('p')}`;

/** Parâmetros de afericao_valor lidos para o cálculo de dose (códigos do cadastro parametro_vital; kg e cm). */
const PARAMETRO_PESO = 'peso';
const PARAMETRO_ALTURA = 'altura';

interface Estabelecimento {
  readonly id: number;
  readonly fuso: string;
}

export class PortaPrescricaoPropria implements PortaPrescricao {
  readonly destino = 'proprio' as const;
  private readonly registro: PortaRegistroPropria;

  private readonly catalogo: CatalogoPrescricaoPropria;
  private readonly gravacao: GravacaoPrescricaoPropria;
  /** Regra de alerta e ficha de antimicrobiano (prescricao-propria-regras-2.ts). */
  private readonly regras2: RegrasPrescricaoPropria2;
  /** Registro único da via impressa (prescricao-propria-impressao.ts, 01-ADM L82). */
  private readonly impressao: ImpressaoPrescricaoPropria;

  constructor(
    private readonly nucleo: NucleoRegistroGravacao,
    /** Cliente desta API (configuração; um banco por cliente), quando o contexto da sessão não o traz. */
    private readonly cliente: string,
  ) {
    this.registro = new PortaRegistroPropria(nucleo, cliente);
    this.catalogo = new CatalogoPrescricaoPropria(nucleo, cliente);
    this.gravacao = new GravacaoPrescricaoPropria(nucleo, cliente);
    this.regras2 = new RegrasPrescricaoPropria2(nucleo, cliente);
    this.impressao = new ImpressaoPrescricaoPropria(nucleo, cliente);
  }

  private ler<T>(
    c: ContextoPrescricao,
    rotulo: string,
    fn: (l: Leitor, est: Estabelecimento) => Promise<T>,
  ): Promise<T> {
    return this.nucleo.lerSomente(
      { cliente: c.cliente || this.cliente, correlacao: `pep.prescricao.${rotulo}` },
      async (l) => {
        const e = await l.uma<{ id: unknown; fuso_horario: unknown }>(
          'SELECT id, fuso_horario FROM estabelecimento WHERE codigo = ? AND excluido_em IS NULL',
          [c.hospital],
        );
        if (!e)
          throw new ErroOperacao(
            404,
            'estabelecimento-inexistente',
            'Estabelecimento não encontrado',
            'O estabelecimento da sessão não existe neste cliente.',
          );
        return fn(l, { id: num(e.id), fuso: fusoValido(e.fuso_horario) });
      },
    );
  }

  // ── Atendimento e relógio (os mesmos da porta própria do registro) ─────────────────────────────────
  atendimentos(c: ContextoPrescricao, paciente: number): Promise<AtendimentoLido[]> {
    return this.registro.atendimentos(c, paciente);
  }
  retratos(c: ContextoPrescricao, atendimento: number, paciente: number): Promise<RetratosAtuais | null> {
    return this.registro.retratos(c, atendimento, paciente);
  }
  agora(c: ContextoPrescricao): Promise<string> {
    return this.registro.agora(c);
  }

  atendimento(c: ContextoPrescricao, id: number): Promise<AtendimentoDaPrescricao | null> {
    return this.ler(c, 'atendimento', async (l, est) => {
      const x = await l.uma(
        `SELECT a.id, a.numero, a.paciente_id, k.tipo_base, a.situacao, a.alta_medica_em, a.saida_em,
                COALESCE(uin.unidade_assistencial_id, a.unidade_assistencial_id) AS unidade_assistencial_id,
                COALESCE(lh.bloco_internacao_id, uin.bloco_internacao_id) AS bloco, a.fonte_pagadora_id
           FROM atendimento a
           JOIN categoria_atendimento k ON k.id = a.categoria_atendimento_id
           LEFT JOIN internacao i ON i.atendimento_id = a.id AND i.excluido_em IS NULL
           LEFT JOIN unidade_internacao uin ON uin.id = i.unidade_internacao_id
           LEFT JOIN leito_hospitalar lh ON lh.id = i.leito_hospitalar_id
          WHERE a.id = ? AND a.estabelecimento_id = ? AND a.excluido_em IS NULL`,
        [id, est.id],
      );
      if (!x) return null;
      const numero = textoOuNull(x['numero']);
      return {
        id: num(x['id']),
        numero: numero !== null && /^\d{1,15}$/.test(numero) ? Number(numero) : null,
        paciente: num(x['paciente_id']),
        // A regra de horário da prescrição separa internação (I) do externo (E: ambulatório, pronto atendimento...).
        tipo: x['tipo_base'] === 'internacao' ? 'I' : 'E',
        aberto: atendimentoEmCurso({
          situacao: String(x['situacao']) as Parameters<typeof atendimentoEmCurso>[0]['situacao'],
          altaMedica: dataHora(x['alta_medica_em'], est.fuso),
          saida: dataHora(x['saida_em'], est.fuso),
        }),
        // Bloco e unidade da internação: a regra de horário é a da unidade, senão a do bloco, senão a geral.
        bloco: numOuNull(x['bloco']) === null ? null : String(num(x['bloco'])),
        unidade: numOuNull(x['unidade_assistencial_id']),
        convenio: numOuNull(x['fonte_pagadora_id']),
      };
    });
  }

  // ── Prescrições do atendimento, cabeçalho e itens ─────────────────────────────────────────────────
  private cabecalhoDe(x: Record<string, unknown>, fuso: string): PrescricaoCabecalhoLida {
    // A cancelada nunca sai como vigente nem conta entre as ativas: chega ao serviço como encerrada (suspensão) no
    // instante do evento de cancelamento (sem evento, a última alteração), com quem cancelou e o motivo.
    if (x['situacao'] === 'cancelada') {
      const motivo = textoOuNull(x['motivo_cancelamento']);
      return {
        ...this.cabecalhoBase(x, fuso),
        suspensaoEm: dataHora(x['cancelada_em'] ?? x['alterado_em'] ?? x['criado_em'], fuso),
        suspensaoPor: textoOuNull(x['cancelada_por']),
        suspensaoJustificativa: motivo ? `Prescrição cancelada: ${motivo}` : 'Prescrição cancelada',
      };
    }
    return this.cabecalhoBase(x, fuso);
  }

  private cabecalhoBase(x: Record<string, unknown>, fuso: string): PrescricaoCabecalhoLida {
    return {
      id: num(x['id']),
      atendimento: num(x['atendimento_id']),
      // Sem retratos no banco próprio: o atendimento e o paciente são os próprios registros.
      htPaciente: num(x['paciente_id']),
      htAtendimento: num(x['atendimento_id']),
      dataHora: dataHora(x['prescrito_em'], fuso),
      inicio: dataHora(x['vigencia_inicio_em'], fuso),
      fim: dataHora(x['vigencia_fim_em'], fuso),
      cbo: cboDe(x['codigo_cbo']),
      prescritor: textoOuNull(x['prescritor']),
      suspensaoEm: dataHora(x['suspensa_em'], fuso),
      suspensaoPor: x['suspensa_em'] === null ? null : textoOuNull(x['suspensao_por']),
      suspensaoJustificativa: x['suspensa_em'] === null ? null : textoOuNull(x['motivo_suspensao']),
      gravacao: dataHora(x['criado_em'], fuso),
      itens: num(x['itens']),
    };
  }

  prescricoes(c: ContextoPrescricao, atendimento: number): Promise<PrescricaoCabecalhoLida[]> {
    return this.ler(c, 'prescricoes', async (l, est) => {
      const linhas = await l.consultar(
        `${SQL_CABECALHO} AND p.atendimento_id = ? ORDER BY p.prescrito_em DESC, p.id DESC`,
        [est.id, atendimento],
      );
      return linhas.map((x) => this.cabecalhoDe(x, est.fuso));
    });
  }

  cabecalho(c: ContextoPrescricao, prescricao: number): Promise<PrescricaoCabecalhoLida | null> {
    return this.ler(c, 'cabecalho', async (l, est) => {
      const x = await l.uma(`${SQL_CABECALHO} AND p.id = ?`, [est.id, prescricao]);
      return x ? this.cabecalhoDe(x, est.fuso) : null;
    });
  }

  itens(c: ContextoPrescricao, prescricao: number): Promise<ItemPrescricaoLido[]> {
    return this.ler(c, 'itens', async (l, est) => {
      const linhas = await l.consultar(
        `SELECT i.id, i.prescricao_id, i.tipo_item_prescricao_id, t.categoria, t.descricao AS tipo_nome,
                i.frequencia_administracao_id, f.descricao AS frequencia_nome, f.doses_por_dia,
                COALESCE(v.sigla, v.descricao) AS via, i.observacao_enfermagem, o.codigo_cbo, i.criado_em,
                p.liberada_em,
                EXISTS(SELECT 1 FROM prescricao_evento pe WHERE pe.prescricao_item_id = i.id
                          AND pe.evento = 'inclusao_item') AS adendo,
                i.situacao, i.suspenso_em, i.alterado_em,
                m.id AS med_id, COALESCE(m.item_prescritivel_id, i.item_prescritivel_id) AS produto,
                ip.descricao AS produto_nome, ip.principio_ativo_id, m.dose, up.sigla AS unidade,
                m.iniciar_agora, m.nao_ajustar_horario, m.justificativa_nao_padronizado,
                m.justificativa_alergia, m.tempo_infusao_minutos, i.se_necessario, i.prioridade,
                i.nao_ajustar_horario AS item_nao_ajustar,
                IF(t.categoria IN ('procedimento', 'cuidado'), i.item_prescritivel_id, NULL) AS procedimento_id,
                pd.id AS dieta_id, pd.modalidade_dieta_id, pd.via_dieta_id, pd.volume AS dieta_volume,
                pd.tipo_infusao_id AS dieta_tipo_infusao, pd.velocidade_infusao AS dieta_velocidade,
                pd.unidade_infusao_id AS dieta_unidade_infusao, du.sigla AS dieta_unidade,
                md.descricao AS dieta_nome, md.classe AS dieta_classe
           FROM prescricao_item i
           JOIN prescricao p ON p.id = i.prescricao_id
           JOIN tipo_item_prescricao t ON t.id = i.tipo_item_prescricao_id
           LEFT JOIN ocupacao_cbo o ON o.id = p.ocupacao_cbo_id
           LEFT JOIN frequencia_administracao f ON f.id = i.frequencia_administracao_id
           LEFT JOIN via_de_uso v ON v.id = i.via_de_uso_id
           LEFT JOIN prescricao_item_medicamento m ON m.prescricao_item_id = i.id AND m.excluido_em IS NULL
           LEFT JOIN item_prescritivel ip ON ip.id = COALESCE(m.item_prescritivel_id, i.item_prescritivel_id)
           LEFT JOIN unidade_prescricao up ON up.id = m.unidade_prescricao_id
           LEFT JOIN prescricao_item_dieta pd ON pd.prescricao_item_id = i.id AND pd.excluido_em IS NULL
           LEFT JOIN modalidade_dieta md ON md.id = pd.modalidade_dieta_id
           LEFT JOIN unidade_prescricao du ON du.id = pd.unidade_prescricao_id
          WHERE i.prescricao_id = ? AND ${VISIVEL('p')} AND i.excluido_em IS NULL
          ORDER BY i.sequencia, i.id`,
        [prescricao, est.id],
      );
      if (linhas.length === 0) return [];
      const horarios = await l.consultar(
        `SELECT h.id, h.prescricao_item_id, h.previsto_em, h.suspenso, s.codigo, s.categoria
           FROM horario_administracao h
           JOIN situacao_checagem s ON s.id = h.situacao_checagem_id
          WHERE h.prescricao_id = ? AND h.estabelecimento_id = ? AND h.excluido_em IS NULL
          ORDER BY h.previsto_em, h.id`,
        [prescricao, est.id],
      );
      // A composição da dieta por refeição (03-PEP L112), lida de volta para a visão do item.
      const dietas = linhas.filter((x) => x['dieta_id'] !== null && x['dieta_id'] !== undefined);
      const composicao = dietas.length
        ? await l.consultar(
            `SELECT ri.prescricao_item_dieta_id, rd.descricao AS refeicao, ar.descricao AS alimento, ri.quantidade,
                    mc.descricao AS medida, ri.quantidade_medida_caseira, ri.substituto_prescricao_dieta_refeicao_item_id
               FROM prescricao_dieta_refeicao_item ri
               JOIN horario_refeicao hr ON hr.id = ri.horario_refeicao_id
               JOIN refeicao_do_dia rd ON rd.id = hr.refeicao_do_dia_id
               JOIN alimento_referencia ar ON ar.id = ri.alimento_referencia_id
               LEFT JOIN medida_caseira_alimento mc ON mc.id = ri.medida_caseira_alimento_id
              WHERE ri.excluido_em IS NULL AND ri.prescricao_item_dieta_id IN (${dietas.map(() => '?').join(', ')})
              ORDER BY ri.prescricao_item_dieta_id, ri.sequencia`,
            dietas.map((x) => x['dieta_id']),
          )
        : [];
      const resumoDaDieta = (x: Record<string, unknown>): string | undefined => {
        const doItem = composicao.filter((r) => num(r['prescricao_item_dieta_id']) === num(x['dieta_id']));
        if (doItem.length === 0) return undefined;
        const porRefeicao = new Map<string, string[]>();
        for (const r of doItem) {
          const medida =
            r['medida'] === null
              ? ''
              : ` (${String(r['quantidade_medida_caseira'] ?? '')} ${String(r['medida'])})`;
          const alimento = `${String(r['alimento'])} ${Number(r['quantidade']).toLocaleString('pt-BR')}${medida}`;
          const ref = String(r['refeicao']);
          porRefeicao.set(ref, [
            ...(porRefeicao.get(ref) ?? []),
            r['substituto_prescricao_dieta_refeicao_item_id'] === null ? alimento : `ou ${alimento}`,
          ]);
        }
        const nome = textoOuNull(x['dieta_nome']) ?? textoOuNull(x['tipo_nome']) ?? 'Dieta';
        return `${nome}: ${[...porRefeicao].map(([ref, as]) => `${ref}: ${as.join('; ')}`).join(' | ')}`;
      };
      const daTabela = async (tabela: string, sql: string, marca: string) => {
        const ids = linhas
          .filter((x) => x[marca] !== null && Number(x[marca]) !== 0)
          .map((x) => num(x['id']));
        const r = new Map<number, Record<string, unknown>[]>();
        if (ids.length === 0) return r;
        for (const x of await l.consultar(
          sql.replace('?ITENS', ids.map(() => '?').join(', ')).replace('?TABELA', tabela),
          ids,
        ))
          r.set(num(x['item']), [...(r.get(num(x['item'])) ?? []), x]);
        return r;
      };
      const condicoes = await daTabela(
        'prescricao_item_se_necessario',
        `SELECT s.prescricao_item_id AS item, s.condicao_se_necessario_id AS condicao, c.descricao,
                s.intervalo_minimo_minutos, s.dose_maxima_periodo, s.periodo_horas
           FROM ?TABELA s JOIN condicao_se_necessario c ON c.id = s.condicao_se_necessario_id
          WHERE s.excluido_em IS NULL AND s.prescricao_item_id IN (?ITENS) ORDER BY s.prescricao_item_id, s.id`,
        'se_necessario',
      );
      const caracteristicas = await daTabela(
        'prescricao_item_dieta_caracteristica',
        `SELECT pd.prescricao_item_id AS item, k.caracteristica_dieta_id, cd.descricao, k.resposta
           FROM ?TABELA k JOIN prescricao_item_dieta pd ON pd.id = k.prescricao_item_dieta_id
           JOIN caracteristica_dieta cd ON cd.id = k.caracteristica_dieta_id
          WHERE k.excluido_em IS NULL AND pd.prescricao_item_id IN (?ITENS) ORDER BY pd.prescricao_item_id, k.id`,
        'dieta_id',
      );
      const faixas = await daTabela(
        'prescricao_item_glicemia',
        `SELECT g.prescricao_item_id AS item, g.glicemia_minima, g.glicemia_maxima, g.item_prescritivel_id, g.dose,
                u.sigla AS unidade, COALESCE(v.sigla, v.descricao) AS via
           FROM ?TABELA g LEFT JOIN unidade_prescricao u ON u.id = g.unidade_prescricao_id
           LEFT JOIN via_de_uso v ON v.id = g.via_de_uso_id
          WHERE g.excluido_em IS NULL AND g.prescricao_item_id IN (?ITENS) ORDER BY g.prescricao_item_id, g.sequencia`,
        'procedimento_id',
      );
      const seNecessarioDe = (id: number): SeNecessarioLido | null => {
        const cs = condicoes.get(id);
        const c = cs?.[0];
        if (!cs || !c) return null;
        const minutos = numOuNull(c['intervalo_minimo_minutos']);
        const dose = numOuNull(c['dose_maxima_periodo']);
        const periodo = numOuNull(c['periodo_horas']);
        return {
          condicoes: cs.map((k) => String(k['descricao'])),
          intervaloMinimoHoras: minutos === null ? null : minutos / 60,
          doseMaxima: dose === null || periodo === null ? null : { dose, periodoHoras: periodo },
        };
      };
      const detalheDe = (x: Record<string, unknown>): DetalheLido => {
        const id = num(x['id']);
        const motivosSeNecessario = (condicoes.get(id) ?? []).map((k) => num(k['condicao']));
        if (x['med_id'] !== null && x['med_id'] !== undefined)
          return {
            tipo: 'medicamento',
            id: num(x['med_id']),
            produto: numOuNull(x['produto']),
            produtoNome: textoOuNull(x['produto_nome']),
            dose: numOuNull(x['dose']),
            unidade: textoOuNull(x['unidade']),
            agora: verdadeiro(x['iniciar_agora']),
            naoAjustar: verdadeiro(x['nao_ajustar_horario']),
            tempoInfusaoMinutos: numOuNull(x['tempo_infusao_minutos']),
            motivosSeNecessario,
            seNecessario: seNecessarioDe(id),
            justificativaNaoPadronizado: textoOuNull(x['justificativa_nao_padronizado']),
            justificativaAlergia: textoOuNull(x['justificativa_alergia']),
            principios: x['principio_ativo_id'] === null ? [] : [num(x['principio_ativo_id'])],
          };
        if (x['dieta_id'] !== null && x['dieta_id'] !== undefined) {
          const resumo = resumoDaDieta(x);
          return {
            tipo: 'dieta',
            id: num(x['dieta_id']),
            dieta: num(x['modalidade_dieta_id']),
            dietaNome: textoOuNull(x['dieta_nome']),
            quantidade: numOuNull(x['dieta_volume']),
            viaDieta: numOuNull(x['via_dieta_id']),
            unidade: textoOuNull(x['dieta_unidade']),
            tipoInfusao: numOuNull(x['dieta_tipo_infusao']),
            velocidade: numOuNull(x['dieta_velocidade']),
            unidadeInfusao: numOuNull(x['dieta_unidade_infusao']),
            caracteristicas: (caracteristicas.get(id) ?? []).map((k) => ({
              caracteristica: num(k['caracteristica_dieta_id']),
              nome: String(k['descricao']),
              resposta: textoOuNull(k['resposta']) || null,
            })),
            ...(resumo === undefined ? {} : { resumo }),
          };
        }
        if (x['procedimento_id'] !== null && x['procedimento_id'] !== undefined)
          return {
            tipo: 'procedimento',
            id: num(x['procedimento_id']),
            procedimento: num(x['procedimento_id']),
            procedimentoNome: textoOuNull(x['produto_nome']),
            faixas: (faixas.get(id) ?? []).map((k) => ({
              de: num(k['glicemia_minima']),
              ate: numOuNull(k['glicemia_maxima']),
              produto: numOuNull(k['item_prescritivel_id']),
              dose: numOuNull(k['dose']),
              unidade: textoOuNull(k['unidade']),
              via: textoOuNull(k['via']),
            })),
            agora: x['prioridade'] === 'agora',
            naoAjustar: verdadeiro(x['item_nao_ajustar']),
            motivosSeNecessario,
            seNecessario: seNecessarioDe(id),
          };
        return { tipo: 'outro', id: null };
      };
      const porItem = new Map<number, HorarioPadraoLido[]>();
      for (const h of horarios) {
        const item = num(h['prescricao_item_id']);
        const categoria = String(h['categoria']);
        const lista = porItem.get(item) ?? [];
        lista.push({
          id: num(h['id']),
          dataHora: dataHora(h['previsto_em'], est.fuso) ?? '',
          situacao: verdadeiro(h['suspenso'])
            ? 'S'
            : (CHECAGEM_DA_CATEGORIA[categoria] ?? String(h['codigo'])),
          acessoria: false,
        });
        porItem.set(item, lista);
      }
      return linhas.map((x) => {
        const id = num(x['id']);
        const categoria = String(x['categoria']);
        const criado = instanteDe(x['criado_em']);
        const liberada = instanteDe(x['liberada_em']);
        const detalhe = detalheDe(x);
        return {
          id,
          prescricao: num(x['prescricao_id']),
          plano:
            planoDoItem(categoria, x, faixas.has(id)) ??
            BASE_PLANO_PROPRIO + num(x['tipo_item_prescricao_id']),
          planoNome: textoOuNull(x['tipo_nome']),
          numDoses: numOuNull(x['doses_por_dia']),
          frequencia: numOuNull(x['frequencia_administracao_id']),
          frequenciaNome: textoOuNull(x['frequencia_nome']),
          via: textoOuNull(x['via']),
          observacaoEnfermagem: textoOuNull(x['observacao_enfermagem']),
          cboLancamento: cboDe(x['codigo_cbo']),
          // Incluído depois (adendo): criado depois da liberação da prescrição. Os itens da própria prescrição são
          // gravados milésimos depois da hora da liberação: até um minuto, só o adendo registrado conta.
          incluidoEm:
            criado !== null &&
            liberada !== null &&
            (Number(x['adendo'] ?? 0) === 1 || Number(criado) - Number(liberada) > 60_000)
              ? dataHora(x['criado_em'], est.fuso)
              : null,
          corrigidoEm: x['situacao'] === 'suspenso_correcao' ? dataHora(x['suspenso_em'], est.fuso) : null,
          // Suspenso ou cancelado pela situação do item, com ou sem horários marcados (o domínio decide a situação).
          suspenso: x['situacao'] === 'suspenso' || x['situacao'] === 'cancelado',
          gravacao: dataHora(x['alterado_em'] ?? x['criado_em'], est.fuso),
          detalhe,
          horarios: porItem.get(id) ?? [],
        };
      });
    });
  }

  /** Marcas da prescrição (coassinatura pendente = exigida e não coassinada), pelas colunas da gravação. */
  marcas(...a: Parameters<PortaPrescricao['marcas']>) {
    return this.gravacao.marcas(...a);
  }

  /** Decisões de alerta (com as sem item, pela chave da tela) e a versão da regra no momento da decisão. */
  decisoes(...a: Parameters<PortaPrescricao['decisoes']>) {
    return this.gravacao.decisoes(...a);
  }

  // ── Prescritor da sessão e dados clínicos para o cálculo de dose ──────────────────────────────────
  /**
   * Ocupações ativas do profissional que a conta de acesso representa (vínculo vigente em usuario_profissional), a
   * principal primeiro. A categoria (médico, residente...) é decidida no serviço pelo código CBO. Sem vínculo ou sem
   * ocupação, lista vazia (o serviço trata como "sem prescritor").
   */
  prescritores(c: ContextoPrescricao, login: string): Promise<PrescritorLido[]> {
    return this.ler(c, 'prescritores', async (l) => {
      const linhas = await l.consultar(
        `SELECT o.codigo_cbo, pf.nome_exibicao
           FROM usuario u
           JOIN usuario_profissional up ON up.usuario_id = u.id AND up.excluido_em IS NULL
             AND up.vigencia_inicio <= CURRENT_DATE AND (up.vigencia_fim IS NULL OR up.vigencia_fim >= CURRENT_DATE)
           JOIN profissional pf ON pf.id = up.profissional_id AND pf.excluido_em IS NULL
           JOIN profissional_ocupacao po ON po.profissional_id = pf.id AND po.ativo AND po.excluido_em IS NULL
           JOIN ocupacao_cbo o ON o.id = po.ocupacao_cbo_id AND o.ativo
          WHERE u.login = ? AND u.excluido_em IS NULL
          ORDER BY po.principal DESC, po.id`,
        [login],
      );
      return linhas.map((x) => ({
        cbo: cboDe(x['codigo_cbo']),
        ocupacao: textoOuNull(x['codigo_cbo'])?.trim() ?? null,
        nome: textoOuNull(x['nome_exibicao']),
      }));
    });
  }

  /**
   * Peso e altura da aferição mais recente (afericao_valor dos parâmetros peso e altura, do estabelecimento), sexo e
   * nascimento da pessoa do paciente. A creatinina sai null: o cadastro próprio ainda não liga um exame do
   * laboratório à creatinina (sem o dado, o cálculo de dose pede, como na porta de memória).
   */
  dadosClinicos(c: ContextoPrescricao, paciente: number): Promise<DadosClinicosLidos> {
    return this.ler(c, 'dadosClinicos', async (l, est) => {
      const medida = (codigo: string) =>
        l.uma(
          `SELECT v.valor_numerico, a.aferido_em
             FROM afericao a
             JOIN afericao_valor v ON v.afericao_id = a.id AND v.excluido_em IS NULL AND NOT v.nao_aferido
             JOIN parametro_vital pv ON pv.id = v.parametro_vital_id
            WHERE a.paciente_id = ? AND a.estabelecimento_id = ? AND a.excluido_em IS NULL
              AND pv.codigo = ? AND v.valor_numerico IS NOT NULL
            ORDER BY a.aferido_em DESC, a.id DESC LIMIT 1`,
          [paciente, est.id, codigo],
        );
      const peso = await medida(PARAMETRO_PESO);
      const altura = await medida(PARAMETRO_ALTURA);
      const pessoa = await l.uma(
        `SELECT DATE_FORMAT(pf.data_nascimento, '%Y-%m-%d') AS nascimento, s.sigla
           FROM paciente pc
           JOIN pessoa_fisica pf ON pf.id = pc.pessoa_fisica_id
           LEFT JOIN sexo s ON s.id = pf.sexo_id
          WHERE pc.id = ? AND pc.excluido_em IS NULL`,
        [paciente],
      );
      const sigla = pessoa ? textoOuNull(pessoa['sigla']) : null;
      return {
        pesoKg: peso ? numOuNull(peso['valor_numerico']) : null,
        alturaCm: altura ? numOuNull(altura['valor_numerico']) : null,
        dataPeso: peso ? (dataHora(peso['aferido_em'], est.fuso)?.slice(0, 10) ?? null) : null,
        sexo: sigla === 'F' || sigla === 'M' ? sigla : null,
        nascimento: pessoa ? dataDe(pessoa['nascimento']) : null,
        creatinina: null,
        dataCreatinina: null,
      };
    });
  }

  /** Coassinatura exigida/feita pelas colunas da prescrição e os eventos de coassinatura. */
  prova(...a: Parameters<PortaPrescricao['prova']>) {
    return this.gravacao.prova(...a);
  }
  async hashAtual(): Promise<string> {
    return '';
  }

  /** Prescritor da sessão (profissional com inscrição ativa) e a liberação do executor para a operação. */
  podeGravar(...a: Parameters<PortaPrescricao['podeGravar']>) {
    return this.gravacao.podeGravar(...a);
  }

  // ── Catálogo (família prescrição-catálogo), alergias e gravação (família prescrição-gravação) ──────────────────────────────────────────────────
  regras(...a: Parameters<PortaPrescricao['regras']>) {
    return this.catalogo.regras(...a);
  }
  relativos(...a: Parameters<PortaPrescricao['relativos']>) {
    return this.catalogo.relativos(...a);
  }
  horariosDieta(...a: Parameters<PortaPrescricao['horariosDieta']>) {
    return this.catalogo.horariosDieta(...a);
  }
  dominios(...a: Parameters<PortaPrescricao['dominios']>) {
    return this.catalogo.dominios(...a);
  }
  produtos(...a: Parameters<PortaPrescricao['produtos']>) {
    return this.catalogo.produtos(...a);
  }
  itensParaIndice(...a: Parameters<PortaPrescricao['itensParaIndice']>) {
    return this.catalogo.itensParaIndice(...a);
  }
  kits(...a: Parameters<PortaPrescricao['kits']>) {
    return this.catalogo.kits(...a);
  }
  cadastro(...a: Parameters<PortaPrescricao['cadastro']>) {
    return this.catalogo.cadastro(...a);
  }
  protocolos(...a: Parameters<PortaPrescricao['protocolos']>) {
    return this.catalogo.protocolos(...a);
  }
  especialidadesDoPrescritor(...a: Parameters<PortaPrescricao['especialidadesDoPrescritor']>) {
    return this.catalogo.especialidadesDoPrescritor(...a);
  }
  itensDoProtocolo(...a: Parameters<PortaPrescricao['itensDoProtocolo']>) {
    return this.catalogo.itensDoProtocolo(...a);
  }
  async alergias(...a: Parameters<PortaPrescricao['alergias']>) {
    // 03-PEP L103: a reação adversa não inativada do paciente alerta na prescrição seguinte como alergia.
    const [alergias, reacoes] = await Promise.all([
      alergiasDaPrescricao(this.nucleo, this.cliente, ...a),
      new FarmacovigilanciaPropria(this.nucleo as never, this.cliente).alertasDaPrescricao(a[0], a[1]),
    ]);
    return [...alergias, ...reacoes];
  }
  produtosAtivos(...a: Parameters<PortaPrescricao['produtosAtivos']>) {
    return this.catalogo.produtosAtivos(...a);
  }
  dietaDeOutro(...a: Parameters<PortaPrescricao['dietaDeOutro']>) {
    return this.catalogo.dietaDeOutro(...a);
  }
  parametrosPrescricao(...a: Parameters<PortaPrescricao['parametrosPrescricao']>) {
    return this.catalogo.parametrosPrescricao(...a);
  }
  regrasAlerta(...a: Parameters<PortaPrescricao['regrasAlerta']>) {
    return this.catalogo.regrasAlerta(...a);
  }
  interacoes(...a: Parameters<PortaPrescricao['interacoes']>) {
    return this.catalogo.interacoes(...a);
  }
  /** Ajuste renal por faixa, restrição de posologia e alerta por setor (prescricao-propria-restricoes.ts). */
  restricoesAlertas(
    c: ContextoPrescricao,
    paciente: number,
    unidade: number | null,
    produtos: readonly { produto: number; principios: readonly number[] }[],
  ) {
    return this.ler(c, 'restricoes', (l, est) =>
      lerRestricoesAlertas(l, est.id, paciente, unidade, produtos),
    );
  }
  futuras(...a: Parameters<PortaPrescricao['futuras']>) {
    return this.gravacao.futuras(...a);
  }
  reconciliacoes(...a: Parameters<PortaPrescricao['reconciliacoes']>) {
    return this.gravacao.reconciliacoes(...a);
  }
  fichas(...a: Parameters<PortaPrescricao['fichas']>) {
    return this.gravacao.fichas(...a);
  }
  fichasAntigas(...a: Parameters<PortaPrescricao['fichasAntigas']>) {
    return this.gravacao.fichasAntigas(...a);
  }
  planejamentosAntigos(...a: Parameters<PortaPrescricao['planejamentosAntigos']>) {
    return this.gravacao.planejamentosAntigos(...a);
  }
  grades(...a: Parameters<PortaPrescricao['grades']>) {
    return this.gravacao.grades(...a);
  }
  vencemAte(...a: Parameters<PortaPrescricao['vencemAte']>) {
    return this.gravacao.vencemAte(...a);
  }
  cabecalhoDocumento(...a: Parameters<PortaPrescricao['cabecalhoDocumento']>) {
    return this.gravacao.cabecalhoDocumento(...a);
  }
  prescrever(...a: Parameters<PortaPrescricao['prescrever']>) {
    return this.gravacao.prescrever(...a);
  }
  incluirItem(...a: Parameters<PortaPrescricao['incluirItem']>) {
    return this.gravacao.incluirItem(...a);
  }
  suspenderItem(...a: Parameters<PortaPrescricao['suspenderItem']>) {
    return this.gravacao.suspenderItem(...a);
  }
  suspenderPrescricao(...a: Parameters<PortaPrescricao['suspenderPrescricao']>) {
    return this.gravacao.suspenderPrescricao(...a);
  }
  coassinar(...a: Parameters<PortaPrescricao['coassinar']>) {
    return this.gravacao.coassinar(...a);
  }
  gravarRegra(...a: Parameters<PortaPrescricao['gravarRegra']>) {
    return this.regras2.gravarRegra(...a);
  }
  programarFutura(...a: Parameters<PortaPrescricao['programarFutura']>) {
    return this.gravacao.programarFutura(...a);
  }
  cancelarFutura(...a: Parameters<PortaPrescricao['cancelarFutura']>) {
    return this.gravacao.cancelarFutura(...a);
  }
  registrarReconciliacao(...a: Parameters<PortaPrescricao['registrarReconciliacao']>) {
    return this.gravacao.registrarReconciliacao(...a);
  }
  registrarFicha(...a: Parameters<PortaPrescricao['registrarFicha']>) {
    return this.regras2.registrarFicha(...a);
  }
  gravarGrade(...a: Parameters<PortaPrescricao['gravarGrade']>) {
    return this.gravacao.gravarGrade(...a);
  }
  favoritos(...a: Parameters<PortaPrescricao['favoritos']>) {
    return this.gravacao.favoritos(...a);
  }
  marcarFavorito(...a: Parameters<PortaPrescricao['marcarFavorito']>) {
    return this.gravacao.marcarFavorito(...a);
  }
  desmarcarFavorito(...a: Parameters<PortaPrescricao['desmarcarFavorito']>) {
    return this.gravacao.desmarcarFavorito(...a);
  }
  registrarImpressao(...a: Parameters<PortaPrescricao['registrarImpressao']>) {
    return this.impressao.registrarImpressao(...a);
  }
}
