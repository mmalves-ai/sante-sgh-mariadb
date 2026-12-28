// A entrada REAL (FonteAcessoPropria, porta da senha e serviço da identidade ligados como na aplicação) contra o banco
// do cliente, com contas sintéticas próprias:
//   - senha migrada do sistema de origem: entra pela fórmula da origem, só para trocar; é regravada em argon2id; o
//     próprio resumo da origem não vale como senha; depois da troca, a entrada seguinte não pede outra;
//   - senha provisória: depois da troca, a conta deixa de exigir a troca;
//   - tentativas erradas fecham a porta também para a conta migrada;
//   - segundo fator do aplicativo: cadastrado, a entrada exige o código.
// SGH_NUCLEO_SEM_BANCO=1 pula este arquivo.
import { randomUUID } from 'node:crypto';
import { ALGORITMO_SENHA_MIGRADA, cifrarSenha, codigoTotp, resumoDaOrigem } from '@sgh/dominio-acesso';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { PortaIdentidadePropria } from '../modulos/acesso/identidade/porta-identidade-propria.js';
import { ServicoIdentidade } from '../modulos/acesso/identidade/servico-identidade.js';
import { portaSenhaDoNucleo } from '../modulos/acesso/senha/porta-senha.js';
import { ArmazemMemoria } from './armazem.js';
import { FonteAcessoPropria } from './fonte-propria.js';
import { IdentidadeTardia } from './identidade-tardia.js';
import { ServicoSessao } from './servico-sessao.js';

const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';
const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o2';
const REDE = 'rede-teste';
const EST = 'smgent';
const SUFIXO = randomUUID().slice(0, 6);
const MIGRADA = `teste.smg${SUFIXO}`;
const PROVISORIA = `teste.spv${SUFIXO}`;
const TENTATIVAS = `teste.stt${SUFIXO}`;
const LEVE = { memoria: 8192, passes: 1, paralelismo: 1 };
const SAL = 'Sál9';
const ANTIGA = 'Antiga#São1';

let nucleo: NucleoProprio;
let sessao: ServicoSessao;
let identidade: ServicoIdentidade;
const ids: Record<string, number> = {};
const avisos: string[] = [];

const credencial = (login: string) =>
  nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'teste-smg' }, (l) =>
    l.uma<Record<string, unknown>>(
      `SELECT c.algoritmo, c.sal_origem, c.origem, c.troca_obrigatoria, u.exige_troca_senha
         FROM credencial_usuario c JOIN usuario u ON u.id = c.usuario_id WHERE u.login = ?`,
      [login],
    ),
  );
const entrar = (login: string, senha: string, codigoSegundoFator?: string) =>
  sessao.entrar({ estabelecimento: EST, login, senha, codigoSegundoFator }, REDE);
const nova = () => `Nova#${randomUUID().slice(0, 12)}Zq7`;

describe.skipIf(SEM_BANCO)(
  'entrada com a senha migrada, a provisória e o segundo fator (banco próprio)',
  () => {
    const provisoria = nova();

    beforeAll(async () => {
      nucleo = new NucleoProprio();
      const resumo = resumoDaOrigem(ANTIGA, SAL, 'sha1-sal-senha') as string;
      await nucleo.escrever({ cliente: CLIENTE, correlacao: 'preparo-smg' }, async (e) => {
        const agora = new Date();
        const est =
          (await e.uma<{ id: number }>('SELECT id FROM estabelecimento WHERE codigo = ?', [EST]))?.id ??
          (await e.inserir(
            'INSERT INTO estabelecimento (codigo, nome_fantasia, razao_social, criado_em) VALUES (?, ?, ?, ?)',
            [EST, 'Hospital sintético da entrada', 'Hospital sintético da entrada (fictício)', agora],
          ));
        for (const login of [MIGRADA, PROVISORIA, TENTATIVAS]) {
          const id = await e.inserir(
            'INSERT INTO usuario (login, nome, dispensa_cpf, exige_troca_senha, criado_em) VALUES (?, ?, TRUE, TRUE, ?)',
            [login, 'Conta sintética da entrada', agora],
          );
          ids[login] = id;
          await e.inserir(
            "INSERT INTO usuario_estabelecimento (usuario_id, estabelecimento_id, vigencia_inicio, criado_em) VALUES (?, ?, '2020-01-01', ?)",
            [id, est, agora],
          );
          if (login === PROVISORIA)
            await e.inserir(
              `INSERT INTO credencial_usuario (usuario_id, resumo_senha, senha_alterada_em, troca_obrigatoria, criado_em)
             VALUES (?, ?, ?, TRUE, ?)`,
              [id, await cifrarSenha(provisoria, LEVE), agora, agora],
            );
          else
            await e.inserir(
              `INSERT INTO credencial_usuario (usuario_id, algoritmo, resumo_senha, sal_origem, senha_alterada_em,
                troca_obrigatoria, regravar_no_login, origem, criado_em)
             VALUES (?, ?, ?, ?, '2020-02-01', TRUE, TRUE, 'migracao', ?)`,
              [id, ALGORITMO_SENHA_MIGRADA, await cifrarSenha(resumo, LEVE), SAL, agora],
            );
        }
      });
      const fonte = new FonteAcessoPropria(nucleo, CLIENTE, REDE, (m) => avisos.push(m));
      await fonte.carregar();
      const executor = nucleo.criarExecutor();
      const tardia = new IdentidadeTardia(true);
      identidade = new ServicoIdentidade({
        porta: new PortaIdentidadePropria(nucleo, CLIENTE),
        chave: Buffer.alloc(32, 7),
        emissor: 'Produto sintético',
        argon2: LEVE,
        aviso: (m) => avisos.push(m),
      });
      tardia.ligar(identidade);
      sessao = new ServicoSessao(fonte, new ArmazemMemoria(), () => Date.now(), {
        senha: portaSenhaDoNucleo(nucleo, () => executor, CLIENTE),
        segundoFatorAplicativo: tardia,
      });
    }, 60_000);

    afterAll(async () => {
      // A trilha é imutável: a conta fica, inativa e sem credencial nem segundo fator.
      const contas = Object.values(ids);
      if (contas.length)
        await nucleo.escrever({ cliente: CLIENTE, correlacao: 'limpeza-smg' }, async (e) => {
          const em = contas.map(() => '?').join(',');
          await e.executar(`DELETE FROM segundo_fator_usuario WHERE usuario_id IN (${em})`, contas);
          await e.executar(`DELETE FROM credencial_usuario WHERE usuario_id IN (${em})`, contas);
          await e.executar(`UPDATE usuario SET situacao = 'inativo' WHERE id IN (${em})`, contas);
        });
      await nucleo?.encerrar();
    });

    it('a senha migrada entra só para a troca, é regravada e a troca encerra a exigência', async () => {
      const recusada = { tipo: 'credencial-invalida' };
      await expect(entrar(MIGRADA, `${ANTIGA}x`)).rejects.toMatchObject(recusada);
      // O resumo da origem, se vazar, não é senha.
      const vazado = resumoDaOrigem(ANTIGA, SAL, 'sha1-sal-senha') as string;
      await expect(entrar(MIGRADA, vazado)).rejects.toMatchObject(recusada);

      expect((await entrar(MIGRADA, ANTIGA)).sessao.trocaSenha).toBe('senha-migrada');
      expect(avisos).toContain('senha migrada conferida');
      const regravada = await credencial(MIGRADA);
      expect(regravada).toMatchObject({ algoritmo: 'argon2id', sal_origem: null, origem: 'migracao' });

      // Saiu sem trocar: a entrada seguinte continua exigindo.
      const r = await entrar(MIGRADA, ANTIGA);
      expect(r.sessao.trocaSenha).toBe('senha-migrada');
      const escolhida = nova();
      const t = await sessao.trocarSenha(r.idSessao, REDE, { senhaAtual: ANTIGA, senhaNova: escolhida });
      expect(t.trocaSenha).toBeNull();
      expect((await entrar(MIGRADA, escolhida)).sessao.trocaSenha).toBeNull();
      await expect(entrar(MIGRADA, ANTIGA)).rejects.toMatchObject(recusada);
      const fim = await credencial(MIGRADA);
      expect(fim?.['origem']).toBe('sistema');
      expect([Number(fim?.['troca_obrigatoria']), Number(fim?.['exige_troca_senha'])]).toEqual([0, 0]);
    });

    it('a troca da senha provisória encerra a exigência; com o segundo fator, a entrada pede o código', async () => {
      const r = await entrar(PROVISORIA, provisoria);
      expect(r.sessao.trocaSenha).toBe('senha-provisoria');
      const escolhida = nova();
      await sessao.trocarSenha(r.idSessao, REDE, { senhaAtual: provisoria, senhaNova: escolhida });
      expect((await entrar(PROVISORIA, escolhida)).sessao.trocaSenha).toBeNull();

      const ator = {
        rede: REDE,
        hospital: EST,
        login: PROVISORIA,
        idUsuario: ids[PROVISORIA] as number,
        estacao: null,
        correlacao: `teste-smg-${SUFIXO}`,
      };
      const { segredo } = await identidade.iniciarCadastro(ator);
      // O passo anterior confirma; o atual fica para a entrada (cada código vale uma vez).
      const agora = Date.now();
      await identidade.confirmarCadastro(ator, codigoTotp(segredo, agora - 30_000));
      await expect(entrar(PROVISORIA, escolhida)).rejects.toMatchObject({ codigo: 'segundo-fator-codigo' });
      await expect(entrar(PROVISORIA, escolhida, '000000')).rejects.toMatchObject({
        tipo: expect.stringMatching(/segundo-fator/),
      });
      const com = await entrar(PROVISORIA, escolhida, codigoTotp(segredo, Date.now()));
      expect(com.sessao.segundoFator?.cadastrado).toBe(true);
    });

    it('tentativas erradas fecham a porta da conta migrada, mesmo com a senha certa depois', async () => {
      for (let i = 0; i < 12; i++) {
        const e = await entrar(TENTATIVAS, `errada${i}`).catch((x: unknown) => x as { tipo: string });
        if ('tipo' in e && e.tipo === 'muitas-tentativas') break;
      }
      await expect(entrar(TENTATIVAS, ANTIGA)).rejects.toMatchObject({ tipo: 'muitas-tentativas' });
    });
  },
);
