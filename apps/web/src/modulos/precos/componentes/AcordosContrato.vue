<script setup lang="ts">
// Contratos com o convênio (incluir, alterar, ligar as tabelas de preço por vigência, encerrar com motivo) e a cobertura
// de cada plano (tabela, acomodação, o que cobre), na ficha do convênio. As datas e os períodos são conferidos na hora
// pela mesma regra que a API usa; nada se apaga.
import type { CoberturaDoPlano, ContratoFonte } from '@sgh/contratos';
import { TIPOS_TABELA_DO_CONTRATO } from '@sgh/contratos';
import { validarContratoFonte, validarPeriodo } from '@sgh/dominio-preco';
import { SanteBotao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { lerAcordos } from '../api-comercial.js';
import {
  type CampoComercial,
  doRegistro,
  errosDeDigitacao,
  type FormularioComercial,
  paraEnvio,
} from '../formulario-comercial.js';
import { usarComercial } from '../usar-comercial.js';
import CamposComerciais from './CamposComerciais.vue';

const props = defineProps<{ codigo: number; podeEditar: boolean }>();
const cliente = useQueryClient();
const chave = computed(() => ['convenio', 'acordos', props.codigo]);
const q = useQuery({ queryKey: chave, queryFn: () => lerAcordos(props.codigo) });
const { tc, erro, mensagem, ocupado, gravar, opcoes, periodo } = usarComercial(async () => {
  await cliente.invalidateQueries({ queryKey: chave.value });
  // A aba do convênio mostra as tabelas e os dados do contrato em vigor.
  await cliente.invalidateQueries({ queryKey: ['contrato', props.codigo] });
});
const base = computed(() => `cadastros/convenios/${props.codigo}`);
type Aberto = 'contrato' | 'encerrar' | 'tabelas' | 'encerrarTabela' | 'plano';
const aberto = ref<Aberto | null>(null);
const alvo = ref(0);
const alvoTabela = ref(0);
const form = ref<FormularioComercial>({});
const tentou = ref(false);

const opcoesTabela = computed(() => [
  { valor: '', rotulo: tc('escolha') },
  ...(q.data.value?.tabelas ?? []).map((x) => ({ valor: String(x.id), rotulo: x.nome })),
]);
const camposContrato = computed<CampoComercial[]>(() => {
  const texto = (campo: string, maximo: number, obrigatorio = false): CampoComercial => ({
    campo,
    tipo: 'texto',
    rotulo: tc(`contratos.${campo}`),
    maximo,
    obrigatorio,
  });
  const num = (campo: string, tipo: 'inteiro' | 'decimal', maximo: number): CampoComercial => ({
    campo,
    tipo,
    rotulo: tc(`contratos.${campo}`),
    maximo,
  });
  const sim = (campo: string): CampoComercial => ({ campo, tipo: 'sim', rotulo: tc(`contratos.${campo}`) });
  return [
    texto('numero', 30, true),
    texto('descricao', 150, true),
    {
      campo: 'planoId',
      tipo: 'opcao',
      numerica: true,
      rotulo: tc('contratos.plano'),
      opcoes: [
        { valor: '', rotulo: tc('contratos.todosPlanos') },
        ...(q.data.value?.planos ?? []).map((p) => ({ valor: String(p.id), rotulo: p.descricao })),
      ],
    },
    {
      campo: 'situacao',
      tipo: 'opcao',
      rotulo: tc('situacao'),
      obrigatorio: true,
      opcoes: opcoes('contratos.situacoes', ['rascunho', 'vigente', 'suspenso']),
    },
    { campo: 'inicio', tipo: 'data', rotulo: tc('inicio'), obrigatorio: true },
    { campo: 'fim', tipo: 'data', rotulo: tc('fim') },
    texto('codigoPrestador', 20),
    num('prazoRetornoDias', 'inteiro', 3650),
    num('prazoApresentacaoDias', 'inteiro', 3650),
    num('prazoPagamentoDias', 'inteiro', 3650),
    num('diaCorteFaturamento', 'inteiro', 31),
    num('percentualIss', 'decimal', 100),
    num('percentualIr', 'decimal', 100),
    num('percentualCustoFinanceiro', 'decimal', 100),
    ...[
      'exigeGuia',
      'exigeValidadeCarteira',
      'cobraInsumos',
      'faturaPelaDataAlta',
      'abateDevolucao',
      'exigeAuditoriaInterna',
      'issRetidoPelaFonte',
    ].map(sim),
    { campo: 'observacao', tipo: 'area', rotulo: tc('observacao'), maximo: 5000 },
  ];
});
const camposTabela = computed<CampoComercial[]>(() => [
  {
    campo: 'tipoItem',
    tipo: 'opcao',
    rotulo: tc('contratos.tipoItem'),
    obrigatorio: true,
    opcoes: [{ valor: '', rotulo: tc('escolha') }, ...opcoes('contratos.tipos', TIPOS_TABELA_DO_CONTRATO)],
  },
  {
    campo: 'tabelaId',
    tipo: 'opcao',
    numerica: true,
    rotulo: tc('contratos.tabela'),
    obrigatorio: true,
    opcoes: opcoesTabela.value,
  },
  { campo: 'inicio', tipo: 'data', rotulo: tc('inicio'), obrigatorio: true },
  { campo: 'fim', tipo: 'data', rotulo: tc('fim') },
]);
const camposFim = computed<CampoComercial[]>(() => [
  { campo: 'fim', tipo: 'data', rotulo: tc('fimEncerrar'), obrigatorio: true },
  ...(aberto.value === 'encerrar'
    ? [{ campo: 'motivo', tipo: 'texto', rotulo: tc('motivo'), maximo: 500, obrigatorio: true } as const]
    : []),
]);
const camposPlano = computed<CampoComercial[]>(() => [
  { campo: 'codigo', tipo: 'texto', rotulo: tc('codigo'), maximo: 30, obrigatorio: true },
  { campo: 'descricao', tipo: 'texto', rotulo: tc('planos.descricao'), maximo: 150, obrigatorio: true },
  { campo: 'registroAns', tipo: 'texto', rotulo: tc('planos.registroAns'), maximo: 20 },
  {
    campo: 'tabelaId',
    tipo: 'opcao',
    numerica: true,
    rotulo: tc('planos.tabela'),
    opcoes: [{ valor: '', rotulo: tc('nenhumaOpcao') }, ...opcoesTabela.value.slice(1)],
  },
  {
    campo: 'acomodacaoId',
    tipo: 'opcao',
    numerica: true,
    rotulo: tc('planos.acomodacao'),
    opcoes: [
      { valor: '', rotulo: tc('nenhumaOpcao') },
      ...(q.data.value?.acomodacoes ?? []).map((a) => ({ valor: String(a.id), rotulo: a.nome })),
    ],
  },
  {
    campo: 'situacao',
    tipo: 'opcao',
    rotulo: tc('situacao'),
    obrigatorio: true,
    opcoes: opcoes('planos.situacoes', ['ativo', 'suspenso', 'cancelado']),
  },
  ...[
    'permiteAmbulatorio',
    'permiteUrgencia',
    'permiteInternacao',
    'permiteExterno',
    'permiteDomiciliar',
    'pagaAcompanhante',
    'coparticipacao',
    'exigeSenha',
    'validaNumeroGuia',
    'validadeIndeterminada',
  ].map((campo): CampoComercial => ({ campo, tipo: 'sim', rotulo: tc(`planos.${campo}`) })),
  { campo: 'observacao', tipo: 'area', rotulo: tc('observacao'), maximo: 5000 },
]);
const contrato = computed(() => q.data.value?.contratos.find((k) => k.id === alvo.value) ?? null);
const plano = computed(() => q.data.value?.planos.find((p) => p.id === alvo.value) ?? null);
const nomePlano = (id: number | null) =>
  id === null
    ? tc('contratos.todosPlanos')
    : (q.data.value?.planos.find((p) => p.id === id)?.descricao ?? String(id));

const campos = computed<readonly CampoComercial[]>(() =>
  aberto.value === 'contrato'
    ? camposContrato.value
    : aberto.value === 'tabelas'
      ? camposTabela.value
      : aberto.value === 'plano'
        ? camposPlano.value
        : camposFim.value,
);
const errosAgora = computed<Record<string, string>>(() => {
  const e = errosDeDigitacao(campos.value, form.value);
  if (Object.keys(e).length) return e;
  const v = paraEnvio(campos.value, form.value) as { inicio: string; fim: string | null };
  if (aberto.value === 'contrato')
    return validarContratoFonte(
      { ...v, planoId: (v as never)['planoId'], situacao: (v as never)['situacao'] },
      (q.data.value?.contratos ?? []).filter((k) => k.id !== alvo.value),
    );
  if (aberto.value === 'tabelas') return validarPeriodo(v);
  if (aberto.value === 'encerrar' && contrato.value)
    return validarPeriodo({ inicio: contrato.value.inicio, fim: v.fim });
  return {};
});
const erros = computed(() => (tentou.value ? errosAgora.value : {}));

function abrir(o: Aberto, id: number, valores: FormularioComercial): void {
  aberto.value = o;
  alvo.value = id;
  form.value = valores;
  tentou.value = false;
  erro.value = null;
  mensagem.value = null;
}
const novoContrato = () =>
  abrir(
    'contrato',
    0,
    doRegistro(camposContrato.value, {
      situacao: 'vigente',
      exigeGuia: true,
      cobraInsumos: true,
      abateDevolucao: true,
    }),
  );
const editarContrato = (k: ContratoFonte) =>
  abrir('contrato', k.id, doRegistro(camposContrato.value, { ...k }));
const editarPlano = (p: CoberturaDoPlano) => abrir('plano', p.id, doRegistro(camposPlano.value, { ...p }));

async function salvar(): Promise<void> {
  tentou.value = true;
  if (Object.keys(errosAgora.value).length || ocupado.value) return;
  const v = paraEnvio(campos.value, form.value);
  const doContrato = `${base.value}/acordos/${alvo.value}`;
  let ok: number | null = null;
  if (aberto.value === 'contrato')
    ok = contrato.value
      ? await gravar('PUT', doContrato, { ...v, versao: contrato.value.versao })
      : await gravar('POST', `${base.value}/acordos`, v);
  else if (aberto.value === 'encerrar')
    ok = await gravar('POST', `${doContrato}/encerramento`, { ...v, versao: contrato.value?.versao });
  else if (aberto.value === 'tabelas') {
    // Continua no mesmo contrato, pronto para ligar a próxima tabela.
    if ((await gravar('POST', `${doContrato}/tabelas`, v)) !== null) {
      form.value = {};
      tentou.value = false;
    }
    return;
  } else if (aberto.value === 'encerrarTabela') {
    const t = contrato.value?.tabelas.find((x) => x.id === alvoTabela.value);
    ok = await gravar('POST', `${doContrato}/tabelas/${alvoTabela.value}/encerramento`, {
      ...v,
      versao: t?.versao,
    });
  } else if (plano.value)
    ok = await gravar('PUT', `${base.value}/planos/${alvo.value}/cobertura`, {
      ...v,
      versao: plano.value.versao,
    });
  if (ok !== null) aberto.value = null;
}
</script>

<template>
  <section class="acordos" aria-labelledby="acordos-titulo" data-testid="acordos-contrato">
    <h2 id="acordos-titulo">{{ tc('contratos.titulo') }}</h2>
    <p>{{ tc('contratos.texto') }}</p>
    <p v-if="mensagem" role="status" data-testid="acordos-mensagem">{{ mensagem }}</p>
    <MensagemErro v-if="erro" :erro="erro" />
    <MensagemErro v-if="q.isError.value" :erro="q.error.value" />
    <p v-else-if="!q.data.value" role="status">{{ tc('carregando') }}</p>
    <template v-else>
      <p v-if="q.data.value.contratos.length === 0" data-testid="acordos-vazio">
        {{ tc('contratos.vazio') }}
      </p>
      <table v-else data-testid="lista-acordos">
        <thead>
          <tr>
            <th scope="col">{{ tc('contratos.numero') }}</th>
            <th scope="col">{{ tc('contratos.descricao') }}</th>
            <th scope="col">{{ tc('contratos.plano') }}</th>
            <th scope="col">{{ tc('vigencia') }}</th>
            <th scope="col">{{ tc('situacao') }}</th>
            <th scope="col">{{ tc('acoes') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="k in q.data.value.contratos" :key="k.id" :data-testid="`acordo-${k.id}`">
            <th scope="row">{{ k.numero }}</th>
            <td>{{ k.descricao }}</td>
            <td>{{ nomePlano(k.planoId) }}</td>
            <td>{{ periodo(k.inicio, k.fim) }}</td>
            <td>{{ tc(`contratos.situacoes.${k.situacao}`) }}</td>
            <td class="botoes">
              <SanteBotao
                :rotulo="tc('contratos.verTabelas')"
                variante="texto"
                :data-testid="`acordo-tabelas-${k.id}`"
                @acionar="abrir('tabelas', k.id, {})"
              />
              <template v-if="podeEditar && k.situacao !== 'encerrado'">
                <SanteBotao
                  :rotulo="tc('editar')"
                  variante="texto"
                  :data-testid="`acordo-editar-${k.id}`"
                  @acionar="editarContrato(k)"
                />
                <SanteBotao
                  :rotulo="tc('encerrar')"
                  variante="texto"
                  :data-testid="`acordo-encerrar-${k.id}`"
                  @acionar="abrir('encerrar', k.id, {})"
                />
              </template>
            </td>
          </tr>
        </tbody>
      </table>
      <SanteBotao
        v-if="podeEditar && aberto !== 'contrato'"
        :rotulo="tc('contratos.novo')"
        variante="secundario"
        data-testid="acordo-novo"
        @acionar="novoContrato"
      />

      <div v-if="contrato && (aberto === 'tabelas' || aberto === 'encerrarTabela')" class="bloco">
        <h3>{{ tc('contratos.tabelas', { numero: contrato.numero }) }}</h3>
        <p>{{ tc('contratos.tabelasTexto') }}</p>
        <p v-if="contrato.tabelas.length === 0">{{ tc('contratos.semTabelas') }}</p>
        <table v-else data-testid="lista-acordo-tabelas">
          <thead>
            <tr>
              <th scope="col">{{ tc('contratos.tipoItem') }}</th>
              <th scope="col">{{ tc('contratos.tabela') }}</th>
              <th scope="col">{{ tc('vigencia') }}</th>
              <th v-if="podeEditar" scope="col">{{ tc('acoes') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="x in contrato.tabelas" :key="x.id">
              <th scope="row">{{ tc(`contratos.tipos.${x.tipoItem}`) }}</th>
              <td>{{ x.tabela }}</td>
              <td>{{ periodo(x.inicio, x.fim) }}</td>
              <td v-if="podeEditar">
                <SanteBotao
                  :rotulo="tc('encerrar')"
                  variante="texto"
                  :data-testid="`acordo-tabela-encerrar-${x.id}`"
                  @acionar="((alvoTabela = x.id), abrir('encerrarTabela', alvo, {}))"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <template v-if="aberto !== 'plano'">
        <form
          v-if="aberto && podeEditar && !(aberto === 'tabelas' && contrato?.situacao === 'encerrado')"
          class="bloco"
          novalidate
          data-testid="form-acordo"
          @submit.prevent="salvar"
        >
          <CamposComerciais v-model="form" :campos="campos" :erros="erros" prefixo="acordo" />
          <div class="botoes">
            <SanteBotao
              :rotulo="
                aberto === 'tabelas'
                  ? tc('contratos.ligar')
                  : aberto === 'contrato'
                    ? tc('salvar')
                    : tc('confirmarEncerramento')
              "
              tipo="submit"
              :desabilitado="ocupado"
              data-testid="acordo-salvar"
            />
            <SanteBotao :rotulo="tc('cancelar')" variante="texto" @acionar="aberto = null" />
          </div>
        </form>
      </template>

      <h2>{{ tc('planos.titulo') }}</h2>
      <p>{{ tc('planos.texto') }}</p>
      <p v-if="q.data.value.planos.length === 0">{{ tc('planos.vazio') }}</p>
      <table v-else data-testid="lista-cobertura">
        <thead>
          <tr>
            <th scope="col">{{ tc('codigo') }}</th>
            <th scope="col">{{ tc('planos.descricao') }}</th>
            <th scope="col">{{ tc('planos.tabela') }}</th>
            <th scope="col">{{ tc('situacao') }}</th>
            <th v-if="podeEditar" scope="col">{{ tc('acoes') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in q.data.value.planos" :key="p.id">
            <td>{{ p.codigo }}</td>
            <th scope="row">{{ p.descricao }}</th>
            <td>
              {{ q.data.value.tabelas.find((x) => x.id === p.tabelaId)?.nome ?? tc('nenhumaOpcao') }}
            </td>
            <td>{{ tc(`planos.situacoes.${p.situacao}`) }}</td>
            <td v-if="podeEditar">
              <SanteBotao
                :rotulo="tc('editar')"
                variante="texto"
                :data-testid="`cobertura-editar-${p.id}`"
                @acionar="editarPlano(p)"
              />
            </td>
          </tr>
        </tbody>
      </table>
      <form
        v-if="aberto === 'plano' && plano"
        class="bloco"
        novalidate
        data-testid="form-cobertura"
        @submit.prevent="salvar"
      >
        <h3>{{ plano.descricao }}</h3>
        <CamposComerciais v-model="form" :campos="campos" :erros="erros" prefixo="cobertura" />
        <div class="botoes">
          <SanteBotao
            :rotulo="tc('salvar')"
            tipo="submit"
            :desabilitado="ocupado"
            data-testid="cobertura-salvar"
          />
          <SanteBotao :rotulo="tc('cancelar')" variante="texto" @acionar="aberto = null" />
        </div>
      </form>
      <p v-if="!podeEditar">{{ tc('somenteConsulta') }}</p>
    </template>
  </section>
</template>

<style scoped>
.acordos,
.bloco {
  display: grid;
  gap: var(--sgh-espaco-2);
  justify-items: start;
  min-width: 0;
}
.acordos {
  margin-top: var(--sgh-espaco-3);
}
.acordos > *,
.bloco > * {
  max-width: 100%;
}
.bloco {
  width: 100%;
}
.bloco > :first-child {
  width: 100%;
}
.botoes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-1);
}
</style>
