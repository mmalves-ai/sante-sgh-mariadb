<script lang="ts">
import { shallowReactive } from 'vue';

/** As recusas por falta de vínculo na tela agora: várias leituras recusam juntas e só a primeira mostra a oferta. */
const recusas = shallowReactive<{ readonly erro: () => unknown }[]>([]);
/** As recusas já atendidas por um acesso aberto, com o fim dele: a tela que guarda o erro da gravação não oferece de novo. */
const atendidas = shallowReactive(new WeakMap<object, string>());
</script>

<script setup lang="ts">
// O erro das telas do prontuário. Quando o servidor recusa por falta de vínculo com o paciente (ou por paciente com
// acesso restrito) e oferece o acesso de emergência, quem tem a permissão abre daqui o diálogo; aberto o acesso, só as
// leituras recusadas são refeitas (as que já estão na tela ficam, e com elas o que foi digitado) e a recusa de uma
// gravação dá lugar à confirmação, com o pedido de gravar de novo. A tela só mostra: o servidor decide de novo.
import { type EmergenciaAberta, PERMISSOES_ACESSO, tipoDoProblema } from '@sgh/contratos';
import { SanteAlerta, SanteBotao } from '@sgh/ui';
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
const eu = { erro: () => props.erro };
const dialogo = ref(false);

const paciente = computed(() => {
  const p = rota?.params['paciente'];
  const n = Number(Array.isArray(p) ? p[0] : p);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
});
const fimDoAcesso = computed(() => (props.erro instanceof ErroApi ? atendidas.get(props.erro) : undefined));
const textoAberto = computed(() => {
  const fim = new Date(fimDoAcesso.value ?? '');
  return Number.isNaN(fim.getTime())
    ? t('aberto')
    : t('abertoAte', { hora: fim.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) });
});
const oferece = computed(
  () =>
    fimDoAcesso.value === undefined &&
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

async function aposAbrir(aberta: EmergenciaAberta): Promise<void> {
  dialogo.value = false;
  for (const r of [...recusas]) {
    const e = r.erro();
    if (e instanceof ErroApi) atendidas.set(e, aberta.fim);
  }
  // As demais leituras só ficam vencidas: refazê-las agora redesenharia o formulário em digitação.
  await cliente.invalidateQueries({ refetchType: 'none' });
  await cliente.refetchQueries({ type: 'active', predicate: (q) => q.state.status === 'error' });
}
</script>

<template>
  <div class="erro-prontuario">
    <p v-if="fimDoAcesso !== undefined" class="aberto" role="status" data-testid="acesso-emergencia-aberto">
      <SanteAlerta variante="info" :texto="textoAberto" />
    </p>
    <MensagemErro v-else :erro="props.erro" />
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
.oferta p,
.aberto {
  margin: 0;
}
</style>
