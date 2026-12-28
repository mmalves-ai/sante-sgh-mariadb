<script setup lang="ts">
// Área (setor) de um registro da qualidade: o servidor só aceita um setor ativo do hospital, pelo nome ou pelo código.
// O campo sugere os setores do cadastro enquanto se digita; sem a lista (falha de leitura), vale o texto.
import { SanteCampoTexto } from '@sgh/ui';
import { onMounted, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import { listarSetoresGestao } from '../api-gestao.js';

const area = defineModel<string>({ required: true });
withDefaults(defineProps<{ obrigatorio?: boolean; rotulo?: string }>(), { obrigatorio: false, rotulo: '' });
const { t } = useI18n();
const idLista = `setores-${useId()}`;
const raiz = ref<HTMLElement | null>(null);
const setores = ref<{ id: number; codigo: string | null; nome: string }[]>([]);
onMounted(async () => {
  raiz.value?.querySelector('input')?.setAttribute('list', idLista);
  try {
    setores.value = (await listarSetoresGestao()).itens;
  } catch {
    setores.value = [];
  }
});
</script>

<template>
  <div ref="raiz">
    <SanteCampoTexto
      v-model="area"
      :rotulo="rotulo || t('gestaoQualidade.areaSetor')"
      :max-bytes="80"
      :obrigatorio="obrigatorio"
    />
    <datalist :id="idLista">
      <option v-for="s in setores" :key="s.id" :value="s.nome">{{ s.codigo ?? '' }}</option>
    </datalist>
  </div>
</template>
