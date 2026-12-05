// P10 P04: canal push da comunicação com o paciente — o destino é o aparelho cadastrado, com consentimento.
import { describe, expect, it } from 'vitest';
import {
  type ContatoPaciente,
  escolherDestino,
  podePedirEnvio,
  podeRevogarAparelho,
  validarRevogacaoAparelho,
  validarAparelhoComunicacao,
} from './mensagens-paciente.js';

const aparelho = (endereco: string, aceita = true, principal = false): ContatoPaciente => ({
  tipo: 'aparelho',
  endereco,
  principal,
  aceitaComunicacao: aceita,
  usaAplicativo: true,
});
const telefone: ContatoPaciente = {
  tipo: 'telefone',
  endereco: '11987654321',
  principal: true,
  aceitaComunicacao: true,
  usaAplicativo: true,
};

const pedido = (e: ReturnType<typeof escolherDestino>) =>
  podePedirEnvio({
    canal: 'push',
    destino: e.destino,
    destinoNoCadastro: e.noCadastro,
    exigeConsentimento: true,
    temConsentimento: e.consentido,
    descadastradoNoCanal: false,
    maximoEnviosPaciente: null,
    enviosDaRegraAoPaciente: 0,
    regraAtiva: true,
  }).map((x) => x.codigo);

describe('canal push: destino pelo aparelho cadastrado', () => {
  it('sem destino pedido, usa o aparelho com consentimento (nunca o telefone)', () => {
    const e = escolherDestino(
      'push',
      [telefone, aparelho('aparelho-sem-aceite', false), aparelho('aparelho-ok-123')],
      null,
    );
    expect(e).toEqual({ destino: 'aparelho-ok-123', noCadastro: true, consentido: true });
    expect(pedido(e)).toEqual([]);
  });

  it('sem aparelho cadastrado, recusa por falta de contato', () => {
    const e = escolherDestino('push', [telefone], null);
    expect(e.destino).toBeNull();
    expect(pedido(e)).toContain('sem-contato');
  });

  it('identificador solto, fora do cadastro, é recusado', () => {
    const e = escolherDestino('push', [aparelho('aparelho-ok-123')], 'outro-aparelho-999');
    expect(e.noCadastro).toBe(false);
    expect(pedido(e)).toContain('destino-fora-do-cadastro');
  });

  it('destino pedido igual ao aparelho cadastrado é aceito', () => {
    const e = escolherDestino('push', [aparelho('aparelho-ok-123')], ' aparelho-ok-123 ');
    expect(e).toEqual({ destino: 'aparelho-ok-123', noCadastro: true, consentido: true });
  });

  it('o aparelho principal vem primeiro', () => {
    const e = escolherDestino(
      'push',
      [aparelho('aparelho-aaa-1'), aparelho('aparelho-bbb-2', true, true)],
      null,
    );
    expect(e.destino).toBe('aparelho-bbb-2');
  });
});

describe('cadastro do aparelho', () => {
  it('aceita identificador, plataforma e consentimento válidos', () => {
    expect(
      validarAparelhoComunicacao({
        identificador: 'aparelho-ok-123',
        plataforma: 'android',
        aceitaComunicacao: true,
      }),
    ).toEqual([]);
  });

  it('recusa identificador curto, plataforma desconhecida e falta de consentimento', () => {
    const e = validarAparelhoComunicacao({ identificador: 'abc', plataforma: 'S', aceitaComunicacao: false });
    expect(e.map((x) => x.codigo)).toEqual([
      'identificador-invalido',
      'plataforma-invalida',
      'sem-consentimento',
    ]);
  });

  it('só revoga o aparelho ativo', () => {
    expect(podeRevogarAparelho(null)).toBe(true);
    expect(podeRevogarAparelho('2026-12-05T10:00:00.000Z')).toBe(false);
  });

  it('revogar exige o motivo e recusa o motivo acima do limite (sem cortar)', () => {
    expect(validarRevogacaoAparelho('  ').map((e) => e.codigo)).toEqual(['motivo-obrigatorio']);
    expect(validarRevogacaoAparelho(undefined).map((e) => e.codigo)).toEqual(['motivo-obrigatorio']);
    expect(validarRevogacaoAparelho('x'.repeat(501)).map((e) => e.codigo)).toEqual(['motivo-longo']);
    expect(validarRevogacaoAparelho(' Paciente pediu ')).toEqual([]);
  });
});
