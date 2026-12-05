<script setup lang="ts">
// P10 P04 (08-INTG L133): o canal push da comunicação com o paciente. O aparelho é cadastrado pela Hal-AI (pelo pedido em
// que o paciente respondeu no aplicativo, com o consentimento dado no próprio aparelho); aqui a recepção vê os aparelhos
// do paciente e revoga, com o motivo, quando o paciente pede. Do identificador só aparece o final.
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { aparelhosDoPaciente, revogarAparelho } from '../api-comunicacao.js';

const props = defineProps<{ pacienteId: number | null }>();

const { t } = useI18n({
  useScope: 'local',
  messages: {
    'pt-BR': {
      titulo: 'Aparelhos para notificação (push)',
      explicacao:
        'O aparelho entra pela Hal-AI quando o paciente aceita a comunicação no aplicativo. Sem aparelho ativo, o aviso por push é recusado.',
      nenhum: 'Nenhum aparelho cadastrado para este paciente.',
      aparelho: 'Aparelho (final)',
      final: '…{f}',
      plataforma: 'Plataforma',
      cadastrado: 'Cadastrado em',
      situacao: 'Situação',
      ativo: 'Ativo',
      revogado: 'Revogado: {m}',
      motivo: 'Motivo da revogação',
      revogar: 'Revogar',
      revogadoOk: 'Aparelho revogado.',
    },
  },
});

const qc = useQueryClient();
const aparelhos = useQuery({
  queryKey: computed(() => ['integracoes', 'mensagens', 'aparelhos', props.pacienteId]),
  queryFn: () => aparelhosDoPaciente(props.pacienteId!),
  enabled: computed(() => !!props.pacienteId),
});
const motivo = ref('');
const aviso = ref('');
const falha = ref('');
async function revogar(id: number) {
  aviso.value = '';
  falha.value = '';
  try {
    await revogarAparelho(id, motivo.value);
    motivo.value = '';
    aviso.value = t('revogadoOk');
    await qc.invalidateQueries({ queryKey: ['integracoes', 'mensagens', 'aparelhos'] });
  } catch (e) {
    falha.value = e instanceof Error ? e.message : String(e);
  }
}
</script>

<template>
  <div v-if="pacienteId" data-testid="mensagens-aparelhos">
    <h3>{{ t('titulo') }}</h3>
    <p class="secundario">{{ t('explicacao') }}</p>
    <p v-if="aviso" role="status">{{ aviso }}</p>
    <p v-if="falha" role="alert" data-testid="mensagens-aparelhos-falha">{{ falha }}</p>
    <p v-if="aparelhos.data.value && !aparelhos.data.value.itens.length">{{ t('nenhum') }}</p>
    <table v-else-if="aparelhos.data.value">
      <thead>
        <tr>
          <th>{{ t('aparelho') }}</th>
          <th>{{ t('plataforma') }}</th>
          <th>{{ t('cadastrado') }}</th>
          <th>{{ t('situacao') }}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        <tr v-for="a in aparelhos.data.value.itens" :key="a.id" data-testid="mensagens-aparelho">
          <td>{{ t('final', { f: a.identificadorFinal }) }}</td>
          <td>{{ a.plataforma }}</td>
          <td>{{ new Date(a.cadastradoEm).toLocaleString('pt-BR') }}</td>
          <td>{{ a.revogadoEm ? t('revogado', { m: a.motivoRevogacao ?? '' }) : t('ativo') }}</td>
          <td>
            <template v-if="!a.revogadoEm">
              <input v-model="motivo" :placeholder="t('motivo')" maxlength="500" />
              <button type="button" :disabled="!motivo.trim()" @click="revogar(a.id)">
                {{ t('revogar') }}
              </button>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
