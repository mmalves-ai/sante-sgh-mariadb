// Acomodação e leito no banco próprio (Cadastros › Estrutura), pelo Executor (trilha, saída e idempotência na mesma
// transação). A acomodação nasce no bloco e na unidade de internação, com a categoria (que traz o tipo do padrão TISS)
// e o centro de custo opcional; o leito nasce ativo e livre, com a data de ativação de hoje no fuso do hospital.
// Inativar guarda a data e tira o leito das listas; leito ocupado ou reservado não é inativado, e a acomodação só com
// todos os leitos inativos. Nada é apagado.
import {
  esquemaAlterarAcomodacao,
  esquemaAlterarLeito,
  esquemaIncluirAcomodacao,
  esquemaIncluirLeito,
  esquemaSituacaoAcomodacao,
  esquemaSituacaoLeito,
} from '@sgh/contratos';
import { definirOperacao, erroConflitoVersao, recusa, type TxOperacao } from '@sgh/nucleo';
import { FUSO_PADRAO, relogioNoFuso } from '../exames/relogio.js';

const num = (v: unknown): number => Number(v);
const bool = (v: unknown): boolean => v === true || num(v) === 1;
/** O banco guarda a faixa etária em dias (a mesma conversão dos atributos do tipo de acomodação). */
const dias = (anos: number | null | undefined): number | null => (anos == null ? null : anos * 365);
/** A faixa etária gravada, em anos completos, como a tela a mostra. */
export const anosDaFaixa = (d: unknown): number | null => (d == null ? null : Math.floor(num(d) / 365));
/** A faixa etária da acomodação `a`: máximo de zero dias vindo da migração é campo sem preencher, não limite. */
export const IDADES_ACOMODACAO_SQL = `a.idade_minima_dias,
            IF(a.origem = 'migracao' AND a.idade_maxima_dias = 0, NULL, a.idade_maxima_dias) AS idade_maxima_dias`;
/** O sexo da acomodação no vocabulário do leito. */
const SEXO_DO_LEITO: Readonly<Record<string, string>> = { feminino: 'feminino', masculino: 'masculino' };
const sexoDoLeito = (daAcomodacao: unknown): string => SEXO_DO_LEITO[String(daAcomodacao)] ?? 'qualquer';

interface ChaveAcomodacao {
  readonly bloco: string;
  readonly unidade: number;
  readonly acomodacao: string;
}

const est = (tx: TxOperacao): number => tx.contexto.estabelecimento!;

/** Hoje no fuso do hospital (a data de ativação e a de desativação do leito são dias civis de lá). */
async function hojeNoHospital(tx: TxOperacao): Promise<string> {
  const e = await tx.uma('SELECT fuso_horario FROM estabelecimento WHERE id = ?', [est(tx)]);
  return relogioNoFuso(String(e?.['fuso_horario'] ?? '') || FUSO_PADRAO).hoje;
}

/** Item escolhido numa lista: tem de existir ativo no estabelecimento (ou no cliente, quando a tabela é dele). */
async function conferirAtivo(
  tx: TxOperacao,
  tabela: 'unidade_internacao' | 'centro_custo' | 'categoria_acomodacao',
  id: number,
  codigo: string,
  mensagem: string,
  campo: string,
): Promise<void> {
  const doCliente = tabela === 'categoria_acomodacao';
  const r = await tx.uma(
    `SELECT id FROM ${tabela} WHERE id = ? AND ativo${doCliente ? '' : ' AND estabelecimento_id = ? AND excluido_em IS NULL'}`,
    doCliente ? [id] : [id, est(tx)],
  );
  if (!r) throw recusa(codigo, mensagem, { campos: [campo] });
}
const conferirCentro = (tx: TxOperacao, id: number) =>
  conferirAtivo(
    tx,
    'centro_custo',
    id,
    'centro-custo-inexistente',
    'Centro de custo inexistente ou inativo.',
    'centroCusto',
  );
const conferirCategoria = (tx: TxOperacao, id: number) =>
  conferirAtivo(
    tx,
    'categoria_acomodacao',
    id,
    'tipo-inexistente',
    'Tipo de acomodação inexistente ou inativo.',
    'tipo',
  );

/** A acomodação travada para a gravação (a unidade e o código a identificam; o bloco confere). */
async function acomodacaoTravada(tx: TxOperacao, e: ChaveAcomodacao) {
  const [a] = await tx.consultarParaAtualizar(
    `SELECT a.id, a.versao, a.ativo, a.sexo_permitido, a.bloco_internacao_id,
            ${IDADES_ACOMODACAO_SQL}
       FROM acomodacao a JOIN bloco_internacao b ON b.id = a.bloco_internacao_id
      WHERE a.estabelecimento_id = ? AND a.unidade_internacao_id = ? AND a.codigo = ? AND b.codigo = ?
        AND a.excluido_em IS NULL`,
    [est(tx), e.unidade, e.acomodacao, e.bloco],
  );
  if (!a) throw recusa('acomodacao-inexistente', 'Acomodação inexistente no bloco.');
  return a;
}

async function leitoTravado(tx: TxOperacao, id: number) {
  const [l] = await tx.consultarParaAtualizar(
    `SELECT l.id, l.versao, l.ativo, l.data_ativacao, a.ativo AS acomodacao_ativa
       FROM leito_hospitalar l JOIN acomodacao a ON a.id = l.acomodacao_id
      WHERE l.id = ? AND l.estabelecimento_id = ? AND l.excluido_em IS NULL`,
    [id, est(tx)],
  );
  if (!l) throw recusa('leito-inexistente', 'Leito inexistente.');
  return l;
}

/** A versão lida pela tela ainda é a do banco (antes de qualquer outra recusa: a tela pode estar velha). */
function conferirVersao(linha: Record<string, unknown>, versao: string): number {
  const v = num(linha['versao']);
  if (String(v) !== versao) throw erroConflitoVersao(['versao']);
  return v;
}

async function situacaoBase(tx: TxOperacao, base: 'livre' | 'inativo'): Promise<number> {
  const s = await tx.uma(
    'SELECT id FROM situacao_leito WHERE situacao_base = ? AND ativo ORDER BY ordem_exibicao, id LIMIT 1',
    [base],
  );
  if (!s)
    throw recusa(
      'situacao-leito-ausente',
      `A situação de leito "${base}" não está cadastrada: confira as tabelas auxiliares da internação.`,
    );
  return num(s['id']);
}

const evento = (id: number) => [{ tipo: 'organizacao.leito.alterado', carga: { id } }];

const incluirAcomodacao = definirOperacao({
  nome: 'organizacao.incluir_acomodacao',
  tabelas: ['acomodacao'],
  entrada: esquemaIncluirAcomodacao,
  acao: 'inclusao',
  async gravar(tx, e) {
    // O bloco travado põe em fila duas inclusões do mesmo código no bloco.
    const [b] = await tx.consultarParaAtualizar(
      'SELECT id FROM bloco_internacao WHERE estabelecimento_id = ? AND codigo = ? AND ativo AND excluido_em IS NULL',
      [est(tx), e.bloco],
    );
    if (!b) throw recusa('bloco-inexistente', 'Bloco inexistente ou inativo.');
    await conferirAtivo(
      tx,
      'unidade_internacao',
      e.unidade,
      'unidade-inexistente',
      'Unidade de internação inexistente ou inativa.',
      'unidade',
    );
    await conferirCategoria(tx, e.tipo);
    if (e.centroCusto != null) await conferirCentro(tx, e.centroCusto);
    // A internação acha o leito pelo bloco, pela acomodação e pelo leito: o código não repete no bloco nem na unidade.
    const ja = await tx.uma(
      'SELECT id FROM acomodacao WHERE estabelecimento_id = ? AND codigo = ? AND (bloco_internacao_id = ? OR unidade_internacao_id = ?)',
      [est(tx), e.acomodacao, b['id'], e.unidade],
    );
    if (ja)
      throw recusa(
        'acomodacao-existente',
        'Já existe uma acomodação com este código no bloco ou na unidade.',
        {
          campos: ['acomodacao'],
        },
      );
    const id = await tx.incluir('acomodacao', {
      estabelecimento_id: est(tx),
      bloco_internacao_id: num(b['id']),
      unidade_internacao_id: e.unidade,
      categoria_acomodacao_id: e.tipo,
      codigo: e.acomodacao,
      nome: e.nome,
      andar: e.andar,
      quantidade_leitos: e.leitos,
      sexo_permitido: e.sexo,
      centro_custo_id: e.centroCusto ?? null,
      abrangencia_cobertura: e.cobertura,
      idade_minima_dias: dias(e.idadeMinima),
      idade_maxima_dias: dias(e.idadeMaxima),
    });
    return { id };
  },
  alvo: (_e, r) => ({ tabela: 'acomodacao', id: r.id }),
  eventos: (_e, r) => evento(r.id),
});

const alterarAcomodacao = definirOperacao({
  nome: 'organizacao.alterar_acomodacao',
  tabelas: ['acomodacao', 'leito_hospitalar'],
  entrada: esquemaAlterarAcomodacao,
  acao: 'alteracao',
  async gravar(tx, e) {
    const a = await acomodacaoTravada(tx, e);
    const versao = conferirVersao(a, e.versao);
    if (e.tipo !== undefined) await conferirCategoria(tx, e.tipo);
    if (e.centroCusto != null) await conferirCentro(tx, e.centroCusto);
    const minima = e.idadeMinima === undefined ? a['idade_minima_dias'] : dias(e.idadeMinima);
    const maxima = e.idadeMaxima === undefined ? a['idade_maxima_dias'] : dias(e.idadeMaxima);
    if (minima != null && maxima != null && num(maxima) < num(minima))
      throw recusa('idade-invertida', 'A idade máxima é menor que a idade mínima.', {
        campos: ['idadeMaxima'],
      });
    const valores = {
      ...(e.nome !== undefined ? { nome: e.nome } : {}),
      ...(e.leitos !== undefined ? { quantidade_leitos: e.leitos } : {}),
      ...(e.andar !== undefined ? { andar: e.andar } : {}),
      ...(e.sexo !== undefined ? { sexo_permitido: e.sexo } : {}),
      ...(e.tipo !== undefined ? { categoria_acomodacao_id: e.tipo } : {}),
      ...(e.cobertura !== undefined ? { abrangencia_cobertura: e.cobertura } : {}),
      ...(e.centroCusto !== undefined ? { centro_custo_id: e.centroCusto } : {}),
      ...(e.idadeMinima !== undefined ? { idade_minima_dias: dias(e.idadeMinima) } : {}),
      ...(e.idadeMaxima !== undefined ? { idade_maxima_dias: dias(e.idadeMaxima) } : {}),
    };
    if (Object.keys(valores).length) await tx.alterar('acomodacao', num(a['id']), versao, valores);
    // A internação confere o sexo do leito: o leito que seguia a acomodação continua seguindo; o que tem sexo próprio
    // (definido no mapa de leitos) fica como está.
    const antes = sexoDoLeito(a['sexo_permitido']);
    if (e.sexo !== undefined && sexoDoLeito(e.sexo) !== antes)
      for (const l of await tx.consultarParaAtualizar(
        `SELECT id, versao FROM leito_hospitalar
          WHERE acomodacao_id = ? AND sexo_permitido = ? AND excluido_em IS NULL ORDER BY id`,
        [a['id'], antes],
      ))
        await tx.alterar('leito_hospitalar', num(l['id']), num(l['versao']), {
          sexo_permitido: sexoDoLeito(e.sexo),
        });
    return { id: num(a['id']) };
  },
  alvo: (_e, r) => ({ tabela: 'acomodacao', id: r.id }),
  eventos: (_e, r) => evento(r.id),
});

const situacaoAcomodacao = (inativar: boolean) =>
  definirOperacao({
    nome: inativar ? 'organizacao.inativar_acomodacao' : 'organizacao.reativar_acomodacao',
    tabelas: ['acomodacao'],
    entrada: esquemaSituacaoAcomodacao,
    acao: 'alteracao',
    async gravar(tx, e) {
      const a = await acomodacaoTravada(tx, e);
      const versao = conferirVersao(a, e.versao);
      if (bool(a['ativo']) !== inativar)
        throw recusa(
          inativar ? 'ja-inativa' : 'ja-ativa',
          `A acomodação já está ${inativar ? 'inativa' : 'ativa'}.`,
        );
      if (
        inativar &&
        (await tx.uma(
          'SELECT id FROM leito_hospitalar WHERE acomodacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1',
          [a['id']],
        ))
      )
        throw recusa('acomodacao-com-leitos', 'A acomodação tem leitos ativos: inative-os antes.');
      if (!inativar) {
        // Como na inclusão: não há acomodação ativa em bloco ou unidade inativos (o bloco travado espera a inativação).
        const [b] = await tx.consultarParaAtualizar(
          'SELECT id FROM bloco_internacao WHERE id = ? AND ativo AND excluido_em IS NULL',
          [a['bloco_internacao_id']],
        );
        if (!b) throw recusa('bloco-inativo', 'O bloco está inativo: reative-o antes.');
        await conferirAtivo(
          tx,
          'unidade_internacao',
          e.unidade,
          'unidade-inativa',
          'A unidade de internação está inativa: reative-a antes.',
          'unidade',
        );
      }
      await tx.alterar('acomodacao', num(a['id']), versao, { ativo: !inativar });
      return { id: num(a['id']) };
    },
    alvo: (_e, r) => ({ tabela: 'acomodacao', id: r.id }),
    eventos: (_e, r) => evento(r.id),
  });

const incluirLeito = definirOperacao({
  nome: 'organizacao.incluir_leito',
  tabelas: ['leito_hospitalar'],
  entrada: esquemaIncluirLeito,
  acao: 'inclusao',
  async gravar(tx, e) {
    const a = await acomodacaoTravada(tx, e);
    if (!bool(a['ativo'])) throw recusa('acomodacao-inativa', 'A acomodação está inativa: reative-a antes.');
    const ja = await tx.uma('SELECT id FROM leito_hospitalar WHERE acomodacao_id = ? AND codigo = ?', [
      a['id'],
      e.leito,
    ]);
    if (ja) throw recusa('leito-existente', 'Já existe este leito na acomodação.', { campos: ['leito'] });
    const id = await tx.incluir('leito_hospitalar', {
      estabelecimento_id: est(tx),
      unidade_internacao_id: e.unidade,
      bloco_internacao_id: num(a['bloco_internacao_id']),
      acomodacao_id: num(a['id']),
      codigo: e.leito,
      andar: e.andar,
      ramal: e.ramal === undefined ? null : String(e.ramal),
      sexo_permitido: sexoDoLeito(a['sexo_permitido']),
      situacao_leito_id: await situacaoBase(tx, 'livre'),
      data_ativacao: await hojeNoHospital(tx),
    });
    return { id };
  },
  alvo: (_e, r) => ({ tabela: 'leito_hospitalar', id: r.id }),
  eventos: (_e, r) => evento(r.id),
});

const alterarLeito = definirOperacao({
  nome: 'organizacao.alterar_leito',
  tabelas: ['leito_hospitalar'],
  entrada: esquemaAlterarLeito,
  acao: 'alteracao',
  async gravar(tx, e) {
    const l = await leitoTravado(tx, e.id);
    const versao = conferirVersao(l, e.versao);
    const valores = {
      ...(e.ramal !== undefined ? { ramal: e.ramal === null ? null : String(e.ramal) } : {}),
      ...(e.andar !== undefined ? { andar: e.andar } : {}),
    };
    if (Object.keys(valores).length) await tx.alterar('leito_hospitalar', e.id, versao, valores);
    return { id: e.id };
  },
  alvo: (_e, r) => ({ tabela: 'leito_hospitalar', id: r.id }),
  eventos: (_e, r) => evento(r.id),
});

const situacaoLeito = (inativar: boolean) =>
  definirOperacao({
    nome: inativar ? 'organizacao.inativar_leito' : 'organizacao.reativar_leito',
    tabelas: ['leito_hospitalar'],
    entrada: esquemaSituacaoLeito,
    acao: 'alteracao',
    async gravar(tx, e) {
      const l = await leitoTravado(tx, e.id);
      const versao = conferirVersao(l, e.versao);
      if (bool(l['ativo']) !== inativar)
        throw recusa(
          inativar ? 'ja-inativo' : 'ja-ativo',
          `O leito já está ${inativar ? 'inativo' : 'ativo'}.`,
        );
      if (!inativar) {
        if (!bool(l['acomodacao_ativa']))
          throw recusa('acomodacao-inativa', 'A acomodação está inativa: reative-a antes.');
        // Volta com a situação do período ainda aberto (limpeza, bloqueio); sem período, livre.
        const p = await tx.uma(
          'SELECT situacao_leito_id FROM periodo_situacao_leito WHERE leito_hospitalar_id = ? AND data_hora_fim IS NULL',
          [e.id],
        );
        await tx.alterar('leito_hospitalar', e.id, versao, {
          ativo: true,
          data_desativacao: null,
          situacao_leito_id: p ? num(p['situacao_leito_id']) : await situacaoBase(tx, 'livre'),
        });
        return { id: e.id };
      }
      if (
        await tx.uma(
          `SELECT id FROM ocupacao_leito WHERE leito_hospitalar_id = ? AND data_hora_fim IS NULL
              AND excluido_em IS NULL LIMIT 1`,
          [e.id],
        )
      )
        throw recusa(
          'leito-ocupado',
          'Leito ocupado não é inativado: dê alta ou transfira o paciente antes.',
        );
      if (await tx.uma('SELECT id FROM reserva_leito WHERE leito_reservado_vigente = ? LIMIT 1', [e.id]))
        throw recusa('leito-reservado', 'Leito reservado não é inativado: cancele a reserva antes.');
      await tx.alterar('leito_hospitalar', e.id, versao, {
        ativo: false,
        data_desativacao: await hojeNoHospital(tx),
        situacao_leito_id: await situacaoBase(tx, 'inativo'),
      });
      return { id: e.id };
    },
    alvo: (_e, r) => ({ tabela: 'leito_hospitalar', id: r.id }),
    eventos: (_e, r) => evento(r.id),
  });

/** Receitas de acomodação e leito ligadas no banco próprio (o mapa OPERACOES da fonte própria as soma). */
export const OPERACOES_LEITOS_PROPRIA = {
  'organizacao.incluirAcomodacao': incluirAcomodacao,
  'organizacao.alterarAcomodacao': alterarAcomodacao,
  'organizacao.inativarAcomodacao': situacaoAcomodacao(true),
  'organizacao.reativarAcomodacao': situacaoAcomodacao(false),
  'organizacao.incluirLeito': incluirLeito,
  'organizacao.alterarLeito': alterarLeito,
  'organizacao.inativarLeito': situacaoLeito(true),
  'organizacao.reativarLeito': situacaoLeito(false),
} as const;

export const NOMES_OPERACOES_LEITOS_PROPRIA = Object.keys(OPERACOES_LEITOS_PROPRIA);
