// O administrador da plataforma dentro do banco de um cliente (ADR 0002: ele pode tudo). Quem assina as colunas de
// auditoria é a conta técnica do cliente (LOGIN_CONTA_PLATAFORMA, tipo_conta 'servico', inativa e sem senha); quem é a
// pessoa vai na trilha, em dados.ator. A API marca a requisição da sessão da plataforma (executarComoPlataforma) e a
// trilha lê a marca: nenhuma porta precisa lembrar de gravar o login real.
import { AsyncLocalStorage } from 'node:async_hooks';

/** Login reservado da conta técnica: nenhuma tela o aceita (esquemaLogin) e ela não entra no sistema. */
export const LOGIN_CONTA_PLATAFORMA = 'administrador-da-plataforma';
export const NOME_CONTA_PLATAFORMA = 'Administrador da plataforma';

export interface AtorDaPlataforma {
  /** Login do administrador com o prefixo da sessão ('plataforma:<login>'). */
  readonly login: string;
}

const contexto = new AsyncLocalStorage<AtorDaPlataforma>();

/** O administrador da plataforma que faz a requisição em curso, ou null (usuário do cliente ou processo automático). */
export function atorPlataformaAtual(): AtorDaPlataforma | null {
  return contexto.getStore() ?? null;
}

/** Roda `fn` (e tudo o que ela encadear) como requisição do administrador da plataforma. */
export function executarComoPlataforma<T>(ator: AtorDaPlataforma, fn: () => T): T {
  return contexto.run(ator, fn);
}

const objeto = (v: unknown): v is Readonly<Record<string, unknown>> =>
  typeof v === 'object' && v !== null && !Array.isArray(v);

/** Os dados da linha da trilha com o login real em dados.ator, quando a requisição é do administrador da plataforma. */
export function comAtorDaPlataforma(dadosDepois: unknown): unknown {
  const a = atorPlataformaAtual();
  if (!a) return dadosDepois;
  const base = objeto(dadosDepois) ? dadosDepois : dadosDepois == null ? {} : { valor: dadosDepois };
  const d = base['dados'];
  const dados = objeto(d) ? d : d == null ? {} : { valor: d };
  return { ...base, dados: { ...dados, ator: a.login } };
}
