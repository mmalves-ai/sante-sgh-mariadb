// Resolvedores do acesso restrito: fatia pep-nutricao-farmacia (C2-011). Formato e regras em ./tipos.ts.
// recursos: { 'tipo-do-recurso': 'SELECT paciente_id FROM tabela WHERE id = ?' }
// rotas: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, param: 'id', recurso: 'tipo-do-recurso' }
// semPaciente: { rota: /^\/api\/<modulo>\/<caminho>\/:id(?:\/|$)/, motivo: 'catálogo de ... (sem dado de paciente)' }
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {},
  rotas: [],
  semPaciente: [],
};
