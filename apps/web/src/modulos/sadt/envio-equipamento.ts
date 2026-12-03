// Envio do lote da bancada ao equipamento do laboratório (F3.5, 05-SADT linha 13, C3-004). Regras só de tela: quais
// interfaces aparecem no combo (ativas e que enviam lista de trabalho) e quais exames do lote seguem (os que ainda vão
// ser processados: a processar e a repetir). A regra de verdade (interface inativa, de mão única, exame sem código no
// de-para) é do domínio e volta como recusa da API.
import type { InterfaceEquipamentoLida } from '../integracoes/api-interfaces-equipamento.js';
import type { LoteDeTrabalho } from './api-lote-trabalho.js';

type InterfaceResumo = Pick<
  InterfaceEquipamentoLida,
  'id' | 'codigo' | 'descricao' | 'ativo' | 'enviaListaTrabalho' | 'equipamento'
>;

/** As interfaces que podem receber a lista de trabalho, como opções do combo (valor = id da interface). */
export function interfacesQueEnviam(lista: readonly InterfaceResumo[]): { valor: number; rotulo: string }[] {
  return lista
    .filter((i) => i.ativo && i.enviaListaTrabalho)
    .map((i) => ({
      valor: i.id,
      rotulo: i.equipamento
        ? `${i.codigo} · ${i.descricao} (${i.equipamento.descricao})`
        : `${i.codigo} · ${i.descricao}`,
    }));
}

const VAO_AO_EQUIPAMENTO = new Set(['pendente', 'repetir']);

/** Os exames do lote que vão ao equipamento: os ainda a processar e os marcados para repetir, sem repetição. */
export function examesAEnviar(itens: LoteDeTrabalho['itens']): number[] {
  return [...new Set(itens.filter((i) => VAO_AO_EQUIPAMENTO.has(i.situacao)).map((i) => i.exame))];
}

/** Nomes dos exames que ficaram fora do envio por falta de código no equipamento, para o aviso da tela. */
export function nomesSemDePara(itens: LoteDeTrabalho['itens'], semDePara: readonly number[]): string[] {
  const fora = new Set(semDePara);
  return [...new Set(itens.filter((i) => fora.has(i.exame)).map((i) => i.exameNome))];
}
