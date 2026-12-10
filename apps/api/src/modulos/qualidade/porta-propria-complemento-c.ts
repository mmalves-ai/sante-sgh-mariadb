// Complemento da porta PRÓPRIA da segurança do paciente (modulos-proprios-2, família qualidade-c): as leituras que vêm
// de outros módulos pelo banco do cliente, antes recusadas com 503 `modelo-pendente`.
//
// - candidatos: as origens de sugestão de notificação registradas pelo login desde o instante: o horário marcado como
//   não administrado (evento `nao_administrado` do horário, com o código do motivo e os avisos gravados em `dados`), a
//   reação transfusional que ele registrou, o checklist de cirurgia segura dispensado por urgência (autor e instante da
//   trilha da dispensa) e a ficha de LPP finalizada e vigente (a lesão inativada vai marcada). A regra
//   (dominio-qualidade, sugestao.ts) decide o que vira sugestão.
// - painelAdesao: as contagens do período: checagens (com a pulseira lida, `dados.pulseiraLida`), checklists de cirurgia
//   segura pelo dia da cirurgia já iniciada (concluídos e com a pausa antes da incisão) e as reavaliações de Morse e
//   Braden devidas e cumpridas no prazo (as dispensadas fora; a pendente só conta depois de vencido o prazo).
// - Fuso: os parâmetros são a hora civil do estabelecimento (estabelecimento.fuso_horario) e o banco guarda o instante
//   em UTC; os limites vão convertidos e as horas devolvidas saem na hora civil.
// - protocolosGerenciados: as versões publicadas e as inclusões do período, pela leitura da classificação de risco
//   (recepção), que é a dona dos protocolos gerenciados.
// - expostos: os pacientes expostos ao item e ao lote pelo rastreio reverso da OPME (suprimentos): as saídas do lote no
//   estoque; sem saída, os consumos em sala.
// - historicoRiscos (S10-Q3): a contagem por ano civil do estabelecimento dos registros assistenciais (finalizados ou
//   aguardando coassinatura, não excluídos) dos modelos de documento marcados como formulário de gerenciamento de riscos
//   (modelo_documento_clinico.gerenciamento_risco, migração 99zz_s10). Quem marca é o cliente, no cadastro do modelo:
//   fixar o código de um hospital no produto é proibido (ADR 0002). Sem nenhum modelo marcado, falha fechada (503
//   `modelo-nao-marcado`), nunca zero.
//
// Ligação (integrador): a PortaQualidadePropria delega os cinco métodos a esta classe (texto exato no relatório).
import type { EstagioLpp } from '@sgh/contratos';
import { ESTAGIOS_LPP } from '@sgh/contratos';
import { ErroOperacao } from '@sgh/nucleo';
import type { ContextoClassificacao } from '../recepcao/classificacao-porta.js';
import { PortaClassificacaoPropria } from '../recepcao/classificacao-porta-propria.js';
import type { NucleoRecepcao } from '../recepcao/porta-propria.js';
import { PortaOpmePropria } from '../suprimentos/opme-porta-propria.js';
import { civilDe, FUSO_PADRAO, instanteDe } from '../enfermagem/banco-apoio.js';
import {
  type L,
  lerNoEstabelecimento,
  n,
  nn,
  type NucleoQualidade,
  texto,
  textoN,
  usuarioPeloLogin,
  verdadeiro,
} from './apoio-propria.js';
import type { CandidatosSugestao, ContagensAdesaoLidas, ContextoQualidade } from './porta.js';
import type { ProtocoloDoPaciente, VersaoProtocoloGerenciado } from './tipos.js';

/** Teto de cada fonte de candidatos (o mesmo do legado: a regra corta em `TETO_SUGESTOES_POR_FONTE`). */
export const TETO_CANDIDATOS = 200;

/** Os registros que contam no histórico (o suspenso e o corrigido ficam fora: a correção conta uma vez só). */
const REGISTROS_DO_HISTORICO = `FROM registro_assistencial r
   JOIN modelo_documento_clinico m ON m.id = r.modelo_documento_clinico_id AND m.gerenciamento_risco = TRUE
  WHERE r.estabelecimento_id = ? AND r.excluido_em IS NULL AND r.situacao IN ('finalizado','aguardando_coassinatura')`;

/** Sem nenhum modelo marcado, o histórico não existe (falha fechada, nunca zero). */
const semModeloMarcado = () =>
  new ErroOperacao(
    503,
    'modelo-nao-marcado',
    'Histórico de riscos sem o formulário',
    'Nenhum modelo de documento está marcado como formulário de gerenciamento de riscos assistenciais. ' +
      'Marque o modelo no cadastro de modelos de documento para ver o histórico (não é "nenhum registro").',
  );

const ESTAGIOS = new Set<string>(ESTAGIOS_LPP);
const estagioLpp = (v: unknown): EstagioLpp | null => {
  const s = textoN(v);
  return s !== null && ESTAGIOS.has(s) ? (s as EstagioLpp) : null;
};

/** O fuso do estabelecimento (o banco guarda o instante em UTC; os parâmetros e as saídas são a hora civil dele). */
async function fusoDoEstabelecimento(l: L, est: number): Promise<string> {
  const r = await l.uma('SELECT fuso_horario FROM estabelecimento WHERE id = ?', [est]);
  return textoN(r?.['fuso_horario']) ?? FUSO_PADRAO;
}

/** O valor JSON lido (JSON_EXTRACT devolve o texto JSON; o driver pode já entregá-lo decodificado). */
function decodificar(v: unknown): unknown {
  if (typeof v !== 'string') return v ?? null;
  try {
    return JSON.parse(v) as unknown;
  } catch {
    return v;
  }
}

/** O texto de um campo JSON (null, vazio ou não texto: null). */
export function textoDoJson(v: unknown): string | null {
  const x = decodificar(v);
  return typeof x === 'string' && x.trim() !== '' ? x.trim() : null;
}

/** Os avisos da checagem (lista de textos da tela) num texto só; sem aviso: null. */
export function avisosDoJson(v: unknown): string | null {
  const x = decodificar(v);
  const lista = Array.isArray(x) ? x : x === null || x === undefined ? [] : [x];
  const textos = lista
    .filter((y): y is string => typeof y === 'string' && y.trim() !== '')
    .map((y) => y.trim());
  return textos.length > 0 ? textos.join('; ') : null;
}

/** A escala de risco pelo código ou pela sigla da escala clínica (só Morse e Braden entram no painel). */
const SQL_ESCALA = `CASE WHEN LOWER(CONCAT(e.codigo, ' ', COALESCE(e.sigla, ''))) LIKE '%morse%' THEN 'morse'
                        WHEN LOWER(CONCAT(e.codigo, ' ', COALESCE(e.sigla, ''))) LIKE '%braden%' THEN 'braden'
                        ELSE NULL END`;

/** O núcleo do cliente: a leitura da qualidade e a da classificação (que pede o núcleo da recepção inteiro). */
export type NucleoComplementoC = NucleoQualidade & NucleoRecepcao;

export class ComplementoQualidadeC {
  constructor(private readonly nucleo: NucleoComplementoC) {}

  private ler<T>(c: ContextoQualidade, fn: (l: L, est: number) => Promise<T>): Promise<T> {
    return lerNoEstabelecimento(this.nucleo, c, fn);
  }

  /** Os candidatos à sugestão automática registrados pelo login desde o instante (das mais recentes às mais antigas). */
  candidatos(c: ContextoQualidade, login: string, desde: string): Promise<CandidatosSugestao> {
    return this.ler(c, async (l, est) => {
      const usuario = await usuarioPeloLogin(l, login);
      if (usuario === null) return { checagens: [], reacoes: [], checklists: [], horarios: [], lesoes: [] };
      // O banco guarda o instante (UTC); `desde` é a hora civil do estabelecimento.
      const fuso = await fusoDoEstabelecimento(l, est);
      const d = instanteDe(desde, fuso);
      const p = { teto: TETO_CANDIDATOS };
      // O gravador da checagem guarda o código do motivo da lista e os avisos da tela em `dados` (o texto livre do
      // motivo vai em `motivo`); a coluna do catálogo de motivos vale quando a carga ou a integração a preenche.
      const checagens = await l.consultar(
        `SELECT ev.id, mna.codigo AS motivo_lista, JSON_EXTRACT(ev.dados, '$.motivo') AS motivo_dados,
                ev.motivo AS texto_motivo, JSON_EXTRACT(ev.dados, '$.avisos') AS avisos_dados,
                ev.ocorrido_em, h.atendimento_id
           FROM horario_administracao_evento ev
           JOIN horario_administracao h ON h.id = ev.horario_administracao_id
           LEFT JOIN motivo_nao_administracao mna ON mna.id = ev.motivo_nao_administracao_id
          WHERE h.estabelecimento_id = ? AND ev.evento = 'nao_administrado' AND ev.operacao <> 'exclusao'
            AND ev.usuario_id = ? AND ev.ocorrido_em >= ?
          ORDER BY ev.ocorrido_em DESC, ev.id DESC LIMIT ${TETO_CANDIDATOS}`,
        [est, usuario, d],
        p,
      );
      const reacoes = await l.consultar(
        `SELECT r.id, r.inicio_em, r.grau, r.notificacao_enviada_em, r.notificacao_incidente_id
           FROM reacao_transfusional r
          WHERE r.estabelecimento_id = ? AND r.excluido_em IS NULL AND r.registrado_por_usuario_id = ?
            AND r.inicio_em >= ?
          ORDER BY r.inicio_em DESC, r.id DESC LIMIT ${TETO_CANDIDATOS}`,
        [est, usuario, d],
        p,
      );
      // A exceção do checklist é a dispensa por urgência. Quem a registrou e quando vêm da trilha da operação que
      // gravou `dispensado_urgencia` (fixos: uma alteração posterior do checklist não troca o autor nem o instante).
      // O checklist aberto pelo agendamento ainda não tem o ato: o estabelecimento vem do agendamento (ou do ato).
      const checklists = await l.consultar(
        `SELECT k.id, MIN(t.ocorrido_em) AS excecao_em
           FROM trilha_auditoria t
           JOIN JSON_TABLE(t.dados_depois, '$.escritas[*]'
                  COLUMNS (tabela VARCHAR(64) PATH '$.tabela', registro BIGINT UNSIGNED PATH '$.id')) w
           JOIN checklist_cirurgia_segura k ON k.id = w.registro
           LEFT JOIN ato_cirurgico a ON a.id = k.ato_cirurgico_id
           LEFT JOIN agendamento_cirurgico g ON g.id = COALESCE(k.agendamento_cirurgico_id, a.agendamento_cirurgico_id)
          WHERE t.estabelecimento_id = ? AND t.usuario_id = ? AND t.ocorrido_em >= ?
            AND w.tabela = 'checklist_cirurgia_segura'
            AND JSON_CONTAINS(JSON_EXTRACT(t.dados_depois, '$.escritas'),
                  JSON_OBJECT('tabela', 'checklist_cirurgia_segura', 'id', k.id, 'colunas', JSON_ARRAY('dispensado_urgencia')))
            AND k.excluido_em IS NULL AND k.dispensado_urgencia = TRUE
            AND COALESCE(g.estabelecimento_id, a.estabelecimento_id) = t.estabelecimento_id
          GROUP BY k.id
          ORDER BY excecao_em DESC, k.id DESC LIMIT ${TETO_CANDIDATOS}`,
        [est, usuario, d],
        p,
      );
      // A LPP pela ficha (a versão vigente finalizada pelo login; curativo, reavaliação e foto não são a ficha). A ficha
      // lançada por engano (inativada) não é candidata; a lesão inativada ou excluída vai marcada (a regra descarta).
      const lesoes = await l.consultar(
        `SELECT lp.id, COALESCE(ea.codigo, el.codigo) AS estagio, lp.presente_na_admissao, lp.identificada_em,
                lp.atendimento_id, (lp.inativada = TRUE OR lp.excluido_em IS NOT NULL) AS inativada
           FROM lesao_pele_avaliacao av
           JOIN lesao_pele_paciente lp ON lp.id = av.lesao_pele_paciente_id
           JOIN tipo_lesao_pele t ON t.id = lp.tipo_lesao_pele_id AND t.categoria = 'lesao_pressao'
           LEFT JOIN estagio_lesao_pele ea ON ea.id = av.estagio_lesao_pele_id
           LEFT JOIN estagio_lesao_pele el ON el.id = lp.estagio_lesao_pele_id
          WHERE lp.estabelecimento_id = ? AND av.tipo_avaliacao = 'ficha' AND av.inativada = FALSE
            AND av.finalizada = TRUE AND av.vigente = TRUE AND av.excluido_em IS NULL
            AND av.criado_por = ? AND av.criado_em >= ?
          ORDER BY av.criado_em DESC, av.id DESC LIMIT ${TETO_CANDIDATOS}`,
        [est, usuario, d],
        p,
      );
      const civil = (v: unknown) => civilDe(v, fuso) ?? '';
      return {
        checagens: checagens.map((x) => ({
          id: n(x['id']),
          // O evento `nao_administrado` é a situação "não administrado" da checagem (a regra só olha esta).
          situacao: 'N',
          motivo: textoN(x['motivo_lista']) ?? textoDoJson(x['motivo_dados']) ?? textoN(x['texto_motivo']),
          avisos: avisosDoJson(x['avisos_dados']),
          horaReal: civil(x['ocorrido_em']),
          atendimento: nn(x['atendimento_id']),
        })),
        reacoes: reacoes.map((x) => ({
          id: n(x['id']),
          inicioEm: civil(x['inicio_em']),
          grau: n(x['grau']),
          enviada: x['notificacao_enviada_em'] != null || x['notificacao_incidente_id'] != null,
        })),
        checklists: checklists.map((x) => ({ id: n(x['id']), excecaoEm: civil(x['excecao_em']) })),
        // No modelo próprio todo horário não administrado tem o registro da checagem (vai em `checagens`).
        horarios: [],
        lesoes: lesoes.map((x) => ({
          id: n(x['id']),
          estagio: estagioLpp(x['estagio']),
          presenteNaAdmissao: verdadeiro(x['presente_na_admissao']),
          inativada: verdadeiro(x['inativada']),
          identificadaEm: civil(x['identificada_em']),
          atendimento: nn(x['atendimento_id']),
        })),
      };
    });
  }

  /** As contagens de adesão do período [de, fimExclusivo) (datas civis do estabelecimento da sessão). */
  painelAdesao(
    c: ContextoQualidade,
    de: string,
    fimExclusivo: string,
    agora: string,
  ): Promise<ContagensAdesaoLidas> {
    return this.ler(c, async (l, est) => {
      const fuso = await fusoDoEstabelecimento(l, est);
      const ini = instanteDe(`${de.slice(0, 10)}T00:00:00`, fuso);
      const fim = instanteDe(`${fimExclusivo.slice(0, 10)}T00:00:00`, fuso);
      const ag = instanteDe(agora, fuso);
      // A identificação do paciente é a pulseira lida na checagem (gravada em `dados.pulseiraLida`), não o canal.
      const ch = await l.uma(
        `SELECT COUNT(*) AS total,
                COALESCE(SUM(COALESCE(JSON_VALUE(ev.dados, '$.pulseiraLida'), '') IN ('true', '1')), 0) AS pulseira
           FROM horario_administracao_evento ev
           JOIN horario_administracao h ON h.id = ev.horario_administracao_id
          WHERE h.estabelecimento_id = ? AND ev.evento = 'checagem' AND ev.operacao <> 'exclusao'
            AND ev.ocorrido_em >= ? AND ev.ocorrido_em < ?`,
        [est, ini, fim],
      );
      // O checklist entra pelo dia da cirurgia (o início do ato ou, antes dele, o previsto no agendamento) e só a
      // cirurgia que já começou (a aberta com antecedência para uma cirurgia futura não conta).
      const k = await l.uma(
        `SELECT COUNT(*) AS total, COALESCE(SUM(x.situacao = 'concluido'), 0) AS concluidos,
                COALESCE(SUM(x.incisao_concluida_em IS NOT NULL), 0) AS pausa
           FROM (SELECT k.situacao, k.incisao_concluida_em,
                        COALESCE(a.inicio_cirurgia_em, a.entrada_sala_em, g.inicio_previsto_em) AS cirurgia_em,
                        COALESCE(g.estabelecimento_id, a.estabelecimento_id) AS estabelecimento_id
                   FROM checklist_cirurgia_segura k
                   LEFT JOIN ato_cirurgico a ON a.id = k.ato_cirurgico_id
                   LEFT JOIN agendamento_cirurgico g
                          ON g.id = COALESCE(k.agendamento_cirurgico_id, a.agendamento_cirurgico_id)
                  WHERE k.excluido_em IS NULL) x
          WHERE x.estabelecimento_id = ? AND x.cirurgia_em >= ? AND x.cirurgia_em < ? AND x.cirurgia_em < ?`,
        [est, ini, fim, ag],
      );
      const rs = await l.consultar(
        `SELECT x.escala, COUNT(*) AS devidas, COALESCE(SUM(x.no_prazo), 0) AS cumpridas
           FROM (SELECT ${SQL_ESCALA} AS escala,
                        (r.situacao = 'cumprida' AND r.cumprida_em <= r.prazo_em) AS no_prazo
                   FROM reavaliacao_escala r JOIN escala_clinica e ON e.id = r.escala_clinica_id
                  WHERE r.estabelecimento_id = ? AND r.excluido_em IS NULL AND r.situacao <> 'dispensada'
                    AND r.devida_em >= ? AND r.devida_em < ? AND (r.situacao = 'cumprida' OR r.prazo_em < ?)) x
          WHERE x.escala IS NOT NULL
          GROUP BY x.escala ORDER BY x.escala`,
        [est, ini, fim, ag],
        { teto: 10 },
      );
      return {
        checagens: n(ch?.['total']),
        checagensComPulseira: n(ch?.['pulseira']),
        checklists: n(k?.['total']),
        checklistsConcluidos: n(k?.['concluidos']),
        checklistsComPausa: n(k?.['pausa']),
        reavaliacoes: rs.map((x) => ({
          escala: texto(x['escala']) as 'morse' | 'braden',
          devidas: n(x['devidas']),
          cumpridasNoPrazo: n(x['cumpridas']),
        })),
      };
    });
  }

  /**
   * Ver o cabeçalho: a contagem por ano civil (no fuso do estabelecimento) dos registros dos modelos marcados como
   * formulário de gerenciamento de riscos, em ordem de ano, só os anos com registro. Os limites de cada ano são o
   * instante UTC da meia-noite de 1º de janeiro no fuso (o banco guarda UTC), numa consulta só.
   */
  historicoRiscos(c: ContextoQualidade): Promise<{ ano: number; registros: number }[]> {
    return this.ler(c, async (l, est) => {
      const marcados = await l.uma(
        'SELECT COUNT(*) AS n FROM modelo_documento_clinico WHERE gerenciamento_risco = TRUE AND excluido_em IS NULL',
      );
      if (n(marcados?.['n']) === 0) throw semModeloMarcado();
      const fuso = await fusoDoEstabelecimento(l, est);
      const faixa = await l.uma(
        `SELECT MIN(r.data_hora_clinica) AS inicio, MAX(r.data_hora_clinica) AS fim ${REGISTROS_DO_HISTORICO}`,
        [est],
      );
      const primeiro = civilDe(faixa?.['inicio'], fuso);
      const ultimo = civilDe(faixa?.['fim'], fuso);
      if (primeiro === null || ultimo === null) return [];
      const anos: number[] = [];
      for (let a = Number(primeiro.slice(0, 4)); a <= Number(ultimo.slice(0, 4)); a++) anos.push(a);
      const limite = (a: number) => instanteDe(`${a}-01-01T00:00:00`, fuso);
      const colunas = anos.map((a) => `SUM(r.data_hora_clinica >= ? AND r.data_hora_clinica < ?) AS a${a}`);
      const params = anos.flatMap((a) => [limite(a), limite(a + 1)]);
      const linha = await l.uma(`SELECT ${colunas.join(', ')} ${REGISTROS_DO_HISTORICO}`, [...params, est]);
      return anos.map((ano) => ({ ano, registros: n(linha?.[`a${ano}`]) })).filter((x) => x.registros > 0);
    });
  }

  /** As versões publicadas dos protocolos gerenciados e as inclusões do período (a leitura da classificação). */
  async protocolosGerenciados(
    c: ContextoQualidade,
    inicio: string,
    fim: string,
  ): Promise<{ versoes: VersaoProtocoloGerenciado[]; protocolos: ProtocoloDoPaciente[] }> {
    const codigo = await this.ler(c, async (l, est) =>
      texto((await l.uma('SELECT codigo FROM estabelecimento WHERE id = ?', [est]))?.['codigo']),
    );
    const classificacao = new PortaClassificacaoPropria(this.nucleo, this.nucleo.criarExecutor(), c.cliente);
    const cc: ContextoClassificacao = { rede: '', hospital: codigo };
    const versoes = await classificacao.versoesGerenciadas(cc);
    const protocolos = await classificacao.protocolosDoPeriodo(cc, inicio, fim);
    return { versoes, protocolos } as {
      versoes: VersaoProtocoloGerenciado[];
      protocolos: ProtocoloDoPaciente[];
    };
  }

  /** Os expostos ao lote (as saídas do lote no estoque; sem saída, os consumos em sala). */
  async expostos(
    c: ContextoQualidade,
    item: number,
    lote: string,
  ): Promise<{
    itemNome: string | null;
    expostos: {
      origem: 'consumo-em-sala' | 'estoque';
      data: string | null;
      atendimento: number;
      paciente: number | null;
      quantidade: number;
    }[];
    cortada: boolean;
  }> {
    const r = await new PortaOpmePropria(this.nucleo).rastreioReverso(c, {
      item,
      lote,
      serie: null,
      registroAnvisa: null,
    });
    const expostos =
      r.saidasEstoque.length > 0
        ? r.saidasEstoque.map((x) => ({
            origem: x.origem,
            data: x.data,
            atendimento: x.atendimento,
            paciente: x.paciente,
            quantidade: x.quantidade,
          }))
        : r.expostos.map((x) => ({
            origem: 'consumo-em-sala' as const,
            data: x.dataHora ? x.dataHora.slice(0, 10) : null,
            atendimento: x.atendimento,
            paciente: x.paciente,
            quantidade: x.quantidade,
          }));
    return { itemNome: r.itemNome, expostos, cortada: r.cortada };
  }
}
