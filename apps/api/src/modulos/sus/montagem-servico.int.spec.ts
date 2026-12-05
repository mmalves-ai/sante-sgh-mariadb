// Contrato de ponta a ponta do serviço e da classificação do serviço automático na montagem (F7, 06-SUS linha 61) contra
// o MariaDB real (cliente de teste): a regra gravada no cadastro SUS do estabelecimento pela porta própria, lida de volta
// pela regrasDaCritica (o mesmo caminho do controlador), leva os códigos oficiais à linha do BPA-I no BPA-Mag, ao
// procedimento da APAC e à linha 03 do SISAIH01; a regra inativada deixa os campos em branco. Massa SINTÉTICA: um
// estabelecimento com o código do teste, um grupo e um serviço da tabela unificada fictícios (vigência de 1999, removidos
// na limpeza); a produção vem da porta em memória com os códigos do grupo sintético. SGH_NUCLEO_SEM_BANCO=1 pula este
// arquivo.
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaEstabelecimentoSusPropria } from './estabelecimento-sus-propria.js';
import { type CodigosDaMassa, montarSaidasComServico } from './montagem-servico.spec-util.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const P = 'p10p06sv';
const FONTE = 'p10p06';
// A consulta e a hemodiálise caem no grupo sintético 97; o ECG fica fora dele.
const C: CodigosDaMassa = { consulta: '9701010010', apac: '9705010107', ecg: '0211020036' };
const BRANCO = '   ';

async function limpar(e: Escritor): Promise<void> {
  const est = '(SELECT id FROM estabelecimento WHERE codigo = ?)';
  await e.executar(`DELETE FROM regra_servico_classificacao_sus WHERE estabelecimento_id IN ${est}`, [P]);
  await e.executar('DELETE FROM servico_classificacao_sigtap WHERE versao_fonte = ?', [FONTE]);
  await e.executar('DELETE FROM grupo_sigtap WHERE versao_fonte = ?', [FONTE]);
  await limparTrilhaDaMassa(e, { codigos: [P] });
  await e.executar('DELETE FROM estabelecimento WHERE codigo = ?', [P]);
}

describe.skipIf(SEM_BANCO)('montagem com o serviço automático gravado no cadastro SUS (MariaDB)', () => {
  let nucleo: NucleoProprio;
  let porta: PortaEstabelecimentoSusPropria;
  let m: { usuario: number; grupo: number; servico: number };
  const ctx = () => ({ cliente: CLIENTE, hospital: P, usuario: m.usuario, correlacao: P });

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    m = await nucleo.escrever({ cliente: CLIENTE, correlacao: `preparo-${P}` }, async (e) => {
      await limpar(e);
      const agora = new Date();
      const usuario = await e.uma('SELECT MIN(id) AS id FROM usuario WHERE excluido_em IS NULL');
      if (!usuario?.['id']) throw new Error('O cliente de teste precisa de usuário.');
      await e.inserir(
        `INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, fuso_horario, criado_em)
         VALUES (?, ?, ?, 'America/Sao_Paulo', ?)`,
        [P, `Hospital sintético ${P}`, `Hospital sintético ${P} (fictício)`, agora],
      );
      const grupo = await e.inserir(
        `INSERT INTO grupo_sigtap (nivel, codigo_sigtap, descricao, vigencia_inicio, versao_fonte, criado_em)
         VALUES ('grupo', '97', 'Grupo sintético P06', '1999-01-01', ?, ?)`,
        [FONTE, agora],
      );
      const servico = await e.inserir(
        `INSERT INTO servico_classificacao_sigtap (codigo_sigtap_servico, descricao_servico, codigo_sigtap_classificacao,
                descricao, vigencia_inicio, versao_fonte, criado_em)
         VALUES ('997', 'Serviço sintético P06', '002', 'Classificação sintética P06', '1999-01-01', ?, ?)`,
        [FONTE, agora],
      );
      return { usuario: Number(usuario['id']), grupo, servico };
    });
    porta = new PortaEstabelecimentoSusPropria(nucleo, CLIENTE);
  });

  afterAll(async () => {
    if (!nucleo) return;
    await nucleo.escrever({ cliente: CLIENTE, correlacao: `limpeza-${P}` }, limpar);
    await nucleo.encerrar?.();
  });

  it('sem regra gravada, BPA-I, APAC e SISAIH01 saem com o serviço e a classificação em branco', async () => {
    const s = await montarSaidasComServico(await porta.regrasDaCritica(ctx(), ''), C);
    expect(s.bpaI.length).toBeGreaterThan(0);
    expect(s.bpaI.every(([, sv, cl]) => sv === BRANCO && cl === BRANCO)).toBe(true);
    expect(s.apac).toEqual({ servico: null, classificacao: null });
    expect(s.aih.every(([, sv, cl]) => sv === BRANCO && cl === BRANCO)).toBe(true);
  });

  it('a regra do grupo gravada leva os códigos oficiais às três saídas; inativada, os campos voltam ao branco', async () => {
    const r = await porta.incluirRegraServico(ctx(), {
      servicoClassificacao: m.servico,
      grupo: m.grupo,
      prioridade: 5,
    });
    const regras = await porta.regrasDaCritica(ctx(), '');
    expect(regras.codigosServico?.[m.servico]).toEqual({ servico: '997', classificacao: '002' });
    const s = await montarSaidasComServico(regras, C);
    expect(s.bpaI).toContainEqual([C.consulta, '997', '002']);
    expect(s.apac).toEqual({ servico: '997', classificacao: '002' });
    expect(s.aih).toEqual([
      [C.consulta, '997', '002'],
      [C.ecg, BRANCO, BRANCO],
    ]);

    await porta.inativarRegraServico(ctx(), r.id, { versao: 1 });
    const depois = await montarSaidasComServico(await porta.regrasDaCritica(ctx(), ''), C);
    expect(depois.bpaI).not.toContainEqual([C.consulta, '997', '002']);
    expect(depois.apac).toEqual({ servico: null, classificacao: null });
    expect(depois.aih[0]).toEqual([C.consulta, BRANCO, BRANCO]);
  });
});
