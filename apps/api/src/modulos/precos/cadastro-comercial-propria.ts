// Cadastros comerciais no banco do cliente: contrato com o convênio e as tabelas dele por vigência, cobertura do plano,
// tabela de preço com edições, item faturável próprio e preço do item. Grava pelo Executor (trilha, autoria e
// idempotência na mesma transação); as regras são do @sgh/dominio-preco. Efeitos:
// - contrato: contrato_fonte_pagadora e um retrato em contrato_fonte_pagadora_versao a cada mudança (original, aditivo,
//   rescisão); encerrar exige motivo e nunca apaga; contrato encerrado não muda mais.
// - plano: nome, cobertura e situação são da rede (plano_fonte_pagadora); a tabela escolhida é só do hospital da sessão
//   (plano_fonte_pagadora_estabelecimento).
// - tabela: tabela_preco do estabelecimento da sessão (a da rede só se consulta) já com a primeira edição em
//   versao_tabela_preco; encerrada a última edição, a tabela deixa de dar preço à conta (preco-conta.ts).
// - preço: preco_procedimento + preco_procedimento_valor; a correção na mesma data e a retirada gravam a linha de
//   exclusão antes (nada se apaga) e são recusadas quando a vigência já valorou item de conta.
import {
  type AcordosDoConvenio,
  esquemaAlterarContratoFonte,
  esquemaAlterarItemFaturavel,
  esquemaAlterarTabelaPreco,
  esquemaCoberturaDoPlano,
  esquemaEncerrarContratoFonte,
  esquemaEncerrarVigenciaComercial,
  esquemaIncluirContratoFonte,
  esquemaIncluirEdicaoTabela,
  esquemaIncluirItemFaturavel,
  esquemaIncluirPrecoItem,
  esquemaIncluirTabelaDoContrato,
  esquemaIncluirTabelaPreco,
  esquemaRetirarVigenciaPreco,
  esquemaSituacaoPrecoItem,
  esquemaVigenciaPrecoItem,
  type PaginaItensFaturaveis,
  type PaginaPrecosTabela,
  type TabelasCadastro,
} from '@sgh/contratos';
import {
  type ErrosComerciais,
  periodosSeCruzam,
  totalDoPrecoItem,
  validarContratoFonte,
  validarEdicaoTabela,
  validarItemFaturavel,
  validarPeriodo,
  validarPrecoItem,
  type ValoresPrecoItem,
} from '@sgh/dominio-preco';
import { definirOperacao, ErroOperacao, type Leitor, recusa, type TxOperacao } from '@sgh/nucleo';
import { z } from 'zod';
import { FUSO_PADRAO, relogioNoFuso } from '../exames/relogio.js';
import { VALOR_VALIDO } from './reajuste-propria.js';

type Linha = Record<string, unknown>;
const n = (v: unknown) => Number(v ?? 0);
const nn = (v: unknown) => (v === null || v === undefined ? null : Number(v));
const tx_ = (v: unknown) => (v === null || v === undefined ? '' : String(v));
const txn = (v: unknown) => (v === null || v === undefined || v === '' ? null : String(v));
const sim = (v: unknown) => v === true || Number(v ?? 0) === 1;
const dia = (v: unknown): string | null =>
  v === null || v === undefined
    ? null
    : v instanceof Date
      ? v.toISOString().slice(0, 10)
      : String(v).slice(0, 10);
const id = z.number().int().positive();

function exigirValido(erros: ErrosComerciais): void {
  const campos = Object.keys(erros);
  if (campos.length) throw recusa('entrada-invalida', Object.values(erros).join(' '), { campos });
}
function estDe(tx: TxOperacao): number {
  const est = tx.contexto.estabelecimento;
  if (est === null) throw recusa('sem-estabelecimento', 'Escolha o estabelecimento da sessão.');
  return est;
}
function inexistente(oQue: string): ErroOperacao {
  return new ErroOperacao(
    404,
    'registro-inexistente',
    'Registro não encontrado',
    `${oQue} não existe neste hospital.`,
  );
}
async function travar(tx: TxOperacao, sql: string, p: unknown[], oQue: string): Promise<Linha> {
  const [r] = await tx.consultarParaAtualizar<Linha>(sql, p);
  if (!r) throw inexistente(oQue);
  return r;
}
const jsonDe = (v: unknown) =>
  JSON.stringify(v, (_k, x: unknown) => (typeof x === 'bigint' ? Number(x) : Buffer.isBuffer(x) ? null : x));

// ── Contrato com o convênio ─────────────────────────────────────────────────────────────────────────

const colunasDoContrato = (e: z.output<typeof esquemaIncluirContratoFonte>) => ({
  numero: e.numero,
  descricao: e.descricao,
  plano_fonte_pagadora_id: e.planoId,
  codigo_prestador_na_fonte: e.codigoPrestador,
  vigencia_inicio: e.inicio,
  vigencia_fim: e.fim,
  situacao: e.situacao,
  prazo_retorno_dias: e.prazoRetornoDias,
  prazo_apresentacao_dias: e.prazoApresentacaoDias,
  prazo_pagamento_dias: e.prazoPagamentoDias,
  dia_corte_faturamento: e.diaCorteFaturamento,
  exige_guia: e.exigeGuia,
  exige_validade_carteira: e.exigeValidadeCarteira,
  cobra_insumos: e.cobraInsumos,
  fatura_pela_data_alta: e.faturaPelaDataAlta,
  abate_devolucao: e.abateDevolucao,
  exige_auditoria_interna: e.exigeAuditoriaInterna,
  iss_retido_pela_fonte: e.issRetidoPelaFonte,
  percentual_iss: e.percentualIss,
  percentual_ir: e.percentualIr,
  percentual_custo_financeiro: e.percentualCustoFinanceiro,
  observacao: e.observacao,
});

async function conferirContrato(
  tx: TxOperacao,
  est: number,
  fonte: number,
  e: z.output<typeof esquemaIncluirContratoFonte>,
  proprio: number,
): Promise<void> {
  // A linha do convênio travada serializa dois contratos gravados ao mesmo tempo.
  await travar(
    tx,
    `SELECT fe.id FROM fonte_pagadora_estabelecimento fe JOIN fonte_pagadora f ON f.id = fe.fonte_pagadora_id
      WHERE fe.fonte_pagadora_id = ? AND fe.estabelecimento_id = ? AND fe.excluido_em IS NULL AND f.excluido_em IS NULL`,
    [fonte, est],
    'O convênio',
  );
  if (
    e.planoId !== null &&
    !(await tx.uma(
      'SELECT id FROM plano_fonte_pagadora WHERE id = ? AND fonte_pagadora_id = ? AND excluido_em IS NULL',
      [e.planoId, fonte],
    ))
  )
    throw recusa('plano-inexistente', 'O plano não é deste convênio.', { campos: ['planoId'] });
  if (
    await tx.uma(
      'SELECT id FROM contrato_fonte_pagadora WHERE estabelecimento_id = ? AND numero = ? AND id <> ?',
      [est, e.numero, proprio],
    )
  )
    throw recusa('numero-repetido', 'Já existe um contrato com este número neste hospital.', {
      campos: ['numero'],
    });
  const outros = await tx.consultar<Linha>(
    `SELECT plano_fonte_pagadora_id, situacao, vigencia_inicio, vigencia_fim FROM contrato_fonte_pagadora
      WHERE fonte_pagadora_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL AND id <> ?`,
    [fonte, est, proprio],
  );
  exigirValido(
    validarContratoFonte(
      e,
      outros.map((o) => ({
        planoId: nn(o['plano_fonte_pagadora_id']),
        situacao: tx_(o['situacao']),
        inicio: dia(o['vigencia_inicio']) ?? '',
        fim: dia(o['vigencia_fim']),
      })),
    ),
  );
}

async function retratoDoContrato(
  tx: TxOperacao,
  contrato: number,
  tipo: 'original' | 'aditivo' | 'rescisao',
  descricao: string | null,
): Promise<void> {
  const k = await tx.uma<Linha>('SELECT * FROM contrato_fonte_pagadora WHERE id = ?', [contrato]);
  const u = await tx.uma<Linha>(
    'SELECT COALESCE(MAX(numero_versao), 0) + 1 AS v FROM contrato_fonte_pagadora_versao WHERE contrato_fonte_pagadora_id = ?',
    [contrato],
  );
  await tx.incluir('contrato_fonte_pagadora_versao', {
    contrato_fonte_pagadora_id: contrato,
    numero_versao: n(u?.['v']),
    tipo,
    vigencia_inicio: dia(k?.['vigencia_inicio']),
    vigencia_fim: dia(k?.['vigencia_fim']),
    descricao,
    operacao: tipo === 'original' ? 'inclusao' : 'alteracao',
    dados: jsonDe(k),
    ocorrido_em: new Date(),
    usuario_id: tx.contexto.usuario,
  });
}

const contratoTravado = (tx: TxOperacao, est: number, fonte: number, contrato: number) =>
  travar(
    tx,
    `SELECT * FROM contrato_fonte_pagadora
      WHERE id = ? AND fonte_pagadora_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL`,
    [contrato, fonte, est],
    'O contrato',
  );
function exigirContratoAberto(k: Linha): void {
  if (tx_(k['situacao']) === 'encerrado')
    throw recusa(
      'contrato-encerrado',
      'O contrato já foi encerrado e não muda mais. Cadastre um contrato novo.',
    );
}

const opIncluirContrato = definirOperacao({
  nome: 'convenio.incluir-contrato-fonte',
  tabelas: ['contrato_fonte_pagadora', 'contrato_fonte_pagadora_versao'],
  entrada: z.object({ fonteId: id, dados: esquemaIncluirContratoFonte }),
  async gravar(tx, { fonteId, dados }) {
    const est = estDe(tx);
    await conferirContrato(tx, est, fonteId, dados, 0);
    const novo = await tx.incluir('contrato_fonte_pagadora', {
      estabelecimento_id: est,
      fonte_pagadora_id: fonteId,
      ...colunasDoContrato(dados),
    });
    await retratoDoContrato(tx, novo, 'original', null);
    return { id: novo };
  },
  alvo: (_e, r) => ({ tabela: 'contrato_fonte_pagadora', id: r.id }),
});

const opAlterarContrato = definirOperacao({
  nome: 'convenio.alterar-contrato-fonte',
  tabelas: ['contrato_fonte_pagadora', 'contrato_fonte_pagadora_versao'],
  entrada: z.object({ fonteId: id, id, dados: esquemaAlterarContratoFonte }),
  async gravar(tx, e) {
    const est = estDe(tx);
    const { versao, ...dados } = e.dados;
    await conferirContrato(tx, est, e.fonteId, dados, e.id);
    const k = await contratoTravado(tx, est, e.fonteId, e.id);
    exigirContratoAberto(k);
    await tx.alterar('contrato_fonte_pagadora', e.id, versao, colunasDoContrato(dados));
    await retratoDoContrato(tx, e.id, 'aditivo', null);
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: 'contrato_fonte_pagadora', id: e.id }),
});

const opEncerrarContrato = definirOperacao({
  nome: 'convenio.encerrar-contrato-fonte',
  tabelas: ['contrato_fonte_pagadora', 'contrato_fonte_pagadora_versao', 'contrato_tabela_vigencia'],
  entrada: z.object({ fonteId: id, id, dados: esquemaEncerrarContratoFonte }),
  async gravar(tx, e) {
    const est = estDe(tx);
    const k = await contratoTravado(tx, est, e.fonteId, e.id);
    exigirContratoAberto(k);
    exigirValido(validarPeriodo({ inicio: dia(k['vigencia_inicio']) ?? '', fim: e.dados.fim }));
    await tx.alterar('contrato_fonte_pagadora', e.id, e.dados.versao, {
      situacao: 'encerrado',
      vigencia_fim: e.dados.fim,
    });
    // As tabelas do contrato param no mesmo dia (a que só começaria depois fica como está: o contrato já não a alcança).
    for (const t of await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao FROM contrato_tabela_vigencia
        WHERE contrato_fonte_pagadora_id = ? AND vigencia_inicio <= ? AND (vigencia_fim IS NULL OR vigencia_fim > ?)`,
      [e.id, e.dados.fim, e.dados.fim],
    ))
      await tx.alterar('contrato_tabela_vigencia', n(t['id']), n(t['versao']), { vigencia_fim: e.dados.fim });
    await retratoDoContrato(tx, e.id, 'rescisao', e.dados.motivo);
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: 'contrato_fonte_pagadora', id: e.id }),
  trilha: (e) => ({ motivo: e.dados.motivo }),
});

const opIncluirTabelaDoContrato = definirOperacao({
  nome: 'convenio.incluir-tabela-do-contrato',
  tabelas: ['contrato_tabela_vigencia'],
  entrada: z.object({ fonteId: id, id, dados: esquemaIncluirTabelaDoContrato }),
  async gravar(tx, e) {
    const est = estDe(tx);
    const k = await contratoTravado(tx, est, e.fonteId, e.id);
    exigirContratoAberto(k);
    exigirValido(validarPeriodo(e.dados));
    const contrato = { inicio: dia(k['vigencia_inicio']) ?? '', fim: dia(k['vigencia_fim']) };
    if (e.dados.inicio < contrato.inicio || (contrato.fim !== null && e.dados.inicio > contrato.fim))
      throw recusa('fora-do-contrato', 'O início precisa estar dentro da vigência do contrato.', {
        campos: ['inicio'],
      });
    if (
      !(await tx.uma(
        `SELECT id FROM tabela_preco WHERE id = ? AND excluido_em IS NULL AND situacao = 'ativa'
            AND (estabelecimento_id = ? OR estabelecimento_id IS NULL)
            AND (fonte_pagadora_id = ? OR fonte_pagadora_id IS NULL)`,
        [e.dados.tabelaId, est, e.fonteId],
      ))
    )
      throw recusa('tabela-inexistente', 'A tabela não existe, não está ativa ou é de outro convênio.', {
        campos: ['tabelaId'],
      });
    const outras = await tx.consultar<Linha>(
      `SELECT vigencia_inicio, vigencia_fim FROM contrato_tabela_vigencia
        WHERE contrato_fonte_pagadora_id = ? AND tipo_item = ? AND grupo_faturamento_id IS NULL AND item_faturavel_id IS NULL`,
      [e.id, e.dados.tipoItem],
    );
    if (
      outras.some((o) =>
        periodosSeCruzam(e.dados, { inicio: dia(o['vigencia_inicio']) ?? '', fim: dia(o['vigencia_fim']) }),
      )
    )
      throw recusa(
        'vigencia-cruzada',
        'O contrato já tem tabela para este tipo de item no período. Encerre a anterior antes.',
        { campos: ['inicio'] },
      );
    const novo = await tx.incluir('contrato_tabela_vigencia', {
      contrato_fonte_pagadora_id: e.id,
      tipo_item: e.dados.tipoItem,
      tabela_preco_id: e.dados.tabelaId,
      vigencia_inicio: e.dados.inicio,
      vigencia_fim: e.dados.fim,
    });
    return { id: novo };
  },
  alvo: (_e, r) => ({ tabela: 'contrato_tabela_vigencia', id: r.id }),
});

const opEncerrarTabelaDoContrato = definirOperacao({
  nome: 'convenio.encerrar-tabela-do-contrato',
  tabelas: ['contrato_tabela_vigencia'],
  entrada: z.object({ fonteId: id, id, vigenciaId: id, dados: esquemaEncerrarVigenciaComercial }),
  async gravar(tx, e) {
    await contratoTravado(tx, estDe(tx), e.fonteId, e.id);
    const v = await travar(
      tx,
      'SELECT id, vigencia_inicio, vigencia_fim FROM contrato_tabela_vigencia WHERE id = ? AND contrato_fonte_pagadora_id = ?',
      [e.vigenciaId, e.id],
      'A tabela do contrato',
    );
    exigirFimMenor(v, e.dados.fim);
    await tx.alterar('contrato_tabela_vigencia', e.vigenciaId, e.dados.versao, { vigencia_fim: e.dados.fim });
    return { id: e.vigenciaId };
  },
  alvo: (e) => ({ tabela: 'contrato_tabela_vigencia', id: e.vigenciaId }),
});
/** Encerrar só encurta o período: nunca o estica por cima de outro. */
function exigirFimMenor(v: Linha, fim: string): void {
  exigirValido(validarPeriodo({ inicio: dia(v['vigencia_inicio']) ?? '', fim }));
  const atual = dia(v['vigencia_fim']);
  if (atual !== null && fim > atual)
    throw recusa('vigencia-invalida', 'A vigência já termina antes desta data.', { campos: ['fim'] });
}

// ── Cobertura do plano ──────────────────────────────────────────────────────────────────────────────

/** A tabela padrão do plano na rede, quando vale neste hospital (a exclusiva de outro hospital não vale). */
async function tabelaDaRedeNoHospital(
  l: Pick<Leitor, 'uma'>,
  est: number,
  tabela: number | null,
): Promise<number | null> {
  if (tabela === null) return null;
  const t = await l.uma<Linha>(
    'SELECT id FROM tabela_preco WHERE id = ? AND excluido_em IS NULL AND (estabelecimento_id = ? OR estabelecimento_id IS NULL)',
    [tabela, est],
  );
  return t ? tabela : null;
}

const opCoberturaDoPlano = definirOperacao({
  nome: 'convenio.alterar-cobertura-do-plano',
  tabelas: ['plano_fonte_pagadora', 'plano_fonte_pagadora_estabelecimento'],
  entrada: z.object({ fonteId: id, id, dados: esquemaCoberturaDoPlano }),
  async gravar(tx, e) {
    const est = estDe(tx);
    const d = e.dados;
    const p = await travar(
      tx,
      'SELECT id, situacao, tabela_preco_id FROM plano_fonte_pagadora WHERE id = ? AND fonte_pagadora_id = ? AND excluido_em IS NULL',
      [e.id, e.fonteId],
      'O plano',
    );
    if (
      await tx.uma(
        'SELECT id FROM plano_fonte_pagadora WHERE fonte_pagadora_id = ? AND codigo = ? AND id <> ?',
        [e.fonteId, d.codigo, e.id],
      )
    )
      throw recusa('codigo-repetido', 'Outro plano deste convênio já usa este código.', {
        campos: ['codigo'],
      });
    const daRede = await tabelaDaRedeNoHospital(tx, est, nn(p['tabela_preco_id']));
    const doHospital = await tx.consultarParaAtualizar<Linha>(
      `SELECT id, versao, tabela_preco_id FROM plano_fonte_pagadora_estabelecimento
        WHERE plano_fonte_pagadora_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL
        ORDER BY vigencia_inicio DESC, id DESC`,
      [e.id, est],
    );
    const escolhida = doHospital.find((x) => x['tabela_preco_id'] !== null);
    const atual = nn(escolhida?.['tabela_preco_id']) ?? daRede;
    if (
      d.tabelaId !== null &&
      (d.tabelaId !== atual || (d.situacao === 'ativo' && tx_(p['situacao']) !== 'ativo')) &&
      !(await tx.uma(
        `SELECT id FROM tabela_preco WHERE id = ? AND excluido_em IS NULL AND situacao = 'ativa'
            AND (estabelecimento_id = ? OR estabelecimento_id IS NULL)
            AND (fonte_pagadora_id = ? OR fonte_pagadora_id IS NULL)`,
        [d.tabelaId, est, e.fonteId],
      ))
    )
      throw recusa('tabela-inexistente', 'A tabela não existe, não está ativa ou é de outro convênio.', {
        campos: ['tabelaId'],
      });
    if (
      d.acomodacaoId !== null &&
      !(await tx.uma('SELECT id FROM categoria_acomodacao WHERE id = ?', [d.acomodacaoId]))
    )
      throw recusa('acomodacao-inexistente', 'A acomodação não existe.', { campos: ['acomodacaoId'] });
    // O plano é da rede inteira: a tabela escolhida aqui fica na linha deste hospital e não muda a dos outros.
    const tirarDaRede = d.tabelaId === null && daRede !== null;
    if (
      tirarDaRede &&
      (await tx.uma(
        `SELECT fe.id FROM fonte_pagadora_estabelecimento fe JOIN tabela_preco t ON t.id = ? AND t.estabelecimento_id IS NULL
          WHERE fe.fonte_pagadora_id = ? AND fe.estabelecimento_id <> ? AND fe.excluido_em IS NULL LIMIT 1`,
        [daRede, e.fonteId, est],
      ))
    )
      throw recusa(
        'tabela-da-rede',
        'Esta é a tabela do plano em toda a rede. Para mudar só neste hospital, escolha outra tabela.',
        { campos: ['tabelaId'] },
      );
    if (d.tabelaId !== atual) {
      for (const x of doHospital)
        if (nn(x['tabela_preco_id']) !== d.tabelaId)
          await tx.alterar('plano_fonte_pagadora_estabelecimento', n(x['id']), n(x['versao']), {
            tabela_preco_id: d.tabelaId,
          });
      if (!doHospital.length && d.tabelaId !== null) {
        const f = await tx.uma<Linha>('SELECT fuso_horario FROM estabelecimento WHERE id = ?', [est]);
        await tx.incluir('plano_fonte_pagadora_estabelecimento', {
          plano_fonte_pagadora_id: e.id,
          estabelecimento_id: est,
          vigencia_inicio: relogioNoFuso(tx_(f?.['fuso_horario']) || FUSO_PADRAO).hoje,
          tabela_preco_id: d.tabelaId,
        });
      }
    }
    await tx.alterar('plano_fonte_pagadora', e.id, d.versao, {
      codigo: d.codigo,
      descricao: d.descricao,
      registro_ans: d.registroAns,
      ...(tirarDaRede ? { tabela_preco_id: null } : {}),
      categoria_acomodacao_id: d.acomodacaoId,
      coparticipacao: d.coparticipacao,
      permite_ambulatorio: d.permiteAmbulatorio,
      permite_urgencia: d.permiteUrgencia,
      permite_internacao: d.permiteInternacao,
      permite_externo: d.permiteExterno,
      permite_domiciliar: d.permiteDomiciliar,
      paga_acompanhante: d.pagaAcompanhante,
      exige_senha: d.exigeSenha,
      valida_numero_guia: d.validaNumeroGuia,
      validade_indeterminada: d.validadeIndeterminada,
      situacao: d.situacao,
      observacao: d.observacao,
    });
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: 'plano_fonte_pagadora', id: e.id }),
});

// ── Tabela de preço e edições ───────────────────────────────────────────────────────────────────────

/** A tabela do estabelecimento da sessão, travada (a da rede só se consulta). */
const tabelaTravada = (tx: TxOperacao, tabela: number) =>
  travar(
    tx,
    'SELECT * FROM tabela_preco WHERE id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
    [tabela, estDe(tx)],
    'A tabela de preço',
  );
async function conferirDonoDaTabela(
  tx: TxOperacao,
  referencia: string,
  convenio: number | null,
): Promise<void> {
  if (referencia === 'operadora' && convenio === null)
    throw recusa('convenio-obrigatorio', 'A tabela da operadora precisa do convênio dono dela.', {
      campos: ['convenioId'],
    });
  if (
    convenio !== null &&
    !(await tx.uma(
      `SELECT f.id FROM fonte_pagadora f JOIN fonte_pagadora_estabelecimento fe ON fe.fonte_pagadora_id = f.id
          AND fe.estabelecimento_id = ? AND fe.excluido_em IS NULL WHERE f.id = ? AND f.excluido_em IS NULL`,
      [estDe(tx), convenio],
    ))
  )
    throw recusa('convenio-inexistente', 'O convênio não existe neste hospital.', { campos: ['convenioId'] });
}
const incluirEdicao = (tx: TxOperacao, tabela: number, e: z.output<typeof esquemaIncluirEdicaoTabela>) =>
  tx.incluir('versao_tabela_preco', {
    tabela_preco_id: tabela,
    operacao: 'inclusao',
    ocorrido_em: new Date(),
    usuario_id: tx.contexto.usuario,
    edicao: e.edicao,
    vigencia_inicio: e.inicio,
    vigencia_fim: e.fim,
    origem_carga: 'manual',
  });

const opIncluirTabela = definirOperacao({
  nome: 'preco.incluir-tabela',
  tabelas: ['tabela_preco', 'versao_tabela_preco'],
  entrada: esquemaIncluirTabelaPreco,
  async gravar(tx, e) {
    const est = estDe(tx);
    if (await tx.uma('SELECT id FROM tabela_preco WHERE codigo = ?', [e.codigo]))
      throw recusa('codigo-repetido', 'Já existe uma tabela de preço com este código.', {
        campos: ['codigo'],
      });
    await conferirDonoDaTabela(tx, e.referencia, e.convenioId);
    exigirValido(validarEdicaoTabela(e.primeiraEdicao, []));
    const novo = await tx.incluir('tabela_preco', {
      estabelecimento_id: est,
      codigo: e.codigo,
      descricao: e.descricao,
      tipo_item: e.tipoItem,
      referencia: e.referencia,
      codigo_tabela_tiss: e.codigoTabelaTiss,
      fonte_pagadora_id: e.convenioId,
      situacao: e.situacao,
      observacao: e.observacao,
    });
    await incluirEdicao(tx, novo, e.primeiraEdicao);
    return { id: novo };
  },
  alvo: (_e, r) => ({ tabela: 'tabela_preco', id: r.id }),
});

/** O plano `p` usa a tabela: como padrão da rede ou escolhida por um hospital (dois parâmetros: a tabela). */
const PLANO_USA_TABELA = `(p.tabela_preco_id = ? OR EXISTS (SELECT 1 FROM plano_fonte_pagadora_estabelecimento pe
                 WHERE pe.plano_fonte_pagadora_id = p.id AND pe.tabela_preco_id = ? AND pe.excluido_em IS NULL))`;

/**
 * A tabela que outro convênio já usa (plano, contrato ou conta) não troca de dono: ele passaria a cobrar pela tabela
 * alheia, e o preço já usado nas contas dele deixaria de ser protegido. Sem dono (tabela geral), vale para todos.
 */
async function conferirTrocaDeDono(
  tx: TxOperacao,
  tabela: number,
  antes: number | null,
  novo: number | null,
): Promise<void> {
  if (novo === null || novo === antes) return;
  const emUso =
    (await tx.uma(
      `SELECT p.id FROM plano_fonte_pagadora p
        WHERE p.fonte_pagadora_id <> ? AND p.excluido_em IS NULL AND ${PLANO_USA_TABELA} LIMIT 1`,
      [novo, tabela, tabela],
    )) ??
    (await tx.uma(
      `SELECT v.id FROM contrato_tabela_vigencia v JOIN contrato_fonte_pagadora k ON k.id = v.contrato_fonte_pagadora_id
        WHERE v.tabela_preco_id = ? AND k.fonte_pagadora_id <> ? AND k.excluido_em IS NULL LIMIT 1`,
      [tabela, novo],
    )) ??
    (await tx.uma(
      `SELECT m.id FROM conta_hospitalar_item_memoria m JOIN conta_hospitalar_item ci ON ci.id = m.conta_hospitalar_item_id
         JOIN conta_hospitalar ch ON ch.id = ci.conta_hospitalar_id
        WHERE m.tabela_preco_id = ? AND ch.fonte_pagadora_id <> ? AND ci.excluido_em IS NULL
          AND ci.situacao <> 'estornado' LIMIT 1`,
      [tabela, novo],
    )) ??
    // A conta sem memória do cálculo (importada): item da tabela valorado para o dono de hoje.
    (antes === null
      ? null
      : await tx.uma(
          `SELECT ci.id FROM preco_procedimento pp JOIN conta_hospitalar_item ci ON ci.item_faturavel_id = pp.item_faturavel_id
             JOIN conta_hospitalar ch ON ch.id = ci.conta_hospitalar_id
            WHERE pp.tabela_preco_id = ? AND ch.fonte_pagadora_id = ? AND ch.estabelecimento_id = ?
              AND ci.tipo_valorizacao = 'tabela' AND ci.excluido_em IS NULL AND ci.situacao <> 'estornado'
              AND ci.realizado_em >= (SELECT MIN(pv.vigencia_inicio) FROM preco_procedimento_valor pv
                                       WHERE pv.preco_procedimento_id = pp.id) LIMIT 1`,
          [tabela, antes, estDe(tx)],
        ));
  if (emUso)
    throw recusa(
      'tabela-em-uso',
      'Outro convênio já usa esta tabela em plano, contrato ou conta de paciente. Crie uma tabela nova para este convênio.',
      { campos: ['convenioId'] },
    );
}

const opAlterarTabela = definirOperacao({
  nome: 'preco.alterar-tabela',
  tabelas: ['tabela_preco'],
  entrada: z.object({ id, dados: esquemaAlterarTabelaPreco }),
  async gravar(tx, e) {
    const t = await tabelaTravada(tx, e.id);
    const d = e.dados;
    await conferirDonoDaTabela(tx, d.referencia, d.convenioId);
    if (d.situacao !== 'ativa' && tx_(t['situacao']) === 'ativa') {
      const uso = await tx.uma<Linha>(
        `SELECT p.descricao FROM plano_fonte_pagadora p WHERE ${PLANO_USA_TABELA} AND p.situacao = 'ativo'
            AND p.excluido_em IS NULL LIMIT 1`,
        [e.id, e.id],
      );
      if (uso)
        throw recusa(
          'tabela-em-uso',
          `O plano ${tx_(uso['descricao'])} cobra por esta tabela. Troque a tabela do plano antes.`,
          { campos: ['situacao'] },
        );
    }
    await conferirTrocaDeDono(tx, e.id, nn(t['fonte_pagadora_id']), d.convenioId);
    await tx.alterar('tabela_preco', e.id, d.versao, {
      descricao: d.descricao,
      tipo_item: d.tipoItem,
      referencia: d.referencia,
      codigo_tabela_tiss: d.codigoTabelaTiss,
      fonte_pagadora_id: d.convenioId,
      situacao: d.situacao,
      observacao: d.observacao,
    });
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: 'tabela_preco', id: e.id }),
});

const opIncluirEdicao = definirOperacao({
  nome: 'preco.incluir-edicao-da-tabela',
  tabelas: ['versao_tabela_preco'],
  entrada: z.object({ id, dados: esquemaIncluirEdicaoTabela }),
  async gravar(tx, e) {
    await tabelaTravada(tx, e.id);
    const outras = await tx.consultar<Linha>(
      'SELECT edicao, vigencia_inicio, vigencia_fim FROM versao_tabela_preco WHERE tabela_preco_id = ?',
      [e.id],
    );
    exigirValido(
      validarEdicaoTabela(
        e.dados,
        outras.map((o) => ({
          edicao: tx_(o['edicao']),
          inicio: dia(o['vigencia_inicio']) ?? '',
          fim: dia(o['vigencia_fim']),
        })),
      ),
    );
    return { id: await incluirEdicao(tx, e.id, e.dados) };
  },
  alvo: (_e, r) => ({ tabela: 'versao_tabela_preco', id: r.id }),
});

const opEncerrarEdicao = definirOperacao({
  nome: 'preco.encerrar-edicao-da-tabela',
  tabelas: ['versao_tabela_preco'],
  entrada: z.object({ id, edicaoId: id, dados: esquemaEncerrarVigenciaComercial }),
  async gravar(tx, e) {
    await tabelaTravada(tx, e.id);
    const v = await travar(
      tx,
      'SELECT id, vigencia_inicio, vigencia_fim FROM versao_tabela_preco WHERE id = ? AND tabela_preco_id = ?',
      [e.edicaoId, e.id],
      'A edição',
    );
    exigirFimMenor(v, e.dados.fim);
    await tx.alterar('versao_tabela_preco', e.edicaoId, e.dados.versao, { vigencia_fim: e.dados.fim });
    return { id: e.edicaoId };
  },
  alvo: (e) => ({ tabela: 'versao_tabela_preco', id: e.edicaoId }),
});

// ── Item faturável próprio ──────────────────────────────────────────────────────────────────────────

async function colunasDoItem(
  tx: TxOperacao,
  d: Omit<z.output<typeof esquemaIncluirItemFaturavel>, 'codigo' | 'tipoItem'>,
  antes: Linha | null,
) {
  exigirValido(validarItemFaturavel(d));
  if (
    !(await tx.uma('SELECT id FROM grupo_faturamento WHERE id = ? AND (ativo = TRUE OR id = ?)', [
      d.grupoId,
      n(antes?.['grupo_faturamento_id']),
    ]))
  )
    throw recusa('grupo-inexistente', 'O grupo de faturamento não existe ou está inativo.', {
      campos: ['grupoId'],
    });
  const f = await tx.uma<Linha>('SELECT fuso_horario FROM estabelecimento WHERE id = ?', [estDe(tx)]);
  const ativo = d.situacao === 'ativo';
  return {
    descricao: d.descricao,
    descricao_resumida: d.descricaoResumida,
    grupo_faturamento_id: d.grupoId,
    sexo_permitido: d.sexo,
    idade_minima: d.idadeMinima,
    idade_maxima: d.idadeMaxima,
    quantidade_maxima: d.quantidadeMaxima,
    numero_auxiliares: d.numeroAuxiliares,
    porte_anestesico: d.porteAnestesico,
    exige_autorizacao: d.exigeAutorizacao,
    situacao: d.situacao,
    inativado_em: ativo
      ? null
      : (dia(antes?.['inativado_em']) ?? relogioNoFuso(tx_(f?.['fuso_horario']) || FUSO_PADRAO).hoje),
    motivo_inativacao: ativo ? null : d.motivoInativacao,
  };
}

const opIncluirItem = definirOperacao({
  nome: 'preco.incluir-item-faturavel',
  tabelas: ['item_faturavel'],
  entrada: esquemaIncluirItemFaturavel,
  async gravar(tx, e) {
    if (await tx.uma('SELECT id FROM item_faturavel WHERE codigo = ?', [e.codigo]))
      throw recusa('codigo-repetido', 'Já existe um item com este código.', { campos: ['codigo'] });
    const { codigo, tipoItem, ...d } = e;
    return {
      id: await tx.incluir('item_faturavel', {
        codigo,
        tipo_item: tipoItem,
        ...(await colunasDoItem(tx, d, null)),
      }),
    };
  },
  alvo: (_e, r) => ({ tabela: 'item_faturavel', id: r.id }),
});

const opAlterarItem = definirOperacao({
  nome: 'preco.alterar-item-faturavel',
  tabelas: ['item_faturavel'],
  entrada: z.object({ id, dados: esquemaAlterarItemFaturavel }),
  async gravar(tx, e) {
    const antes = await travar(
      tx,
      'SELECT id, grupo_faturamento_id, inativado_em FROM item_faturavel WHERE id = ? AND excluido_em IS NULL',
      [e.id],
      'O item',
    );
    const { versao, ...d } = e.dados;
    await tx.alterar('item_faturavel', e.id, versao, await colunasDoItem(tx, d, antes));
    return { id: e.id };
  },
  alvo: (e) => ({ tabela: 'item_faturavel', id: e.id }),
});

// ── Preço do item na tabela ─────────────────────────────────────────────────────────────────────────

const colunasDoPreco = (v: ValoresPrecoItem) => ({
  valor_honorario: v.honorario,
  valor_custo_operacional: v.custoOperacional,
  valor_filme: v.filme,
  valor_anestesia: v.anestesia,
  valor_outros: v.outros,
  valor_total: totalDoPrecoItem(v),
});
const incluirVigencia = (tx: TxOperacao, preco: number, inicio: string, v: ValoresPrecoItem, quando: Date) =>
  tx.incluir('preco_procedimento_valor', {
    preco_procedimento_id: preco,
    operacao: 'inclusao',
    ocorrido_em: quando,
    usuario_id: tx.contexto.usuario,
    vigencia_inicio: inicio,
    ...colunasDoPreco(v),
  });
const precoTravado = async (tx: TxOperacao, tabela: number, preco: number) => {
  await tabelaTravada(tx, tabela);
  return travar(
    tx,
    `SELECT id, versao, item_faturavel_id, modelo_valor, ativo FROM preco_procedimento
      WHERE id = ? AND tabela_preco_id = ? AND excluido_em IS NULL`,
    [preco, tabela],
    'O preço',
  );
};
/** A vigência retirada de circulação pela linha de exclusão; recusa quando algum item de conta já saiu por ela. */
async function retirarVigencia(
  tx: TxOperacao,
  tabela: number,
  p: Linha,
  valor: Linha,
  inicio: string,
  quando: Date,
): Promise<void> {
  const proxima = await tx.uma<Linha>(
    `SELECT MIN(x.vigencia_inicio) AS i FROM preco_procedimento_valor x
      WHERE x.preco_procedimento_id = ? AND x.vigencia_inicio > ? AND ${VALOR_VALIDO}`,
    [p['id'], inicio],
  );
  const usado = await tx.uma(
    `SELECT 1 AS um FROM conta_hospitalar_item ci JOIN conta_hospitalar ch ON ch.id = ci.conta_hospitalar_id
       JOIN tabela_preco t ON t.id = ?
      WHERE ci.item_faturavel_id = ? AND ci.realizado_em >= ? AND (? IS NULL OR ci.realizado_em < ?)
        AND ci.excluido_em IS NULL AND ci.situacao <> 'estornado' AND ci.tipo_valorizacao = 'tabela'
        AND ch.estabelecimento_id = ? AND (t.fonte_pagadora_id IS NULL OR t.fonte_pagadora_id = ch.fonte_pagadora_id)
      LIMIT 1`,
    [tabela, p['item_faturavel_id'], inicio, dia(proxima?.['i']), dia(proxima?.['i']), estDe(tx)],
  );
  if (usado)
    throw recusa(
      'vigencia-usada',
      'Este preço já foi usado em conta de paciente. Cadastre um preço novo com outra data de início.',
      { campos: ['inicio'] },
    );
  await tx.incluir('preco_procedimento_valor', {
    preco_procedimento_id: n(p['id']),
    operacao: 'exclusao',
    dados: jsonDe(valor),
    ocorrido_em: quando,
    usuario_id: tx.contexto.usuario,
    vigencia_inicio: inicio,
  });
}
const vigenciaNaData = (tx: TxOperacao, preco: number, inicio: string) =>
  tx.uma<Linha>(
    `SELECT x.* FROM preco_procedimento_valor x
      WHERE x.preco_procedimento_id = ? AND x.vigencia_inicio = ? AND ${VALOR_VALIDO} ORDER BY x.id DESC LIMIT 1`,
    [preco, inicio],
  );

const opIncluirPreco = definirOperacao({
  nome: 'preco.incluir-preco-do-item',
  tabelas: ['preco_procedimento', 'preco_procedimento_valor'],
  entrada: z.object({ id, dados: esquemaIncluirPrecoItem }),
  async gravar(tx, e) {
    await tabelaTravada(tx, e.id);
    exigirValido(validarPrecoItem(e.dados));
    const item = await tx.uma<Linha>(
      "SELECT id FROM item_faturavel WHERE codigo = ? AND situacao = 'ativo' AND excluido_em IS NULL",
      [e.dados.codigoItem],
    );
    if (!item)
      throw recusa(
        'item-inexistente',
        'Não há item faturável ativo com este código. Cadastre o item antes.',
        {
          campos: ['codigoItem'],
        },
      );
    if (
      await tx.uma('SELECT id FROM preco_procedimento WHERE tabela_preco_id = ? AND item_faturavel_id = ?', [
        e.id,
        item['id'],
      ])
    )
      throw recusa('item-ja-na-tabela', 'O item já está nesta tabela. Use "Novo preço" na linha dele.', {
        campos: ['codigoItem'],
      });
    const s = await tx.uma<Linha>(
      'SELECT COALESCE(MAX(sequencia), 0) + 1 AS s FROM preco_procedimento WHERE tabela_preco_id = ?',
      [e.id],
    );
    const novo = await tx.incluir('preco_procedimento', {
      tabela_preco_id: e.id,
      sequencia: n(s?.['s']),
      item_faturavel_id: n(item['id']),
      modelo_valor: 'valor',
    });
    await incluirVigencia(tx, novo, e.dados.inicio, e.dados.valores, new Date());
    return { id: novo };
  },
  alvo: (_e, r) => ({ tabela: 'preco_procedimento', id: r.id }),
});

const opVigenciaPreco = definirOperacao({
  nome: 'preco.registrar-preco-do-item',
  tabelas: ['preco_procedimento_valor'],
  entrada: z.object({ id, precoId: id, dados: esquemaVigenciaPrecoItem }),
  async gravar(tx, e) {
    const p = await precoTravado(tx, e.id, e.precoId);
    if (tx_(p['modelo_valor']) !== 'valor')
      throw recusa(
        'modelo-indice',
        'Este item é cobrado por índice ou porte: o valor sai do contrato do convênio.',
      );
    exigirValido(validarPrecoItem(e.dados));
    const agora = new Date();
    const ja = await vigenciaNaData(tx, e.precoId, e.dados.inicio);
    if (ja) await retirarVigencia(tx, e.id, p, ja, e.dados.inicio, agora);
    // O instante da linha nova vem depois do da exclusão (a unicidade é por item, início e instante).
    await incluirVigencia(tx, e.precoId, e.dados.inicio, e.dados.valores, new Date(agora.getTime() + 1));
    return { id: e.precoId };
  },
  alvo: (e) => ({ tabela: 'preco_procedimento', id: e.precoId }),
});

const opRetirarVigencia = definirOperacao({
  nome: 'preco.retirar-preco-do-item',
  tabelas: ['preco_procedimento_valor'],
  entrada: z.object({ id, precoId: id, dados: esquemaRetirarVigenciaPreco }),
  async gravar(tx, e) {
    const p = await precoTravado(tx, e.id, e.precoId);
    const v = await vigenciaNaData(tx, e.precoId, e.dados.inicio);
    if (!v) throw inexistente('O preço desta data');
    await retirarVigencia(tx, e.id, p, v, e.dados.inicio, new Date());
    return { id: e.precoId };
  },
  alvo: (e) => ({ tabela: 'preco_procedimento', id: e.precoId }),
  trilha: (e) => ({ motivo: e.dados.motivo }),
});

const opSituacaoPreco = definirOperacao({
  nome: 'preco.situacao-do-item-na-tabela',
  tabelas: ['preco_procedimento'],
  entrada: z.object({ id, precoId: id, dados: esquemaSituacaoPrecoItem }),
  async gravar(tx, e) {
    await precoTravado(tx, e.id, e.precoId);
    await tx.alterar('preco_procedimento', e.precoId, e.dados.versao, { ativo: e.dados.ativo });
    return { id: e.precoId };
  },
  alvo: (e) => ({ tabela: 'preco_procedimento', id: e.precoId }),
});

export const OPERACOES_COMERCIAIS = {
  'contrato.incluir': opIncluirContrato,
  'contrato.alterar': opAlterarContrato,
  'contrato.encerrar': opEncerrarContrato,
  'contrato.tabela.incluir': opIncluirTabelaDoContrato,
  'contrato.tabela.encerrar': opEncerrarTabelaDoContrato,
  'plano.cobertura': opCoberturaDoPlano,
  'tabela.incluir': opIncluirTabela,
  'tabela.alterar': opAlterarTabela,
  'tabela.edicao.incluir': opIncluirEdicao,
  'tabela.edicao.encerrar': opEncerrarEdicao,
  'item.incluir': opIncluirItem,
  'item.alterar': opAlterarItem,
  'preco.incluir': opIncluirPreco,
  'preco.vigencia': opVigenciaPreco,
  'preco.retirar': opRetirarVigencia,
  'preco.situacao': opSituacaoPreco,
} as const;
export type NomeOperacaoComercial = keyof typeof OPERACOES_COMERCIAIS;

// ── Leituras ────────────────────────────────────────────────────────────────────────────────────────

export async function acordosDoConvenio(
  l: Leitor,
  est: number,
  fonte: number,
): Promise<AcordosDoConvenio | null> {
  const f = await l.uma(
    `SELECT f.id FROM fonte_pagadora f JOIN fonte_pagadora_estabelecimento fe ON fe.fonte_pagadora_id = f.id
        AND fe.estabelecimento_id = ? AND fe.excluido_em IS NULL WHERE f.id = ? AND f.excluido_em IS NULL`,
    [est, fonte],
  );
  if (!f) return null;
  const contratos = await l.consultar<Linha>(
    `SELECT * FROM contrato_fonte_pagadora WHERE fonte_pagadora_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL
      ORDER BY vigencia_inicio DESC, id DESC`,
    [fonte, est],
    { teto: 500 },
  );
  const doContrato = await l.consultar<Linha>(
    `SELECT v.*, t.codigo, t.descricao FROM contrato_tabela_vigencia v
       JOIN contrato_fonte_pagadora k ON k.id = v.contrato_fonte_pagadora_id JOIN tabela_preco t ON t.id = v.tabela_preco_id
      WHERE k.fonte_pagadora_id = ? AND k.estabelecimento_id = ? AND k.excluido_em IS NULL
      ORDER BY v.tipo_item, v.vigencia_inicio DESC`,
    [fonte, est],
    { teto: 5_000 },
  );
  const planos = await l.consultar<Linha>(
    'SELECT * FROM plano_fonte_pagadora WHERE fonte_pagadora_id = ? AND excluido_em IS NULL ORDER BY descricao, id',
    [fonte],
    { teto: 2_000 },
  );
  const tabelas = await l.consultar<Linha>(
    `SELECT id, codigo, descricao, fonte_pagadora_id FROM tabela_preco
      WHERE excluido_em IS NULL AND (estabelecimento_id = ? OR estabelecimento_id IS NULL)
        AND ((situacao = 'ativa' AND (fonte_pagadora_id = ? OR fonte_pagadora_id IS NULL))
             OR id IN (SELECT tabela_preco_id FROM plano_fonte_pagadora
                        WHERE fonte_pagadora_id = ? AND tabela_preco_id IS NOT NULL)
             OR id IN (SELECT pe.tabela_preco_id FROM plano_fonte_pagadora_estabelecimento pe
                         JOIN plano_fonte_pagadora p ON p.id = pe.plano_fonte_pagadora_id
                        WHERE p.fonte_pagadora_id = ? AND pe.estabelecimento_id = ? AND pe.excluido_em IS NULL
                          AND pe.tabela_preco_id IS NOT NULL))
      ORDER BY fonte_pagadora_id IS NULL, descricao, id`,
    [est, fonte, fonte, fonte, est],
    { teto: 2_000 },
  );
  // A tabela do plano neste hospital: a escolhida por ele; sem ela, a padrão da rede (se for da rede ou dele).
  const escolhidas = await l.consultar<Linha>(
    `SELECT pe.plano_fonte_pagadora_id, pe.tabela_preco_id FROM plano_fonte_pagadora_estabelecimento pe
       JOIN plano_fonte_pagadora p ON p.id = pe.plano_fonte_pagadora_id
      WHERE p.fonte_pagadora_id = ? AND pe.estabelecimento_id = ? AND pe.excluido_em IS NULL
        AND pe.tabela_preco_id IS NOT NULL ORDER BY pe.vigencia_inicio DESC, pe.id DESC`,
    [fonte, est],
    { teto: 5_000 },
  );
  const tabelaNoHospital = (p: Linha) =>
    nn(escolhidas.find((x) => n(x['plano_fonte_pagadora_id']) === n(p['id']))?.['tabela_preco_id']) ??
    (tabelas.some((t) => n(t['id']) === n(p['tabela_preco_id'])) ? n(p['tabela_preco_id']) : null);
  const acom = await l.consultar<Linha>(
    'SELECT id, descricao FROM categoria_acomodacao ORDER BY descricao, id',
    [],
    { teto: 500 },
  );
  return {
    contratos: contratos.map((k) => ({
      id: n(k['id']),
      versao: n(k['versao']),
      numero: tx_(k['numero']),
      descricao: tx_(k['descricao']),
      planoId: nn(k['plano_fonte_pagadora_id']),
      codigoPrestador: txn(k['codigo_prestador_na_fonte']),
      inicio: dia(k['vigencia_inicio']) ?? '',
      fim: dia(k['vigencia_fim']),
      situacao: tx_(k['situacao']) as AcordosDoConvenio['contratos'][number]['situacao'],
      prazoRetornoDias: nn(k['prazo_retorno_dias']),
      prazoApresentacaoDias: nn(k['prazo_apresentacao_dias']),
      prazoPagamentoDias: nn(k['prazo_pagamento_dias']),
      diaCorteFaturamento: nn(k['dia_corte_faturamento']),
      exigeGuia: sim(k['exige_guia']),
      exigeValidadeCarteira: sim(k['exige_validade_carteira']),
      cobraInsumos: sim(k['cobra_insumos']),
      faturaPelaDataAlta: sim(k['fatura_pela_data_alta']),
      abateDevolucao: sim(k['abate_devolucao']),
      exigeAuditoriaInterna: sim(k['exige_auditoria_interna']),
      issRetidoPelaFonte: sim(k['iss_retido_pela_fonte']),
      percentualIss: nn(k['percentual_iss']),
      percentualIr: nn(k['percentual_ir']),
      percentualCustoFinanceiro: nn(k['percentual_custo_financeiro']),
      observacao: txn(k['observacao']),
      tabelas: doContrato
        .filter((v) => n(v['contrato_fonte_pagadora_id']) === n(k['id']))
        .map((v) => ({
          id: n(v['id']),
          versao: n(v['versao']),
          tipoItem: tx_(v['tipo_item']),
          tabelaId: n(v['tabela_preco_id']),
          tabela: `${tx_(v['codigo'])} — ${tx_(v['descricao'])}`,
          inicio: dia(v['vigencia_inicio']) ?? '',
          fim: dia(v['vigencia_fim']),
        })),
    })),
    planos: planos.map((p) => ({
      id: n(p['id']),
      versao: n(p['versao']),
      codigo: tx_(p['codigo']),
      descricao: tx_(p['descricao']),
      registroAns: txn(p['registro_ans']),
      tabelaId: tabelaNoHospital(p),
      acomodacaoId: nn(p['categoria_acomodacao_id']),
      coparticipacao: sim(p['coparticipacao']),
      permiteAmbulatorio: sim(p['permite_ambulatorio']),
      permiteUrgencia: sim(p['permite_urgencia']),
      permiteInternacao: sim(p['permite_internacao']),
      permiteExterno: sim(p['permite_externo']),
      permiteDomiciliar: sim(p['permite_domiciliar']),
      pagaAcompanhante: sim(p['paga_acompanhante']),
      exigeSenha: sim(p['exige_senha']),
      validaNumeroGuia: sim(p['valida_numero_guia']),
      validadeIndeterminada: sim(p['validade_indeterminada']),
      situacao: tx_(p['situacao']) as AcordosDoConvenio['planos'][number]['situacao'],
      observacao: txn(p['observacao']),
    })),
    tabelas: tabelas.map((t) => ({
      id: n(t['id']),
      nome: `${tx_(t['codigo'])} — ${tx_(t['descricao'])}`,
      doConvenio: nn(t['fonte_pagadora_id']) === fonte,
    })),
    acomodacoes: acom.map((a) => ({ id: n(a['id']), nome: tx_(a['descricao']) })),
  };
}

/** Tabelas do hospital e da rede com as edições; `escopo`: só os convênios da sessão (null: todos). */
export async function tabelasDoCadastro(
  l: Leitor,
  est: number,
  escopo: readonly number[] | null,
): Promise<TabelasCadastro> {
  const noEscopo = (c: number | null) => escopo === null || c === null || escopo.includes(c);
  const ts = await l.consultar<Linha>(
    `SELECT t.*, f.nome AS convenio,
            (SELECT COUNT(*) FROM preco_procedimento p WHERE p.tabela_preco_id = t.id AND p.excluido_em IS NULL) AS itens
       FROM tabela_preco t LEFT JOIN fonte_pagadora f ON f.id = t.fonte_pagadora_id
      WHERE (t.estabelecimento_id = ? OR t.estabelecimento_id IS NULL) AND t.excluido_em IS NULL
      ORDER BY t.situacao = 'inativa', t.descricao, t.id`,
    [est],
    { teto: 5_000 },
  );
  const eds = await l.consultar<Linha>(
    `SELECT v.id, v.versao, v.tabela_preco_id, v.edicao, v.vigencia_inicio, v.vigencia_fim FROM versao_tabela_preco v
       JOIN tabela_preco t ON t.id = v.tabela_preco_id
      WHERE (t.estabelecimento_id = ? OR t.estabelecimento_id IS NULL) AND t.excluido_em IS NULL
      ORDER BY v.vigencia_inicio DESC`,
    [est],
    { teto: 20_000 },
  );
  const convs = await l.consultar<Linha>(
    `SELECT f.id, f.nome FROM fonte_pagadora f JOIN fonte_pagadora_estabelecimento fe ON fe.fonte_pagadora_id = f.id
        AND fe.estabelecimento_id = ? AND fe.excluido_em IS NULL WHERE f.excluido_em IS NULL ORDER BY f.nome, f.id`,
    [est],
    { teto: 5_000 },
  );
  const grupos = await l.consultar<Linha>(
    'SELECT id, descricao, tipo_grupo FROM grupo_faturamento WHERE ativo = TRUE ORDER BY descricao, id',
    [],
    { teto: 1_000 },
  );
  return {
    tabelas: ts
      .filter((t) => noEscopo(nn(t['fonte_pagadora_id'])))
      .map((t) => ({
        id: n(t['id']),
        versao: n(t['versao']),
        codigo: tx_(t['codigo']),
        descricao: tx_(t['descricao']),
        tipoItem: tx_(t['tipo_item']) as TabelasCadastro['tabelas'][number]['tipoItem'],
        referencia: tx_(t['referencia']) as TabelasCadastro['tabelas'][number]['referencia'],
        codigoTabelaTiss: txn(t['codigo_tabela_tiss']),
        convenioId: nn(t['fonte_pagadora_id']),
        convenio: txn(t['convenio']),
        situacao: tx_(t['situacao']) as TabelasCadastro['tabelas'][number]['situacao'],
        observacao: txn(t['observacao']),
        daRede: nn(t['estabelecimento_id']) === null,
        itens: n(t['itens']),
        edicoes: eds
          .filter((v) => n(v['tabela_preco_id']) === n(t['id']))
          .map((v) => ({
            id: n(v['id']),
            versao: n(v['versao']),
            edicao: tx_(v['edicao']),
            inicio: dia(v['vigencia_inicio']) ?? '',
            fim: dia(v['vigencia_fim']),
          })),
      })),
    convenios: convs
      .filter((c) => noEscopo(n(c['id'])))
      .map((c) => ({ id: n(c['id']), nome: tx_(c['nome']) })),
    grupos: grupos.map((g) => ({ id: n(g['id']), nome: tx_(g['descricao']), tipo: tx_(g['tipo_grupo']) })),
  };
}

/** O convênio dono da tabela (undefined: a tabela não existe para o estabelecimento). */
export async function donoDaTabela(
  l: Leitor,
  est: number,
  tabela: number,
): Promise<number | null | undefined> {
  const t = await l.uma<Linha>(
    `SELECT fonte_pagadora_id FROM tabela_preco WHERE id = ? AND excluido_em IS NULL
        AND (estabelecimento_id = ? OR estabelecimento_id IS NULL)`,
    [tabela, est],
  );
  return t ? nn(t['fonte_pagadora_id']) : undefined;
}

interface PaginaPedida {
  readonly busca: string;
  readonly pagina: number;
  readonly porPagina: number;
}
/** Pelo código (começo) ou por parte do nome. */
const filtroItem = (busca: string) => {
  const b = busca.trim().replace(/[%_\\]/g, '');
  return b
    ? { sql: ' AND (i.codigo LIKE ? OR i.descricao LIKE ?)', p: [`${b}%`, `%${b}%`] }
    : { sql: '', p: [] };
};

export async function itensFaturaveis(l: Leitor, f: PaginaPedida): Promise<PaginaItensFaturaveis> {
  const w = filtroItem(f.busca);
  const total = await l.uma<Linha>(
    `SELECT COUNT(*) AS t FROM item_faturavel i WHERE i.excluido_em IS NULL${w.sql}`,
    w.p,
  );
  const ls = await l.consultar<Linha>(
    `SELECT i.*, g.descricao AS grupo FROM item_faturavel i JOIN grupo_faturamento g ON g.id = i.grupo_faturamento_id
      WHERE i.excluido_em IS NULL${w.sql} ORDER BY i.descricao, i.id LIMIT ? OFFSET ?`,
    [...w.p, f.porPagina, f.pagina * f.porPagina],
  );
  return {
    total: n(total?.['t']),
    itens: ls.map((i) => ({
      id: n(i['id']),
      versao: n(i['versao']),
      codigo: tx_(i['codigo']),
      tipoItem: tx_(i['tipo_item']),
      descricao: tx_(i['descricao']),
      descricaoResumida: txn(i['descricao_resumida']),
      grupoId: n(i['grupo_faturamento_id']),
      grupo: tx_(i['grupo']),
      sexo: tx_(i['sexo_permitido']) as PaginaItensFaturaveis['itens'][number]['sexo'],
      idadeMinima: nn(i['idade_minima']),
      idadeMaxima: nn(i['idade_maxima']),
      quantidadeMaxima: nn(i['quantidade_maxima']),
      numeroAuxiliares: n(i['numero_auxiliares']),
      porteAnestesico: nn(i['porte_anestesico']),
      exigeAutorizacao: sim(i['exige_autorizacao']),
      situacao: tx_(i['situacao']) as PaginaItensFaturaveis['itens'][number]['situacao'],
      motivoInativacao: txn(i['motivo_inativacao']),
    })),
  };
}

export async function precosDaTabela(
  l: Leitor,
  tabela: number,
  f: PaginaPedida,
): Promise<PaginaPrecosTabela> {
  const w = filtroItem(f.busca);
  const de = `FROM preco_procedimento p JOIN item_faturavel i ON i.id = p.item_faturavel_id
              WHERE p.tabela_preco_id = ? AND p.excluido_em IS NULL${w.sql}`;
  const total = await l.uma<Linha>(`SELECT COUNT(*) AS t ${de}`, [tabela, ...w.p]);
  const ls = await l.consultar<Linha>(
    `SELECT p.id, p.versao, p.item_faturavel_id, p.modelo_valor, p.ativo, i.codigo, i.descricao, i.tipo_item ${de}
      ORDER BY i.descricao, p.id LIMIT ? OFFSET ?`,
    [tabela, ...w.p, f.porPagina, f.pagina * f.porPagina],
  );
  const vs = ls.length
    ? await l.consultar<Linha>(
        `SELECT x.* FROM preco_procedimento_valor x WHERE x.preco_procedimento_id IN (${ls.map(() => '?').join(', ')})
            AND ${VALOR_VALIDO} ORDER BY x.vigencia_inicio DESC, x.id DESC`,
        ls.map((p) => p['id']),
        { teto: 20_000 },
      )
    : [];
  return {
    total: n(total?.['t']),
    itens: ls.map((p) => ({
      id: n(p['id']),
      versao: n(p['versao']),
      itemId: n(p['item_faturavel_id']),
      codigo: tx_(p['codigo']),
      descricao: tx_(p['descricao']),
      tipoItem: tx_(p['tipo_item']),
      porIndice: tx_(p['modelo_valor']) !== 'valor',
      ativo: sim(p['ativo']),
      vigencias: vs
        .filter((v) => n(v['preco_procedimento_id']) === n(p['id']))
        .map((v) => {
          const valores = {
            honorario: n(v['valor_honorario']),
            custoOperacional: n(v['valor_custo_operacional']),
            filme: n(v['valor_filme']),
            anestesia: n(v['valor_anestesia']),
            outros: n(v['valor_outros']),
          };
          return {
            inicio: dia(v['vigencia_inicio']) ?? '',
            valores,
            total: v['valor_total'] === null ? totalDoPrecoItem(valores) : n(v['valor_total']),
          };
        }),
    })),
  };
}
