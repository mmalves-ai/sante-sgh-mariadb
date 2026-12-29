<script setup lang="ts">
// OIDs, tipos de certificado e formas de assinatura (M49, etapa 3; item `Administração > Assinatura digital > OIDs,
// tipos de certificado e formas de assinatura`; `documento.cadastro.ler` / `.editar`): o CRUD genérico dos cadastros que o
// banco tem (OIDs ICP-Brasil e tipos de certificado) e, em consulta, a política de assinatura ICP-Brasil. As formas e as
// situações dos provedores em nuvem são códigos das APIs deles e moram no conector de cada provedor, não em cadastro. As
// ações aparecem só com a permissão de cada cadastro e o servidor confere de novo.
import { useI18n } from 'vue-i18n';
import GrupoDominiosTela from '../../config/telas/GrupoDominiosTela.vue';

const { t } = useI18n();
</script>

<template>
  <section class="tela-assinatura" aria-labelledby="cad-assin-titulo" data-testid="tela-cadastros-assinatura">
    <h1 id="cad-assin-titulo">{{ t('assinatura.cadastros.titulo') }}</h1>
    <p>{{ t('assinatura.cadastros.subtitulo') }}</p>
    <p class="secundario">{{ t('assinatura.cadastros.ajuda') }}</p>
    <nav :aria-label="t('assinatura.cadastros.links')">
      <RouterLink to="/administracao/assinatura/politica" data-testid="cad-assin-politica">{{
        t('assinatura.cadastros.politica')
      }}</RouterLink>
      ·
      <RouterLink to="/administracao/assinatura/provedores" data-testid="cad-assin-provedores">{{
        t('assinatura.cadastros.provedores')
      }}</RouterLink>
    </nav>
    <GrupoDominiosTela subitem="assinaturaCadastros" embutida />
  </section>
</template>

<style scoped src="../estilo-assinatura.css"></style>
