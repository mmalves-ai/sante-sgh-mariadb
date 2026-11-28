// Rascunho de alergia do autor (recusas da carga, fase 3) na porta EM MEMÓRIA (fonte sintética): a leitura só do autor
// com a ação "Confirmar" ou "Retirar", e a finalização pela mesma regra do domínio que a porta própria usa
// (conferirFinalizacaoRascunhoAlergia): retirar inativa a confirmada do mesmo agente, grava o passo 'inativacao' com o
// motivo e tira o rascunho da lista; retirada sem alergia ativa, confirmação duplicada, outro autor e versão velha
// recusam. Pacientes e agentes SINTÉTICOS.
import type { ContextoOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import type { ContextoDocs } from './documentos-porta.js';
import { PortaDocumentosMemoria } from './documentos-porta-memoria.js';
import { MOTIVO_RETIRADA_PELO_RASCUNHO } from './documentos-propria-operacoes.js';

const c: ContextoDocs = {
  cliente: 'demo',
  estabelecimento: null,
  usuario: null,
  correlacao: 'rascunho-alergia-memoria',
  rede: 'REDE',
  hospital: 'HOSP',
};
const ctx = { usuario: 1, login: 'SINT.MEDICO' } as unknown as ContextoOperacao;
const PACIENTE = 987_654; // sem alergia semeada na fonte sintética
const AUTOR = 1; // o idProfissional que a memória dá ao login sintético

async function codigo(p: Promise<unknown>): Promise<string> {
  try {
    await p;
    return 'gravou';
  } catch (e) {
    return (e as { problema?: { codigo?: string } }).problema?.codigo ?? String(e);
  }
}

function cenario() {
  const porta = new PortaDocumentosMemoria();
  const semear = (agenteId: number, retiradaProposta: boolean, profissional = AUTOR) =>
    porta.semearRascunhoAlergia(c.hospital, {
      paciente: PACIENTE,
      profissional,
      agenteId,
      agente: `AGENTE ${agenteId}`,
      retiradaProposta,
    });
  const finalizar = async (rascunho: number, versao?: string) =>
    porta.executar(
      c,
      'pep.finalizarRascunhoAlergia',
      { paciente: PACIENTE, rascunho, versao: versao ?? (await porta.versaoAlergias(c, PACIENTE)) },
      ctx,
    );
  return { porta, semear, finalizar };
}

describe('rascunho de alergia do autor (porta em memória)', () => {
  it('a leitura mostra só os rascunhos do autor, com a ação e o rótulo do domínio', async () => {
    const { porta, semear } = cenario();
    semear(1, false);
    semear(2, true);
    semear(3, false, 99);
    const r = await porta.rascunhosAlergia(c, PACIENTE, AUTOR);
    expect(r.map((x) => [x.acao, x.retiradaProposta])).toEqual([
      ['confirmar', false],
      ['retirar', true],
    ]);
    expect(r.map((x) => x.rotulo)).toEqual(['Confirmar alergia', 'Retirar alergia']);
    expect(await porta.rascunhosAlergia(c, PACIENTE, 99)).toHaveLength(1);
  });

  it('confirmar: a alergia entra ativa e o rascunho sai da lista do autor', async () => {
    const { porta, semear, finalizar } = cenario();
    const id = semear(1, false);
    expect(await codigo(finalizar(id))).toBe('gravou');
    const als = await porta.alergias(c, PACIENTE);
    expect(als.filter((a) => a.ativa).map((a) => a.agenteId)).toEqual([1]);
    expect(await porta.rascunhosAlergia(c, PACIENTE, AUTOR)).toEqual([]);
  });

  it('retirar: inativa a confirmada do mesmo agente, grava o passo inativação com o motivo e descarta o rascunho', async () => {
    const { porta, semear, finalizar } = cenario();
    await finalizar(semear(2, false));
    const [ativa] = await porta.alergias(c, PACIENTE);
    const retirar = semear(2, true);
    expect(await codigo(finalizar(retirar))).toBe('gravou');
    const [depois] = await porta.alergias(c, PACIENTE);
    expect(depois!.id).toBe(ativa!.id);
    expect(depois!.ativa).toBe(false);
    expect(depois!.motivoInativacao).toBe(MOTIVO_RETIRADA_PELO_RASCUNHO);
    const h = await porta.historicoAlergia(c, PACIENTE, ativa!.id);
    expect(h.passos.map((p) => [p.titulo, p.motivo])).toContainEqual([
      'Retirada da lista',
      MOTIVO_RETIRADA_PELO_RASCUNHO,
    ]);
    expect(await porta.rascunhosAlergia(c, PACIENTE, AUTOR)).toEqual([]);
    // Nunca cria outra alergia: só a que existia, agora inativa.
    expect(await porta.alergias(c, PACIENTE)).toHaveLength(1);
  });

  it('retirada sem alergia ativa do agente recusa (retirada-sem-alergia) e o rascunho fica', async () => {
    const { porta, semear, finalizar } = cenario();
    const id = semear(3, true);
    expect(await codigo(finalizar(id))).toBe('retirada-sem-alergia');
    expect(await porta.rascunhosAlergia(c, PACIENTE, AUTOR)).toHaveLength(1);
  });

  it('confirmar um agente já ativo recusa (duplicada)', async () => {
    const { semear, finalizar } = cenario();
    await finalizar(semear(4, false));
    expect(await codigo(finalizar(semear(4, false)))).toBe('duplicada');
  });

  it('rascunho de outro autor recusa; versão velha da lista recusa', async () => {
    const { semear, finalizar } = cenario();
    expect(await codigo(finalizar(semear(1, false, 99)))).toBe('rascunho-de-outro-autor');
    const id = semear(1, false);
    expect(await codigo(finalizar(id, '999'))).toBe('conflito-versao');
    expect(await codigo(finalizar(999_999))).toBe('registro-inexistente');
  });
});
