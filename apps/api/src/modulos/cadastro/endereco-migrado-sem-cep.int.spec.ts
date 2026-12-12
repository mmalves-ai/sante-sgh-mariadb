// S14-B2C (revisão da S14-B2): prova com banco da migração 03_CAD/99zy_s14b2. O endereço nacional MIGRADO sem CEP e
// com município passa no ck_endereco_pessoa_local; o endereço novo (origem 'sistema') sem CEP continua recusado; o
// migrado sem CEP e sem município continua recusado; e o CEP malformado continua recusado pelo ck_endereco_pessoa_cep
// (a exceção não afrouxa outra trava). Massa SINTÉTICA no cliente f22_o3: usa ids que já existem (pessoa física, tipo
// de endereço, município) e apaga só as linhas que cria.
import { randomUUID } from 'node:crypto';
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o3';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const PREFIXO = 'S14B2C-';

const nucleo = new NucleoProprio();
let ids: { pessoa: number; tipo: number; municipio: number };
let sequencia = 60000 + Math.floor(Math.random() * 5000);

const ctx = { cliente: CLIENTE, correlacao: 'teste-s14b2c' };
const escrever = <T>(fn: (e: Escritor) => Promise<T>) => nucleo.escrever(ctx, fn);

function inserirEndereco(e: Escritor, campos: Record<string, unknown>): Promise<number> {
  const linha: Record<string, unknown> = {
    pessoa_fisica_id: ids.pessoa,
    sequencia: sequencia++,
    tipo_endereco_id: ids.tipo,
    exterior: false,
    logradouro: `${PREFIXO}${randomUUID().slice(0, 8)}`,
    cep: '01001000',
    municipio_ibge_id: ids.municipio,
    sem_numero: true,
    numero: null,
    criado_em: new Date(),
    ...campos,
  };
  const cols = Object.keys(linha);
  return e.inserir(
    `INSERT INTO endereco_pessoa (${cols.join(', ')}) VALUES (${cols.map(() => '?').join(', ')})`,
    cols.map((c) => linha[c]),
  );
}

beforeAll(async () => {
  if (SEM_BANCO) return;
  ids = await nucleo.lerSomente(ctx, async (l) => {
    const um = async (sql: string) => {
      const [r] = (await l.consultar(sql, [])) as { id: number }[];
      expect(r, sql).toBeDefined();
      return Number(r!.id);
    };
    return {
      pessoa: await um('SELECT MIN(id) AS id FROM pessoa_fisica HAVING id IS NOT NULL'),
      tipo: await um('SELECT MIN(id) AS id FROM tipo_endereco HAVING id IS NOT NULL'),
      municipio: await um('SELECT MIN(id) AS id FROM municipio_ibge HAVING id IS NOT NULL'),
    };
  });
});

afterAll(async () => {
  if (SEM_BANCO) return;
  await escrever((e) => e.executar('DELETE FROM endereco_pessoa WHERE logradouro LIKE ?', [`${PREFIXO}%`]));
  await nucleo.encerrar();
});

describe.skipIf(SEM_BANCO)('endereço migrado sem CEP (99zy_s14b2, f22_o3)', () => {
  it('aceita o endereço nacional migrado sem CEP e com município', async () => {
    const id = await escrever((e) => inserirEndereco(e, { origem: 'migracao', cep: null }));
    const [r] = (await nucleo.lerSomente(ctx, (l) =>
      l.consultar('SELECT origem, cep, municipio_ibge_id FROM endereco_pessoa WHERE id = ?', [id]),
    )) as Record<string, unknown>[];
    expect(r).toEqual({ origem: 'migracao', cep: null, municipio_ibge_id: ids.municipio });
  });

  it('continua recusando o endereço novo (sistema e integração) sem CEP', async () => {
    await expect(escrever((e) => inserirEndereco(e, { origem: 'sistema', cep: null }))).rejects.toThrow(
      /ck_endereco_pessoa_local/,
    );
    await expect(escrever((e) => inserirEndereco(e, { origem: 'integracao', cep: null }))).rejects.toThrow(
      /ck_endereco_pessoa_local/,
    );
  });

  it('continua recusando o migrado sem CEP e sem município', async () => {
    await expect(
      escrever((e) => inserirEndereco(e, { origem: 'migracao', cep: null, municipio_ibge_id: null })),
    ).rejects.toThrow(/ck_endereco_pessoa_local/);
  });

  it('continua recusando o CEP malformado no migrado (ck_endereco_pessoa_cep)', async () => {
    await expect(escrever((e) => inserirEndereco(e, { origem: 'migracao', cep: '0100100' }))).rejects.toThrow(
      /ck_endereco_pessoa_cep/,
    );
  });
});
