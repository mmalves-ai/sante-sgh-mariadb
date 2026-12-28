<script lang="ts">
import { shallowReactive } from 'vue';

/** As recusas por falta de vínculo na tela agora: várias leituras recusam juntas e só a primeira mostra a oferta. */
const recusas = shallowReactive<symbol[]>([]);
</script>

<script setup lang="ts">
// O erro das telas do prontuário. Quando o servidor recusa por falta de vínculo com o paciente (ou por paciente com
// acesso restrito) e oferece o acesso de emergência, quem tem a permissão abre daqui o diálogo; aberto o acesso, as
// leituras da tela são refeitas e o que já foi digitado continua. A tela só mostra: o servidor decide de novo.
import { type EmergenciaAberta, PERMISSOES_ACESSO, tipoDoProblema } from '@sgh/contratos';
import { SanteBotao } from '@sgh/ui';
import { useQueryClient } from '@tanstack/vue-query';
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';
import { ErroApi } from '../../../casca/erros/problem-details.js';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { pode } from '../../../casca/sessao/pode.js';
import QuebraVidroDialogo from '../../acesso/componentes/QuebraVidroDialogo.vue';
import { i18nErroProntuario } from '../i18n-erro-prontuario.js';

const props = defineProps<{ erro: unknown }>();
const { t } = useI18n({ useScope: 'local', messages: i18nErroProntuario });
const rota = useRoute();
const cliente = useQueryClient();
const eu = Symbol('recusa');
const dialogo = ref(false);

const paciente = computed(() => {
  const p = rota?.params['paciente'];
  const n = Number(Array.isArray(p) ? p[0] : p);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
});
const oferece = computed(
  () =>
    props.erro instanceof ErroApi &&
    !!props.erro.problema &&
    tipoDoProblema(props.erro.problema) === 'sem-vinculo' &&
    props.erro.problema['quebraDeVidro'] === true &&
    paciente.value !== null &&
    pode(PERMISSOES_ACESSO.emergenciaSolicitar),
);
function sair(): void {
  const i = recusas.indexOf(eu);
  if (i !== -1) recusas.splice(i, 1);
}
watch(
  oferece,
  (v) => {
    sair();
    if (v) recusas.push(eu);
  },
  { immediate: true },
);
onBeforeUnmount(sair);
const mostra = computed(() => oferece.value && recusas[0] === eu);

async function aposAbrir(_: EmergenciaAberta): Promise<void> {
  dialogo.value = false;
  await cliente.invalidateQueries();
}
</script>

<template>
  <div class="erro-prontuario">
    <MensagemErro :erro="props.erro" />
    <div v-if="mostra && paciente !== null" class="oferta" data-testid="oferta-acesso-emergencia">
      <p>{{ t('texto') }}</p>
      <SanteBotao :rotulo="t('abrir')" data-testid="abrir-acesso-emergencia" @acionar="dialogo = true" />
      <QuebraVidroDialogo v-model:visivel="dialogo" :id-paciente="paciente" @aberta="aposAbrir" />
    </div>
  </div>
</template>

<style scoped>
.erro-prontuario,
.oferta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--sgh-espaco-2);
}
.oferta p {
  margin: 0;
}
</style>
