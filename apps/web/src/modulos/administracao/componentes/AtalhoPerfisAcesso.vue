<script setup lang="ts">
// Atalho para a tela que cria os perfis de acesso e escolhe as ações deles (só para quem gere os acessos).
import { useI18n } from 'vue-i18n';
import { pode } from '../../../casca/sessao/pode.js';

const { t } = useI18n({
  useScope: 'local',
  messages: { 'pt-BR': { rotulo: 'Perfis de acesso: criar e escolher as ações' } },
});
</script>

<template>
  <router-link
    v-if="pode('acesso.perfil.gerir')"
    to="/administracao/acesso/perfis-acesso"
    class="atalho"
    data-testid="atalho-perfis-acesso"
    >{{ t('rotulo') }}</router-link
  >
</template>

<style scoped>
.atalho {
  display: inline-flex;
  align-items: center;
  min-block-size: 24px;
}
</style>
