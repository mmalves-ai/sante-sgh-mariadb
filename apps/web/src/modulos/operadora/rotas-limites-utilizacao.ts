// Rota do limite de utilização por período (P10-08, 08-SGO L98, C2-116), aberta pelo atalho da tela de regras de
// coparticipação. A rota exige a permissão de leitura; o servidor confere de novo.
import type { RouteRecordRaw } from 'vue-router';

export const rotasLimitesUtilizacao: RouteRecordRaw[] = [
  {
    path: '/operadora/limites-utilizacao',
    name: 'operadora.limites-utilizacao',
    component: () => import('./telas/LimitesUtilizacaoTela.vue'),
    meta: { permissao: 'operadora.beneficiario.ler' },
  },
];
