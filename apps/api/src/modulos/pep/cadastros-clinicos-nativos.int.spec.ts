// Migração 06_PEP/99zzb: o cliente novo tem um tipo de documento por categoria e as situações que o prontuário procura;
// a categoria que o hospital já tem não muda, e rodar de novo não duplica. Tudo é desfeito no fim. Sem banco: pula.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const ARQUIVO = 'db/migracoes/06_PEP/99zzb_cadastros_clinicos_nativos_tabelas.sql';
const comandos = readFileSync(resolve(import.meta.dirname, '../../../../..', ARQUIVO), 'utf8')
  .replace(/^--.*$/gm, '')
  .split(';')
  .map((x) => x.trim())
  .filter(Boolean);

describe.skipIf(process.env['SGH_NUCLEO_SEM_BANCO'] === '1')('cadastros clínicos nativos (MariaDB)', () => {
  let nucleo: NucleoProprio;
  beforeAll(() => {
    nucleo = new NucleoProprio();
  });
  afterAll(() => nucleo?.encerrar());

  it('completa só a categoria que falta e não duplica ao rodar de novo', async () => {
    const desfazer = new Error('desfazer');
    const prova = nucleo.escrever({ cliente: CLIENTE, correlacao: 'nativos-pep' }, async (e) => {
      const contar = async () =>
        (
          await e.consultar(
            'SELECT categoria, COUNT(*) AS n FROM tipo_documento_clinico GROUP BY categoria ORDER BY categoria',
          )
        ).map((x) => [String(x['categoria']), Number(x['n'])] as const);
      const antes = new Map(await contar());
      for (const c of comandos) await e.executar(c, []);
      const depois = await contar();
      expect(depois).toHaveLength(16);
      for (const [c, n] of depois) expect([c, n]).toEqual([c, antes.get(c) ?? 1]);
      const situacoes = await e.consultar(
        "SELECT DISTINCT categoria FROM situacao_documento_prontuario WHERE categoria IN ('assinado','suspenso','cancelado')",
      );
      expect(situacoes).toHaveLength(3);
      for (const c of comandos) await e.executar(c, []);
      expect(await contar()).toEqual(depois);
      throw desfazer;
    });
    await expect(prova).rejects.toBe(desfazer);
  });
});
