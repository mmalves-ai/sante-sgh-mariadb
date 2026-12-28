<script setup lang="ts">
// Campo de dia, mês ou dia e hora da operadora, com o seletor do próprio navegador: a pessoa escolhe no calendário (ou
// digita dd/mm/aaaa) e o valor continua no formato do contrato (AAAA-MM-DD, AAAA-MM ou AAAA-MM-DDTHH:MM; vazio é '').
import { useId } from 'vue';

const props = withDefaults(
  defineProps<{
    rotulo: string;
    tipo?: 'date' | 'month' | 'datetime-local';
    id?: string;
    obrigatorio?: boolean;
  }>(),
  { tipo: 'date', id: '', obrigatorio: false },
);
const valor = defineModel<string>({ required: true });
const idGerado = `campo-data-${useId()}`;
</script>

<template>
  <div class="campo-data">
    <label :for="props.id || idGerado" class="campo-data__rotulo">{{ rotulo }}</label>
    <input
      :id="props.id || idGerado"
      v-model="valor"
      :type="tipo"
      :required="obrigatorio"
      :max="tipo === 'date' ? '9999-12-31' : undefined"
    />
  </div>
</template>

<style scoped>
.campo-data {
  display: flex;
  flex-direction: column;
  align-self: flex-start;
  gap: var(--sgh-espaco-1);
}
.campo-data__rotulo {
  font-weight: 600;
}
</style>
