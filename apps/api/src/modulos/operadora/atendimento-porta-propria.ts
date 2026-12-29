// Porta PRÓPRIA do atendimento ao beneficiário e do portal do prestador (F2.2, lote 02-09) sobre o MariaDB do cliente,
// pelo @sgh/nucleo:
//   - protocolo = protocolo_beneficiario (número regulatório, origem, motivo do contato, prazo e situação), com os
//     andamentos em protocolo_beneficiario_andamento e a resposta conclusiva em protocolo_beneficiario_resposta;
//   - conta do portal do prestador = conta_portal_prestador (com a credencial desde a P10; as funções em
//     conta_portal_prestador_funcao);
//   - consulta de elegibilidade do portal = consulta_elegibilidade_recebida;
//   - domínios pelo id do registro (origem_protocolo, funcao_portal_prestador, motivo_contato_beneficiario);
//   - beneficiário (elegibilidade e vias da carteirinha) e prestador vêm das portas da F1 e da rede.
// Número de negócio: `protocolo_atendimento` (por estabelecimento).
// Dado da rede inteira: os domínios. Protocolos, contas do portal e consultas filtram pelo estabelecimento da sessão
// (a conta do portal, pela operadora que atua nele).
// Melhoria: o protocolo encerrado ou cancelado guarda quando (CHECK); a resposta por e-mail exige o destinatário
// (CHECK); o login do portal é único por operadora (UNIQUE).
// Melhoria: o protocolo guarda a instância, a natureza, a classe (assistencial ou não), o canal, o assunto, o número da
// NIP, a prorrogação do prazo (com motivo, por CHECK), o pedido e o envio da resposta por escrito, e a reanálise é um
// protocolo novo que aponta o anterior (reanalise_de_protocolo_beneficiario_id). O motivo de contato do cadastro é o
// primeiro ativo do tipo que corresponde à natureza; sem nenhum, a gravação recusa com o tipo a cadastrar.
// Melhoria: o tipo de prazo guarda imediato, complexo ou padrão (CHECK); o padrão volta pela instância e pela classe.
// P10: a credencial da conta do portal (resumo da senha, segredo do autenticador cifrado, código de ativação de uso
// único e bloqueio temporário) fica na própria conta, como no portal do profissional externo (migração 99zv_p10).
// S10-Q3: a resposta do prestador a uma interação da operadora, pelo portal, é um andamento novo do protocolo
// (`resposta_prestador`) e um registro em resposta_prestador_interacao, ligado à interação respondida; o anexo opcional
// vai à porta de armazenamento de arquivos (ADR 0004: disco, imutável), guardado dentro da gravação, antes da primeira
// leitura da transação e depois da conferência (domínio e protocolo, por leitura à parte); se a transação falha, o
// arquivo novo sem dono sai da porta; depois do COMMIT, a guarda legal é fixada. Mesmo padrão da P09 (autorização).
import { FUNCAO_PORTAL } from '@sgh/contratos';
import { funcoesDoTexto } from '@sgh/dominio-operadora';
import {
  type Leitor,
  type Linha,
  type NucleoArmazem,
  type OpcoesExecucao,
  recusa,
  type TxOperacao,
} from '@sgh/nucleo';
import type { RegistroTrilhaTela } from '../cadastro/tipos.js';
import { type ArquivosDoModulo, arquivosDoAmbiente, dataDaqui } from '../arquivos-locais.js';
import {
  BasePortaOperadoraPropria,
  data,
  exigirOperadora,
  inexistente,
  instante,
  type NucleoOperadora,
  bool,
  num,
  numOuNulo,
  txt,
  txtOuNulo,
  versaoDe,
} from './apoio-porta-propria.js';
import { conferirAnexoResposta, type TipoAnexoResposta } from './aplicacao/regras-portas.js';
import type {
  ContextoAtendimento,
  DominiosAtendimento,
  GravadorAtendimento,
  PortaAtendimentoOperadora,
} from './atendimento-porta.js';
import type {
  DadosAcessoPortalParaEntrada,
  DadosAcessoPortalPrestador,
  DadosConsultaElegibilidade,
  DadosConsultaProtocolo,
  DadosElegibilidadeBeneficiario,
  DadosEventoProtocolo,
  DadosProtocolo,
  DadosProtocoloResumo,
  DadosReanalise,
  DadosRespostaPrestador,
  FiltroProtocolosPorta,
  SituacaoProtocoloPorta,
  TotaisProtocolos,
} from './dados-portas.js';
import { LIMITE_PAGINA_PROTOCOLOS } from './dados-portas.js';
import type { ContextoGravacaoOperadora } from './contexto-gravacao.js';
import type { PortaOperadora } from './porta.js';
import type { PortaRedeOperadora, Prestador } from './rede-porta.js';
import { HOJE_SQL, diaNoHospital } from './dia-do-hospital-sql.js';

export const TABELAS_ATENDIMENTO = [
  'protocolo_beneficiario',
  'protocolo_beneficiario_andamento',
  'protocolo_beneficiario_resposta',
  'conta_portal_prestador',
  'conta_portal_prestador_funcao',
  'consulta_elegibilidade_recebida',
  'resposta_prestador_interacao',
] as const;

/** A finalidade do anexo da resposta do prestador na porta de arquivos e a guarda legal fixada depois do COMMIT. */
export const FINALIDADE_ANEXO_RESPOSTA_PRESTADOR = 'resposta_prestador_interacao';
const ANOS_GUARDA_ANEXO_RESPOSTA = 20;

/** O anexo já conferido pelo domínio, pronto para a porta de arquivos. */
interface AnexoRespostaConferido {
  readonly nome: string;
  readonly tipo: TipoAnexoResposta;
  readonly tamanho: number;
  readonly sha256: string;
  readonly bytes: Uint8Array;
}
type GuardarAnexoResposta = (x: AnexoRespostaConferido) => Promise<number>;
type EntradaRespostaPrestador = Parameters<GravadorAtendimento['responderInteracaoPrestador']>[0];

/** O gravador próprio: a resposta com a guarda do anexo (só pelo `gravar` desta porta). */
interface GravadorAtendimentoPropria extends GravadorAtendimento {
  responderComArquivo(
    a: EntradaRespostaPrestador,
    guardar: GuardarAnexoResposta,
  ): ReturnType<GravadorAtendimento['responderInteracaoPrestador']>;
}

/** As situações do banco em que o prestador ainda responde (as da tela em SITUACOES_RESPOSTA_PRESTADOR). */
const SITUACOES_BANCO_RESPOSTA = ['aberto', 'em_andamento', 'aguardando_solicitante', 'respondido'] as const;

/** A interação que a resposta alcança: do protocolo, do estabelecimento e do prestador, ainda aberta à resposta. */
const INTERACAO_DO_PORTAL = `SELECT a.id, p.prestador_rede_id, p.situacao
   FROM protocolo_beneficiario_andamento a
   JOIN protocolo_beneficiario p ON p.id = a.protocolo_beneficiario_id
  WHERE a.id = ? AND a.protocolo_beneficiario_id = ? AND p.estabelecimento_id = ?
    AND a.acao = 'interacao' AND a.excluido_em IS NULL AND p.excluido_em IS NULL`;

/** As recusas da resposta do portal, iguais às da porta em memória (o protocolo e a interação, antes de gravar). */
function conferirInteracaoDoPortal(x: Linha | null | undefined, prestador: number): void {
  if (!x)
    throw recusa(
      'interacao-inexistente',
      'Esta interação não existe neste protocolo ou não pede resposta. Abra o protocolo de novo.',
    );
  if (numOuNulo(x['prestador_rede_id']) !== prestador)
    throw recusa('protocolo-de-outro-prestador', 'Este protocolo não é do seu credenciamento.');
  if (!(SITUACOES_BANCO_RESPOSTA as readonly string[]).includes(txt(x['situacao'])))
    throw recusa(
      'protocolo-fechado',
      'O protocolo foi encerrado ou cancelado: a resposta não entra mais. Abra um novo contato, se precisar.',
    );
}

/** O texto da resposta (ao menos 3 caracteres) e o anexo conferido pelo conteúdo, antes de qualquer gravação. */
function conferirRespostaDoPortal(a: EntradaRespostaPrestador) {
  const anexo = a.anexo ? { ...conferirAnexoResposta(a.anexo), bytes: a.anexo.bytes } : null;
  const texto = a.texto.trim();
  if (texto.length < 3)
    throw recusa('texto-curto', 'Escreva a resposta (ao menos 3 caracteres).', { campos: ['texto'] });
  return { texto: texto.slice(0, 1000), anexo };
}

/** P10: o código da função no catálogo (funcao_portal_prestador.codigo) é o nome da função do contrato. */
const CODIGO_DA_FUNCAO: Readonly<Record<number, string>> = Object.fromEntries(
  Object.entries(FUNCAO_PORTAL).map(([nome, n]) => [n, nome]),
);
const FUNCAO_DO_CODIGO: Readonly<Record<string, number>> = { ...FUNCAO_PORTAL };
/** As funções da conta (texto "1,2,3") a partir dos códigos do catálogo (texto "solicitar,consultar"). */
export const funcoesDosCodigos = (codigos: string | null): string =>
  (codigos ?? '')
    .split(',')
    .map((c) => FUNCAO_DO_CODIGO[c.trim()])
    .filter((n): n is number => n !== undefined)
    .sort((a, b) => a - b)
    .join(',');

const SITUACAO_DO_BANCO: Readonly<Record<string, SituacaoProtocoloPorta>> = {
  aberto: 'aberto',
  em_andamento: 'em-analise',
  aguardando_solicitante: 'em-analise',
  respondido: 'respondido',
  encerrado: 'encerrado',
  cancelado: 'cancelado',
};
const SITUACOES_DA_TELA: Readonly<Record<SituacaoProtocoloPorta, readonly string[]>> = {
  aberto: ['aberto'],
  'em-analise': ['em_andamento', 'aguardando_solicitante'],
  respondido: ['respondido'],
  encerrado: ['encerrado'],
  cancelado: ['cancelado'],
};
const SITUACAO_CONTA: Readonly<Record<string, DadosAcessoPortalPrestador['situacao']>> = {
  convidada: 'pendente',
  ativa: 'ativo',
  bloqueada: 'ativo',
  encerrada: 'encerrado',
};
/** Valor do contrato (com hífen) ↔ valor do banco (snake_case). */
const paraBanco = (v: string): string => v.replace(/-/g, '_');
const doBanco = (v: unknown): string => txt(v).replace(/_/g, '-');
/** Tipo do motivo de contato do cadastro que corresponde à natureza da demanda. */
const tipoContato = (natureza: string): string =>
  natureza === 'informacao' ? 'informacao' : natureza.startsWith('reclamacao') ? 'reclamacao' : 'solicitacao';
/** Só imediato e complexo são guardados; o prazo padrão volta pela instância e pela classe. */
const prazoDoBanco = (p: Linha): string => {
  const t = txt(p['prazo_tipo']);
  if (t === 'imediato' || t === 'complexo') return t;
  const assistencial = txt(p['classe']) !== 'nao_assistencial';
  const instancia = txt(p['instancia']);
  if (instancia === 'ouvidoria') return 'ouvidoria';
  if (instancia === 'nip') return assistencial ? 'nip-assistencial' : 'nip-nao-assistencial';
  return assistencial ? 'assistencial' : 'nao-assistencial';
};

/** Quem fez o contato ↔ grau do vínculo do solicitante no cadastro. */
const GRAU_SOLICITANTE: Readonly<Record<string, string>> = {
  beneficiario: 'proprio',
  representante: 'representante_legal',
  prestador: 'prestador',
  ans: 'orgao_publico',
  outro: 'terceiro',
};
const SOLICITANTE_DO_GRAU: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(GRAU_SOLICITANTE).map(([k, v]) => [v, k]),
);

const MEIOS = ['email', 'carta', 'portal', 'aplicativo', 'mensagem', 'telefone', 'presencial'] as const;

const SELECT_PROTOCOLO = `
  SELECT p.*, op.codigo AS origem_codigo, mc.codigo AS motivo_codigo, mc.descricao AS motivo_descricao,
         mc.tipo_contato, pf.nome AS beneficiario_nome, b.matricula, oe.operadora_saude_id AS operadora_vinculada,
         pa.protocolo AS autorizacao_protocolo, pa.situacao AS autorizacao_situacao,
         (SELECT r.resposta FROM protocolo_beneficiario_resposta r WHERE r.protocolo_beneficiario_id = p.id
           ORDER BY r.sequencia DESC LIMIT 1) AS resposta,
         (SELECT r.meio_envio FROM protocolo_beneficiario_resposta r WHERE r.protocolo_beneficiario_id = p.id
           ORDER BY r.sequencia DESC LIMIT 1) AS resposta_meio,
         (SELECT r.criado_em FROM protocolo_beneficiario_resposta r WHERE r.protocolo_beneficiario_id = p.id
           ORDER BY r.sequencia DESC LIMIT 1) AS respondido_em,
         (SELECT u.login FROM protocolo_beneficiario_resposta r JOIN usuario u ON u.id = r.respondido_por_usuario_id
           WHERE r.protocolo_beneficiario_id = p.id ORDER BY r.sequencia DESC LIMIT 1) AS respondido_por,
         (SELECT a.mensagem FROM protocolo_beneficiario_andamento a WHERE a.protocolo_beneficiario_id = p.id
             AND a.acao = 'resposta' AND a.excluido_em IS NULL ORDER BY a.sequencia DESC LIMIT 1) AS conclusao,
         ra.numero_protocolo AS reanalise_de_numero, vs.grau AS solicitante_grau
    FROM protocolo_beneficiario p
    JOIN origem_protocolo op ON op.id = p.origem_protocolo_id
    JOIN motivo_contato_beneficiario mc ON mc.id = p.motivo_contato_beneficiario_id
    LEFT JOIN beneficiario_plano b ON b.id = p.beneficiario_plano_id
    LEFT JOIN pessoa_fisica pf ON pf.id = b.pessoa_fisica_id
    LEFT JOIN contrato_plano k ON k.id = b.contrato_plano_id
    LEFT JOIN operadora_saude_estabelecimento oe ON oe.estabelecimento_id = p.estabelecimento_id AND oe.principal = TRUE
         AND oe.excluido_em IS NULL
    LEFT JOIN pedido_autorizacao_plano pa ON pa.id = p.pedido_autorizacao_plano_id
    LEFT JOIN protocolo_beneficiario ra ON ra.id = p.reanalise_de_protocolo_beneficiario_id
    LEFT JOIN vinculo_solicitante_protocolo vs ON vs.id = p.vinculo_solicitante_protocolo_id`;

function resumoDe(p: Linha, agora: string): DadosProtocoloResumo {
  const situacao = SITUACAO_DO_BANCO[txt(p['situacao'])] ?? 'aberto';
  const prazo = instante(p['prazo_em']) ?? '';
  const prorrogadoAte = instante(p['prorrogado_ate']);
  const limite = prorrogadoAte ?? prazo;
  const escritaPedida = p['escrita_pedida_em'] !== null && p['escrita_pedida_em'] !== undefined;
  const escritaEnviadaEm = instante(p['escrita_enviada_em']);
  const escritaPrazoEm = instante(p['escrita_prazo_em']);
  return {
    id: num(p['id']),
    operadora: num(p['operadora_saude_id'] ?? p['operadora_vinculada']),
    protocolo: txt(p['numero_protocolo']),
    instancia: p['instancia'] ? txt(p['instancia']) : 'atendimento',
    natureza: p['natureza'] ? doBanco(p['natureza']) : txt(p['tipo_contato']),
    classe: p['classe'] ? doBanco(p['classe']) : txt(p['motivo_codigo']),
    canal: p['canal'] ? doBanco(p['canal']) : txt(p['origem_codigo']),
    beneficiario: numOuNulo(p['beneficiario_plano_id']),
    beneficiarioNome: txtOuNulo(p['beneficiario_nome']),
    carteirinha: txtOuNulo(p['matricula']),
    prestador: numOuNulo(p['prestador_rede_id']),
    assunto: p['assunto'] ? txt(p['assunto']) : txt(p['motivo_descricao']),
    situacao,
    abertoEm: instante(p['aberto_em']) ?? '',
    prazoEm: prazo,
    prorrogadoAte,
    vencido: (situacao === 'aberto' || situacao === 'em-analise') && limite !== '' && limite < agora,
    escritaPedida,
    escritaEnviadaEm,
    escritaVencida:
      escritaPedida && escritaEnviadaEm === null && escritaPrazoEm !== null && escritaPrazoEm < agora,
    conclusao: txtOuNulo(p['conclusao']),
    versao: num(p['versao']),
  };
}

/** A conta do portal lida do banco (sem a credencial). */
function contaDaLinha(x: Linha): DadosAcessoPortalPrestador {
  return {
    id: num(x['id']),
    operadora: num(x['operadora_saude_id']),
    prestador: num(x['prestador_rede_id']),
    prestadorNome: txt(x['prestador_nome']),
    login: txt(x['login']),
    nome: txt(x['nome_responsavel'] ?? x['operador_nome'] ?? x['login']),
    funcoes: funcoesDosCodigos(txtOuNulo(x['funcao_codigos'])),
    tipoAtendimento: numOuNulo(x['tipo_atendimento_portal']),
    situacao: SITUACAO_CONTA[txt(x['situacao'])] ?? 'pendente',
    ativacaoValidaAte: txt(x['situacao']) === 'convidada' ? instante(x['ativacao_valida_ate']) : null,
    tentativas: num(x['tentativas_falhas']),
    bloqueadoAte:
      instante(x['bloqueada_ate']) ??
      (txt(x['situacao']) === 'bloqueada' ? instante(x['bloqueada_em']) : null),
    ultimoAcessoEm: instante(x['ultimo_acesso_em']),
    motivoEncerramento: txt(x['situacao']) === 'encerrada' ? txtOuNulo(x['motivo_bloqueio']) : null,
    versao: num(x['versao']),
  };
}

/** O instante UTC que o serviço manda, com ou sem o fuso escrito (não depende do fuso do processo). */
const emUtc = (v: string): Date => new Date(/Z$|[+-]\d{2}:\d{2}$/.test(v) ? v : `${v}Z`);

export class PortaAtendimentoOperadoraPropria
  extends BasePortaOperadoraPropria<GravadorAtendimento>
  implements PortaAtendimentoOperadora
{
  constructor(
    nucleo: NucleoOperadora,
    cliente: string,
    private readonly f1: Pick<PortaOperadora, 'elegibilidade' | 'vias'>,
    private readonly rede: Pick<PortaRedeOperadora, 'prestador'>,
  ) {
    super(nucleo, cliente, 'operadora.atendimento', TABELAS_ATENDIMENTO);
  }

  private async agoraDo(l: Leitor): Promise<string> {
    return instante((await l.uma<{ agora: unknown }>('SELECT NOW() AS agora'))?.agora) ?? '';
  }

  // ---- domínios e apoio ----

  async dominios(c: ContextoAtendimento): Promise<DominiosAtendimento> {
    return this.ler(c, async (l) => {
      const lista = async (tabela: string) =>
        (
          await l.consultar(`SELECT id, descricao FROM ${tabela} WHERE ativo = TRUE ORDER BY descricao, id`)
        ).map((x) => ({ id: num(x['id']), rotulo: txt(x['descricao']) }));
      return {
        origem: await lista('origem_protocolo'),
        funcoesPortal: await lista('funcao_portal_prestador'),
        tiposAtendimento: await lista('motivo_contato_beneficiario'),
      };
    });
  }

  elegibilidade(c: ContextoAtendimento, carteirinha: string): Promise<DadosElegibilidadeBeneficiario | null> {
    return this.f1.elegibilidade(c, carteirinha) as Promise<DadosElegibilidadeBeneficiario | null>;
  }

  async validadeCarteirinha(c: ContextoAtendimento, beneficiario: number): Promise<string | null> {
    const vias = (await this.f1.vias(c, beneficiario)) as readonly { via: number; validade: string | null }[];
    return [...vias].sort((a, b) => b.via - a.via)[0]?.validade ?? null;
  }

  consultasElegibilidade(c: ContextoAtendimento, prestador: number): Promise<DadosConsultaElegibilidade[]> {
    return this.ler(c, async (l) =>
      (
        await l.consultar(
          `SELECT ce.id, ce.numero_carteira, ce.consultado_em, ce.resultado, ce.motivo_inelegibilidade,
                  ce.beneficiario_plano_id, u.login
             FROM consulta_elegibilidade_recebida ce LEFT JOIN usuario u ON u.id = ce.criado_por
            WHERE ce.estabelecimento_id = ? AND ce.prestador_rede_id = ? AND ce.excluido_em IS NULL
            ORDER BY ce.id DESC LIMIT 30`,
          [c.estabelecimento ?? 0, prestador],
        )
      ).map((x) => ({
        id: num(x['id']),
        carteirinha: txt(x['numero_carteira']),
        data: data(x['consultado_em']) ?? '',
        elegivel: txt(x['resultado']) === 'elegivel',
        motivos: txtOuNulo(x['motivo_inelegibilidade'])?.split('|').filter(Boolean) ?? [],
        beneficiario: numOuNulo(x['beneficiario_plano_id']),
        em: instante(x['consultado_em']) ?? '',
        por: txt(x['login']),
      })),
    );
  }

  prestador(c: ContextoAtendimento, id: number): Promise<Prestador | null> {
    return this.rede.prestador(c, id);
  }

  // ---- protocolos ----

  protocolos(
    c: ContextoAtendimento,
    f: FiltroProtocolosPorta,
  ): Promise<{ itens: DadosProtocoloResumo[]; proxima: number | null }> {
    const limite = Math.min(f.limite ?? LIMITE_PAGINA_PROTOCOLOS, LIMITE_PAGINA_PROTOCOLOS);
    const cond = ['p.estabelecimento_id = ?', 'p.excluido_em IS NULL'];
    const p: unknown[] = [c.estabelecimento ?? 0];
    if (f.situacao) {
      const s = SITUACOES_DA_TELA[f.situacao];
      cond.push(`p.situacao IN (${s.map(() => '?').join(', ')})`);
      p.push(...s);
    }
    if (f.instancia) {
      cond.push("COALESCE(p.instancia, 'atendimento') = ?");
      p.push(f.instancia);
    }
    if (f.natureza) {
      cond.push('p.natureza = ?');
      p.push(paraBanco(f.natureza));
    }
    if (f.vencidos)
      cond.push(
        `((p.situacao IN ('aberto','em_andamento','aguardando_solicitante') AND COALESCE(p.prorrogado_ate, p.prazo_em) < NOW())
          OR (p.situacao = 'respondido' AND p.escrita_pedida_em IS NOT NULL AND p.escrita_enviada_em IS NULL
              AND p.escrita_prazo_em < NOW()))`,
      );
    if (f.busca) {
      cond.push('(p.numero_protocolo = ? OR b.matricula = ?)');
      p.push(f.busca, f.busca);
    }
    if (f.apos) {
      cond.push('p.id < ?');
      p.push(f.apos);
    }
    return this.ler(c, async (l) => {
      const agora = await this.agoraDo(l);
      const linhas = await l.consultar(
        `${SELECT_PROTOCOLO} WHERE ${cond.join(' AND ')} ORDER BY p.id DESC LIMIT ${limite + 1}`,
        p,
      );
      const itens = linhas.slice(0, limite).map((x) => resumoDe(x, agora));
      return { itens, proxima: linhas.length > limite ? (itens.at(-1)?.id ?? null) : null };
    });
  }

  totais(c: ContextoAtendimento): Promise<TotaisProtocolos> {
    return this.ler(c, async (l) => {
      const t = await l.uma(
        `SELECT SUM(situacao = 'aberto') AS abertos,
                SUM(situacao IN ('em_andamento','aguardando_solicitante')) AS em_analise,
                SUM(situacao IN ('aberto','em_andamento','aguardando_solicitante')
                    AND COALESCE(prorrogado_ate, prazo_em) < NOW()) AS vencidos,
                SUM(situacao = 'respondido' AND escrita_pedida_em IS NOT NULL AND escrita_enviada_em IS NULL) AS escrita,
                (SELECT COUNT(*) FROM protocolo_beneficiario_resposta r JOIN protocolo_beneficiario x
                    ON x.id = r.protocolo_beneficiario_id
                  WHERE x.estabelecimento_id = ? AND ${diaNoHospital('r.criado_em')} = ${HOJE_SQL}) AS hoje
           FROM protocolo_beneficiario WHERE estabelecimento_id = ? AND excluido_em IS NULL`,
        [c.estabelecimento ?? 0, c.estabelecimento ?? 0],
      );
      return {
        abertos: num(t?.['abertos']),
        emAnalise: num(t?.['em_analise']),
        vencidos: num(t?.['vencidos']),
        escritaPendente: num(t?.['escrita']),
        respondidosHoje: num(t?.['hoje']),
      };
    });
  }

  protocolo(c: ContextoAtendimento, id: number): Promise<DadosProtocolo | null> {
    return this.ler(c, async (l) => {
      const p = await l.uma(
        `${SELECT_PROTOCOLO} WHERE p.id = ? AND p.estabelecimento_id = ? AND p.excluido_em IS NULL`,
        [id, c.estabelecimento ?? 0],
      );
      if (!p) return null;
      return {
        ...resumoDe(p, await this.agoraDo(l)),
        origem: num(p['origem_protocolo_id']),
        solicitante:
          SOLICITANTE_DO_GRAU[txt(p['solicitante_grau'])] ??
          (p['beneficiario_plano_id'] ? 'beneficiario' : p['prestador_rede_id'] ? 'prestador' : 'outro'),
        solicitanteNome: txtOuNulo(p['solicitante_nome']),
        autorizacao: p['pedido_autorizacao_plano_id']
          ? {
              id: num(p['pedido_autorizacao_plano_id']),
              protocolo: txt(p['autorizacao_protocolo']),
              situacao: txt(p['autorizacao_situacao']).replace('_', '-'),
            }
          : null,
        origemProtocolo: p['reanalise_de_protocolo_beneficiario_id']
          ? { id: num(p['reanalise_de_protocolo_beneficiario_id']), protocolo: txt(p['reanalise_de_numero']) }
          : null,
        numeroNip: txtOuNulo(p['numero_nip']),
        urgente: bool(p['urgente']),
        altaComplexidade: bool(p['alta_complexidade']),
        relato: txt(p['detalhe']),
        prazoTipo: prazoDoBanco(p),
        prorrogacaoMotivo: txtOuNulo(p['motivo_prorrogacao']),
        resposta: txtOuNulo(p['resposta']),
        fundamento: txtOuNulo(p['consideracao_operadora']),
        meio: txtOuNulo(p['resposta_meio']),
        respondidoEm: instante(p['respondido_em']),
        respondidoPor: txtOuNulo(p['respondido_por']),
        escritaPedidaEm: instante(p['escrita_pedida_em']),
        escritaPrazoEm: instante(p['escrita_prazo_em']),
        escritaMeio: txtOuNulo(p['escrita_meio']),
        encerradoEm: instante(p['encerrado_em']),
        motivoCancelamento:
          txt(p['situacao']) === 'cancelado' ? txtOuNulo(p['consideracao_operadora']) : null,
      };
    });
  }

  reanalises(c: ContextoAtendimento, id: number): Promise<DadosReanalise[]> {
    return this.ler(c, async (l) =>
      (
        await l.consultar(
          `SELECT id, numero_protocolo, situacao FROM protocolo_beneficiario
            WHERE reanalise_de_protocolo_beneficiario_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL ORDER BY id`,
          [id, c.estabelecimento ?? 0],
        )
      ).map((x) => ({
        id: num(x['id']),
        protocolo: txt(x['numero_protocolo']),
        situacao: SITUACAO_DO_BANCO[txt(x['situacao'])] ?? 'aberto',
      })),
    );
  }

  eventos(c: ContextoAtendimento, id: number): Promise<DadosEventoProtocolo[]> {
    return this.ler(c, async (l) =>
      (
        await l.consultar(
          `SELECT a.id, a.tipo, a.acao, a.mensagem, a.inicio_em, u.login, p.situacao
             FROM protocolo_beneficiario_andamento a
             JOIN protocolo_beneficiario p ON p.id = a.protocolo_beneficiario_id
             LEFT JOIN usuario u ON u.id = a.responsavel_usuario_id
            WHERE a.protocolo_beneficiario_id = ? AND p.estabelecimento_id = ? AND a.excluido_em IS NULL
            ORDER BY a.sequencia`,
          [id, c.estabelecimento ?? 0],
        )
      ).map((a) => ({
        id: num(a['id']),
        evento: txt(a['acao']) || txt(a['tipo']),
        situacao: SITUACAO_DO_BANCO[txt(a['situacao'])] ?? 'aberto',
        texto: txtOuNulo(a['mensagem']),
        em: instante(a['inicio_em']) ?? '',
        por: txt(a['login']),
      })),
    );
  }

  consulta(
    c: ContextoAtendimento,
    numero: string,
    prestador?: number,
  ): Promise<DadosConsultaProtocolo | null> {
    return this.ler(c, async (l) => {
      const agora = await this.agoraDo(l);
      const p = await l.uma(
        `SELECT id, numero_protocolo, situacao, aberto_em, prazo_em, prestador_rede_id FROM protocolo_beneficiario
          WHERE estabelecimento_id = ? AND numero_protocolo = ? AND excluido_em IS NULL
            ${prestador !== undefined ? 'AND prestador_rede_id = ?' : ''}`,
        prestador !== undefined
          ? [c.estabelecimento ?? 0, numero, prestador]
          : [c.estabelecimento ?? 0, numero],
      );
      if (p) {
        const r = resumoDe(p, agora);
        return {
          tipo: 'atendimento',
          id: r.id,
          protocolo: r.protocolo,
          situacao: r.situacao,
          abertoEm: r.abertoEm,
          prazoEm: r.prazoEm,
          vencido: r.vencido,
          prestador: r.prestador,
        };
      }
      const a = await l.uma(
        `SELECT id, protocolo, situacao, solicitada_em, prazo_em, solicitante_prestador_rede_id
           FROM pedido_autorizacao_plano
          WHERE estabelecimento_id = ? AND protocolo = ? AND excluido_em IS NULL
            ${prestador !== undefined ? 'AND solicitante_prestador_rede_id = ?' : ''}`,
        prestador !== undefined
          ? [c.estabelecimento ?? 0, numero, prestador]
          : [c.estabelecimento ?? 0, numero],
      );
      if (!a) return null;
      const prazo = instante(a['prazo_em']) ?? '';
      const situacao = txt(a['situacao']).replace('_', '-');
      return {
        tipo: 'autorizacao',
        id: num(a['id']),
        protocolo: txt(a['protocolo']),
        situacao,
        abertoEm: instante(a['solicitada_em']) ?? '',
        prazoEm: prazo,
        vencido: ['em-analise', 'pendente', 'em-junta'].includes(situacao) && prazo < agora,
        prestador: numOuNulo(a['solicitante_prestador_rede_id']),
      };
    });
  }

  /** As respostas do prestador pelo portal no protocolo (sem o conteúdo do anexo), na ordem em que chegaram. */
  respostasPrestador(c: ContextoAtendimento, id: number): Promise<DadosRespostaPrestador[]> {
    return this.ler(c, async (l) =>
      (
        await l.consultar(
          `SELECT r.id, r.interacao_andamento_id, r.resposta_andamento_id, r.prestador_rede_id,
                  r.conta_portal_prestador_id, r.texto, r.nome_arquivo, r.tipo_mime, r.tamanho_bytes, r.hash_sha256,
                  r.arquivo_id, r.respondido_em, cp.login
             FROM resposta_prestador_interacao r
             LEFT JOIN conta_portal_prestador cp ON cp.id = r.conta_portal_prestador_id
            WHERE r.protocolo_beneficiario_id = ? AND r.estabelecimento_id = ? AND r.excluido_em IS NULL
            ORDER BY r.id`,
          [id, c.estabelecimento ?? 0],
        )
      ).map((r) => ({
        id: num(r['id']),
        interacao: num(r['interacao_andamento_id']),
        evento: num(r['resposta_andamento_id']),
        prestador: num(r['prestador_rede_id']),
        acesso: num(r['conta_portal_prestador_id']),
        texto: txt(r['texto']),
        anexo:
          r['arquivo_id'] === null || r['arquivo_id'] === undefined
            ? null
            : {
                nome: txt(r['nome_arquivo']),
                tipo: txt(r['tipo_mime']),
                tamanho: num(r['tamanho_bytes']),
                sha256: txt(r['hash_sha256']),
              },
        em: instante(r['respondido_em']) ?? '',
        por: txt(r['login']),
      })),
    );
  }

  /** O anexo de uma resposta, com o conteúdo lido da porta de arquivos (do prestador, se dado); sem anexo, nulo. */
  async anexoDaResposta(
    c: ContextoAtendimento,
    resposta: number,
    prestador?: number,
  ): Promise<{ protocolo: number; nome: string; tipo: string; sha256: string; bytes: Buffer } | null> {
    const x = await this.ler(c, (l) =>
      l.uma(
        `SELECT r.protocolo_beneficiario_id, r.arquivo_id, r.nome_arquivo, r.tipo_mime, r.hash_sha256
           FROM resposta_prestador_interacao r
          WHERE r.id = ? AND r.estabelecimento_id = ? AND r.excluido_em IS NULL AND r.arquivo_id IS NOT NULL
            AND (? IS NULL OR r.prestador_rede_id = ?)`,
        [resposta, c.estabelecimento ?? 0, prestador ?? null, prestador ?? null],
      ),
    );
    if (!x) return null;
    const lido = await this.arquivosDe().ler(c.hospital, num(x['arquivo_id']));
    if (!lido) return null;
    const sha256 = txt(x['hash_sha256']);
    if (lido.metadado.hash !== sha256)
      throw new Error(
        `resposta_prestador_interacao ${resposta}: o hash do registro difere do arquivo guardado`,
      );
    return {
      protocolo: num(x['protocolo_beneficiario_id']),
      nome: txt(x['nome_arquivo']),
      tipo: txt(x['tipo_mime']),
      sha256,
      bytes: lido.conteudo,
    };
  }

  /** Porta de arquivos (disco local, ADR 0004); `undefined` até o primeiro uso, nos testes injetada. */
  arquivos?: ArquivosDoModulo | null;

  private arquivosDe(): ArquivosDoModulo {
    if (this.arquivos === undefined)
      this.arquivos = arquivosDoAmbiente(this.nucleo as unknown as NucleoArmazem, this.cliente);
    if (!this.arquivos)
      throw recusa('armazenamento-indisponivel', 'O armazenamento de arquivos não está configurado.');
    return this.arquivos;
  }

  /**
   * A gravação com a guarda do anexo da resposta do prestador. O arquivo vai à porta de arquivos dentro da gravação,
   * depois das conferências (domínio, e protocolo e interação por leitura à parte; a transação confere de novo) e antes
   * da primeira leitura da transação (a FK para `arquivo`, confirmado noutra conexão, sob o isolamento por instantâneo);
   * se a transação falha, o arquivo novo (não reaproveitado) sai da porta; depois do COMMIT, a guarda legal é fixada.
   */
  override async gravar<T>(
    c: ContextoGravacaoOperadora,
    trilha: RegistroTrilhaTela | ((r: T) => RegistroTrilhaTela),
    fn: (g: GravadorAtendimento) => Promise<T>,
    opcoes: OpcoesExecucao = {},
  ): Promise<T> {
    const novos: number[] = [];
    const guardados: number[] = [];
    const guardar: GuardarAnexoResposta = async (x) => {
      const a = await this.arquivosDe().guardar(c.hospital, {
        conteudo: x.bytes,
        nomeOriginal: x.nome,
        tipoMime: x.tipo,
        finalidade: FINALIDADE_ANEXO_RESPOSTA_PRESTADOR,
        entidade: 'resposta_prestador_interacao',
      });
      if (!a.reaproveitado) novos.push(a.id);
      guardados.push(a.id);
      return a.id;
    };
    let r: T;
    try {
      r = await super.gravar(
        c,
        trilha,
        (g) =>
          fn({
            ...g,
            responderInteracaoPrestador: async (a) => {
              if (a.anexo) {
                conferirRespostaDoPortal(a);
                await this.ler(c, async (l) =>
                  conferirInteracaoDoPortal(
                    (await l.consultar(INTERACAO_DO_PORTAL, [a.interacao, a.id, c.estabelecimento ?? 0]))[0],
                    a.prestador,
                  ),
                );
              }
              return (g as GravadorAtendimentoPropria).responderComArquivo(a, guardar);
            },
          }),
        opcoes,
      );
    } catch (e) {
      for (const id of novos)
        await this.arquivosDe()
          .excluir(c.hospital, id)
          .catch(() => undefined);
      throw e;
    }
    for (const id of guardados)
      await this.arquivosDe().fixarRetencao(c.hospital, id, dataDaqui(ANOS_GUARDA_ANEXO_RESPOSTA));
    return r;
  }

  // ---- contas do portal do prestador ----

  private linhasDasContas(l: Leitor, est: number, filtro: string, p: unknown[]): Promise<Linha[]> {
    return l.consultar(
      `SELECT cp.*, pr.nome AS prestador_nome, pf.nome AS operador_nome,
                (SELECT GROUP_CONCAT(fp.codigo ORDER BY fp.ordem SEPARATOR ',')
                   FROM conta_portal_prestador_funcao cf
                   JOIN funcao_portal_prestador fp ON fp.id = cf.funcao_portal_prestador_id
                  WHERE cf.conta_portal_prestador_id = cp.id AND cf.excluido_em IS NULL) AS funcao_codigos
           FROM conta_portal_prestador cp
           JOIN prestador_rede pr ON pr.id = cp.prestador_rede_id
           LEFT JOIN pessoa_fisica pf ON pf.id = cp.operador_pessoa_fisica_id
          WHERE cp.excluido_em IS NULL
            AND EXISTS (SELECT 1 FROM operadora_saude_estabelecimento oe
                         WHERE oe.operadora_saude_id = cp.operadora_saude_id AND oe.estabelecimento_id = ?
                           AND oe.excluido_em IS NULL)
            ${filtro}
          ORDER BY pr.nome, cp.login`,
      [est, ...p],
    );
  }

  private contasDoPortal(
    l: Leitor,
    est: number,
    filtro: string,
    p: unknown[],
  ): Promise<DadosAcessoPortalPrestador[]> {
    return this.linhasDasContas(l, est, filtro, p).then((linhas) => linhas.map((x) => contaDaLinha(x)));
  }

  acessos(c: ContextoAtendimento): Promise<DadosAcessoPortalPrestador[]> {
    return this.ler(c, (l) => this.contasDoPortal(l, c.estabelecimento ?? 0, '', []));
  }

  async acesso(c: ContextoAtendimento, id: number): Promise<DadosAcessoPortalPrestador | null> {
    return (
      (await this.ler(c, (l) => this.contasDoPortal(l, c.estabelecimento ?? 0, 'AND cp.id = ?', [id])))[0] ??
      null
    );
  }

  /** P10: a conta pelo e-mail de acesso ou pelo resumo do código de ativação, com a credencial (só para a entrada). */
  async acessoParaEntrada(
    c: ContextoAtendimento,
    chave: { login: string } | { ativacaoResumo: string },
  ): Promise<DadosAcessoPortalParaEntrada | null> {
    const [filtro, valor] =
      'login' in chave
        ? ['AND cp.login = ?', chave.login]
        : ['AND cp.ativacao_resumo = ?', chave.ativacaoResumo];
    const x = (await this.ler(c, (l) => this.linhasDasContas(l, c.estabelecimento ?? 0, filtro, [valor])))[0];
    if (!x) return null;
    return {
      ...contaDaLinha(x),
      senhaResumo: txtOuNulo(x['resumo_senha']),
      segundoFator: txtOuNulo(x['segredo_segundo_fator_cifrado']),
    };
  }

  // ---- gravação ----

  protected gravador(tx: TxOperacao): GravadorAtendimentoPropria {
    const est = tx.contexto.estabelecimento ?? 0;
    const protocolo = async (id: number) => {
      const p = await versaoDe(tx, 'protocolo_beneficiario', id, 'O protocolo');
      if (num(p['estabelecimento_id']) !== est) throw inexistente('O protocolo');
      return p;
    };
    // ---- P10: a identidade da conta do portal (credencial na própria conta, como no portal do profissional externo) ----
    const conta = async (id: number) => {
      const cp = await versaoDe(tx, 'conta_portal_prestador', id, 'A conta do portal');
      await exigirOperadora(tx, est, num(cp['operadora_saude_id']));
      return cp;
    };
    const naoEncerrada = (cp: Linha) => {
      if (txt(cp['situacao']) === 'encerrada')
        throw recusa('acesso-encerrado', 'A conta do portal já foi encerrada.');
    };
    /** As funções liberadas (texto "1,2,3") viram as linhas de conta_portal_prestador_funcao; nada é apagado. */
    const gravarFuncoes = async (id: number, funcoes: string) => {
      const numeros = [...new Set(funcoesDoTexto(funcoes))];
      const codigos = numeros.map((n) => CODIGO_DA_FUNCAO[n]);
      if (numeros.length === 0 || codigos.some((c) => c === undefined))
        throw recusa('funcoes-invalidas', 'Escolha ao menos uma função do portal válida.', {
          campos: ['funcoes'],
        });
      const ph = codigos.map(() => '?').join(',');
      const ids = (
        await tx.consultar(
          `SELECT id FROM funcao_portal_prestador WHERE ativo = TRUE AND codigo IN (${ph})`,
          codigos,
        )
      ).map((x) => num(x['id']));
      if (ids.length !== codigos.length)
        throw recusa(
          'funcao-nao-cadastrada',
          'Uma das funções escolhidas não está cadastrada ou ativa no catálogo de funções do portal.',
          { campos: ['funcoes'] },
        );
      await tx.executar(
        `UPDATE conta_portal_prestador_funcao
            SET excluido_em = NOW(3), versao = versao + 1
          WHERE conta_portal_prestador_id = ? AND excluido_em IS NULL
            AND funcao_portal_prestador_id NOT IN (${ids.map(() => '?').join(',')})`,
        [id, ...ids],
      );
      for (const f of ids)
        await tx.executar(
          `INSERT INTO conta_portal_prestador_funcao (conta_portal_prestador_id, funcao_portal_prestador_id, criado_em)
           VALUES (?, ?, NOW(3))
           ON DUPLICATE KEY UPDATE
             versao = IF(excluido_em IS NULL, versao, versao + 1),
             alterado_em = IF(excluido_em IS NULL, alterado_em, NOW(3)),
             excluido_por = NULL,
             excluido_em = NULL`,
          [id, f],
        );
    };
    const andamento = async (
      id: number,
      tipo: string,
      acao: string,
      mensagem: string | null,
    ): Promise<number> => {
      const seq =
        num(
          (
            await tx.uma(
              'SELECT MAX(sequencia) AS s FROM protocolo_beneficiario_andamento WHERE protocolo_beneficiario_id = ?',
              [id],
            )
          )?.['s'],
        ) + 1;
      return tx.incluir('protocolo_beneficiario_andamento', {
        protocolo_beneficiario_id: id,
        sequencia: seq,
        tipo,
        responsavel_usuario_id: tx.contexto.usuario,
        inicio_em: new Date(),
        acao,
        mensagem,
      });
    };
    const emAberto = (p: Linha) => {
      if (['encerrado', 'cancelado'].includes(txt(p['situacao'])))
        throw recusa('protocolo-encerrado', 'O protocolo já foi encerrado.');
    };
    /** A situação vista na tela ainda é a do banco (senão, conflito de versão, como a trava otimista). */
    const naSituacao = async (id: number, situacao: string) => {
      const p = await protocolo(id);
      if ((SITUACAO_DO_BANCO[txt(p['situacao'])] ?? '') !== situacao)
        throw recusa('conflito-versao', 'O protocolo mudou de situação; recarregue a tela.');
      return p;
    };
    const registrar = async (r: Parameters<GravadorAtendimento['registrar']>[0]) => {
      await exigirOperadora(tx, est, r.operadora);
      if (!(await tx.uma('SELECT id FROM origem_protocolo WHERE id = ? AND ativo = TRUE', [r.origem])))
        throw recusa('origem-inexistente', 'A origem do atendimento não está no cadastro.', {
          campos: ['origem'],
        });
      const tipo = tipoContato(r.natureza);
      const motivo = await tx.uma(
        'SELECT id FROM motivo_contato_beneficiario WHERE tipo_contato = ? AND ativo = TRUE ORDER BY id LIMIT 1',
        [tipo],
      );
      if (!motivo)
        throw recusa(
          'motivo-contato-ausente',
          `Cadastre um motivo de contato do beneficiário do tipo "${tipo}" antes de registrar este protocolo.`,
          { campos: ['natureza'] },
        );
      if (r.origemProtocolo !== null) await protocolo(r.origemProtocolo);
      // O vínculo do solicitante é o primeiro ativo do grau; sem cadastro, fica vazio (a coluna é opcional).
      const vinculo = await tx.uma(
        'SELECT id FROM vinculo_solicitante_protocolo WHERE grau = ? AND ativo = TRUE ORDER BY id LIMIT 1',
        [GRAU_SOLICITANTE[r.solicitante] ?? 'terceiro'],
      );
      const id = await tx.incluir('protocolo_beneficiario', {
        estabelecimento_id: est,
        operadora_saude_id: r.operadora,
        numero_protocolo: r.protocolo,
        origem_protocolo_id: r.origem,
        beneficiario_plano_id: r.beneficiario,
        prestador_rede_id: r.prestador,
        vinculo_solicitante_protocolo_id: vinculo ? num(vinculo['id']) : null,
        solicitante_nome:
          r.solicitanteNome ??
          (r.beneficiario === null && r.prestador === null && r.solicitante === 'ans' ? 'ANS' : null),
        motivo_contato_beneficiario_id: num(motivo['id']),
        pedido_autorizacao_plano_id: r.autorizacao,
        atendente_usuario_id: tx.contexto.usuario,
        aberto_em: new Date(r.abertoEm),
        prazo_em: new Date(r.prazoEm),
        detalhe: r.relato,
        instancia: r.instancia,
        natureza: paraBanco(r.natureza),
        classe: paraBanco(r.classe),
        canal: paraBanco(r.canal),
        assunto: r.assunto,
        numero_nip: r.numeroNip,
        urgente: r.urgente,
        alta_complexidade: r.altaComplexidade,
        prazo_tipo: r.prazoTipo === 'imediato' || r.prazoTipo === 'complexo' ? r.prazoTipo : 'padrao',
        escrita_pedida_em: r.escritaPedida ? new Date(r.abertoEm) : null,
        reanalise_de_protocolo_beneficiario_id: r.origemProtocolo,
        situacao: 'aberto',
      });
      await andamento(id, 'mudanca_fase', 'registro', `Protocolo ${r.protocolo}`);
      return { id, versao: 1 };
    };
    const responderComArquivo: GravadorAtendimentoPropria['responderComArquivo'] = async (a, guardar) => {
      const conf = conferirRespostaDoPortal(a);
      // O arquivo vai à porta antes da primeira leitura desta transação (ver o invólucro em `gravar`).
      const arquivo = conf.anexo ? await guardar(conf.anexo) : null;
      conferirInteracaoDoPortal(await tx.uma(INTERACAO_DO_PORTAL, [a.interacao, a.id, est]), a.prestador);
      await protocolo(a.id);
      // A situação não muda: a resposta entra no histórico e a versão sobe (trava otimista da tela do prestador).
      const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {});
      const evento = await andamento(
        a.id,
        'mensagem',
        'resposta_prestador',
        `Resposta do prestador: ${conf.texto}${conf.anexo ? ` [anexo: ${conf.anexo.nome}]` : ''}`,
      );
      const resposta = await tx.incluir('resposta_prestador_interacao', {
        estabelecimento_id: est,
        protocolo_beneficiario_id: a.id,
        interacao_andamento_id: a.interacao,
        resposta_andamento_id: evento,
        prestador_rede_id: a.prestador,
        conta_portal_prestador_id: a.acesso,
        texto: conf.texto,
        arquivo_id: arquivo,
        nome_arquivo: conf.anexo?.nome ?? null,
        tipo_mime: conf.anexo?.tipo ?? null,
        tamanho_bytes: conf.anexo?.tamanho ?? null,
        hash_sha256: conf.anexo?.sha256 ?? null,
        respondido_em: new Date(),
      });
      return { id: a.id, versao, resposta, evento };
    };
    return {
      proximoProtocolo: async () =>
        (
          await tx.proximoNumero('protocolo_atendimento', {
            origem: { tabela: 'protocolo_beneficiario', coluna: 'numero_protocolo' },
          })
        ).valor,
      registrar,
      async analisar(a) {
        const p = await protocolo(a.id);
        if (txt(p['situacao']) !== 'aberto')
          throw recusa('protocolo-em-analise', 'O protocolo já está em análise.');
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          situacao: 'em_andamento',
          atendente_usuario_id: tx.contexto.usuario,
        });
        await andamento(a.id, 'mudanca_fase', 'analise', null);
        return { id: a.id, versao };
      },
      async interagir(a) {
        emAberto(await naSituacao(a.id, a.situacao));
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {});
        await andamento(a.id, 'mensagem', 'interacao', a.texto);
        return { id: a.id, versao };
      },
      async prorrogar(a) {
        emAberto(await naSituacao(a.id, a.situacao));
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          prorrogado_ate: new Date(a.ate),
          motivo_prorrogacao: a.motivo,
        });
        await andamento(a.id, 'ocorrencia', 'prorrogacao', `Prazo até ${a.ate.slice(0, 10)}: ${a.motivo}`);
        return { id: a.id, versao };
      },
      async responder(a) {
        const p = await protocolo(a.id);
        emAberto(p);
        const meio = (MEIOS as readonly string[]).includes(a.meio) ? a.meio : 'portal';
        const seq =
          num(
            (
              await tx.uma(
                'SELECT MAX(sequencia) AS s FROM protocolo_beneficiario_resposta WHERE protocolo_beneficiario_id = ?',
                [a.id],
              )
            )?.['s'],
          ) + 1;
        await tx.incluir('protocolo_beneficiario_resposta', {
          protocolo_beneficiario_id: a.id,
          sequencia: seq,
          resposta: a.resposta,
          conclusiva: true,
          meio_envio: meio,
          enviado_em: new Date(a.respondidoEm),
          respondido_por_usuario_id: tx.contexto.usuario,
        });
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          situacao: 'respondido',
          consideracao_operadora: a.fundamento,
          retorno_meio: meio,
        });
        await andamento(a.id, 'mudanca_fase', 'resposta', a.conclusao);
        return { id: a.id, versao };
      },
      async pedirEscrita(a) {
        emAberto(await naSituacao(a.id, a.situacao));
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          escrita_pedida_em: new Date(a.pedidaEm),
          escrita_prazo_em: a.escritaPrazoEm === null ? null : new Date(a.escritaPrazoEm),
        });
        await andamento(a.id, 'ocorrencia', 'escrita-pedida', null);
        return { id: a.id, versao };
      },
      async enviarEscrita(a) {
        const p = await naSituacao(a.id, 'respondido');
        if (p['escrita_pedida_em'] === null || p['escrita_pedida_em'] === undefined)
          throw recusa('escrita-nao-pedida', 'A resposta por escrito não foi pedida neste protocolo.');
        const meio = (MEIOS as readonly string[]).includes(a.meio) ? a.meio : 'carta';
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          escrita_enviada_em: new Date(),
          escrita_meio: meio,
        });
        await andamento(a.id, 'ocorrencia', 'escrita-enviada', `Meio: ${meio}`);
        return { id: a.id, versao };
      },
      async encerrar(a) {
        const p = await protocolo(a.id);
        emAberto(p);
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          situacao: 'encerrado',
          encerrado_em: new Date(),
        });
        await andamento(a.id, 'mudanca_fase', 'encerramento', null);
        return { id: a.id, versao };
      },
      async cancelar(a) {
        const p = await protocolo(a.id);
        emAberto(p);
        const versao = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {
          situacao: 'cancelado',
          encerrado_em: new Date(),
          consideracao_operadora: a.motivo,
        });
        await andamento(a.id, 'mudanca_fase', 'cancelamento', a.motivo);
        return { id: a.id, versao };
      },
      async reanalise(a) {
        await naSituacao(a.id, a.situacao);
        const versaoOrigem = await tx.alterar('protocolo_beneficiario', a.id, a.versao, {});
        const novo = await registrar({ ...a.novo, origemProtocolo: a.id });
        await andamento(
          a.id,
          'ocorrencia',
          'reanalise',
          `Reanálise na ouvidoria: protocolo ${a.novo.protocolo}`,
        );
        return { ...novo, origem: { id: a.id, versao: versaoOrigem } };
      },
      async criarAcesso(x) {
        await exigirOperadora(tx, est, x.operadora);
        // O prestador é do cadastro da rede do estabelecimento da sessão; de outro, é como se não existisse.
        const pr = await tx.uma(
          'SELECT id FROM prestador_rede WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
          [x.prestador, est],
        );
        if (!pr) throw inexistente('O prestador');
        const usado = await tx.uma(
          'SELECT id FROM conta_portal_prestador WHERE operadora_saude_id = ? AND login = ?',
          [x.operadora, x.login],
        );
        if (usado)
          throw recusa('login-em-uso', 'Este e-mail já tem acesso ao portal nesta operadora.', {
            campos: ['login'],
          });
        const id = await tx.incluir('conta_portal_prestador', {
          operadora_saude_id: x.operadora,
          prestador_rede_id: x.prestador,
          login: x.login,
          email: x.login,
          nome_responsavel: x.nome.slice(0, 150),
          tipo_atendimento_portal: x.tipoAtendimento,
          situacao: 'convidada',
          convidada_em: new Date(),
          ativacao_resumo: x.ativacaoResumo,
          ativacao_valida_ate: new Date(x.ativacaoValidade),
        });
        await gravarFuncoes(id, x.funcoes);
        return { id, versao: 1 };
      },
      async alterarAcesso(a) {
        naoEncerrada(await conta(a.id));
        const versao = await tx.alterar('conta_portal_prestador', a.id, a.versao, {
          tipo_atendimento_portal: a.tipoAtendimento,
        });
        await gravarFuncoes(a.id, a.funcoes);
        return { id: a.id, versao };
      },
      async reemitirAcesso(a) {
        naoEncerrada(await conta(a.id));
        const versao = await tx.alterar('conta_portal_prestador', a.id, a.versao, {
          situacao: 'convidada',
          convidada_em: new Date(),
          ativacao_resumo: a.ativacaoResumo,
          ativacao_valida_ate: new Date(a.ativacaoValidade),
          credencial_pendente: false,
          resumo_senha: null,
          segredo_segundo_fator_cifrado: null,
          segundo_fator_ativo: false,
          tentativas_falhas: 0,
          bloqueada_ate: null,
        });
        return { id: a.id, versao };
      },
      async encerrarAcesso(a) {
        const cp = await versaoDe(tx, 'conta_portal_prestador', a.id, 'A conta do portal');
        await exigirOperadora(tx, est, num(cp['operadora_saude_id']));
        if (txt(cp['situacao']) === 'encerrada')
          throw recusa('acesso-encerrado', 'A conta do portal já foi encerrada.');
        const versao = await tx.alterar('conta_portal_prestador', a.id, a.versao, {
          situacao: 'encerrada',
          encerrada_em: new Date(),
          motivo_bloqueio: a.motivo.slice(0, 200),
        });
        return { id: a.id, versao };
      },
      async ativarAcesso(a) {
        // Uso único: a linha é travada, o código e a validade são conferidos pelo relógio do banco e o resumo sai.
        const [cp] = await tx.consultarParaAtualizar(
          `SELECT id, versao, operadora_saude_id, situacao, ativacao_resumo,
                  (ativacao_valida_ate IS NOT NULL AND ativacao_valida_ate > NOW(3)) AS valido
             FROM conta_portal_prestador WHERE id = ? AND excluido_em IS NULL`,
          [a.id],
        );
        if (cp) await exigirOperadora(tx, est, num(cp['operadora_saude_id']));
        if (
          !cp ||
          txt(cp['situacao']) !== 'convidada' ||
          txt(cp['ativacao_resumo']) !== a.ativacaoResumo ||
          !bool(cp['valido'])
        )
          throw recusa(
            'ativacao-invalida',
            'Código de ativação inválido ou vencido. Peça outro ao credenciamento da operadora.',
          );
        await tx.alterar('conta_portal_prestador', a.id, num(cp['versao']), {
          situacao: 'ativa',
          ativada_em: new Date(),
          ativacao_resumo: null,
          ativacao_valida_ate: null,
          resumo_senha: a.senhaResumo,
          segredo_segundo_fator_cifrado: a.segundoFator,
          segundo_fator_ativo: true,
          tentativas_falhas: 0,
          bloqueada_ate: null,
        });
        return { id: a.id };
      },
      async trocarCredencial(a) {
        const cp = await conta(a.id);
        if (txt(cp['situacao']) !== 'ativa')
          throw recusa('acesso-desatualizado', 'A conta do portal não está ativa. Entre de novo.');
        const versao = await tx.alterar('conta_portal_prestador', a.id, a.versao, {
          ...(a.senhaResumo ? { resumo_senha: a.senhaResumo } : {}),
          ...(a.segundoFator
            ? { segredo_segundo_fator_cifrado: a.segundoFator, segundo_fator_ativo: true }
            : {}),
        });
        return { id: a.id, versao };
      },
      // Fora da gravação com a guarda (gravar desta porta), a resposta com anexo não tem onde guardar o arquivo.
      async responderInteracaoPrestador(a) {
        if (a.anexo)
          throw recusa('armazenamento-indisponivel', 'O armazenamento de arquivos não está configurado.');
        return responderComArquivo(a, async () => 0);
      },
      responderComArquivo,
      async registrarElegibilidade(x) {
        await exigirOperadora(tx, est, x.operadora);
        const id = await tx.incluir('consulta_elegibilidade_recebida', {
          estabelecimento_id: est,
          operadora_saude_id: x.operadora,
          prestador_rede_id: x.prestador,
          canal: 'portal_prestador',
          beneficiario_plano_id: x.beneficiario,
          numero_carteira: x.carteirinha,
          tipo_identificacao: 'carteira',
          consultado_em: new Date(),
          respondido_em: new Date(),
          resultado: x.elegivel ? 'elegivel' : x.beneficiario === null ? 'nao_localizado' : 'inelegivel',
          motivo_inelegibilidade: x.elegivel ? null : x.motivos.join('|').slice(0, 40) || 'sem_motivo',
        });
        return { id };
      },
      async tentativaPortal(t) {
        // O banco decide o contador numa soma atômica (pedidos simultâneos não se perdem). No MariaDB o SET avalia da
        // esquerda para a direita: o bloqueio olha o contador antigo antes de ele ser zerado.
        const agora = emUtc(t.agora);
        const daOperadora = `AND EXISTS (SELECT 1 FROM operadora_saude_estabelecimento oe
                 WHERE oe.operadora_saude_id = conta_portal_prestador.operadora_saude_id
                   AND oe.estabelecimento_id = ? AND oe.excluido_em IS NULL)`;
        const alteradas = t.acertou
          ? await tx.executar(
              `UPDATE conta_portal_prestador
                  SET tentativas_falhas = 0, bloqueada_ate = NULL, ultimo_acesso_em = NOW(3), versao = versao + 1
                WHERE id = ? AND situacao = 'ativa' AND excluido_em IS NULL
                  AND (bloqueada_ate IS NULL OR bloqueada_ate <= ?) ${daOperadora}`,
              [t.id, agora, est],
            )
          : await tx.executar(
              `UPDATE conta_portal_prestador
                  SET bloqueada_ate = IF(tentativas_falhas + 1 >= ?, ?, bloqueada_ate),
                      tentativas_falhas = IF(tentativas_falhas + 1 >= ?, 0, LEAST(99, tentativas_falhas + 1)),
                      versao = versao + 1
                WHERE id = ? AND situacao = 'ativa' AND excluido_em IS NULL ${daOperadora}`,
              [t.limite, emUtc(t.bloqueioAte), t.limite, t.id, est],
            );
        return { id: t.id, alteradas };
      },
    };
  }
}
