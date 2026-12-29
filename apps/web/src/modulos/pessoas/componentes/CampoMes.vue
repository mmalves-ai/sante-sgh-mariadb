<script setup lang="ts">
// Campo de competência (mês e ano) de Pessoas, com o seletor do próprio navegador: a pessoa escolhe o mês ou digita
// mm/aaaa, e o valor continua no formato do contrato (AAAA-MM; vazio é '').
import { useId } from 'vue';

const props = withDefaults(defineProps<{ rotulo: string; obrigatorio?: boolean }>(), { obrigatorio: false });
const valor = defineModel<string>({ required: true });
const id = `campo-mes-${useId()}`;
</script>

<template>
  <div class="campo-mes">
    <label :for="id" class="campo-mes__rotulo">{{ props.rotulo }}</label>
    <input :id="id" v-model="valor" type="month" max="9999-12" :required="props.obrigatorio" />
  </div>
</template>

<style scoped>
.campo-mes {
  display: flex;
  flex-direction: column;
  align-self: flex-start;
  gap: var(--sgh-espaco-1);
}
.campo-mes__rotulo {
  font-weight: 600;
}
</style>
