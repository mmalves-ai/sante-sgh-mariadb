<script setup lang="ts">
// Dados oncológicos do pedido de quimioterapia ou radioterapia (C2-081, 06-FAT L27): os campos do anexo clínico da
// guia eletrônica (peso, altura e superfície corporal, diagnóstico, estadiamento TNM, ECOG, finalidade, linha e plano
// terapêutico, drogas e ciclos; na radioterapia, diagnóstico por imagem, campos, doses, dias e início). Emite a entrada
// no formato que a API recebe; a conferência na hora é a do domínio (conferirDadosOncologicos), feita pela tela mãe.
import {
  DIAGNOSTICOS_IMAGEM,
  ESTADIOS,
  FINALIDADES_TRATAMENTO,
  METASTASES,
  NODULOS,
  superficieCorporal,
  TUMORES,
} from '@sgh/dominio-faturamento';
import { SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { computed, reactive, watch } from 'vue';
import { useI18n } from 'vue-i18n';

const props = defineProps<{ tipo: 'quimioterapia' | 'radioterapia' }>();
const modelo = defineModel<Record<string, unknown> | null>({ required: true });

const { t } = useI18n();
const k = (c: string) => t(`autorizacaoPrevia.oncologia.${c}`);
const op = (lista: readonly string[], grupo: string) => [
  { valor: '', rotulo: k('escolha') },
  ...lista.map((x) => ({ valor: x, rotulo: t(`autorizacaoPrevia.oncologia.${grupo}.${x}`) })),
];
const opEstadio = op(ESTADIOS, 'estadios');
const opFinalidade = op(FINALIDADES_TRATAMENTO, 'finalidades');
const opTumor = op(TUMORES, 'tnm');
const opNodulo = op(NODULOS, 'tnm');
const opMetastase = op(METASTASES, 'tnm');
const opImagem = op(DIAGNOSTICOS_IMAGEM, 'imagens');
const opEcog = op(['0', '1', '2', '3', '4'], 'ecogs');
const opLinha = op(['1', '2', '3', '4'], 'linhas');

interface DrogaForm {
  dataProvavel: string;
  codigoTabela: string;
  codigo: string;
  descricao: string;
  dose: string;
  unidadeMedida: string;
  viaAdministracao: string;
  frequencia: string;
}
const drogaVazia = (): DrogaForm => ({
  dataProvavel: '',
  codigoTabela: '20',
  codigo: '',
  descricao: '',
  dose: '',
  unidadeMedida: '',
  viaAdministracao: '',
  frequencia: '1',
});
const f = reactive({
  peso: '',
  altura: '',
  dataDiagnostico: '',
  estadio: '',
  finalidade: '',
  ecog: '',
  histopatologico: '',
  tumor: '',
  nodulo: '',
  metastase: '',
  linha: '',
  plano: '',
  ciclos: '',
  cicloAtual: '',
  diasCiclo: '',
  intervalo: '',
  drogas: [drogaVazia()] as DrogaForm[],
  imagem: '',
  campos: '',
  doseCampo: '',
  doseTotal: '',
  dias: '',
  inicio: '',
});

const numero = (s: string) => {
  const n = Number(s.trim().replace(',', '.'));
  return s.trim() && Number.isFinite(n) ? n : null;
};
const ou = (s: string) => s.trim() || null;
const quimio = computed(() => props.tipo === 'quimioterapia');
const superficie = computed(() => {
  const p = numero(f.peso);
  const a = numero(f.altura);
  return p && a ? superficieCorporal(p, a).toFixed(2) : '';
});

watch(
  [f, () => props.tipo],
  () => {
    modelo.value = {
      pesoKg: quimio.value ? numero(f.peso) : null,
      alturaCm: quimio.value ? numero(f.altura) : null,
      dataDiagnostico: ou(f.dataDiagnostico),
      estadio: ou(f.estadio),
      finalidade: ou(f.finalidade),
      ecog: numero(f.ecog),
      diagnosticoHistopatologico: ou(f.histopatologico),
      tumor: quimio.value ? ou(f.tumor) : null,
      nodulo: quimio.value ? ou(f.nodulo) : null,
      metastase: quimio.value ? ou(f.metastase) : null,
      linhaTratamento: quimio.value ? numero(f.linha) : null,
      planoTerapeutico: quimio.value ? ou(f.plano) : null,
      numeroCiclos: quimio.value ? numero(f.ciclos) : null,
      cicloAtual: quimio.value ? numero(f.cicloAtual) : null,
      diasCicloAtual: quimio.value ? numero(f.diasCiclo) : null,
      intervaloCiclos: quimio.value ? numero(f.intervalo) : null,
      drogas: quimio.value
        ? f.drogas.map((g) => ({
            dataProvavel: g.dataProvavel.trim(),
            codigoTabela: g.codigoTabela.trim(),
            codigo: g.codigo.trim(),
            descricao: g.descricao.trim(),
            dose: numero(g.dose) ?? 0,
            unidadeMedida: g.unidadeMedida.trim(),
            viaAdministracao: g.viaAdministracao.trim(),
            frequencia: numero(g.frequencia) ?? 0,
          }))
        : [],
      diagnosticoImagem: quimio.value ? null : ou(f.imagem),
      numeroCampos: quimio.value ? null : numero(f.campos),
      doseCampo: quimio.value ? null : numero(f.doseCampo),
      doseTotal: quimio.value ? null : numero(f.doseTotal),
      numeroDias: quimio.value ? null : numero(f.dias),
      dataPrevistaInicio: quimio.value ? null : ou(f.inicio),
    };
  },
  { deep: true, immediate: true },
);
</script>

<template>
  <fieldset class="oncologia" data-testid="aut-oncologia">
    <legend>{{ k(quimio ? 'tituloQuimio' : 'tituloRadio') }}</legend>
    <div class="linha">
      <template v-if="quimio">
        <SanteCampoTexto v-model="f.peso" :rotulo="k('peso')" :max-bytes="6" data-testid="onc-peso" />
        <SanteCampoTexto v-model="f.altura" :rotulo="k('altura')" :max-bytes="6" data-testid="onc-altura" />
        <p class="superficie" data-testid="onc-superficie">{{ k('superficie') }}: {{ superficie || '—' }}</p>
      </template>
      <SanteCampoTexto
        v-model="f.dataDiagnostico"
        :rotulo="k('dataDiagnostico')"
        :max-bytes="10"
        data-testid="onc-data-diagnostico"
      />
      <SanteSelecao
        v-model="f.estadio"
        :rotulo="k('estadio')"
        :opcoes="opEstadio"
        data-testid="onc-estadio"
      />
      <SanteSelecao
        v-model="f.finalidade"
        :rotulo="k('finalidade')"
        :opcoes="opFinalidade"
        data-testid="onc-finalidade"
      />
      <SanteSelecao v-model="f.ecog" :rotulo="k('ecog')" :opcoes="opEcog" data-testid="onc-ecog" />
    </div>
    <SanteCampoTexto
      v-model="f.histopatologico"
      :rotulo="k('histopatologico')"
      :max-bytes="1000"
      data-testid="onc-histopatologico"
    />
    <template v-if="quimio">
      <div class="linha">
        <SanteSelecao v-model="f.tumor" :rotulo="k('tumor')" :opcoes="opTumor" data-testid="onc-tumor" />
        <SanteSelecao v-model="f.nodulo" :rotulo="k('nodulo')" :opcoes="opNodulo" data-testid="onc-nodulo" />
        <SanteSelecao
          v-model="f.metastase"
          :rotulo="k('metastase')"
          :opcoes="opMetastase"
          data-testid="onc-metastase"
        />
        <SanteSelecao v-model="f.linha" :rotulo="k('linha')" :opcoes="opLinha" data-testid="onc-linha" />
      </div>
      <SanteCampoTexto v-model="f.plano" :rotulo="k('plano')" :max-bytes="1000" data-testid="onc-plano" />
      <div class="linha">
        <SanteCampoTexto v-model="f.ciclos" :rotulo="k('ciclos')" :max-bytes="2" data-testid="onc-ciclos" />
        <SanteCampoTexto
          v-model="f.cicloAtual"
          :rotulo="k('cicloAtual')"
          :max-bytes="2"
          data-testid="onc-ciclo-atual"
        />
        <SanteCampoTexto
          v-model="f.diasCiclo"
          :rotulo="k('diasCiclo')"
          :max-bytes="3"
          data-testid="onc-dias-ciclo"
        />
        <SanteCampoTexto
          v-model="f.intervalo"
          :rotulo="k('intervalo')"
          :max-bytes="3"
          data-testid="onc-intervalo"
        />
      </div>
      <fieldset data-testid="onc-drogas">
        <legend>{{ k('drogas') }}</legend>
        <div v-for="(g, n) in f.drogas" :key="n" class="linha" :data-testid="`onc-droga-${n}`">
          <SanteCampoTexto
            v-model="g.dataProvavel"
            :rotulo="k('dataProvavel')"
            :max-bytes="10"
            data-testid="onc-droga-data"
          />
          <SanteCampoTexto
            v-model="g.codigoTabela"
            :rotulo="k('codigoTabela')"
            :max-bytes="2"
            data-testid="onc-droga-tabela"
          />
          <SanteCampoTexto
            v-model="g.codigo"
            :rotulo="k('codigo')"
            :max-bytes="10"
            data-testid="onc-droga-codigo"
          />
          <SanteCampoTexto
            v-model="g.descricao"
            :rotulo="k('descricao')"
            :max-bytes="150"
            data-testid="onc-droga-descricao"
          />
          <SanteCampoTexto v-model="g.dose" :rotulo="k('dose')" :max-bytes="8" data-testid="onc-droga-dose" />
          <SanteCampoTexto
            v-model="g.unidadeMedida"
            :rotulo="k('unidadeMedida')"
            :max-bytes="3"
            data-testid="onc-droga-unidade"
          />
          <SanteCampoTexto
            v-model="g.viaAdministracao"
            :rotulo="k('via')"
            :max-bytes="2"
            data-testid="onc-droga-via"
          />
          <SanteCampoTexto
            v-model="g.frequencia"
            :rotulo="k('frequencia')"
            :max-bytes="2"
            data-testid="onc-droga-frequencia"
          />
        </div>
        <SanteBotao
          variante="secundario"
          :rotulo="k('maisDroga')"
          data-testid="onc-mais-droga"
          @acionar="f.drogas.push(drogaVazia())"
        />
      </fieldset>
    </template>
    <div v-else class="linha">
      <SanteSelecao v-model="f.imagem" :rotulo="k('imagem')" :opcoes="opImagem" data-testid="onc-imagem" />
      <SanteCampoTexto v-model="f.campos" :rotulo="k('campos')" :max-bytes="3" data-testid="onc-campos" />
      <SanteCampoTexto
        v-model="f.doseCampo"
        :rotulo="k('doseCampo')"
        :max-bytes="4"
        data-testid="onc-dose-campo"
      />
      <SanteCampoTexto
        v-model="f.doseTotal"
        :rotulo="k('doseTotal')"
        :max-bytes="4"
        data-testid="onc-dose-total"
      />
      <SanteCampoTexto v-model="f.dias" :rotulo="k('dias')" :max-bytes="3" data-testid="onc-dias" />
      <SanteCampoTexto v-model="f.inicio" :rotulo="k('inicio')" :max-bytes="10" data-testid="onc-inicio" />
    </div>
  </fieldset>
</template>

<style scoped>
.oncologia .linha {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sante-espaco-2, 0.5rem);
  align-items: end;
}
.superficie {
  margin: 0;
}
</style>
