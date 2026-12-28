// O administrador da plataforma pode tudo (ADR 0002) e não tem conta no cliente: as configurações do prontuário gravam
// sem usuário e a trilha leva o login dele. O que é de uma pessoa (filtro salvo, abertura do prontuário restrito) segue
// recusado sem conta. Contra o MariaDB real (cliente de teste), com massa SINTÉTICA só do prefixo do teste.
// SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { type Escritor, NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { limparTrilhaDaMassa } from '../../teste/limpar-trilha.spec-util.js';
import { PortaRegrasAvisoClinicoPropria } from './avisos-clinicos-regras-propria.js';
import { PortaCabecalhoImpressaoPropria } from './cabecalho-impressao-propria.js';
import { PortaEquipePainelPropria } from './equipe-painel-propria.js';
import { PortaProntuarioRestritoPropria } from './prontuario-restrito-propria.js';
import { PortaGruposResultadoPropria } from './resultados-grupos-propria.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o4';
const P = 'cfgplat';
const DONO = 'plataforma:dono';

async function limpar(e: Escritor): Promise<void> {
  const est = `(SELECT id FROM estabelecimento WHERE codigo = '${P}')`;
  await e.executar(
    `DELETE FROM painel_resultado_grupo_exame WHERE painel_resultado_grupo_id IN
       (SELECT id FROM painel_resultado_grupo WHERE nome LIKE '${P} %')`,
  );
  await e.executar(`DELETE FROM painel_resultado_grupo WHERE nome LIKE '${P} %'`);
  await e.executar(`DELETE FROM exame WHERE codigo = '${P}'`);
  await e.executar(`DELETE FROM tipo_aviso_clinico WHERE codigo = '${P}'`);
  for (const t of [
    'cabecalho_impressao_documento',
    'configuracao_setor_prontuario',
    'configuracao_prontuario_restrito',
    'setor_funcional',
  ])
    await e.executar(`DELETE FROM ${t} WHERE estabelecimento_id IN ${est}`);
  await limparTrilhaDaMassa(e, { codigos: [P] });
  await e.executar('DELETE FROM estabelecimento WHERE codigo = ?', [P]);
}

describe.skipIf(SEM_BANCO)('configuração do prontuário pelo administrador da plataforma', () => {
  let nucleo: NucleoProprio;
  const ids = { est: 0, setor: 0, exame: 0 };
  const semConta = () => ({
    cliente: CLIENTE,
    estabelecimento: ids.est,
    usuario: null,
    correlacao: P,
    rede: 'rede-teste',
    hospital: P,
  });
  const dono = () => ({ ...semConta(), plataforma: DONO });
  const trilha = async (entidade: string, id: number) => {
    const [t] = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: P }, (l) =>
      l.consultar<Record<string, unknown>>(
        'SELECT usuario_id, dados_depois FROM trilha_auditoria WHERE entidade = ? AND entidade_id = ? ORDER BY id DESC LIMIT 1',
        [entidade, id],
      ),
    );
    const d = t?.['dados_depois'];
    return {
      usuario: t?.['usuario_id'],
      ator: (typeof d === 'string' ? JSON.parse(d) : d)?.dados?.ator as unknown,
    };
  };
  const doDono = { usuario: null, ator: DONO };
  const recusada = { problema: { status: 403, codigo: 'usuario-inexistente' } };

  beforeAll(async () => {
    nucleo = new NucleoProprio();
    await nucleo.escrever({ cliente: CLIENTE, correlacao: `preparo-${P}` }, async (e) => {
      await limpar(e);
      const agora = new Date();
      ids.est = await e.inserir(
        `INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, fuso_horario, criado_em)
         VALUES (?, ?, ?, 'America/Sao_Paulo', ?)`,
        [P, `Hospital sintético ${P}`, `Hospital sintético ${P} (fictício)`, agora],
      );
      ids.setor = await e.inserir(
        `INSERT INTO setor_funcional (estabelecimento_id, codigo, nome, tipo, criado_em)
         VALUES (?, ?, 'Setor sintético', 'assistencial', ?)`,
        [ids.est, P, agora],
      );
      ids.exame = await e.inserir(
        "INSERT INTO exame (codigo, sigla, nome, tipo_servico, criado_em) VALUES (?, ?, ?, 'laboratorio', ?)",
        [P, P, `${P} Exame sintético`, agora],
      );
    });
  }, 60_000);

  afterAll(async () => {
    if (!nucleo) return;
    await nucleo.escrever({ cliente: CLIENTE, correlacao: `limpeza-${P}` }, limpar);
    await nucleo.encerrar();
  }, 60_000);

  it('cabeçalho de impressão e tipo de aviso; sem conta e sem ser da plataforma, 403', async () => {
    const cab = new PortaCabecalhoImpressaoPropria(nucleo, CLIENTE);
    const regra = { fonte: 'estabelecimento', rodape: 'Rodapé é' };
    await expect(cab.incluir(semConta(), regra)).rejects.toMatchObject(recusada);
    const c = await cab.incluir(dono(), regra);
    expect(await trilha('cabecalho_impressao_documento', Number(c.id))).toEqual(doDono);
    const avisos = new PortaRegrasAvisoClinicoPropria(nucleo, CLIENTE);
    const t = await avisos.gravarTipo(dono(), {
      codigo: P,
      descricao: 'Evento sintético',
      categoria: 'outro',
    });
    expect(await trilha('tipo_aviso_clinico', Number(t.id))).toEqual(doDono);
  });

  it('regra do setor e grupo de resultados; o filtro salvo é de um usuário', async () => {
    const equipe = new PortaEquipePainelPropria(nucleo, CLIENTE);
    const regra = {
      setor: ids.setor,
      tipoAtendimento: 'todos',
      permiteRetroativo: false,
      toleranciaRetroativoHoras: null,
      assinaturaExigida: 'eletronica',
      exigeEvolucaoMedica: true,
      exigeEvolucaoEnfermagem: false,
    };
    await expect(equipe.gravarConfiguracaoSetor(semConta(), regra)).rejects.toMatchObject(recusada);
    const s = await equipe.gravarConfiguracaoSetor(dono(), regra);
    expect(await trilha('configuracao_setor_prontuario', s.id)).toEqual(doDono);

    const grupos = new PortaGruposResultadoPropria(nucleo, CLIENTE);
    const grupo = { nome: `${P} Grupo`, itens: [{ exame: ids.exame }] };
    await expect(grupos.gravarGrupo(semConta(), grupo)).rejects.toMatchObject(recusada);
    const g = await grupos.gravarGrupo(dono(), grupo);
    expect(await trilha('painel_resultado_grupo', g.id)).toEqual(doDono);
    expect(await grupos.filtros(dono())).toEqual([]);
    await expect(
      grupos.gravarFiltro(dono(), { nome: `${P} Filtro`, exames: [ids.exame] }),
    ).rejects.toMatchObject(recusada);
  });

  it('prontuário restrito: configura a unidade, mas não abre o prontuário de ninguém', async () => {
    const restrito = new PortaProntuarioRestritoPropria(nucleo, CLIENTE);
    const ctx = (chave: string) => ({
      hospital: P,
      login: DONO,
      correlacao: P,
      chaveIdempotencia: `${P}-${chave}-${Date.now()}`,
    });
    const { resultado } = await restrito.configurar(ctx('cfg'), {
      autorizador: 'diretoria_clinica',
      validadeHoras: 24,
      exigeSenhaPaciente: false,
      limiteAcessos: null,
      exigeMotivo: true,
      avisaResponsavel: true,
    });
    expect(await trilha('configuracao_prontuario_restrito', resultado.id)).toEqual(doDono);
    await expect(restrito.abrir(ctx('abrir'), { paciente: 1 })).rejects.toMatchObject({
      problema: { codigo: 'usuario-sem-conta' },
    });
  });
});
