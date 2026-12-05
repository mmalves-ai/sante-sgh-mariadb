// 08-SGO L103 (P10): contrato de efeito do cadastro das regras do rol, das alçadas e da ligação ao auditor no MariaDB
// real (cliente f22_o2, massa sintética "L0209"). A porta inclui a regra do rol (regra_cobertura_rol gravada, trilha na
// mesma transação) e a autorização passa a lê-la (regrasDoRol); recusa o que o domínio recusa e a vigência sobreposta
// sem gravar nada; encerra pela vigência (a linha fica). Inclui a alçada, liga ao auditor (alcadaDoAuditor lê a ligação)
// e recusa o limite do auditor acima do da alçada. SGH_NUCLEO_SEM_BANCO=1 pula. Escrito em 05/12, não rodado (janela).
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { PortaAutorizacaoOperadoraPropria } from './autorizacao-porta-propria.js';
import {
  CLIENTE,
  codigoDe,
  contexto,
  limparNegocio,
  type MassaOperadora,
  prepararMassa,
  SEM_BANCO,
  trilhaTela,
} from './infra/massa-operadora.spec-util.js';
import { PortaRegrasRolAlcadasPropria } from './regras-rol-alcadas-propria.js';

describe.skipIf(SEM_BANCO)('regras do rol e alçadas (MariaDB, cliente f22_o2)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaRegrasRolAlcadasPropria;
  let m: MassaOperadora;
  let item: number;
  let codigoItem: string;
  let auditor: number;
  const ler = (sql: string, p: unknown[] = []) =>
    nucleo.lerSomente({ cliente: CLIENTE, correlacao: 't-p10-rol' }, (l) => l.consultar(sql, p));
  const escrever = (sql: string, p: unknown[] = []) =>
    nucleo.escrever({ cliente: CLIENTE, correlacao: 't-p10-rol-massa' }, (e) => e.executar(sql, p));
  const limpar = async () => {
    await escrever(
      'UPDATE auditor_plano SET alcada_autorizador_plano_id = NULL WHERE operadora_saude_id = ?',
      [m.operadora],
    );
    await escrever('DELETE FROM auditor_plano WHERE operadora_saude_id = ? AND profissional_id = ?', [
      m.operadora,
      m.profissional,
    ]);
    await escrever('DELETE FROM alcada_autorizador_plano WHERE operadora_saude_id = ?', [m.operadora]);
    await escrever('DELETE FROM regra_cobertura_rol WHERE operadora_saude_id = ?', [m.operadora]);
  };
  const contar = async (tabela: string) =>
    Number(
      (await ler(`SELECT COUNT(*) AS n FROM ${tabela} WHERE operadora_saude_id = ?`, [m.operadora]))[0]?.[
        'n'
      ],
    );
  const recusada = async (p: Promise<unknown>) => {
    try {
      await p;
      return null;
    } catch (e) {
      return codigoDe(e);
    }
  };
  const regra = {
    procedimento: 0,
    exigeAutorizacao: true,
    exigeAuditoria: true,
    exigePericia: false,
    exigeJunta: true,
    nivelAutorizacao: 2,
    sexoPermitido: 'feminino' as const,
    idadeMinima: 18,
    idadeMaxima: 60,
    quantidadeMaximaSolicitacao: 2,
    quantidadeMaximaDia: 2,
    quantidadeMaximaMes: 4,
    quantidadeMaximaAno: 12,
    intervaloMinimoDias: 30,
    inicio: '2020-01-01',
    fim: null,
  };

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await prepararMassa(nucleo);
    await limparNegocio(nucleo, m);
    await limpar();
    const [it_] = await ler(
      'SELECT id, codigo FROM item_faturavel WHERE excluido_em IS NULL ORDER BY id LIMIT 1',
    );
    item = Number(it_!['id']);
    codigoItem = String(it_!['codigo']);
    await escrever(
      `INSERT INTO auditor_plano (operadora_saude_id, profissional_id, usuario_id, categoria, vigencia_inicio, criado_em)
       VALUES (?, ?, ?, 'medico', '2020-01-01', NOW(3))`,
      [m.operadora, m.profissional, m.usuario],
    );
    auditor = Number(
      (
        await ler('SELECT id FROM auditor_plano WHERE operadora_saude_id = ? AND profissional_id = ?', [
          m.operadora,
          m.profissional,
        ])
      )[0]?.['id'],
    );
    // O autorizador da alçada precisa de vínculo vigente com o estabelecimento da sessão.
    await escrever(
      `INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, vigencia_inicio, criado_em)
       SELECT ?, ?, '2020-01-01', NOW(3) FROM DUAL WHERE NOT EXISTS (
         SELECT 1 FROM usuario_estabelecimento WHERE usuario_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL)`,
      [m.usuario, m.estabelecimento, m.usuario, m.estabelecimento],
    );
    porta = new PortaRegrasRolAlcadasPropria(nucleo, CLIENTE);
  }, 120_000);
  afterAll(async () => {
    if (m) {
      await limpar();
      await limparNegocio(nucleo, m);
    }
    await nucleo?.encerrar();
  });

  it('inclui a regra do rol com a trilha, a autorização a lê, recusa sobreposição e encerra pela vigência', async () => {
    const g = await porta.incluirRegra(
      contexto(m),
      m.operadora,
      { ...regra, procedimento: item },
      trilhaTela(m, 'regra_cobertura_rol', 'operadora.regra-rol.incluida'),
    );
    const [r] = await ler('SELECT * FROM regra_cobertura_rol WHERE id = ?', [g.id]);
    expect(r).toMatchObject({
      item_faturavel_id: item,
      sexo_permitido: 'feminino',
      idade_minima: 18,
      idade_maxima: 60,
    });
    const trilhas = await ler(
      "SELECT COUNT(*) AS n FROM trilha_auditoria WHERE entidade = 'regra_cobertura_rol' AND entidade_id = ?",
      [g.id],
    );
    expect(Number(trilhas[0]?.['n'])).toBe(1);
    const lidas = await new PortaAutorizacaoOperadoraPropria(
      nucleo,
      CLIENTE,
      {} as never,
      {} as never,
    ).regrasDoRol(contexto(m), m.operadora, m.beneficiario, [codigoItem]);
    expect(lidas.regras).toEqual([
      expect.objectContaining({
        codigo: codigoItem,
        exigeJunta: true,
        sexoPermitido: 'feminino',
        idadeMinima: 18,
      }),
    ]);
    expect(
      await recusada(
        porta.incluirRegra(
          contexto(m),
          m.operadora,
          { ...regra, procedimento: item, inicio: '2021-01-01' },
          trilhaTela(m, 'regra_cobertura_rol', 'x'),
        ),
      ),
    ).toBe('regra-sobreposta');
    expect(
      await recusada(
        porta.incluirRegra(
          contexto(m),
          m.operadora,
          { ...regra, procedimento: item, idadeMaxima: 10 },
          trilhaTela(m, 'regra_cobertura_rol', 'x'),
        ),
      ),
    ).toBe('idade-maxima-abaixo-da-minima');
    expect(await contar('regra_cobertura_rol')).toBe(1);
    await porta.encerrarRegra(
      contexto(m),
      g.id,
      { versao: 1, fim: '2020-12-31' },
      trilhaTela(m, 'regra_cobertura_rol', 'x'),
    );
    expect((await porta.regras(contexto(m), m.operadora))[0]).toMatchObject({ id: g.id, fim: '2020-12-31' });
  });

  it('inclui a alçada, liga ao auditor e recusa o limite acima da alçada', async () => {
    const a = await porta.incluirAlcada(
      contexto(m),
      m.operadora,
      {
        usuario: m.usuario,
        nivel: 1,
        tipoAutorizador: 'medico',
        superior: null,
        valorLimite: 500,
        autorizaGuia: true,
        autorizaProcedimento: false,
        autorizaProrrogacao: false,
        negaItem: true,
        inicio: '2020-01-01',
        fim: null,
      },
      trilhaTela(m, 'alcada_autorizador_plano', 'operadora.alcada.incluida'),
    );
    expect(await contar('alcada_autorizador_plano')).toBe(1);
    expect(
      await recusada(
        porta.ligarAlcada(
          contexto(m),
          auditor,
          { versao: 1, alcada: a.id, limite: 900 },
          trilhaTela(m, 'auditor_plano', 'x'),
        ),
      ),
    ).toBe('limite-acima-da-alcada');
    const l = await porta.ligarAlcada(
      contexto(m),
      auditor,
      { versao: 1, alcada: a.id, limite: 300 },
      trilhaTela(m, 'auditor_plano', 'operadora.alcada.ligada-ao-auditor'),
    );
    expect(l.versao).toBe(2);
    const lida = await new PortaAutorizacaoOperadoraPropria(
      nucleo,
      CLIENTE,
      {} as never,
      {} as never,
    ).alcadaDoAuditor(contexto(m), auditor);
    expect(lida).toMatchObject({
      limite: 300,
      alcada: expect.objectContaining({ valorLimite: 500, negaItem: true }),
    });
    const { auditores } = await porta.alcadas(contexto(m), m.operadora);
    expect(auditores.find((x) => x.id === auditor)).toMatchObject({ alcada: a.id, limite: 300 });
  });

  it('usuário sem vínculo vigente com o estabelecimento: fora do combo e recusado como autorizador', async () => {
    const [u] = await ler('SELECT login FROM usuario WHERE id = ?', [m.usuario]);
    const login = String(u!['login']);
    const vinculos = await ler(
      'SELECT id FROM usuario_estabelecimento WHERE usuario_id = ? AND estabelecimento_id = ? AND excluido_em IS NULL',
      [m.usuario, m.estabelecimento],
    );
    expect((await porta.usuarios(contexto(m), login)).some((o) => o.id === m.usuario)).toBe(true);
    await escrever(
      `UPDATE usuario_estabelecimento SET excluido_em = NOW(3) WHERE id IN (${vinculos.map(() => '?').join(',')})`,
      vinculos.map((v) => v['id']),
    );
    try {
      expect((await porta.usuarios(contexto(m), login)).some((o) => o.id === m.usuario)).toBe(false);
      expect(
        await recusada(
          porta.incluirAlcada(
            contexto(m),
            m.operadora,
            {
              usuario: m.usuario,
              nivel: 3,
              tipoAutorizador: 'medico',
              superior: null,
              valorLimite: 100,
              autorizaGuia: true,
              autorizaProcedimento: false,
              autorizaProrrogacao: false,
              negaItem: false,
              inicio: '2031-01-01',
              fim: null,
            },
            trilhaTela(m, 'alcada_autorizador_plano', 'x'),
          ),
        ),
      ).toBe('referencia-inexistente');
    } finally {
      await escrever(
        `UPDATE usuario_estabelecimento SET excluido_em = NULL WHERE id IN (${vinculos.map(() => '?').join(',')})`,
        vinculos.map((v) => v['id']),
      );
    }
  });
});
