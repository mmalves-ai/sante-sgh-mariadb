// O que se confere ao ligar uma chave pela tela "Funcionalidades por estabelecimento" (M40 a M42 e M58-F5), lido do
// banco do cliente. O critério de uso (a prescrição eletrônica em uso para a farmácia; o critério do setor das ondas 2
// a 4) é alerta: quem liga confirma e escreve o motivo (ADR 0002). O banco em UTF-8 é pré-requisito técnico: sem ele,
// `entrada.utf8` não liga.
import { motivoLigarRegraFarmacia } from '@sgh/dominio-config';
import type { NucleoProprio } from '@sgh/nucleo';
import { lerRegraFarmacia } from '@sgh/persistencia';

export const CRITERIO_LIGAR_SETOR = Symbol('CRITERIO_LIGAR_SETOR');

export interface ContextoCriterioLigar {
  readonly rede: string;
  readonly hospital: string;
}

/** O que convém conferir antes de ligar a chave (null: nada). */
export type AvaliadorLigarSetor = (
  c: ContextoCriterioLigar,
  tipo: 'recurso' | 'operacao',
  chave: string,
) => Promise<string | null>;

export interface CriterioLigarSetor {
  /** O critério do setor das ondas 2, 3 e 4; sem avaliador, fora de dev/ci o alerta pede a conferência à pessoa. */
  readonly avaliar: AvaliadorLigarSetor | null;
  /** M41, regra 1: a prescrição eletrônica em uso nas unidades atendidas (alerta, em todo ambiente). */
  readonly regraFarmacia: AvaliadorLigarSetor | null;
  /** M58-F5, regra 6: o banco em UTF-8 (impede ligar `entrada.utf8`, em todo ambiente). */
  readonly regraEntradaUtf8: ((c: ContextoCriterioLigar) => Promise<string | null>) | null;
}

/** Sem banco (fonte sintética em memória): nenhuma prescrição lida, e a memória aceita qualquer caractere. */
export function criterioLigarMemoria(): CriterioLigarSetor {
  return {
    avaliar: null,
    regraFarmacia: async (_c, _tipo, chave) =>
      motivoLigarRegraFarmacia(chave, { atendidas: [], prescricoes: [] }, []),
    regraEntradaUtf8: async () => null,
  };
}

/** As conferências sobre o banco do cliente. */
export function criterioLigarProprio(
  nucleo: Pick<NucleoProprio, 'lerSomente'>,
  cliente: string,
): CriterioLigarSetor {
  const ctx = { cliente, correlacao: 'config-criterio-ligar' };
  return {
    avaliar: null,
    regraFarmacia: (c, _tipo, chave) =>
      nucleo.lerSomente(ctx, async (l) => {
        const e = await l.uma<{ id: unknown }>(
          'SELECT id FROM estabelecimento WHERE codigo = ? AND excluido_em IS NULL',
          [c.hospital],
        );
        if (!e) return motivoLigarRegraFarmacia(chave, null, []);
        const { leitura, chaves } = await lerRegraFarmacia(l, Number(e.id), new Date());
        return motivoLigarRegraFarmacia(chave, leitura, chaves);
      }),
    regraEntradaUtf8: () =>
      nucleo.lerSomente(ctx, async (l) => {
        const r = await l.uma<{ conjunto: unknown }>('SELECT @@character_set_database AS conjunto');
        return String(r?.conjunto) === 'utf8mb4'
          ? null
          : 'O banco de dados deste hospital ainda não aceita qualquer caractere (UTF-8): a TI precisa convertê-lo antes.';
      }),
  };
}
