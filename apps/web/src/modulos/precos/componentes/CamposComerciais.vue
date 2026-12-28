<script setup lang="ts">
// Campos de um formulário dos cadastros comerciais, desenhados pela descrição (formulario-comercial.ts), com o erro
// embaixo de cada um.
import { SanteSelecao } from '@sgh/ui';
import type { CampoComercial, FormularioComercial } from '../formulario-comercial.js';

defineProps<{
  campos: readonly CampoComercial[];
  erros: Readonly<Record<string, string>>;
  prefixo: string;
}>();
const f = defineModel<FormularioComercial>({ required: true });
const mudar = (campo: string, v: string | boolean) => (f.value = { ...f.value, [campo]: v });
const doEvento = (e: Event) => (e.target as HTMLInputElement).value;
</script>

<template>
  <div class="campos">
    <div v-for="c in campos" :key="c.campo" class="campo" :class="{ largo: c.tipo === 'area' }">
      <SanteSelecao
        v-if="c.tipo === 'opcao'"
        :id="`${prefixo}-${c.campo}`"
        :model-value="String(f[c.campo] ?? '')"
        :rotulo="c.rotulo"
        :opcoes="[...(c.opcoes ?? [])]"
        :obrigatorio="!!c.obrigatorio"
        :data-testid="`${prefixo}-${c.campo}`"
        @update:model-value="(v: unknown) => mudar(c.campo, String(v ?? ''))"
      />
      <label v-else-if="c.tipo === 'sim'" class="marcar">
        <input
          type="checkbox"
          :checked="f[c.campo] === true"
          :data-testid="`${prefixo}-${c.campo}`"
          @change="mudar(c.campo, ($event.target as HTMLInputElement).checked)"
        />
        {{ c.rotulo }}
      </label>
      <template v-else>
        <label :for="`${prefixo}-${c.campo}`">{{ c.rotulo }}</label>
        <textarea
          v-if="c.tipo === 'area'"
          :id="`${prefixo}-${c.campo}`"
          rows="3"
          :maxlength="c.maximo"
          :value="String(f[c.campo] ?? '')"
          :data-testid="`${prefixo}-${c.campo}`"
          @input="mudar(c.campo, doEvento($event))"
        />
        <input
          v-else
          :id="`${prefixo}-${c.campo}`"
          :type="c.tipo === 'data' ? 'date' : 'text'"
          :inputmode="c.tipo === 'inteiro' ? 'numeric' : c.tipo === 'decimal' ? 'decimal' : undefined"
          :maxlength="c.tipo === 'texto' ? c.maximo : undefined"
          :value="String(f[c.campo] ?? '')"
          :aria-invalid="!!erros[c.campo]"
          :aria-describedby="erros[c.campo] ? `${prefixo}-${c.campo}-erro` : undefined"
          :data-testid="`${prefixo}-${c.campo}`"
          @input="mudar(c.campo, doEvento($event))"
        />
      </template>
      <p
        v-if="erros[c.campo]"
        :id="`${prefixo}-${c.campo}-erro`"
        class="erro"
        role="alert"
        :data-testid="`${prefixo}-erro-${c.campo}`"
      >
        {{ erros[c.campo] }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.campos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(16rem, 100%), 1fr));
  gap: var(--sgh-espaco-2);
  align-items: start;
}
.campo {
  display: grid;
  gap: var(--sgh-espaco-1);
  min-width: 0;
}
.largo {
  grid-column: 1 / -1;
}
.marcar {
  display: flex;
  align-items: center;
  gap: var(--sgh-espaco-1);
}
.erro {
  color: var(--sgh-alerta);
  margin: 0;
}
</style>
