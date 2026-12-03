// C2-023-a: a listagem das credenciais de mensageria diz se a credencial é da rede (sem estabelecimento).
import { describe, expect, it } from 'vitest';
import { credencialMensageriaDaLinha } from './mensagens-paciente-propria.js';

const linha = (estabelecimento: number | null): Record<string, unknown> => ({
  id: 7,
  estabelecimento_id: estabelecimento,
  codigo: 'hal-ai',
  nome: 'Plataforma Hal-AI',
  identificador_cliente: 'cli-1',
  situacao: 'ativo',
  login: 'svc.halai',
  sistema_ativo: 1,
  prefixo: 'abcd',
  valida_desde: null,
  com_escopo: 1,
});

describe('credencialMensageriaDaLinha (C2-023-a)', () => {
  it('sem estabelecimento: credencial da rede', () => {
    const c = credencialMensageriaDaLinha(linha(null));
    expect(c.daRede).toBe(true);
    expect(c.comEscopo).toBe(true);
    expect(c.usuarioTecnico).toBe('svc.halai');
  });
  it('com estabelecimento: credencial própria do estabelecimento', () => {
    expect(credencialMensageriaDaLinha(linha(3)).daRede).toBe(false);
  });
});
