// Leitura da regra 1 da farmácia (M41) sobre o banco do cliente: as unidades atendidas por local e as prescrições
// liberadas aqui, para o alerta ao ligar a dispensação e a entrega. A mesma leitura serve à tela de funcionalidades
// (apps/api, módulo config) e ao comando `liberacao:ligar-tudo` (tools/instalacao). Só leitura; a decisão é do domínio
// (motivoLigarRegraFarmacia, @sgh/dominio-config).
import { CHAVE_PRESCRICAO_ONDA2, DIAS_PRESCRICAO_EM_USO } from '@sgh/contratos';
import type { Leitor } from '@sgh/nucleo';

/** As formas que a regra do domínio recebe (a infraestrutura não importa o domínio). */
export interface LeituraFarmacia {
  readonly atendidas: readonly {
    readonly local: number;
    readonly unidade: string;
    readonly dispensacoes: number;
  }[];
  readonly prescricoes: readonly { readonly unidade: string; readonly n: number }[];
}
export interface ChavePrescricao {
  readonly escopo: string;
  readonly valor: string;
  readonly ligada: boolean | null;
}

const TETO_CHAVES = 5000;

/** Primeiro dia do mês anterior ao de `agora` (a janela das unidades atendidas: o mês e o anterior). */
export function inicioMesAnterior(agora: Date): Date {
  return new Date(agora.getFullYear(), agora.getMonth() - 1, 1);
}

/**
 * Leitura da regra 1 da farmácia sobre o modelo próprio, no estabelecimento dado (a unidade é o código do setor
 * funcional, o mesmo valor da chave de liberação por setor):
 *   - unidades atendidas por local: as dispensações não canceladas do mês e do anterior (local_estoque_id ×
 *     setor_funcional_id), mais os setores roteados ao mesmo local por local_estoque_setor (vigente), contados com ao
 *     menos uma dispensação: setor ligado a um local que dispensa também precisa da prescrição em uso (falha fechada);
 *   - prescrições gravadas aqui (origem "sistema", não a migrada) e liberadas nos últimos DIAS_PRESCRICAO_EM_USO dias,
 *     por setor;
 *   - as chaves da prescrição eletrônica (CHAVE_PRESCRICAO_ONDA2) do estabelecimento.
 * Melhoria: o setor roteado ao local entra mesmo sem dispensação na janela (antes só a dispensação contava).
 */
export async function lerRegraFarmacia(
  l: Leitor,
  estabelecimento: number,
  agora: Date,
): Promise<{ leitura: LeituraFarmacia; chaves: ChavePrescricao[] }> {
  const desde = inicioMesAnterior(agora);
  const dispensadas = await l.consultar(
    `SELECT d.local_estoque_id AS local, s.codigo AS unidade, COUNT(*) AS n
       FROM dispensacao d JOIN setor_funcional s ON s.id = d.setor_funcional_id
      WHERE d.estabelecimento_id = ? AND d.excluido_em IS NULL AND d.situacao <> 'cancelada' AND d.dispensado_em >= ?
      GROUP BY d.local_estoque_id, s.codigo`,
    [estabelecimento, desde],
    { teto: 20_000 },
  );
  const roteadas = await l.consultar(
    `SELECT ls.local_estoque_id AS local, s.codigo AS unidade
       FROM local_estoque_setor ls
       JOIN local_estoque le ON le.id = ls.local_estoque_id
       JOIN setor_funcional s ON s.id = ls.setor_funcional_id
      WHERE le.estabelecimento_id = ? AND le.excluido_em IS NULL AND ls.excluido_em IS NULL AND s.excluido_em IS NULL
        AND (ls.vigencia_inicio IS NULL OR ls.vigencia_inicio <= ?) AND (ls.vigencia_fim IS NULL OR ls.vigencia_fim >= ?)
        AND ls.local_estoque_id IN (
          SELECT d.local_estoque_id FROM dispensacao d
           WHERE d.estabelecimento_id = ? AND d.excluido_em IS NULL AND d.situacao <> 'cancelada' AND d.dispensado_em >= ?)`,
    [estabelecimento, agora, agora, estabelecimento, desde],
    { teto: 20_000 },
  );
  const porPar = new Map<string, { local: number; unidade: string; dispensacoes: number }>();
  for (const r of dispensadas) {
    const a = {
      local: Number(r['local']),
      unidade: String(r['unidade']).trim(),
      dispensacoes: Number(r['n']),
    };
    porPar.set(`${a.local}|${a.unidade}`, a);
  }
  for (const r of roteadas) {
    const k = `${Number(r['local'])}|${String(r['unidade']).trim()}`;
    if (!porPar.has(k))
      porPar.set(k, { local: Number(r['local']), unidade: String(r['unidade']).trim(), dispensacoes: 1 });
  }
  const limite = new Date(agora.getTime() - DIAS_PRESCRICAO_EM_USO * 86_400_000);
  const prescricoes = await l.consultar(
    `SELECT s.codigo AS unidade, COUNT(*) AS n
       FROM prescricao p JOIN setor_funcional s ON s.id = p.setor_funcional_id
      WHERE p.estabelecimento_id = ? AND p.excluido_em IS NULL AND p.origem = 'sistema'
        AND p.situacao NOT IN ('rascunho', 'cancelada') AND p.liberada_em IS NOT NULL AND p.liberada_em >= ?
      GROUP BY s.codigo`,
    [estabelecimento, limite],
    { teto: 20_000 },
  );
  const chaves = await l.consultar(
    'SELECT escopo, valor, ligada FROM liberacao_chave WHERE estabelecimento_id = ? AND chave = ?',
    [estabelecimento, CHAVE_PRESCRICAO_ONDA2],
    { teto: TETO_CHAVES },
  );
  return {
    leitura: {
      atendidas: [...porPar.values()],
      prescricoes: prescricoes.map((r) => ({ unidade: String(r['unidade']).trim(), n: Number(r['n']) })),
    },
    chaves: chaves.map((r) => ({
      escopo: String(r['escopo']),
      valor: String(r['valor']),
      ligada: r['ligada'] === null ? null : Boolean(Number(r['ligada'])),
    })),
  };
}
