// P10 (08-SGO L113, F7): o pedido público de credenciamento de quem ainda não é da rede (rota sem sessão). Além das
// regras do pedido do portal (documento com dígito, conselho completo, CNES, e-mail), o pedido só aceita o que a
// operadora oferece no catálogo lido no servidor: o tipo de prestador (da mesma natureza da pessoa), o conselho, a UF e
// as especialidades (sem repetição, até o teto, do mesmo conselho do pedido quando a especialidade tem conselho). A
// pessoa física pede ao menos uma especialidade. Nada é presumido: o que falta volta como problema.
import {
  type PedidoWebPrestadorEntrada,
  type ProblemaPortalPrestador,
  problemasDoPedidoWeb,
} from './portal-prestador-pedidos.js';

export const MAX_ESPECIALIDADES_CREDENCIAMENTO = 5;

/** A natureza de pessoa que o tipo de prestador aceita, no vocabulário do domínio (o mesmo de `pessoa` do pedido). */
export type NaturezaTipoPrestador = 'fisica' | 'juridica' | 'qualquer';

/**
 * O valor gravado em tipo_prestador_rede.natureza_pessoa ('pessoa_fisica', 'pessoa_juridica' ou 'qualquer', pela CHECK
 * do banco) traduzido para o domínio. A porta traduz na leitura; valor fora dos três é erro (nada é presumido).
 */
export function naturezaDoTipoPrestador(valorGravado: string): NaturezaTipoPrestador {
  switch (valorGravado) {
    case 'pessoa_fisica':
      return 'fisica';
    case 'pessoa_juridica':
      return 'juridica';
    case 'qualquer':
      return 'qualquer';
    default:
      throw new Error('Natureza de pessoa do tipo de prestador desconhecida.');
  }
}

export interface ApoioCredenciamento {
  readonly tiposPrestador: readonly {
    readonly id: number;
    readonly descricao: string;
    /** Já no vocabulário do domínio (a porta traduz o valor gravado com `naturezaDoTipoPrestador`). */
    readonly natureza: NaturezaTipoPrestador;
  }[];
  readonly conselhos: readonly {
    readonly id: number;
    readonly sigla: string;
    readonly descricao: string;
    readonly porUf: boolean;
  }[];
  readonly ufs: readonly { readonly id: number; readonly sigla: string }[];
  readonly especialidades: readonly {
    readonly id: number;
    readonly descricao: string;
    readonly conselho: number | null;
  }[];
}

export type CredenciamentoPublicoEntrada = Omit<PedidoWebPrestadorEntrada, 'tipo' | 'prestador'> & {
  readonly tipoPrestador: number | null;
  readonly especialidades: readonly number[];
};

/** A conferência do pedido público contra o catálogo oferecido (a mesma na tela e no servidor). */
export function problemasDoCredenciamentoPublico(
  p: CredenciamentoPublicoEntrada,
  apoio: ApoioCredenciamento,
): ProblemaPortalPrestador[] {
  const r = problemasDoPedidoWeb({ ...p, tipo: 'credenciamento', prestador: null });
  const tipo = apoio.tiposPrestador.find((x) => x.id === p.tipoPrestador);
  if (p.tipoPrestador === null) r.push({ codigo: 'tipo-prestador-obrigatorio', campo: 'tipoPrestador' });
  else if (!tipo) r.push({ codigo: 'tipo-prestador-invalido', campo: 'tipoPrestador' });
  else if (tipo.natureza !== 'qualquer' && tipo.natureza !== p.pessoa)
    r.push({ codigo: 'tipo-prestador-de-outra-natureza', campo: 'tipoPrestador' });
  const c = p.conselho;
  const conselho = c.classe === null ? undefined : apoio.conselhos.find((x) => x.id === c.classe);
  if (c.classe !== null && !conselho) r.push({ codigo: 'conselho-invalido', campo: 'conselho' });
  if (c.uf !== null && !apoio.ufs.some((x) => x.id === c.uf))
    r.push({ codigo: 'uf-invalida', campo: 'conselho' });
  if (c.numero !== null && !/^[A-Za-z0-9./-]{1,20}$/.test(c.numero.trim()))
    r.push({ codigo: 'numero-conselho-invalido', campo: 'conselho' });
  const esp = p.especialidades;
  if (p.pessoa === 'fisica' && esp.length === 0)
    r.push({ codigo: 'especialidade-obrigatoria', campo: 'especialidades' });
  if (esp.length > MAX_ESPECIALIDADES_CREDENCIAMENTO)
    r.push({ codigo: 'especialidades-demais', campo: 'especialidades' });
  if (new Set(esp).size !== esp.length) r.push({ codigo: 'especialidade-repetida', campo: 'especialidades' });
  for (const id of new Set(esp)) {
    const e = apoio.especialidades.find((x) => x.id === id);
    if (!e) r.push({ codigo: 'especialidade-invalida', campo: 'especialidades' });
    else if (e.conselho !== null && c.classe !== null && e.conselho !== c.classe)
      r.push({ codigo: 'especialidade-de-outro-conselho', campo: 'especialidades' });
  }
  return r;
}
