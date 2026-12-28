// 01-ADM L62: a chave do dispositivo (WebAuthn com biometria local) como passo da entrada. Fonte sintética: a conta
// fictícia do teste.spec-util e um autenticador simulado; o desafio passa pelo armazém em memória (uso único).
import { AutenticadorWebAuthnSimulado, type CredencialCadastrada } from '@sgh/dominio-acesso';
import { describe, expect, it } from 'vitest';
import { AcessoEmailController } from '../modulos/acesso/acesso-email.controller.js';
import { CABECALHO_CSRF, COOKIE_CSRF } from './cookies.js';
import type { ServicosAcessoEmail } from './acesso-email-proprio.js';
import { SegundoFatorEmailTardio } from './acesso-email-tardio.js';
import { ArmazemMemoria } from './armazem.js';
import type { MetodoSegundoFator } from './codigo-email.js';
import {
  type CredencialDispositivoPropria,
  ServicoDispositivoSegundoFator,
} from './dispositivo-segundo-fator.js';
import { ErroSessao, type Desfecho2faSessao } from './servico-sessao.js';
import { REDE, entrada, montar } from './teste.spec-util.js';

const SERVIDOR = 'hospital.exemplo';
const ORIGEM = 'https://hospital.exemplo:5310';

function cenario(metodo: MetodoSegundoFator = 'dispositivo', politica?: { atual: Desfecho2faSessao }) {
  const guardadas: { id: number; c: CredencialCadastrada; contador: number; revogada: boolean }[] = [];
  const porta = {
    idUsuario: () => Promise.resolve(1),
    listar: () =>
      Promise.resolve(
        guardadas
          .filter((g) => !g.revogada)
          .map((g) => ({ id: g.id, nome: 'x', criadoEm: '2026-11-26T00:00:00.000Z', ultimoUsoEm: null })),
      ),
    ativas: () =>
      Promise.resolve(
        guardadas
          .filter((g) => !g.revogada)
          .map((g) => ({
            id: g.id,
            idCredencial: g.c.idCredencial,
            chavePublica: g.c.chavePublica,
            contador: g.contador,
          })),
      ),
    incluir: (_a: unknown, c: CredencialCadastrada) => {
      const id = guardadas.length + 1;
      guardadas.push({ id, c, contador: c.contador, revogada: false });
      return Promise.resolve({ id });
    },
    registrarUso: (_a: unknown, id: number, contador: number) => {
      guardadas.find((g) => g.id === id)!.contador = contador;
      return Promise.resolve();
    },
    revogar: (_a: unknown, id: number) => {
      guardadas.find((g) => g.id === id)!.revogada = true;
      return Promise.resolve();
    },
  } as unknown as CredencialDispositivoPropria;
  const dispositivo = new ServicoDispositivoSegundoFator(porta, new ArmazemMemoria(), `${ORIGEM}/`);
  const gancho = new SegundoFatorEmailTardio();
  gancho.ligar({
    preferencia: { metodo: () => Promise.resolve(metodo) },
    dispositivo,
    codigoUsuario: null,
    recuperacaoPlataforma: null,
  } as unknown as ServicosAcessoEmail);
  const { servico } = montar({
    config: {
      segundoFatorEmail: gancho,
      ...(politica
        ? { segundoFatorAplicativo: { segundoFatorNoLogin: () => Promise.resolve(politica.atual) } }
        : {}),
    },
  });
  return { servico, dispositivo, guardadas };
}

async function cadastrar(d: ServicoDispositivoSegundoFator): Promise<AutenticadorWebAuthnSimulado> {
  const disp = new AutenticadorWebAuthnSimulado(-7, 3);
  const ator = { rede: REDE, hospital: 'aa', login: 'SINT.USUARIO', estacao: null, correlacao: 'c' };
  const op = await d.iniciarCadastro('sessao-cadastro', ator, 'Conta fictícia');
  await d.concluirCadastro(
    'sessao-cadastro',
    ator,
    disp.cadastrar(op.challenge, ORIGEM, SERVIDOR),
    'Celular',
  );
  return disp;
}

async function desafioDaRecusa(p: Promise<unknown>): Promise<string> {
  const e = await p.then(
    () => null,
    (x: unknown) => x,
  );
  expect(e).toBeInstanceOf(ErroSessao);
  const erro = e as ErroSessao;
  expect(erro).toMatchObject({ tipo: 'segundo-fator-necessario', codigo: 'segundo-fator-dispositivo' });
  const opcoes = erro.dados?.['opcoesDispositivo'] as { challenge: string; allowCredentials: unknown[] };
  expect(opcoes.allowCredentials).toHaveLength(1);
  return opcoes.challenge;
}

describe('chave do dispositivo como passo da entrada', () => {
  it('sem assinatura: devolve o desafio; com a assinatura do aparelho cadastrado, entra', async () => {
    const { servico, dispositivo, guardadas } = cenario();
    const disp = await cadastrar(dispositivo);
    const desafio = await desafioDaRecusa(servico.entrar(entrada('SINT.USUARIO'), REDE));
    const r = await servico.entrar(
      { ...entrada('SINT.USUARIO'), respostaDispositivo: disp.validar(desafio, ORIGEM, SERVIDOR) },
      REDE,
    );
    expect(r.sessao.usuario.login).toBe('SINT.USUARIO');
    expect(guardadas[0]!.contador).toBeGreaterThan(3);
  });

  it('assinatura repetida (desafio já usado) ou de outra origem: recusa como dispositivo inválido', async () => {
    const { servico, dispositivo } = cenario();
    const disp = await cadastrar(dispositivo);
    const desafio = await desafioDaRecusa(servico.entrar(entrada('SINT.USUARIO'), REDE));
    const resposta = disp.validar(desafio, ORIGEM, SERVIDOR);
    await servico.entrar({ ...entrada('SINT.USUARIO'), respostaDispositivo: resposta }, REDE);
    await expect(
      servico.entrar({ ...entrada('SINT.USUARIO'), respostaDispositivo: resposta }, REDE),
    ).rejects.toMatchObject({ codigo: 'segundo-fator-dispositivo-invalido' });
    const outro = await desafioDaRecusa(servico.entrar(entrada('SINT.USUARIO'), REDE));
    await expect(
      servico.entrar(
        {
          ...entrada('SINT.USUARIO'),
          respostaDispositivo: disp.validar(outro, 'https://falso.exemplo', SERVIDOR),
        },
        REDE,
      ),
    ).rejects.toMatchObject({ codigo: 'segundo-fator-dispositivo-invalido' });
  });

  it('todos os aparelhos revogados: segue o fluxo do aplicativo (não pede o dispositivo)', async () => {
    const { servico, dispositivo, guardadas } = cenario();
    await cadastrar(dispositivo);
    guardadas[0]!.revogada = true;
    const r = await servico.entrar(entrada('SINT.USUARIO'), REDE);
    expect(r.sessao.usuario.login).toBe('SINT.USUARIO');
  });

  it('quem escolheu o aplicativo nunca recebe o desafio do dispositivo', async () => {
    const { servico, dispositivo } = cenario('aplicativo');
    await cadastrar(dispositivo);
    const r = await servico.entrar(entrada('SINT.USUARIO'), REDE);
    expect(r.sessao.usuario.login).toBe('SINT.USUARIO');
  });
});

describe('chave do dispositivo e a política do aplicativo (nunca rebaixa o fator)', () => {
  const info = {
    cadastrado: false,
    disponivel: true,
    exigencia: 'opcional' as const,
    prazoAdesaoAte: null,
  };

  it('política opcional: a entrada pede o dispositivo, não o aplicativo', async () => {
    const { servico, dispositivo } = cenario('dispositivo', { atual: { tipo: 'entrar', info } });
    const disp = await cadastrar(dispositivo);
    const desafio = await desafioDaRecusa(servico.entrar(entrada('SINT.USUARIO'), REDE));
    const r = await servico.entrar(
      { ...entrada('SINT.USUARIO'), respostaDispositivo: disp.validar(desafio, ORIGEM, SERVIDOR) },
      REDE,
    );
    expect(r.sessao.segundoFator).toMatchObject({ exigencia: 'opcional' });
  });

  it('aplicativo ativo: pede o código dele; aplicativo exigido e sem cadastro: recusa pelo cadastro', async () => {
    for (const [tipo, codigo] of [
      ['codigo-necessario', 'segundo-fator-codigo'],
      ['cadastro-obrigatorio', 'segundo-fator-cadastro'],
    ] as const) {
      const { servico, dispositivo } = cenario('dispositivo', { atual: { tipo } });
      await cadastrar(dispositivo);
      await expect(servico.entrar(entrada('SINT.USUARIO'), REDE)).rejects.toMatchObject({ codigo });
    }
  });

  it('a escolha do método segue a situação de agora, não a da entrada', async () => {
    const politica: { atual: Desfecho2faSessao } = { atual: { tipo: 'entrar', info } };
    const { servico } = cenario('aplicativo', politica);
    const e = await servico.entrar(entrada('SINT.USUARIO'), REDE);
    const lido = await servico.ler(e.idSessao, REDE);
    const cookie = `sgh_sessao=${e.idSessao}; __Host-sgh_sessao=${e.idSessao}; ${COOKIE_CSRF}=${e.csrf}`;
    const req = { headers: { cookie, [CABECALHO_CSRF]: e.csrf } };
    const gravados: string[] = [];
    const controle = new AcessoEmailController(
      { ambiente: 'ci' } as never,
      servico,
      { resolver: () => REDE } as never,
      {
        preferencia: {
          metodo: () => Promise.resolve(gravados.at(-1) ?? 'aplicativo'),
          escolher: (_a: unknown, m: string) => {
            gravados.push(m);
            return Promise.resolve({ anterior: 'aplicativo' });
          },
        },
        codigoUsuario: {},
      } as never,
    );
    expect(lido!.registro.segundoFator).toMatchObject({ cadastrado: false });
    expect(await controle.escolherMetodoSegundoFator({ metodo: 'dispositivo' }, req)).toMatchObject({
      metodo: 'dispositivo',
      aplicativoPrevalece: false,
      motivoSoAplicativo: null,
    });
    // O aplicativo é ativado nesta mesma sessão: a tela diz que ele prevalece e a escolha é recusada com o motivo.
    politica.atual = { tipo: 'codigo-necessario' };
    const tela = await controle.metodoSegundoFator(req);
    expect(tela.aplicativoPrevalece).toBe(true);
    expect(tela.motivoSoAplicativo).toMatch(/já usa o aplicativo/);
    await expect(controle.escolherMetodoSegundoFator({ metodo: 'dispositivo' }, req)).rejects.toMatchObject({
      extras: { codigo: 'politica-exige-aplicativo' },
    });
    expect(gravados).toEqual(['dispositivo']);
    // A política venceu e a conta não tem o aplicativo: a tela avisa antes da próxima entrada.
    politica.atual = { tipo: 'cadastro-obrigatorio' };
    expect((await controle.metodoSegundoFator(req)).motivoSoAplicativo).toMatch(/exige o código/);
    // Removido o aplicativo, a escolha volta a valer sem sair e entrar de novo.
    politica.atual = { tipo: 'entrar', info };
    await controle.escolherMetodoSegundoFator({ metodo: 'dispositivo' }, req);
    expect(gravados).toHaveLength(2);
  });
});
