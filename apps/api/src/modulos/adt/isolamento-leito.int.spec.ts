// O isolamento é do paciente, não do leito (MariaDB real, cliente de teste, massa SINTÉTICA): a limpeza mostra a
// precaução de quem ocupava o leito, nunca a do paciente anterior; a troca de leito leva a precaução e solta os vizinhos
// do quarto antigo. E o conselho da inscrição do profissional da sessão, que decide o ato médico quando falta o CBO.
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { medicoComConselhoAtivo } from './ato-medico.js';
import {
  CLIENTE_ADT,
  contextoAdt,
  encerrarMassaAdt,
  lerAdt,
  type MassaAdt,
  operacaoAdt,
  prepararMassaAdt,
  SEM_BANCO_ADT,
} from './massa-adt.spec-util.js';
import { carimboVersao } from './operacoes.js';
import { PortaAdtPropria } from './porta-propria.js';

describe.skipIf(SEM_BANCO_ADT)(`isolamento e leito (MariaDB, cliente ${CLIENTE_ADT})`, () => {
  let m: MassaAdt | null = null;
  let porta: PortaAdtPropria;
  const M = () => m!;
  const Q1 = (leito: string) => ({ bloco: 'B1', acomodacao: 'Q1', leito });
  const Q2 = { bloco: 'B1', acomodacao: 'Q2', leito: '21' };
  const executar = (op: string, entrada: unknown) =>
    porta
      .executar(contextoAdt(M()), op, entrada, { ...operacaoAdt(M()), reautenticadoEm: Date.now() })
      .then((r) => r.resultado as Record<string, unknown>);
  const internar = async (paciente: number, leito: object, extra: Record<string, unknown> = {}) =>
    Number(
      (
        await executar('internacao.internar', {
          paciente,
          leito,
          convenio: M().convenio,
          acomodacaoPlano: 'ENFERMARIA',
          carater: 'urgencia',
          clinica: 'clinica',
          especialidade: M().especialidade,
          medicoAssistente: M().medico,
          medicoSolicitante: M().medico,
          cidPrincipal: M().cid,
          procedimento: M().procedimento,
          procedimentoOrigem: 'sigtap',
          centroCusto: 1,
          unidade: 1,
          origem: 'ambulatorio',
          caraterAdmissao: M().carater,
          caraterTiss: M().caraterTiss,
          categoriaAtendimento: M().categoria,
          modalidade: M().modalidade,
          ...extra,
        })
      )['internacao'],
    );
  const versaoDe = async (id: number) =>
    carimboVersao(
      (await lerAdt<{ versao: number }>(M(), 'SELECT versao FROM internacao WHERE id = ?', [id]))?.versao,
    );
  const darAlta = async (internacao: number) =>
    Number(
      (
        await executar('internacao.darAlta', {
          internacao,
          motivo: M().motivoSaida,
          medicoAlta: M().medico,
          versao: await versaoDe(internacao),
        })
      )['solicitacao'],
    );
  const pedirLimpeza = async (leito: object) =>
    Number(
      (await executar('hotelaria.solicitarLimpeza', { leito, tipoLimpeza: M().tipoLimpeza }))['solicitacao'],
    );
  const liberar = (solicitacao: number) => executar('hotelaria.liberarLeito', { solicitacao });
  const precaucao = async (solicitacao: number) =>
    (await porta.etapas(contextoAdt(M()), solicitacao))[0]!.precaucao;
  const escrever = <T>(f: Parameters<MassaAdt['nucleo']['escrever']>[1]) =>
    M().nucleo.escrever({ cliente: CLIENTE_ADT, correlacao: 'preparo-isolamento-leito' }, f) as Promise<T>;
  const idDoLeito = async (codigo: string) =>
    (await lerAdt<{ id: number }>(
      M(),
      'SELECT id FROM leito_hospitalar WHERE estabelecimento_id = ? AND codigo = ?',
      [M().est, codigo],
    ))!.id;

  beforeAll(async () => {
    m = await prepararMassaAdt('V');
    porta = new PortaAdtPropria(M().nucleo);
    // O segundo quarto, com um leito (a massa comum só tem o Q1).
    await escrever(async (e) => {
      const est = M().est;
      const tem = await e.uma('SELECT id FROM acomodacao WHERE estabelecimento_id = ? AND codigo = ?', [
        est,
        'Q2',
      ]);
      if (tem) return;
      const quarto = await e.inserir(
        `INSERT INTO acomodacao (estabelecimento_id, bloco_internacao_id, unidade_internacao_id, categoria_acomodacao_id, codigo, nome, criado_em)
         SELECT estabelecimento_id, bloco_internacao_id, unidade_internacao_id, categoria_acomodacao_id, 'Q2', 'QUARTO 2', criado_em
           FROM acomodacao WHERE estabelecimento_id = ? AND codigo = 'Q1'`,
        [est],
      );
      await e.inserir(
        `INSERT INTO leito_hospitalar (estabelecimento_id, unidade_internacao_id, acomodacao_id, bloco_internacao_id, codigo, situacao_leito_id, ativo, criado_em)
         SELECT estabelecimento_id, unidade_internacao_id, ?, bloco_internacao_id, '21', situacao_leito_id, TRUE, criado_em
           FROM leito_hospitalar WHERE estabelecimento_id = ? AND codigo = '01'`,
        [quarto, est],
      );
    });
  }, 60_000);
  afterAll(() => encerrarMassaAdt(m));

  it('a limpeza mostra a precaução de quem estava no leito; a transferência leva o isolamento e solta o quarto antigo', async () => {
    const [a, b, c] = M().pacientes as [number, number, number];
    const isolado = await internar(a, Q1('01'), { isolamento: true, precaucao: 'contato' });
    const iso = (await lerAdt<{ id: number }>(
      M(),
      'SELECT id FROM isolamento_paciente WHERE internacao_id = ?',
      [isolado],
    ))!.id;
    // Limpeza com o leito ocupado (sem período próprio): a precaução é a do paciente que está nele.
    const concorrente = await pedirLimpeza(Q1('01'));
    expect(await precaucao(concorrente)).toBe('contato');
    await liberar(concorrente);

    // O vizinho 03 está bloqueado pela precaução, como a CCIH faz.
    const vizinho = await idDoLeito('03');
    await escrever((e) =>
      e.inserir(
        `INSERT INTO periodo_situacao_leito (leito_hospitalar_id, situacao_leito_id, motivo_bloqueio_leito_id, data_hora_inicio,
           isolamento_paciente_id, operacao, ocorrido_em, criado_em)
         SELECT ?, s.id, mb.id, UTC_TIMESTAMP(3), ?, 'inclusao', UTC_TIMESTAMP(3), UTC_TIMESTAMP(3)
           FROM situacao_leito s JOIN motivo_bloqueio_leito mb ON mb.codigo = 'isolamento'
          WHERE s.situacao_base = 'bloqueado' ORDER BY s.id LIMIT 1`,
        [vizinho, iso],
      ),
    );
    await executar('internacao.transferirLeito', {
      internacao: isolado,
      destino: Q2,
      versao: await versaoDe(isolado),
      motivoTroca: M().motivoTroca,
    });
    expect(
      await lerAdt(
        M(),
        'SELECT leito_hospitalar_id AS leito, situacao FROM isolamento_paciente WHERE id = ?',
        [iso],
      ),
    ).toMatchObject({ leito: await idDoLeito('21'), situacao: 'ativo' });
    expect(
      await lerAdt(
        M(),
        'SELECT COUNT(*) AS abertos FROM periodo_situacao_leito WHERE leito_hospitalar_id = ? AND data_hora_fim IS NULL',
        [vizinho],
      ),
    ).toMatchObject({ abertos: 0 });

    // O leito novo mostra a precaução; o antigo, ocupado e deixado por outro paciente, não.
    const noNovo = await pedirLimpeza(Q2);
    expect(await precaucao(noNovo)).toBe('contato');
    await liberar(noNovo);
    const saidaDeB = await darAlta(await internar(b, Q1('01')));
    expect(await precaucao(saidaDeB)).toBeNull();

    // A saída do isolado pede a limpeza com a precaução dele; com o próximo paciente no leito, ela não reaparece.
    const saidaDeA = await darAlta(isolado);
    expect(await precaucao(saidaDeA)).toBe('contato');
    await liberar(saidaDeA);
    // Leito vazio já limpo depois da saída: a limpeza seguinte não herda a precaução.
    const vazio = await pedirLimpeza(Q2);
    expect(await precaucao(vazio)).toBeNull();
    await liberar(vazio);
    const saidaDeC = await darAlta(await internar(c, Q2));
    expect(await precaucao(saidaDeC)).toBeNull();
  });

  it('o profissional da sessão traz o conselho: CRM ativo sem CBO é médico; COREN não', async () => {
    await escrever(async (e) => {
      const { usuario, est, medico } = M();
      await e.executar('DELETE FROM usuario_vinculo_profissional WHERE usuario_id = ?', [usuario]);
      await e.executar('DELETE FROM inscricao_conselho WHERE profissional_id = ?', [medico]);
      await e.inserir(
        'INSERT INTO usuario_vinculo_profissional (usuario_id, estabelecimento_id, profissional_id, vigencia_inicio, criado_em) VALUES (?, ?, ?, ?, UTC_TIMESTAMP(3))',
        [usuario, est, medico, '2020-01-01'],
      );
      await e.inserir(
        `INSERT INTO inscricao_conselho (profissional_id, sequencia, conselho_classe_id, unidade_federativa_id, numero_inscricao, principal, criado_em)
         SELECT ?, 1, cc.id, (SELECT MIN(id) FROM unidade_federativa), '930140', TRUE, UTC_TIMESTAMP(3)
           FROM conselho_classe cc WHERE cc.sigla = 'CRM'`,
        [medico],
      );
    });
    const crm = await porta.profissional(contextoAdt(M()), M().login);
    expect(crm).toMatchObject({ codigoCbo: '', siglaConselho: 'CRM', conselhoAtivo: true });
    expect(medicoComConselhoAtivo(crm)).toBe(true);
    await escrever((e) =>
      e.executar(
        "UPDATE inscricao_conselho SET conselho_classe_id = (SELECT id FROM conselho_classe WHERE sigla = 'COREN') WHERE profissional_id = ?",
        [M().medico],
      ),
    );
    expect(medicoComConselhoAtivo(await porta.profissional(contextoAdt(M()), M().login))).toBe(false);
  });
});
