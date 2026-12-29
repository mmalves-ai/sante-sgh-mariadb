// A hora do hospital nas portas próprias: o banco guarda o instante em UTC e a tela mostra a hora do fuso do cadastro do
// estabelecimento (estabelecimento.fuso_horario). A porta abre a leitura com `noFusoDoEstabelecimento` e devolve cada
// instante por `horaDoHospital`. Só para o que é gravado como instante (new Date()): coluna DATE e hora digitada, que já
// está no relógio do hospital, não passam por aqui.
import { AsyncLocalStorage } from 'node:async_hooks';
import type { Leitor } from '@sgh/nucleo';
import { FUSO_PADRAO, naHoraDoHospital } from './modulos/administracao/fuso-hospital.js';

const fusoDaLeitura = new AsyncLocalStorage<string>();

const valido = (fuso: string): string => {
  try {
    naHoraDoHospital(new Date(), fuso);
    return fuso;
  } catch {
    return FUSO_PADRAO;
  }
};

/** Roda `fn` no fuso já conhecido. */
export const comFuso = <T>(fuso: string | null | undefined, fn: () => T): T =>
  fusoDaLeitura.run(valido(fuso || FUSO_PADRAO), fn);

/** Lê o fuso do estabelecimento (pelo id ou pelo código) e roda `fn` nele. */
export async function noFusoDoEstabelecimento<T>(
  l: Pick<Leitor, 'uma'>,
  estabelecimento: number | string,
  fn: () => Promise<T>,
): Promise<T> {
  const r = await l.uma<Record<string, unknown>>(
    `SELECT fuso_horario FROM estabelecimento WHERE ${typeof estabelecimento === 'number' ? 'id' : 'codigo'} = ?`,
    [estabelecimento],
  );
  return comFuso(r?.['fuso_horario'] ? String(r['fuso_horario']) : null, fn);
}

/** O instante do banco (UTC) na hora do hospital, "AAAA-MM-DDTHH:MM:SS"; sem leitura aberta, no fuso padrão. */
export function horaDoHospital(v: unknown): string | null {
  if (v === null || v === undefined || v === '') return null;
  const d =
    v instanceof Date ? v : new Date(`${String(v).replace(' ', 'T').slice(0, 19).replace(/Z$/, '')}Z`);
  return Number.isNaN(d.getTime()) ? String(v) : naHoraDoHospital(d, fusoDaLeitura.getStore() ?? FUSO_PADRAO);
}

/** O instante (UTC) da hora do hospital ("AAAA-MM-DD[THH:MM[:SS]]"); sem leitura aberta, no fuso padrão. */
export function instanteDaHoraDoHospital(local: string): Date {
  const t = local.replace(' ', 'T');
  const alvo = Date.parse(
    `${t.length === 10 ? `${t}T00:00:00` : t.length === 16 ? `${t}:00` : t.slice(0, 19)}Z`,
  );
  const fuso = fusoDaLeitura.getStore() ?? FUSO_PADRAO;
  const local_ = (x: number) => Date.parse(`${naHoraDoHospital(new Date(x), fuso)}Z`);
  let r = alvo - (local_(alvo) - alvo);
  r += alvo - local_(r);
  return new Date(r);
}
