// S12-B2C (revisão da S12-B2): prova com banco da migração 08_CC/99zz_s12b2. O agendamento cirúrgico MIGRADO com
// situação 'nao_informada' e sem início previsto (data sentinela na origem, decisão 72) passa em TODOS os CHECKs da
// tabela (sala, paciente, duração, cobertura migrada); o agendamento novo (origem 'sistema') sem início continua
// recusado pelo ck_agendamento_cirurgico_sala; e o migrado 'nao_informada' sem paciente continua recusado pelo
// ck_agendamento_cirurgico_paciente (a migração não afrouxa outra trava). Massa SINTÉTICA no cliente f22_o3: usa
// ids que já existem (estabelecimento, paciente, profissional, caráter) e apaga só as linhas que cria.
import { randomUUID } from 'node:crypto';
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o3';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const PREFIXO = 'S12B2C-';

const nucleo = new NucleoProprio();
let ids: { est: number; paciente: number; cirurgiao: number; carater: number };

const ctx = { cliente: CLIENTE, correlacao: 'teste-s12b2c' };
const escrever = <T>(fn: (e: Escritor) => Promise<T>) => nucleo.escrever(ctx, fn);

function inserirAgendamento(e: Escritor, campos: Record<string, unknown>): Promise<number> {
  const linha: Record<string, unknown> = {
    estabelecimento_id: ids.est,
    numero: `${PREFIXO}${randomUUID().slice(0, 8)}`,
    paciente_id: ids.paciente,
    cirurgiao_profissional_id: ids.cirurgiao,
    carater_cirurgia_id: ids.carater,
    tipo_cobertura: 'particular', // sem a fonte pagadora do convênio: só a trava do caso em teste falha
    solicitado_em: new Date('2020-01-02T10:00:00Z'),
    criado_em: new Date(),
    ...campos,
  };
  const cols = Object.keys(linha);
  return e.inserir(
    `INSERT INTO agendamento_cirurgico (${cols.join(', ')}) VALUES (${cols.map(() => '?').join(', ')})`,
    cols.map((c) => linha[c]),
  );
}

const MIGRADO_SEM_DATA = {
  origem: 'migracao',
  situacao: 'nao_informada',
  inicio_previsto_em: null,
  sala_cirurgica_id: null,
  duracao_prevista_minutos: null,
  tipo_cobertura: null,
};

beforeAll(async () => {
  if (SEM_BANCO) return;
  ids = await nucleo.lerSomente(ctx, async (l) => {
    const um = async (sql: string) => {
      const [r] = (await l.consultar(sql, [])) as { id: number }[];
      expect(r, sql).toBeDefined();
      return Number(r!.id);
    };
    return {
      est: await um('SELECT MIN(id) AS id FROM estabelecimento HAVING id IS NOT NULL'),
      paciente: await um('SELECT MIN(id) AS id FROM paciente HAVING id IS NOT NULL'),
      cirurgiao: await um('SELECT MIN(id) AS id FROM profissional HAVING id IS NOT NULL'),
      carater: await um('SELECT MIN(id) AS id FROM carater_cirurgia HAVING id IS NOT NULL'),
    };
  });
});

afterAll(async () => {
  if (SEM_BANCO) return;
  await escrever((e) => e.executar('DELETE FROM agendamento_cirurgico WHERE numero LIKE ?', [`${PREFIXO}%`]));
  await nucleo.encerrar();
});

describe.skipIf(SEM_BANCO)('agendamento cirúrgico migrado sem data (99zz_s12b2, f22_o3)', () => {
  it('aceita o migrado nao_informada sem início, sala, duração nem cobertura (todos os CHECKs)', async () => {
    const id = await escrever((e) => inserirAgendamento(e, MIGRADO_SEM_DATA));
    const [r] = (await nucleo.lerSomente(ctx, (l) =>
      l.consultar(
        'SELECT origem, situacao, inicio_previsto_em, sala_cirurgica_id FROM agendamento_cirurgico WHERE id = ?',
        [id],
      ),
    )) as Record<string, unknown>[];
    expect(r).toEqual({
      origem: 'migracao',
      situacao: 'nao_informada',
      inicio_previsto_em: null,
      sala_cirurgica_id: null,
    });
  });

  it('continua recusando o agendamento novo (sistema) sem início', async () => {
    await expect(
      escrever((e) => inserirAgendamento(e, { situacao: 'agendado', duracao_prevista_minutos: 60 })),
    ).rejects.toThrow(/ck_agendamento_cirurgico_sala/);
    await expect(
      escrever((e) => inserirAgendamento(e, { situacao: 'nao_informada', duracao_prevista_minutos: 60 })),
    ).rejects.toThrow(/ck_agendamento_cirurgico_sala/);
  });

  it('continua recusando o migrado agendado sem início (a exceção é só a situação não informada)', async () => {
    await expect(
      escrever((e) => inserirAgendamento(e, { ...MIGRADO_SEM_DATA, situacao: 'agendado' })),
    ).rejects.toThrow(/ck_agendamento_cirurgico_sala/);
  });

  it('continua recusando o migrado nao_informada sem paciente (ck_agendamento_cirurgico_paciente)', async () => {
    await expect(
      escrever((e) => inserirAgendamento(e, { ...MIGRADO_SEM_DATA, paciente_id: null })),
    ).rejects.toThrow(/ck_agendamento_cirurgico_paciente/);
  });

  it('continua recusando a duração migrada fora de 1 a 1440 (ck_agendamento_cirurgico_duracao)', async () => {
    await expect(
      escrever((e) => inserirAgendamento(e, { ...MIGRADO_SEM_DATA, duracao_prevista_minutos: 0 })),
    ).rejects.toThrow(/ck_agendamento_cirurgico_duracao/);
  });
});
