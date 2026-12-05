<script setup lang="ts">
// Regras de cobertura do rol e alçadas do autorizador da operadora (08-SGO L103, P10). Duas abas:
//   - regras do rol por procedimento (sexo e idade permitidos, quantidades máximas, intervalo, auditoria, perícia e
//     junta), que a autorização transforma em críticas automáticas; gravar com operadora.regraRol.editar;
//   - alçadas do autorizador (nível, tipo, superior, valor limite, o que libera) e a ligação da alçada ao auditor com o
//     limite próprio; gravar com operadora.auditor.designar.
// Validação na hora pelas mesmas regras do domínio (o servidor confere de novo). Nada é apagado: encerra-se pela
// vigência. Os combos de procedimento e usuário buscam no servidor (SanteSelecao com buscar).
import {
  problemasDaRegraRol,
  problemasDoCadastroDaAlcada,
  type ProblemaCadastroRol,
} from '@sgh/dominio-operadora';
import { SanteAlerta, SanteBotao, SanteCampoTexto, SanteData, SanteSelecao } from '@sgh/ui';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { mensagemDoErro } from '../../../casca/erros/problem-details.js';
import { pode } from '../../../casca/sessao/pode.js';
import { lerTelaCobranca } from '../api-cobranca.js';
import {
  type Alcada,
  type AuditorAlcada,
  buscarProcedimentosRol,
  buscarUsuariosAlcada,
  encerrarAlcada,
  encerrarRegraRol,
  incluirAlcada,
  incluirRegraRol,
  lerAlcadas,
  lerRegrasRol,
  ligarAlcadaAuditor,
  type OpcaoRol,
  type RegraRol,
  SEXOS_ROL,
  TIPOS_AUTORIZADOR,
} from '../api-regras-rol.js';
import { mensagensRegrasRol } from '../i18n-regras-rol.js';

const { t } = useI18n({ useScope: 'local', messages: { 'pt-BR': mensagensRegrasRol } });

const podeLerRegra = computed(() => pode('operadora.regraRol.ler'));
const podeGravarRegra = computed(() => pode('operadora.regraRol.editar'));
const podeAlcada = computed(() => pode('operadora.auditor.designar'));
const aba = ref<'regras' | 'alcadas'>(podeLerRegra.value || !podeAlcada.value ? 'regras' : 'alcadas');
// A rota abre com qualquer das duas permissões; cada aba só aparece para quem tem a permissão dela.
const abas = computed(() => [
  ...(podeLerRegra.value ? [{ valor: 'regras', rotulo: t('abas.regras') }] : []),
  ...(podeAlcada.value ? [{ valor: 'alcadas', rotulo: t('abas.alcadas') }] : []),
]);
const erro = ref<string | null>(null);
const aviso = ref<string | null>(null);
const operadoras = ref<{ valor: number | null; rotulo: string }[]>([]);
const operadora = ref<number | null>(null);
const regras = ref<RegraRol[]>([]);
const alcadas = ref<Alcada[]>([]);
const auditores = ref<AuditorAlcada[]>([]);

const moeda = (v: number | null) =>
  v === null ? t('semLimite') : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dataBr = (v: string | null) => (v ? v.split('-').reverse().join('/') : '—');
const numeroBr = (v: string): number | null => {
  const s = v.trim().replace(/\./g, '').replace(',', '.');
  return s === '' || Number.isNaN(Number(s)) ? null : Number(s);
};
const inteiroOuNulo = (v: string): number | null => (v.trim() === '' ? null : Number(v.trim()));
const textosProblemas = (ps: readonly ProblemaCadastroRol[]) => [
  ...new Set(ps.map((p) => t(`problemas.${p.codigo}`))),
];

async function tentar<T>(fn: () => Promise<T>, ok?: string): Promise<T | null> {
  erro.value = null;
  aviso.value = null;
  try {
    const r = await fn();
    if (ok) aviso.value = ok;
    return r;
  } catch (e) {
    // A recusa de negócio mostra o motivo que a regra do domínio escreveu (detail), não só o título genérico.
    erro.value = mensagemDoErro(e).motivo ?? (e instanceof Error ? e.message : String(e));
    return null;
  }
}

void tentar(async () => {
  const c = await lerTelaCobranca();
  operadoras.value = c.operadoras.map((o) => ({
    valor: o.id,
    rotulo: `${o.razaoSocial} (${o.registroAns})`,
  }));
  if (c.operadoras.length === 1) operadora.value = c.operadoras[0]!.id;
});

async function carregar() {
  const op = operadora.value;
  regras.value = [];
  alcadas.value = [];
  auditores.value = [];
  if (!op) return;
  if (aba.value === 'regras' && podeLerRegra.value)
    regras.value = (await tentar(() => lerRegrasRol(op))) ?? [];
  if (aba.value === 'alcadas' && podeAlcada.value) {
    const r = await tentar(() => lerAlcadas(op));
    alcadas.value = r?.alcadas ?? [];
    auditores.value = r?.auditores ?? [];
    ligacoes.value = Object.fromEntries(
      auditores.value.map((a) => [
        a.id,
        { alcada: a.alcada, limite: a.limite === null ? '' : String(a.limite) },
      ]),
    );
  }
}
watch([operadora, aba], () => void carregar());

const periodo = (x: { inicio: string; fim: string | null }) =>
  t('periodo', { inicio: dataBr(x.inicio), fim: dataBr(x.fim) }) + (x.fim === null ? ` ${t('vigente')}` : '');

// ---------------------------------------------------------------- regras do rol -----------------------------------
const procedimentos = ref<OpcaoRol[]>([]);
const opcoesProcedimento = computed(() => [
  { valor: null as number | null, rotulo: t('escolha') },
  ...procedimentos.value.map((o) => ({ valor: o.id as number | null, rotulo: o.rotulo })),
]);
async function buscarProcedimento(termo: string) {
  const escolhido = procedimentos.value.find((o) => o.id === nova.value.procedimento);
  const achados = (await tentar(() => buscarProcedimentosRol(termo))) ?? [];
  procedimentos.value =
    escolhido && !achados.some((o) => o.id === escolhido.id) ? [escolhido, ...achados] : achados;
}
const SEXOS = computed(() => [
  { valor: null as string | null, rotulo: t('sexos.ambos') },
  ...SEXOS_ROL.map((s) => ({ valor: s as string | null, rotulo: t(`sexos.${s}`) })),
]);
const novaVazia = () => ({
  procedimento: null as number | null,
  exigeAutorizacao: true,
  exigeAuditoria: false,
  exigePericia: false,
  exigeJunta: false,
  nivelAutorizacao: '',
  sexoPermitido: null as string | null,
  idadeMinima: '',
  idadeMaxima: '',
  quantidadeMaximaSolicitacao: '',
  quantidadeMaximaDia: '',
  quantidadeMaximaMes: '',
  quantidadeMaximaAno: '',
  intervaloMinimoDias: '',
  inicio: '' as string | null,
  fim: '' as string | null,
});
const nova = ref(novaVazia());
const NUMERICOS_REGRA = [
  'nivelAutorizacao',
  'idadeMinima',
  'idadeMaxima',
  'quantidadeMaximaSolicitacao',
  'quantidadeMaximaDia',
  'quantidadeMaximaMes',
  'quantidadeMaximaAno',
  'intervaloMinimoDias',
] as const;
const corpoRegra = computed(() => {
  const x = nova.value;
  const num = Object.fromEntries(NUMERICOS_REGRA.map((c) => [c, inteiroOuNulo(x[c])])) as Record<
    (typeof NUMERICOS_REGRA)[number],
    number | null
  >;
  return {
    procedimento: x.procedimento ?? 0,
    exigeAutorizacao: x.exigeAutorizacao,
    exigeAuditoria: x.exigeAuditoria,
    exigePericia: x.exigePericia,
    exigeJunta: x.exigeJunta,
    ...num,
    sexoPermitido: (x.sexoPermitido as 'feminino' | 'masculino' | null) ?? null,
    inicio: x.inicio ?? '',
    fim: x.fim || null,
  };
});
const faltaRegra = computed(() => {
  const naoNumericos = NUMERICOS_REGRA.filter((c) => {
    const v = nova.value[c].trim();
    return v !== '' && !/^\d{1,5}$/.test(v);
  }).map((c) => t('numeroInvalido', { campo: t(c) }));
  return [...naoNumericos, ...textosProblemas(problemasDaRegraRol(corpoRegra.value))];
});
async function salvarRegra() {
  if (!operadora.value || faltaRegra.value.length) return;
  const r = await tentar(() => incluirRegraRol(operadora.value!, corpoRegra.value));
  if (r) {
    nova.value = novaVazia();
    await carregar();
    aviso.value = t('cadastrada');
  }
}
const exige = (r: RegraRol) => {
  const xs = [
    r.exigeAutorizacao && t('exige.autorizacao'),
    r.exigeAuditoria && t('exige.auditoria'),
    r.exigePericia && t('exige.pericia'),
    r.exigeJunta && t('exige.junta'),
  ].filter(Boolean);
  return xs.length ? xs.join(', ') : t('exige.nada');
};
const faixa = (a: number | null, b: number | null) =>
  a === null && b === null ? '—' : `${a ?? 0}–${b ?? '…'}`;
const qtd = (r: RegraRol) =>
  [r.quantidadeMaximaSolicitacao, r.quantidadeMaximaDia, r.quantidadeMaximaMes, r.quantidadeMaximaAno]
    .map((v) => v ?? '—')
    .join(' / ');

// ---------------------------------------------------------------- encerrar (regra ou alçada) ----------------------
const encerrando = ref<{ tipo: 'regra' | 'alcada'; id: number; versao: number } | null>(null);
const fimEncerrar = ref<string | null>('');
const fimValido = computed(() => /^\d{4}-\d{2}-\d{2}$/.test(fimEncerrar.value ?? ''));
async function confirmarEncerrar() {
  const e = encerrando.value;
  if (!e || !fimValido.value) return;
  const corpo = { versao: e.versao, fim: fimEncerrar.value! };
  const g = await tentar(() =>
    e.tipo === 'regra' ? encerrarRegraRol(e.id, corpo) : encerrarAlcada(e.id, corpo),
  );
  if (g) {
    encerrando.value = null;
    fimEncerrar.value = '';
    await carregar();
    aviso.value = t('encerrada');
  }
}

// ---------------------------------------------------------------- alçadas -----------------------------------------
const usuarios = ref<OpcaoRol[]>([]);
const opcoesUsuario = computed(() => [
  { valor: null as number | null, rotulo: t('escolha') },
  ...usuarios.value.map((o) => ({ valor: o.id as number | null, rotulo: o.rotulo })),
]);
async function buscarUsuario(termo: string) {
  const escolhido = usuarios.value.find((o) => o.id === novaAlc.value.usuario);
  const achados = (await tentar(() => buscarUsuariosAlcada(termo))) ?? [];
  usuarios.value =
    escolhido && !achados.some((o) => o.id === escolhido.id) ? [escolhido, ...achados] : achados;
}
const TIPOS = computed(() =>
  TIPOS_AUTORIZADOR.map((v) => ({ valor: v as string | null, rotulo: t(`tipos.${v}`) })),
);
const vigentes = computed(() => alcadas.value.filter((a) => a.ativo && a.fim === null));
const opcoesSuperior = computed(() => [
  { valor: null as number | null, rotulo: t('semSuperior') },
  ...vigentes.value.map((a) => ({ valor: a.id as number | null, rotulo: `${a.nivel} — ${a.usuarioRotulo}` })),
]);
const opcoesAlcada = computed(() => [
  { valor: null as number | null, rotulo: t('semAlcada') },
  ...vigentes.value.map((a) => ({
    valor: a.id as number | null,
    rotulo: `${a.nivel} — ${a.usuarioRotulo} (${t(`tipos.${a.tipoAutorizador}`)})`,
  })),
]);
const alcVazia = () => ({
  usuario: null as number | null,
  nivel: '1',
  tipoAutorizador: null as string | null,
  superior: null as number | null,
  valorLimite: '',
  autorizaGuia: true,
  autorizaProcedimento: false,
  autorizaProrrogacao: false,
  negaItem: false,
  inicio: '' as string | null,
  fim: '' as string | null,
});
const novaAlc = ref(alcVazia());
const corpoAlcada = computed(() => {
  const x = novaAlc.value;
  return {
    usuario: x.usuario ?? 0,
    nivel: Number(x.nivel.trim() || 0),
    // Sem tipo presumido: o domínio recusa (tipo-autorizador-invalido) até o operador escolher.
    tipoAutorizador: x.tipoAutorizador as (typeof TIPOS_AUTORIZADOR)[number],
    superior: x.superior,
    valorLimite: numeroBr(x.valorLimite),
    autorizaGuia: x.autorizaGuia,
    autorizaProcedimento: x.autorizaProcedimento,
    autorizaProrrogacao: x.autorizaProrrogacao,
    negaItem: x.negaItem,
    inicio: x.inicio ?? '',
    fim: x.fim || null,
  };
});
const faltaAlcada = computed(() => {
  const sup = alcadas.value.find((a) => a.id === novaAlc.value.superior);
  const f = textosProblemas(problemasDoCadastroDaAlcada(corpoAlcada.value, sup ? sup.nivel : null));
  if (novaAlc.value.valorLimite.trim() !== '' && numeroBr(novaAlc.value.valorLimite) === null)
    f.unshift(t('numeroInvalido', { campo: t('valorLimite') }));
  return f;
});
async function salvarAlcada() {
  if (!operadora.value || faltaAlcada.value.length) return;
  const r = await tentar(() => incluirAlcada(operadora.value!, corpoAlcada.value));
  if (r) {
    novaAlc.value = alcVazia();
    await carregar();
    aviso.value = t('cadastrada');
  }
}
const libera = (a: Alcada) =>
  [
    a.autorizaGuia && t('libera.guia'),
    a.autorizaProcedimento && t('libera.procedimento'),
    a.autorizaProrrogacao && t('libera.prorrogacao'),
    a.negaItem && t('libera.negaItem'),
  ]
    .filter(Boolean)
    .join(', ');

// ---------------------------------------------------------------- ligação ao auditor ------------------------------
const ligacoes = ref<Record<number, { alcada: number | null; limite: string }>>({});
async function ligar(a: AuditorAlcada) {
  const l = ligacoes.value[a.id];
  if (!l) return;
  const g = await tentar(() =>
    ligarAlcadaAuditor(a.id, { versao: a.versao, alcada: l.alcada, limite: numeroBr(l.limite) }),
  );
  if (g) {
    await carregar();
    aviso.value = t('ligada');
  }
}
const categoria = (c: string) => (c === 'medico' || c === 'enfermeiro' ? t(`categorias.${c}`) : c);
</script>

<template>
  <section class="rol" aria-labelledby="rol-titulo" data-testid="tela-regras-rol">
    <h1 id="rol-titulo">{{ t('titulo') }}</h1>
    <p class="rol__ajuda">{{ t('ajuda') }}</p>
    <div class="rol__linha">
      <SanteSelecao
        id="rol-operadora"
        v-model="operadora"
        :rotulo="t('operadora')"
        :opcoes="operadoras"
        data-testid="rol-operadora"
      />
      <SanteSelecao
        id="rol-aba"
        v-model="aba"
        :rotulo="t('titulo')"
        ocultar-rotulo
        :opcoes="abas"
        data-testid="rol-aba"
      />
    </div>
    <p v-if="erro" class="rol__erro" role="alert" data-testid="rol-erro">{{ erro }}</p>
    <p v-if="aviso" role="status" data-testid="rol-aviso">{{ aviso }}</p>

    <div v-if="encerrando" class="rol__cartao" data-testid="rol-encerrar">
      <h2>{{ t('encerrarTitulo') }}</h2>
      <SanteData v-model="fimEncerrar" :rotulo="t('ultimoDia')" editavel data-testid="rol-fim-encerrar" />
      <div class="rol__linha">
        <SanteBotao
          :rotulo="t('confirmar')"
          :desabilitado="!fimValido"
          data-testid="rol-confirmar-encerrar"
          @acionar="confirmarEncerrar"
        />
        <SanteBotao :rotulo="t('cancelar')" variante="secundario" @acionar="encerrando = null" />
      </div>
    </div>

    <!-- ------------------------------------------------------------ regras do rol -->
    <template v-if="aba === 'regras' && podeLerRegra">
      <SanteAlerta
        v-if="!podeGravarRegra"
        :texto="t('somenteLeituraRegra')"
        variante="info"
        data-testid="rol-somente-leitura"
      />
      <table v-if="regras.length" class="rol__tabela" data-testid="rol-regras">
        <thead>
          <tr>
            <th scope="col">{{ t('colunas.procedimento') }}</th>
            <th scope="col">{{ t('colunas.exige') }}</th>
            <th scope="col">{{ t('colunas.sexo') }}</th>
            <th scope="col">{{ t('colunas.idade') }}</th>
            <th scope="col">{{ t('colunas.quantidades') }}</th>
            <th scope="col">{{ t('colunas.intervalo') }}</th>
            <th scope="col">{{ t('colunas.vigencia') }}</th>
            <th scope="col">
              <span class="sgh-visualmente-oculto">{{ t('colunas.acoes') }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in regras" :key="r.id" :data-testid="`rol-regra-${r.id}`">
            <td>{{ r.procedimentoRotulo }}</td>
            <td>{{ exige(r) }}</td>
            <td>{{ r.sexoPermitido ? t(`sexos.${r.sexoPermitido}`) : t('sexos.ambos') }}</td>
            <td>{{ faixa(r.idadeMinima, r.idadeMaxima) }}</td>
            <td>{{ qtd(r) }}</td>
            <td>{{ r.intervaloMinimoDias ?? '—' }}</td>
            <td>{{ periodo(r) }}</td>
            <td>
              <SanteBotao
                v-if="podeGravarRegra && r.fim === null"
                :rotulo="t('encerrar')"
                variante="secundario"
                :data-testid="`rol-encerrar-regra-${r.id}`"
                @acionar="encerrando = { tipo: 'regra', id: r.id, versao: r.versao }"
              />
            </td>
          </tr>
        </tbody>
      </table>

      <form
        v-if="podeGravarRegra && operadora"
        class="rol__cartao"
        data-testid="rol-nova-regra"
        @submit.prevent="salvarRegra"
      >
        <h2>{{ t('novaRegra') }}</h2>
        <div class="rol__linha">
          <SanteSelecao
            id="rol-procedimento"
            v-model="nova.procedimento"
            :rotulo="t('procedimento')"
            :opcoes="opcoesProcedimento"
            :buscar="buscarProcedimento"
            obrigatorio
            data-testid="rol-procedimento"
          />
          <SanteSelecao
            id="rol-sexo"
            v-model="nova.sexoPermitido"
            :rotulo="t('sexoPermitido')"
            :opcoes="SEXOS"
            data-testid="rol-sexo"
          />
        </div>
        <div class="rol__linha">
          <SanteCampoTexto
            v-for="c in NUMERICOS_REGRA"
            :id="`rol-${c}`"
            :key="c"
            v-model="nova[c]"
            :max-bytes="5"
            :rotulo="t(c)"
            :data-testid="`rol-${c}`"
          />
        </div>
        <div class="rol__linha">
          <label
            v-for="c in ['exigeAutorizacao', 'exigeAuditoria', 'exigePericia', 'exigeJunta'] as const"
            :key="c"
            class="rol__marca"
          >
            <input v-model="nova[c]" type="checkbox" :data-testid="`rol-${c}`" />
            {{ t(c) }}
          </label>
        </div>
        <div class="rol__linha">
          <SanteData v-model="nova.inicio" :rotulo="t('inicio')" editavel data-testid="rol-inicio" />
          <SanteData v-model="nova.fim" :rotulo="t('fim')" editavel data-testid="rol-fim" />
        </div>
        <p v-if="faltaRegra.length" class="rol__erro" data-testid="rol-falta">
          {{ t('falta', { itens: faltaRegra.join('; ') }) }}
        </p>
        <SanteBotao
          :rotulo="t('cadastrar')"
          tipo="submit"
          :desabilitado="faltaRegra.length > 0"
          data-testid="rol-salvar-regra"
        />
      </form>
    </template>

    <!-- ------------------------------------------------------------ alçadas e auditores -->
    <template v-else>
      <SanteAlerta
        v-if="!podeAlcada"
        :texto="t('somenteLeituraAlcada')"
        variante="info"
        data-testid="alc-sem-permissao"
      />
      <table v-if="alcadas.length" class="rol__tabela" data-testid="alc-alcadas">
        <thead>
          <tr>
            <th scope="col">{{ t('colunas.usuario') }}</th>
            <th scope="col">{{ t('colunas.nivel') }}</th>
            <th scope="col">{{ t('colunas.tipo') }}</th>
            <th scope="col">{{ t('colunas.limite') }}</th>
            <th scope="col">{{ t('colunas.libera') }}</th>
            <th scope="col">{{ t('colunas.superior') }}</th>
            <th scope="col">{{ t('colunas.vigencia') }}</th>
            <th scope="col">
              <span class="sgh-visualmente-oculto">{{ t('colunas.acoes') }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="a in alcadas" :key="a.id" :data-testid="`alc-alcada-${a.id}`">
            <td>{{ a.usuarioRotulo }}</td>
            <td>{{ a.nivel }}</td>
            <td>{{ t(`tipos.${a.tipoAutorizador}`) }}</td>
            <td>{{ moeda(a.valorLimite) }}</td>
            <td>{{ libera(a) }}</td>
            <td>{{ a.superiorRotulo ?? '—' }}</td>
            <td>{{ periodo(a) }}</td>
            <td>
              <SanteBotao
                v-if="a.fim === null"
                :rotulo="t('encerrar')"
                variante="secundario"
                :data-testid="`alc-encerrar-${a.id}`"
                @acionar="encerrando = { tipo: 'alcada', id: a.id, versao: a.versao }"
              />
            </td>
          </tr>
        </tbody>
      </table>

      <table v-if="auditores.length" class="rol__tabela" data-testid="alc-auditores">
        <thead>
          <tr>
            <th scope="col">{{ t('colunas.auditor') }}</th>
            <th scope="col">{{ t('colunas.categoria') }}</th>
            <th scope="col">{{ t('colunas.alcada') }}</th>
            <th scope="col">{{ t('colunas.limiteAuditor') }}</th>
            <th scope="col">
              <span class="sgh-visualmente-oculto">{{ t('colunas.acoes') }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="a in auditores" :key="a.id" :data-testid="`alc-auditor-${a.id}`">
            <td>{{ a.nome }}</td>
            <td>{{ categoria(a.categoria) }}</td>
            <td>
              <SanteSelecao
                v-if="ligacoes[a.id]"
                :id="`alc-ligar-${a.id}`"
                v-model="ligacoes[a.id]!.alcada"
                :rotulo="t('colunas.alcada')"
                ocultar-rotulo
                :opcoes="opcoesAlcada"
                :data-testid="`alc-ligar-alcada-${a.id}`"
              />
            </td>
            <td>
              <SanteCampoTexto
                v-if="ligacoes[a.id]"
                :id="`alc-limite-${a.id}`"
                v-model="ligacoes[a.id]!.limite"
                :max-bytes="20"
                :rotulo="t('limiteAuditor')"
                :data-testid="`alc-ligar-limite-${a.id}`"
              />
            </td>
            <td>
              <SanteBotao :rotulo="t('ligar')" :data-testid="`alc-ligar-${a.id}`" @acionar="ligar(a)" />
            </td>
          </tr>
        </tbody>
      </table>

      <form
        v-if="podeAlcada && operadora"
        class="rol__cartao"
        data-testid="alc-nova"
        @submit.prevent="salvarAlcada"
      >
        <h2>{{ t('novaAlcada') }}</h2>
        <div class="rol__linha">
          <SanteSelecao
            id="alc-usuario"
            v-model="novaAlc.usuario"
            :rotulo="t('usuario')"
            :opcoes="opcoesUsuario"
            :buscar="buscarUsuario"
            obrigatorio
            data-testid="alc-usuario"
          />
          <SanteCampoTexto
            id="alc-nivel"
            v-model="novaAlc.nivel"
            :max-bytes="2"
            :rotulo="t('nivel')"
            data-testid="alc-nivel"
          />
          <SanteSelecao
            id="alc-tipo"
            v-model="novaAlc.tipoAutorizador"
            :rotulo="t('tipoAutorizador')"
            :opcoes="TIPOS"
            data-testid="alc-tipo"
          />
          <SanteSelecao
            id="alc-superior"
            v-model="novaAlc.superior"
            :rotulo="t('superior')"
            :opcoes="opcoesSuperior"
            data-testid="alc-superior"
          />
          <SanteCampoTexto
            id="alc-valor"
            v-model="novaAlc.valorLimite"
            :max-bytes="20"
            :rotulo="t('valorLimite')"
            data-testid="alc-valor"
          />
        </div>
        <div class="rol__linha">
          <label
            v-for="c in ['autorizaGuia', 'autorizaProcedimento', 'autorizaProrrogacao', 'negaItem'] as const"
            :key="c"
            class="rol__marca"
          >
            <input v-model="novaAlc[c]" type="checkbox" :data-testid="`alc-${c}`" />
            {{ t(c) }}
          </label>
        </div>
        <div class="rol__linha">
          <SanteData v-model="novaAlc.inicio" :rotulo="t('inicio')" editavel data-testid="alc-inicio" />
          <SanteData v-model="novaAlc.fim" :rotulo="t('fim')" editavel data-testid="alc-fim" />
        </div>
        <p v-if="faltaAlcada.length" class="rol__erro" data-testid="alc-falta">
          {{ t('falta', { itens: faltaAlcada.join('; ') }) }}
        </p>
        <SanteBotao
          :rotulo="t('cadastrar')"
          tipo="submit"
          :desabilitado="faltaAlcada.length > 0"
          data-testid="alc-salvar"
        />
      </form>
    </template>
  </section>
</template>

<style scoped>
.rol,
.rol__cartao {
  display: flex;
  flex-direction: column;
  gap: var(--sgh-espaco-2);
}
.rol__linha {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-2);
  align-items: flex-end;
}
.rol__marca {
  display: flex;
  gap: var(--sgh-espaco-1);
  align-items: center;
}
.rol__ajuda {
  color: var(--sgh-texto-secundario);
}
.rol__erro {
  color: var(--sgh-alerta);
}
.rol__cartao {
  padding: var(--sgh-espaco-2);
  border: 1px solid var(--sgh-borda);
}
.rol__tabela {
  width: 100%;
  border-collapse: collapse;
}
.rol__tabela th,
.rol__tabela td {
  text-align: left;
  padding: var(--sgh-espaco-1);
  border-bottom: 1px solid var(--sgh-borda);
}
</style>
