// Resolvedores do acesso restrito: fatia servico-social (C2-011). Formato e regras em ./tipos.ts.
// O dado social do paciente (risco, vulnerabilidades, rede de apoio, parecer) é sensível: o módulo entrou em
// MODULOS_CLINICOS_RESTRITOS. A fila e a conferência da gravação não têm id na rota (a fila tem os nomes mascarados).
import type { FatiaResolvedores } from './tipos.js';

export const fatia: FatiaResolvedores = {
  recursos: {
    'registro-social': 'SELECT paciente_id FROM registro_social WHERE id = ?',
  },
  rotas: [
    { rota: /^\/api\/servico-social\/internacoes\/:reg(?:\/|$)/, param: 'reg', recurso: 'internacao' },
    { rota: /^\/api\/servico-social\/registros\/:id(?:\/|$)/, param: 'id', recurso: 'registro-social' },
  ],
  semPaciente: [],
};
