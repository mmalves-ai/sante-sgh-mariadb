// Agenda em memória (dev e ci): marca também para o paciente cadastrado na sessão pelo módulo cadastro (antes só os da
// massa existiam, e a marcação respondia "Paciente não encontrado"). Dados SINTÉTICOS.
import { afterEach, describe, expect, it } from 'vitest';
import { lembrarCadastroMemoria, PortaCadastroMemoria } from '../cadastro/porta-memoria.js';
import { lerPacientesDaMemoria } from './modulo.js';
import type { ContextoAgenda } from './porta.js';

const ctx = { rede: 'r', hospital: 'aa' } as ContextoAgenda;
afterEach(() => lembrarCadastroMemoria(null as unknown as PortaCadastroMemoria));

describe('pacientes da agenda em memória', () => {
  it('os da massa e os do cadastro da sessão; o que não existe em nenhum fica de fora', async () => {
    expect((await lerPacientesDaMemoria(ctx, [1001, 2001])).map((p) => p.id)).toEqual([1001]);
    const porta = new PortaCadastroMemoria();
    porta.lerPacientes = async (_c, ids) =>
      ids
        .filter((id) => id === 2001)
        .map((id) => ({ id, nome: 'NOVO SINTETICO', prontuario: 77, ativo: true }) as never);
    lembrarCadastroMemoria(porta);
    const r = await lerPacientesDaMemoria(ctx, [1001, 2001, 9999]);
    expect(r.map((p) => [p.id, p.prontuario])).toEqual([
      [1001, 9001],
      [2001, 77],
    ]);
  });
});
