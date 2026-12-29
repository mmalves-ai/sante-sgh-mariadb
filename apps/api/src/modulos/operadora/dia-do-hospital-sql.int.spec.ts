// O dia do hospital nas consultas da operadora: das 21 h às 24 h de Brasília o banco (UTC) já está no dia seguinte.
import { readdirSync, readFileSync } from 'node:fs';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, describe, expect, it } from 'vitest';
import { hojeNoFuso } from '../exames/relogio.js';
import { diaNoHospital, HOJE_SQL } from './dia-do-hospital-sql.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o1';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const PASTA = import.meta.dirname;

describe('portas próprias da operadora', () => {
  it('nenhuma usa a data corrente do banco, que é a de UTC', () => {
    const comData = readdirSync(PASTA).filter(
      (f) =>
        f.endsWith('.ts') &&
        !f.includes('.spec') &&
        /CURRENT_DATE|CURDATE\(/.test(readFileSync(`${PASTA}/${f}`, 'utf8')),
    );
    expect(comData).toEqual([]);
  });
});

describe.skipIf(SEM_BANCO)('no banco do cliente', () => {
  const nucleo = SEM_BANCO ? null : new NucleoProprio();
  afterAll(() => nucleo?.encerrar());

  it('às 22 h de 31/12 o dia é 31/12; à meia-noite do hospital, 01/01; hoje é o dia do hospital', async () => {
    const r = await nucleo!.lerSomente({ cliente: CLIENTE, correlacao: 't-dia-hospital' }, (l) =>
      l.uma<Record<string, string>>(
        `SELECT DATE_FORMAT(${diaNoHospital("TIMESTAMP('2027-01-01 01:00:00')")}, '%Y-%m-%d') AS noite,
                DATE_FORMAT(${diaNoHospital("TIMESTAMP('2027-01-01 03:00:00')")}, '%Y-%m-%d') AS virada,
                DATE_FORMAT(${HOJE_SQL}, '%Y-%m-%d') AS hoje`,
      ),
    );
    expect(r).toEqual({ noite: '2026-12-31', virada: '2027-01-01', hoje: hojeNoFuso() });
  });
});
