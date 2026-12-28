<script setup lang="ts">
// Aviso de quem abre um cadastro do diagnóstico sem a permissão de gravar: a tela mostra os dados e explica por que os
// botões não aparecem, em vez de oferecer uma ação que o servidor recusaria.
import { SanteAlerta } from '@sgh/ui';
import { pode } from '../../../casca/sessao/pode.js';

defineProps<{ permissao: string }>();
const TEXTO =
  'Seu perfil só consulta este cadastro. Para incluir ou alterar, peça a permissão ao administrador.';
</script>

<template>
  <SanteAlerta v-if="!pode(permissao)" variante="info" :texto="TEXTO" data-testid="cadastro-so-consulta" />
</template>
