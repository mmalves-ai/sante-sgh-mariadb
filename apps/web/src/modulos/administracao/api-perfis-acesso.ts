// Perfis de acesso (criar, renomear, escolher as ações, inativar) e o profissional da conta. A senha vai só com o
// pedido (reautenticação) e nunca é guardada.
import { tokenCsrf } from '../../api.js';
import { erroDaResposta } from '../../casca/erros/problem-details.js';

const A = '/api/administracao/acesso';

export interface PerfilAcesso {
  readonly id: number;
  readonly versao: number;
  readonly codigo: string;
  readonly nome: string;
  readonly descricao: string | null;
  readonly ativo: boolean;
  readonly administracao: boolean;
  readonly deTodos: boolean;
  readonly usuarios: number;
  readonly acoes: number;
  readonly podeAlterar: boolean;
}
export interface PainelPerfisAcesso {
  readonly perfis: PerfilAcesso[];
  readonly modulos: { modulo: string; total: number }[];
  readonly podeParaTodos: boolean;
}
export interface AcaoDePerfil {
  readonly codigo: string;
  readonly descricao: string;
  /** Quem abriu a tela tem esta ação (só essas se incluem num perfil). */
  readonly tenho: boolean;
}
export interface DetalhePerfilAcesso extends Omit<PerfilAcesso, 'acoes' | 'podeAlterar'> {
  readonly acoes: string[];
  readonly foraDoAlcance: string[];
}
export interface ProfissionalDaConta {
  readonly disponivel: boolean;
  readonly atual: { id: number; nome: string; registro: string | null; desde: string } | null;
}
export interface CandidatoProfissional {
  readonly id: number;
  readonly nome: string;
  readonly registro: string | null;
  readonly login: string | null;
}

function chaveIdempotencia(): string {
  try {
    return `web-${crypto.randomUUID()}`;
  } catch {
    return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  }
}

async function ler<T>(url: string): Promise<T> {
  const r = await fetch(url, { headers: { accept: 'application/json' } });
  if (!r.ok) throw await erroDaResposta(r);
  return (await r.json()) as T;
}

async function gravar<T>(url: string, corpo: unknown): Promise<T> {
  const r = await fetch(url, {
    method: 'POST',
    headers: {
      accept: 'application/json',
      'content-type': 'application/json',
      'x-csrf': tokenCsrf(),
      'idempotency-key': chaveIdempotencia(),
    },
    body: JSON.stringify(corpo),
  });
  if (!r.ok) throw await erroDaResposta(r);
  return (await r.json()) as T;
}

export const lerPerfisAcesso = () => ler<PainelPerfisAcesso>(`${A}/perfis-acesso`);
export const lerPerfilAcesso = (id: number) => ler<DetalhePerfilAcesso>(`${A}/perfis-acesso/${id}`);
export const lerAcoesDoModulo = (modulo: string) =>
  ler<AcaoDePerfil[]>(`${A}/perfis-acesso/acoes?${new URLSearchParams({ modulo })}`);
export const criarPerfilAcesso = (corpo: Record<string, unknown>) =>
  gravar<{ id: number }>(`${A}/perfis-acesso`, corpo);
export const alterarPerfilAcesso = (id: number, corpo: Record<string, unknown>) =>
  gravar<{ id: number }>(`${A}/perfis-acesso/${id}`, corpo);
export const situacaoPerfilAcesso = (id: number, corpo: Record<string, unknown>) =>
  gravar<{ id: number }>(`${A}/perfis-acesso/${id}/situacao`, corpo);

const conta = (login: string) => `${A}/usuarios/${encodeURIComponent(login)}/profissional`;
export const lerProfissionalDaConta = (login: string) => ler<ProfissionalDaConta>(conta(login));
export const buscarProfissionais = (login: string, busca: string) =>
  ler<CandidatoProfissional[]>(`${conta(login)}/candidatos?${new URLSearchParams({ busca })}`);
export const ligarProfissional = (
  login: string,
  profissional: number,
  senha: string,
  pessoaConferida = false,
) => gravar(conta(login), { profissional, senha, ...(pessoaConferida ? { pessoaConferida } : {}) });
export const encerrarProfissional = (login: string, motivo: string, senha: string) =>
  gravar(`${conta(login)}/encerrar`, { motivo, senha });
