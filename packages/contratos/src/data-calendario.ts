// A data AAAA-MM-DD que existe no calendário (30/02 não existe): o contrato recusa antes de o banco recusar.
/** Data de calendário AAAA-MM-DD que existe (2026-13-45 e 2026-02-30 são recusadas no contrato). */
export function dataDeCalendario(v: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (!m) return false;
  const [a, me, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const x = new Date(Date.UTC(a, me - 1, d));
  return x.getUTCFullYear() === a && x.getUTCMonth() === me - 1 && x.getUTCDate() === d;
}
