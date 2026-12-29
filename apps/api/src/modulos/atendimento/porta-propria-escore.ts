// Escore de deterioração e de sepse do pronto atendimento no banco próprio (escore_pronto_atendimento): grava o que o
// servidor calculou, com os sinais; o errado se estorna com motivo (nunca se apaga) e o certo aponta o estornado. As
// recusas são as mesmas da porta de memória.
import { recusa, type Leitor, type TxOperacao } from '@sgh/nucleo';
import type { EscorePaRegistrado, NovoEscorePa, OrigemEscorePa } from './tipos.js';

export const TABELA_ESCORE_PA = 'escore_pronto_atendimento';

const usuarioDe = (tx: TxOperacao): number => {
  const u = tx.contexto.usuario;
  if (u === null) throw recusa('sem-usuario', 'A gravação exige o usuário da sessão.');
  return u;
};

export async function gravarEscorePa(tx: TxOperacao, atendimento: number, r: NovoEscorePa): Promise<number> {
  if ((r.origem === 'relancamento') !== (r.substitui !== null))
    throw recusa('relancamento-invalido', 'O relançamento aponta o escore estornado que ele substitui.');
  if (r.substitui !== null) {
    const [ant] = await tx.consultarParaAtualizar(
      `SELECT e.estornado_em, (SELECT COUNT(*) FROM ${TABELA_ESCORE_PA} n WHERE n.substitui_escore_id = e.id) AS relancado
         FROM ${TABELA_ESCORE_PA} e WHERE e.id = ? AND e.atendimento_id = ?`,
      [r.substitui, atendimento],
    );
    if (!ant) throw recusa('escore-desconhecido', 'O escore substituído não é deste atendimento.');
    if (!ant['estornado_em'])
      throw recusa('escore-nao-estornado', 'Só se relança no lugar de um escore estornado (estorne antes).');
    if (Number(ant['relancado']) > 0)
      throw recusa('escore-ja-relancado', 'Este escore estornado já foi relançado.');
  }
  const s = r.sinais;
  return tx.incluir(TABELA_ESCORE_PA, {
    atendimento_id: atendimento,
    momento: r.origem,
    aferido_em: new Date(),
    aferido_por_usuario_id: usuarioDe(tx),
    frequencia_respiratoria: s.fr,
    saturacao_oxigenio: s.spo2,
    oxigenio_suplementar: s.o2,
    pressao_sistolica: s.pas,
    frequencia_cardiaca: s.fc,
    consciencia: s.consciencia,
    temperatura: s.temperatura,
    leucocitos: s.leucocitos,
    bastoes_acima_dez: s.bastoes10,
    news2: r.news2,
    news2_completo: r.news2Completo,
    qsofa: r.qsofa,
    qsofa_completo: r.qsofaCompleto,
    sirs: r.sirs,
    sirs_completo: r.sirsCompleto,
    nivel: r.nivel,
    sugere_sepse: r.sugereSepse,
    limiar_news2: r.limiarNews2,
    limiar_qsofa: r.limiarQsofa,
    substitui_escore_id: r.substitui,
    motivo_relancamento: r.motivo,
  });
}

export async function estornarEscorePa(
  tx: TxOperacao,
  atendimento: number,
  r: { id: number; motivo: string },
): Promise<number> {
  const [e] = await tx.consultarParaAtualizar(
    `SELECT id, versao, estornado_em FROM ${TABELA_ESCORE_PA} WHERE id = ? AND atendimento_id = ?`,
    [r.id, atendimento],
  );
  if (!e) throw recusa('escore-desconhecido', 'O escore não é deste atendimento.');
  if (e['estornado_em']) throw recusa('escore-ja-estornado', 'O escore já foi estornado.');
  await tx.alterar(TABELA_ESCORE_PA, r.id, Number(e['versao']), {
    estornado_em: new Date(),
    estornado_por_usuario_id: usuarioDe(tx),
    motivo_estorno: r.motivo,
  });
  return r.id;
}

const num = (v: unknown): number | null => (v === null || v === undefined ? null : Number(v));
const sim = (v: unknown): boolean => v === true || Number(v) === 1;
const txt = (v: unknown): string | null => (v === null || v === undefined ? null : String(v));

/** Os escores dos atendimentos (os estornados também, marcados), do mais novo ao mais antigo. */
export async function lerEscoresPa(
  l: Leitor,
  estabelecimento: number,
  cabecalhos: readonly string[],
  civil: (d: Date) => string,
): Promise<EscorePaRegistrado[]> {
  if (cabecalhos.length === 0) return [];
  const quando = (v: unknown) =>
    civil(v instanceof Date ? v : new Date(`${String(v).replace(' ', 'T')}Z`)).slice(0, 19);
  const linhas = await l.consultar(
    `SELECT e.*, a.numero, u.login AS aferido_por, ue.login AS estornado_por
       FROM ${TABELA_ESCORE_PA} e
       JOIN atendimento a ON a.id = e.atendimento_id
       JOIN usuario u ON u.id = e.aferido_por_usuario_id
       LEFT JOIN usuario ue ON ue.id = e.estornado_por_usuario_id
      WHERE a.estabelecimento_id = ? AND a.numero IN (${cabecalhos.map(() => '?').join(', ')})
      ORDER BY e.aferido_em DESC, e.id DESC`,
    [estabelecimento, ...cabecalhos],
    { teto: 20_000 },
  );
  return linhas.map((x) => ({
    id: Number(x['id']),
    cabecalho: String(x['numero']),
    reg: Number(x['atendimento_id']),
    origem: String(x['momento']) as OrigemEscorePa,
    sinais: {
      fr: num(x['frequencia_respiratoria']),
      spo2: num(x['saturacao_oxigenio']),
      o2: num(x['oxigenio_suplementar']),
      pas: num(x['pressao_sistolica']),
      fc: num(x['frequencia_cardiaca']),
      consciencia: txt(x['consciencia']),
      temperatura: num(x['temperatura']),
      leucocitos: num(x['leucocitos']),
      bastoes10: x['bastoes_acima_dez'] === null ? null : sim(x['bastoes_acima_dez']),
    },
    news2: Number(x['news2']),
    news2Completo: sim(x['news2_completo']),
    qsofa: Number(x['qsofa']),
    qsofaCompleto: sim(x['qsofa_completo']),
    sirs: Number(x['sirs']),
    sirsCompleto: sim(x['sirs_completo']),
    nivel: String(x['nivel']),
    sugereSepse: sim(x['sugere_sepse']),
    limiarNews2: Number(x['limiar_news2']),
    limiarQsofa: Number(x['limiar_qsofa']),
    substitui: num(x['substitui_escore_id']),
    motivo: txt(x['motivo_relancamento']),
    aferidoEm: quando(x['aferido_em']),
    usuario: String(x['aferido_por']),
    estorno: x['estornado_em']
      ? {
          motivo: txt(x['motivo_estorno']) ?? '',
          usuario: txt(x['estornado_por']) ?? '',
          em: quando(x['estornado_em']),
        }
      : null,
  }));
}
