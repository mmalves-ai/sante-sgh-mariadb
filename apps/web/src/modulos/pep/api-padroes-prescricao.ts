// Cadastro editável dos padrões da prescrição (03-PEP L107): protocolos, kits de medicamentos e de soluções e receitas
// padrão, cada um com os itens; e os favoritos do prescritor (atalhos no editor da prescrição). Rotas em
// /api/pep/prescricao/padroes/* e /api/pep/prescricao/favoritos; gravação com a versão lida e chave de idempotência.
import { esquemaDetalheItem } from '@sgh/contratos';
import { z } from 'zod';
import { tokenCsrf } from '../../api.js';
import { erroDaResposta } from '../../casca/erros/problem-details.js';
import { novaChave } from './api-registro.js';

const P = '/api/pep/prescricao';
const JSON_ACEITO = { accept: 'application/json' };

async function lerJson<T>(r: Response, esquema: z.ZodType<T>): Promise<T> {
  if (!r.ok) throw await erroDaResposta(r);
  return esquema.parse(await r.json());
}
const ler = async <T>(url: string, esquema: z.ZodType<T>, buscar: typeof fetch = fetch): Promise<T> =>
  lerJson(await buscar(url, { headers: JSON_ACEITO }), esquema);
async function enviar<T>(url: string, corpo: unknown, esquema: z.ZodType<T>, buscar: typeof fetch = fetch) {
  const r = await buscar(url, {
    method: 'POST',
    headers: {
      ...JSON_ACEITO,
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': novaChave('padroes'),
    },
    body: JSON.stringify(corpo ?? {}),
  });
  return lerJson(r, esquema);
}

const n = z.number().nullable();
const t = z.string().nullable();
const esquemaGravado = z.object({ id: z.number().int(), versao: z.number().int() });
export type Gravado = z.infer<typeof esquemaGravado>;

// S9-F: componente do item de protocolo (material, característica da dieta ou componente da solução por etapa) e os
// detalhes da migração 99zz_s8b (velocidade por etapa, escala de glicemia, condições "se necessário"). Opcionais e com
// padrão: a tela ainda não os edita, mas a lista de protocolos os recebe sem recusar.
const esquemaComponenteProtocolo = z.object({
  tipo: z.string(),
  sequencia: n,
  insumo: n,
  itemNaoPadronizado: n,
  quantidade: n,
  unidade: n,
  caracteristicaDieta: n,
  resposta: t,
  item: n.default(null), // S10-P: o item do catálogo do componente da solução
  itemNome: t.default(null), // S12-P: o nome do item do catálogo (a tela mostra o nome, não o id)
  etapa: n.optional(),
  dose: n.optional(),
  principal: z.boolean().optional(),
});
const esquemaVelocidadeProtocolo = z.object({
  etapa: z.number().int(),
  velocidade: n,
  unidadeInfusao: n,
  volumeMl: n,
  arredondar: z.boolean(),
  inicioEm: t,
  fimEm: t,
});
const esquemaFaixaGlicemiaProtocolo = z.object({
  sequencia: z.number().int(),
  glicemiaMinima: z.number(),
  glicemiaMaxima: n,
  dose: z.number(),
  unidade: n,
  via: n,
  item: n,
  itemNome: t.default(null), // S12-P: o nome do item do catálogo da faixa
  itemNaoPadronizado: n,
});
const esquemaItemProtocolo = z.object({
  sequencia: z.number().int(),
  // J-2: nulo só no item de protocolo migrado sem o tipo na origem; a tela pede o tipo ao salvar
  tipoItem: t,
  item: n,
  itemNome: t,
  descricao: t,
  dose: n,
  unidade: n,
  quantidade: n,
  frequencia: n,
  via: n,
  seNecessario: z.boolean(),
  preSelecionado: z.boolean(),
  observacao: t,
  componentes: z.array(esquemaComponenteProtocolo).default([]),
  tipoInfusao: n.default(null),
  kitSolucao: n.default(null),
  volumeTotal: n.default(null),
  unidadeVolumeTotal: n.default(null),
  velocidades: z.array(esquemaVelocidadeProtocolo).default([]),
  glicemia: z.array(esquemaFaixaGlicemiaProtocolo).default([]),
  condicoesSeNecessario: z.array(z.number().int()).default([]),
});
const esquemaProtocolo = z.object({
  id: z.number().int(),
  versao: z.number().int(),
  codigo: z.string(),
  nome: z.string(),
  todosEstabelecimentos: z.boolean(),
  indicacao: t,
  sexo: z.string(),
  idadeMin: n,
  idadeMax: n,
  pesoMin: n,
  pesoMax: n,
  vigenciaInicio: t,
  vigenciaFim: t,
  ativo: z.boolean(),
  itens: z.array(esquemaItemProtocolo),
});
export type ProtocoloPadrao = z.infer<typeof esquemaProtocolo>;
export type ItemProtocoloLido = ProtocoloPadrao['itens'][number];

// ── S10-P: detalhes do item de protocolo na tela (componentes da solução por etapa, velocidade por etapa, escala de
// glicemia, condições "se necessário", tipo de infusão, kit e volume total). O salvar manda o estado da tela inteiro:
// o que a tela tirou sai do banco (exclusão lógica, na API); o item que não é solução manda a solução vazia.
export interface ComponenteSolucaoEdicao {
  sequencia: number;
  etapa: number;
  item: number | null;
  itemNome: string;
  itemNaoPadronizado: number | null;
  dose: number | null;
  unidade: number | null;
  principal: boolean;
}
export interface VelocidadeEtapaEdicao {
  etapa: number;
  velocidade: number | null;
  unidadeInfusao: number | null;
  volumeMl: number | null;
  arredondar: boolean;
}
export interface FaixaGlicemiaEdicao {
  glicemiaMinima: number;
  glicemiaMaxima: number | null;
  dose: number;
  unidade: number | null;
  via: number | null;
  item: number | null;
  itemNome: string;
  itemNaoPadronizado: number | null;
}
export interface DetalhesItemProtocoloEdicao {
  frequencia: number | null;
  via: number | null;
  seNecessario: boolean;
  preSelecionado: boolean;
  observacao: string | null;
  tipoInfusao: number | null;
  kitSolucao: number | null;
  volumeTotal: number | null;
  unidadeVolumeTotal: number | null;
  componentesSolucao: ComponenteSolucaoEdicao[];
  velocidades: VelocidadeEtapaEdicao[];
  glicemia: FaixaGlicemiaEdicao[];
  condicoesSeNecessario: number[];
}
export const detalhesVazios = (): DetalhesItemProtocoloEdicao => ({
  frequencia: null,
  via: null,
  seNecessario: false,
  preSelecionado: true,
  observacao: null,
  tipoInfusao: null,
  kitSolucao: null,
  volumeTotal: null,
  unidadeVolumeTotal: null,
  componentesSolucao: [],
  velocidades: [],
  glicemia: [],
  condicoesSeNecessario: [],
});
/** Os detalhes do item lido, prontos para editar (só os componentes do tipo solução; o resto a API não toca). */
export function detalhesDoItemLido(i: ItemProtocoloLido): DetalhesItemProtocoloEdicao {
  return {
    frequencia: i.frequencia,
    via: i.via,
    seNecessario: i.seNecessario,
    preSelecionado: i.preSelecionado,
    observacao: i.observacao,
    tipoInfusao: i.tipoInfusao,
    kitSolucao: i.kitSolucao,
    volumeTotal: i.volumeTotal,
    unidadeVolumeTotal: i.unidadeVolumeTotal,
    componentesSolucao: i.componentes
      .filter((c) => c.tipo === 'componente_solucao')
      .map((c, k) => ({
        sequencia: c.sequencia ?? k + 1,
        etapa: c.etapa ?? 1,
        item: c.item,
        itemNome: c.itemNome ?? '',
        itemNaoPadronizado: c.itemNaoPadronizado,
        dose: c.dose ?? null,
        unidade: c.unidade,
        principal: c.principal ?? false,
      })),
    velocidades: i.velocidades.map((v) => ({
      etapa: v.etapa,
      velocidade: v.velocidade,
      unidadeInfusao: v.unidadeInfusao,
      volumeMl: v.volumeMl,
      arredondar: v.arredondar,
    })),
    glicemia: i.glicemia.map((g) => ({
      glicemiaMinima: g.glicemiaMinima,
      glicemiaMaxima: g.glicemiaMaxima,
      dose: g.dose,
      unidade: g.unidade,
      via: g.via,
      item: g.item,
      itemNome: g.itemNome ?? '',
      itemNaoPadronizado: g.itemNaoPadronizado,
    })),
    condicoesSeNecessario: [...i.condicoesSeNecessario],
  };
}
/** Campo numérico da tela: vazio (o `v-model.number` dá '') ou não finito vira nulo. */
export const numeroOuNulo = (v: unknown): number | null =>
  typeof v === 'number' && Number.isFinite(v) ? v : null;
/**
 * Os campos de detalhe do item no corpo do salvar (`POST /padroes/protocolos`, contrato da API S9-P). A solução
 * (componentes, velocidades, volume) só vai no item de solução; as condições só no item "se necessário".
 */
export function corpoDosDetalhes(tipoItem: string | null, d: DetalhesItemProtocoloEdicao) {
  const solucao = tipoItem === 'solucao';
  const volumeTotal = solucao ? numeroOuNulo(d.volumeTotal) : null;
  return {
    frequencia: d.frequencia,
    via: d.via,
    seNecessario: d.seNecessario,
    preSelecionado: d.preSelecionado,
    observacao: d.observacao,
    tipoInfusao: d.tipoInfusao,
    kitSolucao: d.kitSolucao,
    volumeTotal,
    unidadeVolumeTotal: volumeTotal === null ? null : d.unidadeVolumeTotal,
    componentesSolucao: solucao
      ? d.componentesSolucao.map((c) => ({
          sequencia: c.sequencia,
          etapa: numeroOuNulo(c.etapa) ?? 1,
          item: c.item,
          itemNaoPadronizado: c.itemNaoPadronizado,
          dose: numeroOuNulo(c.dose),
          unidade: c.unidade,
          principal: c.principal,
        }))
      : [],
    velocidades: solucao
      ? d.velocidades.map((v) => ({
          etapa: numeroOuNulo(v.etapa) ?? 1,
          velocidade: numeroOuNulo(v.velocidade),
          unidadeInfusao: v.unidadeInfusao,
          volumeMl: numeroOuNulo(v.volumeMl),
          arredondar: v.arredondar,
        }))
      : [],
    glicemia: d.glicemia.map((g) => ({
      glicemiaMinima: numeroOuNulo(g.glicemiaMinima) ?? 0,
      glicemiaMaxima: numeroOuNulo(g.glicemiaMaxima),
      dose: numeroOuNulo(g.dose) ?? 0,
      unidade: g.unidade,
      via: g.via,
      item: g.item,
      itemNaoPadronizado: g.itemNaoPadronizado,
    })),
    condicoesSeNecessario: d.seNecessario ? [...new Set(d.condicoesSeNecessario)] : [],
  };
}

const esquemaItemKit = z.object({
  sequencia: z.number().int(),
  item: n,
  itemNome: t,
  papel: z.string(),
  quantidade: z.number(),
  unidade: n,
  via: n,
  frequencia: n,
  faturavel: z.boolean(),
  observacao: t,
});
const esquemaKit = z.object({
  id: z.number().int(),
  versao: z.number().int(),
  codigo: z.string(),
  nome: z.string(),
  tipoKit: z.string(),
  item: n,
  via: n,
  frequencia: n,
  doseInicial: n,
  doseFinal: n,
  velocidade: n,
  unidadeInfusao: n,
  ativo: z.boolean(),
  itens: z.array(esquemaItemKit),
});
export type KitPadrao = z.infer<typeof esquemaKit>;

const esquemaItemReceita = z.object({
  sequencia: z.number().int(),
  item: n,
  itemNome: t,
  descricaoLivre: t,
  dose: n,
  unidade: n,
  quantidade: n,
  frequencia: n,
  via: n,
  duracao: n,
  unidadeDuracao: n,
  usoContinuo: z.boolean(),
  posologia: t,
});
const esquemaReceita = z.object({
  id: z.number().int(),
  versao: z.number().int(),
  nome: z.string(),
  abrangencia: z.string(),
  propria: z.boolean(),
  especialidade: n,
  formato: z.string(),
  texto: t,
  vigenciaInicio: z.string(),
  vigenciaFim: t,
  ativo: z.boolean(),
  itens: z.array(esquemaItemReceita),
});
export type ReceitaPadrao = z.infer<typeof esquemaReceita>;

export const listarProtocolosPadrao = (b: typeof fetch = fetch) =>
  ler(`${P}/padroes/protocolos`, z.object({ protocolos: z.array(esquemaProtocolo) }), b).then(
    (r) => r.protocolos,
  );
export const listarKitsPadrao = (b: typeof fetch = fetch) =>
  ler(`${P}/padroes/kits`, z.object({ kits: z.array(esquemaKit) }), b).then((r) => r.kits);
export const listarReceitasPadrao = (b: typeof fetch = fetch) =>
  ler(`${P}/padroes/receitas`, z.object({ receitas: z.array(esquemaReceita) }), b).then((r) => r.receitas);
export const gravarProtocoloPadrao = (corpo: unknown, b: typeof fetch = fetch) =>
  enviar(`${P}/padroes/protocolos`, corpo, esquemaGravado, b);
export const gravarKitPadrao = (corpo: unknown, b: typeof fetch = fetch) =>
  enviar(`${P}/padroes/kits`, corpo, esquemaGravado, b);
export const gravarReceitaPadrao = (corpo: unknown, b: typeof fetch = fetch) =>
  enviar(`${P}/padroes/receitas`, corpo, esquemaGravado, b);

// ── Favoritos do prescritor ─────────────────────────────────────────────────────────────────────
const esquemaFavorito = z.object({
  id: z.number().int(),
  tipo: z.enum(['item_prescritivel', 'protocolo_prescricao', 'kit_prescricao']),
  alvo: z.number().int(),
  rotulo: z.string(),
  ordem: z.number().int().nullable(),
});
export type FavoritoPrescritor = z.infer<typeof esquemaFavorito>;
export const listarFavoritos = (b: typeof fetch = fetch) =>
  ler(`${P}/favoritos`, z.object({ favoritos: z.array(esquemaFavorito) }), b).then((r) => r.favoritos);
export const marcarFavorito = (
  f: { tipo: FavoritoPrescritor['tipo']; alvo: number; rotulo?: string },
  b: typeof fetch = fetch,
) => enviar(`${P}/favoritos`, f, z.object({ id: z.number().int() }), b);
export const desmarcarFavorito = (id: number, b: typeof fetch = fetch) =>
  enviar(`${P}/favoritos/${id}/desmarcar`, {}, z.object({ id: z.number().int() }), b);

// ── Aplicação do kit no editor da prescrição ────────────────────────────────────────────────────
const esquemaAplicacaoKit = z.object({
  kit: z.number().int(),
  nome: z.string(),
  tipoKit: z.string(),
  forma: z.enum(['solucao', 'itens']),
  problema: z.string().nullable(),
  mensagem: z.string().nullable(),
  revisar: z.array(z.number().int()),
  linhas: z.array(
    z.object({
      sequencia: z.number().int(),
      papel: z.string(),
      produto: z.number().int(),
      produtoNome: z.string().nullable(),
      dose: z.number(),
      unidade: z.string().nullable(),
      principal: z.boolean(),
    }),
  ),
  sugestoes: z.array(esquemaDetalheItem.nullable()),
});
export type AplicacaoKit = z.infer<typeof esquemaAplicacaoKit>;
export const aplicacaoDoKit = (id: number, b: typeof fetch = fetch) =>
  ler(`${P}/padroes/kits/${id}/aplicacao`, esquemaAplicacaoKit, b);
