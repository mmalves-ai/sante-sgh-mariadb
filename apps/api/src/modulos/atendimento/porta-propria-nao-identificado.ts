// Paciente não identificado da emergência (ficha do M20, regra 9) sobre o banco do cliente. A marca fica no próprio
// cadastro temporário: o motivo da ausência de documento com o código da emergência e, na justificativa, as
// características para a identificação. Identificar é escolher o cadastro da pessoa: a marca sai do cadastro
// temporário e o par entra aberto na fila de duplicidades, com as características na justificativa; é por ela que a
// unificação dos dois cadastros segue. O cadastro de paciente é um só para todos os estabelecimentos do cliente.
import { EVENTOS_AUDITAVEIS } from '@sgh/contratos';
import { type Leitor, type Linha, recusa, restricaoUnicaViolada, type TxOperacao } from '@sgh/nucleo';

export const CODIGO_MOTIVO_NAO_IDENTIFICADO = 'nao_identificado';
export const TABELAS_NAO_IDENTIFICADO = [
  'motivo_ausencia_documento_paciente',
  'paciente',
  'suspeita_duplicidade',
] as const;

interface LinhaPaciente extends Linha {
  id: unknown;
  versao: unknown;
  situacao: unknown;
  motivo: unknown;
  caracteristicas: unknown;
}

async function motivo(tx: TxOperacao): Promise<number> {
  const ler = () =>
    tx.uma<{ id: unknown }>('SELECT id FROM motivo_ausencia_documento_paciente WHERE codigo = ?', [
      CODIGO_MOTIVO_NAO_IDENTIFICADO,
    ]);
  const ja = await ler();
  if (ja) return Number(ja.id);
  try {
    return await tx.incluir('motivo_ausencia_documento_paciente', {
      codigo: CODIGO_MOTIVO_NAO_IDENTIFICADO,
      descricao: 'Paciente não identificado na emergência',
      exige_justificativa: true,
    });
  } catch (e) {
    // Outra marca simultânea criou o motivo antes: vale o dela.
    if (!restricaoUnicaViolada(e)) throw e;
    const [x] = await tx.consultarParaAtualizar<{ id: unknown }>(
      'SELECT id FROM motivo_ausencia_documento_paciente WHERE codigo = ?',
      [CODIGO_MOTIVO_NAO_IDENTIFICADO],
      { teto: 1 },
    );
    if (!x) throw e;
    return Number(x.id);
  }
}

async function travarPaciente(tx: TxOperacao, id: number): Promise<LinhaPaciente> {
  const [x] = await tx.consultarParaAtualizar<LinhaPaciente>(
    `SELECT id, versao, situacao, motivo_ausencia_documento_paciente_id AS motivo,
            justificativa_ausencia_documento AS caracteristicas
       FROM paciente WHERE id = ? AND excluido_em IS NULL`,
    [id],
    { teto: 1 },
  );
  if (!x) throw recusa('registro-inexistente', 'O cadastro do paciente não existe mais.');
  if (x.situacao === 'unificado')
    throw recusa('paciente-unificado', 'Este cadastro foi unificado em outro: use o cadastro que ficou.');
  return x;
}

export async function marcarNaoIdentificado(
  tx: TxOperacao,
  r: { paciente: number; caracteristicas: string },
): Promise<void> {
  const m = await motivo(tx);
  const p = await travarPaciente(tx, r.paciente);
  if (Number(p.motivo) === m)
    throw recusa('ja-marcado', 'O cadastro já está marcado como paciente não identificado.');
  await tx.alterar('paciente', r.paciente, Number(p.versao), {
    motivo_ausencia_documento_paciente_id: m,
    justificativa_ausencia_documento: r.caracteristicas,
  });
}

/** Tamanho da justificativa no par (o mesmo das características no cadastro temporário). */
const LIMITE_JUSTIFICATIVA = 200;

/**
 * As características guardadas no par, sempre inteiras: o cadastro temporário deixa de tê-las na identificação. O
 * rótulo só entra quando cabe junto.
 */
export function justificativaDaIdentificacao(caracteristicas: string): string {
  const comRotulo = `Identificado na emergência: ${caracteristicas}`;
  return comRotulo.length <= LIMITE_JUSTIFICATIVA ? comRotulo : caracteristicas;
}

export async function identificarPaciente(
  tx: TxOperacao,
  r: { paciente: number; destino: number },
): Promise<void> {
  const m = await motivo(tx);
  // Sempre do menor para o maior id: duas identificações cruzadas não se travam uma à outra.
  const [menor, maior] = r.paciente < r.destino ? [r.paciente, r.destino] : [r.destino, r.paciente];
  const a = await travarPaciente(tx, menor);
  const b = await travarPaciente(tx, maior);
  const [temporario, destino] = r.paciente === menor ? [a, b] : [b, a];
  if (Number(temporario.motivo) !== m)
    throw recusa('nao-marcado', 'O cadastro não está marcado como paciente não identificado.');
  if (Number(destino.motivo) === m)
    throw recusa(
      'destino-nao-identificado',
      'O cadastro escolhido também é de um paciente não identificado: escolha o cadastro da pessoa.',
    );
  await tx.alterar('paciente', r.paciente, Number(temporario.versao), {
    motivo_ausencia_documento_paciente_id: null,
    justificativa_ausencia_documento: null,
  });
  const justificativa = justificativaDaIdentificacao(String(temporario.caracteristicas ?? ''));
  const [par] = await tx.consultarParaAtualizar<{ id: unknown; versao: unknown; situacao: unknown }>(
    'SELECT id, versao, situacao FROM suspeita_duplicidade WHERE primeiro_paciente_id = ? AND segundo_paciente_id = ?',
    [menor, maior],
    { teto: 1 },
  );
  if (!par)
    await tx.incluir('suspeita_duplicidade', {
      primeiro_paciente_id: menor,
      segundo_paciente_id: maior,
      escore: 100,
      detectado_em: new Date(),
      situacao: 'aberto',
      justificativa,
    });
  else
    // A identificação vale mais que a decisão antiga ("outra pessoa"): o par volta para a fila.
    await tx.alterar('suspeita_duplicidade', Number(par.id), Number(par.versao), {
      escore: 100,
      situacao: 'aberto',
      decidido_por_usuario_id: null,
      decidido_em: null,
      justificativa,
      excluido_em: null,
      excluido_por: null,
    });
}

/** Os cadastros que ainda esperam a identificação, do mais antigo para o mais novo. */
export async function lerNaoIdentificados(
  l: Leitor,
  local: (d: Date) => string,
): Promise<
  {
    paciente: number;
    prontuario: number;
    caracteristicas: string;
    marcadoEm: string;
    identificadoEm: string | null;
  }[]
> {
  const linhas = await l.consultar<{
    id: unknown;
    prontuario: unknown;
    caracteristicas: unknown;
    marcado_em: unknown;
  }>(
    `SELECT p.id, p.numero_prontuario AS prontuario, p.justificativa_ausencia_documento AS caracteristicas,
            COALESCE((SELECT MAX(t.ocorrido_em) FROM trilha_auditoria t
                       WHERE t.entidade = 'paciente' AND t.entidade_id = p.id AND t.dados_depois LIKE ?),
                     p.alterado_em, p.criado_em) AS marcado_em
       FROM paciente p
       JOIN motivo_ausencia_documento_paciente m ON m.id = p.motivo_ausencia_documento_paciente_id
      WHERE m.codigo = ? AND p.excluido_em IS NULL AND p.situacao <> 'unificado'
      ORDER BY marcado_em, p.id LIMIT 200`,
    [`%"${EVENTOS_AUDITAVEIS.atendimentoNaoIdentificado.codigo}"%`, CODIGO_MOTIVO_NAO_IDENTIFICADO],
  );
  return linhas.map((x) => ({
    paciente: Number(x.id),
    prontuario: Number(x.prontuario),
    caracteristicas: String(x.caracteristicas ?? ''),
    marcadoEm: local(x.marcado_em instanceof Date ? x.marcado_em : new Date(String(x.marcado_em))),
    identificadoEm: null,
  }));
}
