<script setup lang="ts">
// Diálogo de quebra de vidro (M06, regra 8; cap-08 §8.5): aviso de que o acesso é excepcional e auditado,
// motivo da lista do hospital, justificativa curta obrigatória (CP1252, o mesmo validador do servidor), a senha de
// novo (reautenticação) e o prazo. O alerta ao Auditor sai pelo servidor (fila e-mail). A permissão é
// acesso.emergencia.solicitar (só perfil assistencial com conselho; a tela só mostra, o servidor decide).
import { type EmergenciaAberta } from '@sgh/contratos';
import { SanteAlerta, SanteBotao, SanteCampoTexto, SanteDialogo, SanteSelecao } from '@sgh/ui';
import { useQuery } from '@tanstack/vue-query';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { abrirEmergencia, lerMotivosEmergencia } from '../api-acesso.js';

const props = defineProps<{ idPaciente: number; atendimento?: number }>();
const visivel = defineModel<boolean>('visivel', { required: true });
const emit = defineEmits<{ aberta: [EmergenciaAberta] }>();
const { t } = useI18n();
const motivo = ref<string | null>(null);
const justificativa = ref('');
const senha = ref('');
const enviando = ref(false);
const erro = ref<unknown>(null);
const motivos = useQuery({
  queryKey: ['acesso', 'emergencia', 'motivos'],
  queryFn: () => lerMotivosEmergencia(),
  enabled: visivel,
});
const opcoes = computed(() =>
  (motivos.data.value?.motivos ?? []).map((m) => ({ valor: m.codigo, rotulo: m.descricao })),
);
const pronto = computed(
  () => motivo.value !== null && justificativa.value.trim().length >= 15 && senha.value.length > 0,
);
// Fechado (aberto ou cancelado): nem a senha nem a justificativa ficam na tela para a próxima vez.
watch(visivel, (v) => {
  if (v) return;
  motivo.value = null;
  justificativa.value = '';
  senha.value = '';
  erro.value = null;
});

async function confirmar(): Promise<void> {
  if (!pronto.value || motivo.value === null || enviando.value) return;
  enviando.value = true;
  erro.value = null;
  try {
    const r = await abrirEmergencia({
      idPaciente: props.idPaciente,
      ...(props.atendimento ? { atendimento: props.atendimento } : {}),
      motivo: motivo.value,
      justificativa: justificativa.value.trim(),
      senha: senha.value,
    });
    emit('aberta', r);
    visivel.value = false;
  } catch (e) {
    senha.value = '';
    erro.value = e;
  } finally {
    enviando.value = false;
  }
}
</script>

<template>
  <SanteDialogo v-model:visivel="visivel" :titulo="t('acesso.emergencia.titulo')">
    <form class="quebra-vidro" data-testid="dialogo-quebra-vidro" @submit.prevent="confirmar">
      <SanteAlerta variante="aviso" :texto="t('acesso.emergencia.aviso')" />
      <MensagemErro v-if="motivos.isError.value" :erro="motivos.error.value" />
      <SanteSelecao
        v-model="motivo"
        :rotulo="t('acesso.emergencia.motivo')"
        :opcoes="opcoes"
        data-testid="quebra-vidro-motivo"
      />
      <SanteCampoTexto
        v-model="justificativa"
        :rotulo="t('acesso.emergencia.justificativa')"
        :max-bytes="500"
        multilinha
        obrigatorio
      />
      <label class="quebra-vidro__senha">
        <span>{{ t('acesso.emergencia.senha') }}</span>
        <input v-model="senha" type="password" autocomplete="current-password" required />
      </label>
      <p>{{ t('acesso.emergencia.prazo') }}</p>
      <MensagemErro v-if="erro" :erro="erro" />
      <div class="quebra-vidro__acoes">
        <SanteBotao
          :rotulo="t('acesso.emergencia.cancelar')"
          variante="secundario"
          @acionar="visivel = false"
        />
        <SanteBotao
          :rotulo="t('acesso.emergencia.confirmar')"
          tipo="submit"
          :desabilitado="!pronto || enviando"
        />
      </div>
    </form>
  </SanteDialogo>
</template>

<style scoped>
.quebra-vidro {
  display: grid;
  gap: var(--sgh-espaco-3);
}
.quebra-vidro__senha {
  display: grid;
  gap: var(--sgh-espaco-1);
}
.quebra-vidro__acoes {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: var(--sgh-espaco-2);
}
</style>
