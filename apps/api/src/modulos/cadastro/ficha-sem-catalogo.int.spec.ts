// Ficha do paciente sem depender de catálogo carregado, contra o MariaDB real e com massa sintética: telefone de DDD que
// a tabela de áreas não tem, e endereço digitado quando o CEP não está no cadastro de CEPs (município e rua).
// SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import {
  CLIENTE_F22,
  contextoGravacao,
  contextoPorta,
  cpfSintetico,
  limparMassa,
  MARCA,
  type Massa,
  prepararMassa,
  SEM_BANCO,
} from './massa.spec-util.js';
import { PortaCadastroPropria } from './porta-propria.js';

describe.skipIf(SEM_BANCO)('ficha do paciente sem catálogo de DDD nem CEP', () => {
  const cpf = cpfSintetico('990114077');
  const SEM_CEP = '00000002';
  let nucleo: NucleoProprio;
  let m: Massa | null = null;
  let porta: PortaCadastroPropria;
  let municipios: number[] = [];
  let area: Record<string, unknown> | null = null;

  const um = (sql: string, p: unknown[]) =>
    nucleo.lerSomente({ cliente: CLIENTE_F22, correlacao: 'ficha-sem-catalogo' }, (l) => l.uma(sql, p));
  const novo = (extra: Record<string, unknown>) =>
    ({
      nome: `ENDEREÇO À MÃO ${MARCA}`,
      nascimento: '1980-02-29',
      sexo: 'F' as const,
      cpf,
      naturalidade: 'BELO HORIZONTE',
      ufNaturalidade: 'MG',
      cep: SEM_CEP,
      celular: '85987654321',
      ...extra,
    }) as never;

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    porta = new PortaCadastroPropria(nucleo, CLIENTE_F22);
    municipios = (
      await nucleo.lerSomente({ cliente: CLIENTE_F22, correlacao: 'ficha-sem-catalogo' }, (l) =>
        l.consultar('SELECT id FROM municipio_ibge WHERE ativo ORDER BY id LIMIT 2', []),
      )
    ).map((x) => Number(x['id']));
    area = await um("SELECT * FROM area_ddd WHERE codigo_anatel = '85'", []);
  });
  afterAll(async () => {
    await limparMassa(nucleo, m).catch(() => undefined);
    await nucleo?.encerrar();
  });

  it('sem município ou sem rua a recusa aponta o campo e nada é gravado', async () => {
    const tentar = (extra: Record<string, unknown>) =>
      porta.cadastrar(contextoPorta(m!), novo(extra), contextoGravacao(m!));
    await expect(tentar({ logradouro: 'RUA DIGITADA' })).rejects.toMatchObject({
      problema: { codigo: 'cep-inexistente', campos: ['cep'] },
    });
    await expect(tentar({ municipioEndereco: municipios[0] })).rejects.toMatchObject({
      problema: { codigo: 'endereco-invalido', campos: ['logradouro'] },
    });
    await expect(tentar({ municipioEndereco: 999_999_999, logradouro: 'RUA' })).rejects.toMatchObject({
      problema: { codigo: 'municipio-inexistente' },
    });
    expect(await um('SELECT id FROM pessoa_fisica WHERE cpf = ?', [cpf])).toBeNull();
  });

  it('grava, lê e altera o endereço digitado; o celular de DDD vigente vale sem a carga', async () => {
    // Prova a independência da carga: neste banco a tabela de áreas não tem o 85 (ou o tem ativo, e também vale).
    expect(area === null || Number(area['ativo']) === 1).toBe(true);
    const r = await porta.cadastrar(
      contextoPorta(m!),
      novo({
        logradouro: 'RUA DA CONCEIÇÃO',
        numero: 12,
        bairro: 'SÃO JOÃO',
        municipioEndereco: municipios[0],
      }),
      contextoGravacao(m!),
    );
    const id = r.resultado.idPaciente;
    const endereco = () =>
      um(
        `SELECT e.cep, e.logradouro, e.numero, e.bairro_nome, e.municipio_ibge_id, e.logradouro_cep_id, t.ddd, t.numero AS fone
           FROM paciente p JOIN endereco_pessoa e ON e.pessoa_fisica_id = p.pessoa_fisica_id AND e.excluido_em IS NULL
           JOIN telefone_pessoa t ON t.pessoa_fisica_id = p.pessoa_fisica_id AND t.excluido_em IS NULL WHERE p.id = ?`,
        [id],
      );
    const lido = await endereco();
    expect(lido).toMatchObject({
      cep: SEM_CEP,
      logradouro: 'RUA DA CONCEIÇÃO',
      bairro_nome: 'SÃO JOÃO',
      logradouro_cep_id: null,
      ddd: '85',
      fone: '987654321',
    });
    expect(Number(lido?.['municipio_ibge_id'])).toBe(municipios[0]);
    const [p] = await porta.lerPacientes(contextoPorta(m!), [id]);
    await porta.alterar(
      contextoPorta(m!),
      {
        idPaciente: id,
        versao: p!.versao,
        alteracoes: { cep: '00000003', logradouro: 'AVENIDA NOVA', municipioEndereco: municipios[1] },
      } as never,
      contextoGravacao(m!),
    );
    const depois = await endereco();
    // O bairro não foi mandado (a tela só envia o que mudou): fica o que ela mostrava.
    expect(depois).toMatchObject({
      cep: '00000003',
      logradouro: 'AVENIDA NOVA',
      bairro_nome: 'SÃO JOÃO',
      logradouro_cep_id: null,
    });
    expect(Number(depois?.['municipio_ibge_id'])).toBe(municipios[1]);
    // Só o CEP e o município mudaram: a rua e o bairro da ficha continuam.
    const [q] = await porta.lerPacientes(contextoPorta(m!), [id]);
    await porta.alterar(
      contextoPorta(m!),
      {
        idPaciente: id,
        versao: q!.versao,
        alteracoes: { cep: '00000004', municipioEndereco: municipios[0] },
      } as never,
      contextoGravacao(m!),
    );
    expect(await endereco()).toMatchObject({
      cep: '00000004',
      logradouro: 'AVENIDA NOVA',
      bairro_nome: 'SÃO JOÃO',
    });
  });
});
