const API = location.port === "8080" ? "/api/v1" : "http://localhost:8000/api/v1";

const CORES = { brasil: "#b8577d", uf: "#2f9e6e", municipio: "#7a5c9e", barra: "#b9e2c9", destaque: "#e8a3bb", ponto: "#3f9e74", tendencia: "#b8577d", pandemia: "#fbeaf0", textoPandemia: "#a0607a" };
const ANOS_PANDEMIA = [2020, 2021];

const estado = {
  ano: null, uf: "", etapa: "MED", dependencia: "total", localizacao: "total",
  indicador: "abandono", ordem: "maiores", populacao: 0, municipio: null,
};

let meta = null;
let dados = {};

const $ = (id) => document.getElementById(id);
const dica = $("dica");

const formatarPct = (v) => (v == null ? "–" : `${v.toFixed(1).replace(".", ",")}%`);
const formatarPP = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1).replace(".", ",")} p.p.`);
const formatarNum = (v) => (v == null ? "–" : v.toLocaleString("pt-BR"));
const nomeDe = (lista, codigo) => (lista.find((i) => i.codigo === codigo) || {}).nome || codigo;
const infoIndicador = (codigo) => meta.indicadores.find((i) => i.codigo === codigo);

async function buscar(caminho, params = {}) {
  const url = new URL(API + caminho, location.href);
  Object.entries(params).forEach(([k, v]) => {
    if (v !== null && v !== undefined && v !== "") url.searchParams.set(k, v);
  });
  const resposta = await fetch(url);
  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(corpo.erro ? corpo.erro.mensagem : `Erro ${resposta.status}`);
  return corpo;
}

function recorte(extra = {}) {
  return { etapa: estado.etapa, dependencia: estado.dependencia, localizacao: estado.localizacao, ...extra };
}

function mostrarEstado(el, mensagem, tipo = "") {
  el.innerHTML = `<p class="estado ${tipo}">${mensagem}</p>`;
}

function mostrarDica(evento, html) {
  dica.innerHTML = html;
  dica.style.opacity = 1;
  const x = Math.min(evento.clientX + 14, window.innerWidth - 270);
  dica.style.left = `${x}px`;
  dica.style.top = `${evento.clientY + 14}px`;
}

function esconderDica() {
  dica.style.opacity = 0;
}

function lerUrl() {
  const p = new URLSearchParams(location.search);
  for (const chave of Object.keys(estado)) {
    if (p.has(chave)) estado[chave] = p.get(chave);
  }
  estado.ano = estado.ano ? Number(estado.ano) : null;
  estado.populacao = Number(estado.populacao) || 0;
  estado.municipio = estado.municipio ? Number(estado.municipio) : null;
}

function salvarUrl() {
  const p = new URLSearchParams();
  Object.entries(estado).forEach(([k, v]) => {
    if (v !== null && v !== "" && !(k === "populacao" && v === 0)) p.set(k, v);
  });
  history.replaceState(null, "", `${location.pathname}?${p}`);
}

function preencherSelect(el, opcoes, valor) {
  el.innerHTML = opcoes.map((o) => `<option value="${o.valor}">${o.texto}</option>`).join("");
  el.value = valor;
}

function montarFiltros() {
  preencherSelect($("f-ano"), [...meta.anos].reverse().map((a) => ({ valor: a, texto: a })), estado.ano);
  preencherSelect($("f-uf"), [{ valor: "", texto: "Brasil" }, ...meta.ufs.map((u) => ({ valor: u.sigla, texto: `${u.sigla} · ${u.regiao}` }))], estado.uf);
  preencherSelect($("f-etapa"), meta.etapas.map((e) => ({ valor: e.codigo, texto: e.nome })), estado.etapa);
  preencherSelect($("f-dependencia"), meta.dependencias.map((d) => ({ valor: d.codigo, texto: d.nome })), estado.dependencia);
  preencherSelect($("f-localizacao"), meta.localizacoes.map((l) => ({ valor: l.codigo, texto: l.nome })), estado.localizacao);
  preencherSelect($("f-indicador"), meta.indicadores.map((i) => ({ valor: i.codigo, texto: i.nome })), estado.indicador);
  $("r-ordem").value = estado.ordem;
  $("r-populacao").value = String(estado.populacao);

  const ligar = (id, chave, conversor = (v) => v) => {
    $(id).addEventListener("change", (e) => {
      estado[chave] = conversor(e.target.value);
      atualizar();
    });
  };
  ligar("f-ano", "ano", Number);
  ligar("f-uf", "uf");
  ligar("f-etapa", "etapa");
  ligar("f-dependencia", "dependencia");
  ligar("f-localizacao", "localizacao");
  ligar("f-indicador", "indicador");
  $("r-ordem").addEventListener("change", (e) => { estado.ordem = e.target.value; carregarRanking().then(gerarLeituras); salvarUrl(); });
  $("r-populacao").addEventListener("change", (e) => { estado.populacao = Number(e.target.value); carregarRanking().then(gerarLeituras); salvarUrl(); });
  $("limpar").addEventListener("click", () => {
    Object.assign(estado, { ano: meta.anos[meta.anos.length - 1], uf: "", etapa: "MED", dependencia: "total", localizacao: "total", indicador: "abandono", ordem: "maiores", populacao: 0, municipio: null });
    montarFiltrosValores();
    atualizar();
  });
}

function montarFiltrosValores() {
  $("f-ano").value = estado.ano;
  $("f-uf").value = estado.uf;
  $("f-etapa").value = estado.etapa;
  $("f-dependencia").value = estado.dependencia;
  $("f-localizacao").value = estado.localizacao;
  $("f-indicador").value = estado.indicador;
  $("r-ordem").value = estado.ordem;
  $("r-populacao").value = String(estado.populacao);
}

async function verificarApi() {
  const el = $("status-api");
  try {
    const saude = await buscar("/saude");
    el.textContent = "API conectada";
    el.className = "status-api ok";
    const ultima = saude.ultima_ingestao;
    if (ultima) {
      const quando = new Date(ultima.finalizado_em || ultima.iniciado_em).toLocaleString("pt-BR");
      $("ultima-ingestao").textContent = ` · Última atualização dos dados: ${quando} (${ultima.status})`;
    }
    return true;
  } catch (erro) {
    el.textContent = "API indisponível";
    el.className = "status-api erro";
    return false;
  }
}

async function carregarKpis() {
  const el = $("kpis");
  try {
    const resumo = await buscar("/indicadores/resumo", recorte({ ano: estado.ano, uf: estado.uf }));
    dados.resumo = resumo;
    const local = estado.uf || "Brasil";
    el.innerHTML = resumo.kpis.map((k) => {
      let classe = "neutro";
      let seta = "";
      if (k.variacao) {
        const melhorou = k.melhor === "maior" ? k.variacao > 0 : k.variacao < 0;
        classe = melhorou ? "bom" : "ruim";
        seta = k.variacao > 0 ? "▲ " : "▼ ";
      }
      const comparacao = resumo.ano_anterior ? `${seta}${formatarPP(k.variacao)} vs ${resumo.ano_anterior}` : "sem ano anterior";
      return `<div class="kpi clicavel ${k.indicador === estado.indicador ? "destaque" : ""}" data-indicador="${k.indicador}" title="Usar nos gráficos">
        <div class="kpi-nome">${k.nome}</div>
        <div class="kpi-valor">${formatarPct(k.valor)}</div>
        <div class="kpi-variacao ${classe}">${comparacao}</div>
        <div class="kpi-detalhe">${local} · ${resumo.ano} · mediana de ${formatarNum(resumo.municipios)} municípios</div>
      </div>`;
    }).join("");
    el.querySelectorAll(".kpi").forEach((card) => card.addEventListener("click", () => {
      estado.indicador = card.dataset.indicador;
      $("f-indicador").value = estado.indicador;
      atualizar();
    }));
  } catch (erro) {
    dados.resumo = null;
    mostrarEstado(el, `Não foi possível carregar os indicadores: ${erro.message}`, "erro");
  }
}

async function carregarSerie() {
  const el = $("g-serie");
  mostrarEstado(el, "Carregando…");
  try {
    dados.serie = await buscar("/indicadores/serie", recorte({ indicador: estado.indicador, uf: estado.uf, codigo_ibge: estado.municipio }));
    desenharSerie();
  } catch (erro) {
    dados.serie = null;
    mostrarEstado(el, `Erro ao carregar a evolução: ${erro.message}`, "erro");
  }
}

function desenharSerie() {
  const el = $("g-serie");
  const s = dados.serie;
  if (!s) return;
  const series = [{ nome: "Brasil", cor: CORES.brasil, pontos: s.brasil }];
  if (s.uf) series.push({ nome: estado.uf, cor: CORES.uf, pontos: s.uf });
  if (s.municipio && dados.ficha) series.push({ nome: dados.ficha.nome, cor: CORES.municipio, pontos: s.municipio });
  const validas = series.filter((x) => x.pontos.some((p) => p.valor != null));
  if (!validas.length) return mostrarEstado(el, "Sem dados para este recorte.");
  graficoLinhas(el, validas);
}

async function carregarPorUf() {
  const el = $("g-uf");
  mostrarEstado(el, "Carregando…");
  try {
    dados.porUf = await buscar("/indicadores/por-uf", recorte({ indicador: estado.indicador, ano: estado.ano }));
    desenharPorUf();
  } catch (erro) {
    dados.porUf = null;
    mostrarEstado(el, `Erro ao carregar as UFs: ${erro.message}`, "erro");
  }
}

function desenharPorUf() {
  const el = $("g-uf");
  const itens = (dados.porUf?.itens || []).filter((i) => i.valor != null);
  if (!itens.length) return mostrarEstado(el, "Sem dados para este recorte.");
  graficoBarras(el, itens.map((i) => ({
    rotulo: i.uf, valor: i.valor, destaque: i.uf === estado.uf, corDestaque: CORES.uf, chave: i.uf,
    dica: `<strong>${i.uf}</strong> · ${i.regiao}<br>Mediana: ${formatarPct(i.valor)}<br>${formatarNum(i.municipios)} municípios`,
  })), (item) => {
    estado.uf = estado.uf === item.chave ? "" : item.chave;
    $("f-uf").value = estado.uf;
    atualizar();
  });
}

async function carregarRanking() {
  const el = $("g-ranking");
  mostrarEstado(el, "Carregando…");
  try {
    dados.ranking = await buscar("/indicadores/ranking", recorte({
      indicador: estado.indicador, ano: estado.ano, uf: estado.uf,
      ordem: estado.ordem, limite: 15, populacao_minima: estado.populacao,
    }));
    desenharRanking();
  } catch (erro) {
    dados.ranking = null;
    mostrarEstado(el, `Erro ao carregar o ranking: ${erro.message}`, "erro");
  }
}

function desenharRanking() {
  const el = $("g-ranking");
  const itens = dados.ranking?.itens || [];
  if (!itens.length) return mostrarEstado(el, "Nenhum município com dados para este recorte.");
  graficoBarras(el, itens.map((i) => ({
    rotulo: `${i.posicao}. ${i.municipio} (${i.uf})`, valor: i.valor, destaque: i.codigo_ibge === estado.municipio, chave: i.codigo_ibge,
    dica: `<strong>${i.municipio} (${i.uf})</strong><br>${formatarPct(i.valor)}<br>População: ${formatarNum(i.populacao)}`,
  })), (item) => selecionarMunicipio(item.chave));
}

async function carregarDispersao() {
  const el = $("g-dispersao");
  mostrarEstado(el, "Carregando…");
  try {
    dados.dispersao = await buscar("/indicadores/dispersao", recorte({ indicador: estado.indicador, ano: estado.ano, uf: estado.uf }));
    desenharDispersao();
  } catch (erro) {
    dados.dispersao = null;
    mostrarEstado(el, `Erro ao carregar a dispersão: ${erro.message}`, "erro");
  }
}

function desenharDispersao() {
  const el = $("g-dispersao");
  const pontos = (dados.dispersao?.pontos || []).filter((p) => p.populacao > 0);
  if (!pontos.length) return mostrarEstado(el, "Sem dados de população para este recorte.");
  graficoDispersao(el, pontos);
}

function graficoLinhas(el, series) {
  el.innerHTML = "";
  const largura = Math.max(el.clientWidth, 320);
  const altura = 280;
  const m = { topo: 30, direita: 60, baixo: 30, esquerda: 44 };
  const anos = [...new Set(series.flatMap((s) => s.pontos.map((p) => p.ano)))].sort();
  const valores = series.flatMap((s) => s.pontos.map((p) => p.valor)).filter((v) => v != null);
  const x = d3.scaleLinear()
    .domain(anos.length > 1 ? d3.extent(anos) : [anos[0] - 1, anos[0] + 1])
    .range([m.esquerda, largura - m.direita]);
  const y = d3.scaleLinear().domain([0, (d3.max(valores) || 1) * 1.15]).nice().range([altura - m.baixo, m.topo]);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${largura} ${altura}`);

  const inicioPandemia = Math.max(ANOS_PANDEMIA[0] - 0.5, x.domain()[0]);
  const fimPandemia = Math.min(ANOS_PANDEMIA[1] + 0.5, x.domain()[1]);
  if (fimPandemia > inicioPandemia) {
    svg.append("rect").attr("x", x(inicioPandemia)).attr("y", m.topo).attr("width", x(fimPandemia) - x(inicioPandemia))
      .attr("height", altura - m.topo - m.baixo).attr("fill", CORES.pandemia);
    svg.append("text").attr("class", "rotulo").attr("x", (x(inicioPandemia) + x(fimPandemia)) / 2).attr("y", m.topo + 12)
      .attr("text-anchor", "middle").attr("fill", CORES.textoPandemia).text("pandemia");
  }

  svg.append("g").attr("class", "grade-linhas").attr("transform", `translate(${m.esquerda},0)`)
    .call(d3.axisLeft(y).ticks(5).tickSize(-(largura - m.esquerda - m.direita)).tickFormat(""))
    .call((g) => g.select(".domain").remove());
  svg.append("g").attr("class", "eixo").attr("transform", `translate(0,${altura - m.baixo})`)
    .call(d3.axisBottom(x).tickValues(anos).tickFormat(d3.format("d")));
  svg.append("g").attr("class", "eixo").attr("transform", `translate(${m.esquerda},0)`)
    .call(d3.axisLeft(y).ticks(5).tickFormat((v) => `${v}%`));

  const linha = d3.line().defined((p) => p.valor != null).x((p) => x(p.ano)).y((p) => y(p.valor));
  series.forEach((s, i) => {
    svg.append("path").datum(s.pontos).attr("fill", "none").attr("stroke", s.cor).attr("stroke-width", 2.5).attr("d", linha);
    svg.selectAll(null).data(s.pontos.filter((p) => p.valor != null)).join("circle")
      .attr("cx", (p) => x(p.ano)).attr("cy", (p) => y(p.valor)).attr("r", 4).attr("fill", s.cor)
      .on("mousemove", (e, p) => mostrarDica(e, `<strong>${s.nome}</strong> · ${p.ano}<br>${formatarPct(p.valor)}${p.municipios ? `<br>${formatarNum(p.municipios)} municípios` : ""}`))
      .on("mouseleave", esconderDica);
    const ultimo = [...s.pontos].reverse().find((p) => p.valor != null);
    if (ultimo) {
      svg.append("text").attr("class", "rotulo").attr("x", x(ultimo.ano) + 8).attr("y", y(ultimo.valor) + 4)
        .attr("fill", s.cor).attr("font-weight", 600).text(formatarPct(ultimo.valor));
    }
    const legenda = svg.append("g").attr("class", "legenda").attr("transform", `translate(${m.esquerda + i * 150},10)`);
    legenda.append("rect").attr("width", 12).attr("height", 3).attr("y", -2).attr("fill", s.cor);
    legenda.append("text").attr("x", 18).attr("y", 3).text(s.nome.length > 18 ? `${s.nome.slice(0, 17)}…` : s.nome);
  });
}

function graficoBarras(el, itens, aoClicar) {
  el.innerHTML = "";
  const largura = Math.max(el.clientWidth, 320);
  const alturaBarra = 22;
  const m = { topo: 6, direita: 56, baixo: 6, esquerda: Math.min(220, 12 + 6.4 * d3.max(itens, (i) => i.rotulo.length)) };
  const altura = m.topo + m.baixo + itens.length * alturaBarra;
  const x = d3.scaleLinear().domain([0, d3.max(itens, (i) => i.valor) || 1]).range([m.esquerda, largura - m.direita]);
  const y = d3.scaleBand().domain(itens.map((i) => i.chave)).range([m.topo, altura - m.baixo]).padding(0.25);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${largura} ${altura}`);
  const linhas = svg.selectAll(null).data(itens).join("g").attr("class", "clicavel")
    .on("click", (e, i) => { esconderDica(); aoClicar(i); })
    .on("mousemove", (e, i) => mostrarDica(e, i.dica))
    .on("mouseleave", esconderDica);
  linhas.append("rect").attr("x", m.esquerda).attr("y", (i) => y(i.chave)).attr("height", y.bandwidth())
    .attr("width", (i) => Math.max(1, x(i.valor) - m.esquerda)).attr("rx", 3)
    .attr("fill", (i) => (i.destaque ? i.corDestaque || CORES.municipio : i === itens[0] ? CORES.destaque : CORES.barra));
  linhas.append("text").attr("class", "rotulo").attr("x", m.esquerda - 6).attr("y", (i) => y(i.chave) + y.bandwidth() / 2 + 4)
    .attr("text-anchor", "end").text((i) => (i.rotulo.length > 32 ? `${i.rotulo.slice(0, 31)}…` : i.rotulo));
  linhas.append("text").attr("class", "rotulo").attr("x", (i) => x(i.valor) + 5).attr("y", (i) => y(i.chave) + y.bandwidth() / 2 + 4)
    .text((i) => formatarPct(i.valor));
}

function medianasPorFaixa(pontos, faixas = 6) {
  const ordenados = [...pontos].sort((a, b) => a.populacao - b.populacao);
  const tamanho = Math.ceil(ordenados.length / faixas);
  return d3.range(faixas).map((f) => ordenados.slice(f * tamanho, (f + 1) * tamanho)).filter((g) => g.length)
    .map((g) => ({ populacao: d3.median(g, (p) => p.populacao), valor: d3.median(g, (p) => p.valor) }));
}

function graficoDispersao(el, pontos) {
  el.innerHTML = "";
  const largura = Math.max(el.clientWidth, 320);
  const altura = 400;
  const m = { topo: 24, direita: 20, baixo: 42, esquerda: 48 };
  const x = d3.scaleLog().domain(d3.extent(pontos, (p) => p.populacao)).nice().range([m.esquerda, largura - m.direita]);
  const y = d3.scaleLinear().domain([0, d3.max(pontos, (p) => p.valor) || 1]).nice().range([altura - m.baixo, m.topo]);
  const svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${largura} ${altura}`);
  svg.append("g").attr("class", "grade-linhas").attr("transform", `translate(${m.esquerda},0)`)
    .call(d3.axisLeft(y).ticks(5).tickSize(-(largura - m.esquerda - m.direita)).tickFormat(""))
    .call((g) => g.select(".domain").remove());
  svg.append("g").attr("class", "eixo").attr("transform", `translate(0,${altura - m.baixo})`)
    .call(d3.axisBottom(x).ticks(5, "~s"));
  svg.append("g").attr("class", "eixo").attr("transform", `translate(${m.esquerda},0)`)
    .call(d3.axisLeft(y).ticks(5).tickFormat((v) => `${v}%`));
  svg.append("text").attr("class", "rotulo").attr("x", (largura + m.esquerda) / 2).attr("y", altura - 6)
    .attr("text-anchor", "middle").attr("fill", "#7a6470").text("População (escala logarítmica)");

  svg.append("g").selectAll("circle").data(pontos).join("circle").attr("class", "clicavel")
    .attr("cx", (p) => x(p.populacao)).attr("cy", (p) => y(p.valor))
    .attr("r", (p) => (p.codigo_ibge === estado.municipio ? 7 : 3))
    .attr("fill", (p) => (p.codigo_ibge === estado.municipio ? CORES.municipio : CORES.ponto))
    .attr("opacity", (p) => (p.codigo_ibge === estado.municipio ? 1 : 0.35))
    .on("mousemove", (e, p) => mostrarDica(e, `<strong>${p.municipio} (${p.uf})</strong><br>${formatarPct(p.valor)}<br>População: ${formatarNum(p.populacao)}`))
    .on("mouseleave", esconderDica)
    .on("click", (e, p) => { esconderDica(); selecionarMunicipio(p.codigo_ibge); });

  if (pontos.length >= 30) {
    const tendencia = medianasPorFaixa(pontos);
    svg.append("path").datum(tendencia).attr("fill", "none").attr("stroke", CORES.tendencia).attr("stroke-width", 2.5)
      .attr("d", d3.line().x((p) => x(p.populacao)).y((p) => y(p.valor)));
    const legenda = svg.append("g").attr("class", "legenda").attr("transform", `translate(${m.esquerda + 8},${m.topo - 8})`);
    legenda.append("rect").attr("width", 12).attr("height", 3).attr("y", -2).attr("fill", CORES.tendencia);
    legenda.append("text").attr("x", 18).attr("y", 3).text("Mediana por faixa de população");
  }
}

function postos(valores) {
  const ordem = valores.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
  const resultado = new Array(valores.length);
  for (let i = 0; i < ordem.length;) {
    let j = i;
    while (j + 1 < ordem.length && ordem[j + 1][0] === ordem[i][0]) j++;
    const media = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) resultado[ordem[k][1]] = media;
    i = j + 1;
  }
  return resultado;
}

function spearman(xs, ys) {
  if (xs.length < 10) return null;
  const rx = postos(xs);
  const ry = postos(ys);
  const mx = d3.mean(rx);
  const my = d3.mean(ry);
  const cov = d3.sum(rx, (v, i) => (v - mx) * (ry[i] - my));
  const dx = Math.sqrt(d3.sum(rx, (v) => (v - mx) ** 2));
  const dy = Math.sqrt(d3.sum(ry, (v) => (v - my) ** 2));
  return dx && dy ? cov / (dx * dy) : null;
}

function gerarLeituras() {
  const el = $("leituras");
  if (!meta) return;
  const info = infoIndicador(estado.indicador);
  const nomeInd = info.nome.toLowerCase();
  const etapa = nomeDe(meta.etapas, estado.etapa).toLowerCase();
  const local = estado.uf ? `em ${estado.uf}` : "no Brasil";
  const frases = [];

  const kpi = dados.resumo?.kpis.find((k) => k.indicador === estado.indicador);
  if (kpi && kpi.valor != null) {
    let frase = `Em ${dados.resumo.ano}, a mediana da ${nomeInd} no ${etapa} ${local} foi de <strong>${formatarPct(kpi.valor)}</strong>`;
    if (kpi.variacao != null) frase += `, ${formatarPP(kpi.variacao)} em relação a ${dados.resumo.ano_anterior}`;
    frases.push(`${frase}.`);
  }

  const serie = (estado.uf ? dados.serie?.uf : dados.serie?.brasil)?.filter((p) => p.valor != null) || [];
  if (serie.length >= 2) {
    const primeiro = serie[0];
    const ultimo = serie[serie.length - 1];
    const diferenca = ultimo.valor - primeiro.valor;
    frases.push(`Entre ${primeiro.ano} e ${ultimo.ano}, a mediana ${local} foi de ${formatarPct(primeiro.valor)} para ${formatarPct(ultimo.valor)} (${formatarPP(diferenca)}).`);
    const antes = serie.find((p) => p.ano === 2019);
    const durante = serie.find((p) => p.ano === 2021);
    if (antes && durante) {
      frases.push(`Na pandemia, a mediana passou de ${formatarPct(antes.valor)} em 2019 para ${formatarPct(durante.valor)} em 2021. Esses anos tiveram regras excepcionais de aprovação, o que pede cautela na comparação.`);
    }
  }

  const ufs = (dados.porUf?.itens || []).filter((i) => i.valor != null);
  if (ufs.length > 1) {
    const maior = ufs[0];
    const menor = ufs[ufs.length - 1];
    let frase = `Entre as UFs, a maior mediana é de ${maior.uf} (${formatarPct(maior.valor)}) e a menor, de ${menor.uf} (${formatarPct(menor.valor)})`;
    if (estado.uf) {
      const posicao = ufs.findIndex((i) => i.uf === estado.uf) + 1;
      if (posicao) frase += `. ${estado.uf} está na ${posicao}ª posição entre ${ufs.length}`;
    }
    frases.push(`${frase}.`);
  }

  const pontos = (dados.dispersao?.pontos || []).filter((p) => p.populacao > 0);
  const rho = spearman(pontos.map((p) => p.populacao), pontos.map((p) => p.valor));
  if (rho != null) {
    const forca = Math.abs(rho) < 0.1 ? "praticamente nula" : Math.abs(rho) < 0.3 ? "fraca" : Math.abs(rho) < 0.5 ? "moderada" : "forte";
    const sentido = rho > 0 ? "municípios maiores tendem a ter valores mais altos" : "municípios maiores tendem a ter valores mais baixos";
    frases.push(`A associação entre porte do município e ${nomeInd} é ${forca} (Spearman ρ = ${rho.toFixed(2).replace(".", ",")}${Math.abs(rho) >= 0.1 ? `: ${sentido}` : ""}). É uma associação entre municípios, não uma relação de causa.`);
  }

  const ranking = dados.ranking?.itens || [];
  if (ranking.length && estado.populacao === 0) {
    const pequenos = ranking.filter((i) => i.populacao != null && i.populacao < 5000).length;
    if (pequenos >= ranking.length / 3) {
      frases.push(`${pequenos} dos ${ranking.length} municípios do ranking têm menos de 5 mil habitantes. Com poucos alunos, as taxas oscilam muito: use o filtro de população para uma comparação mais estável.`);
    }
  }

  el.innerHTML = frases.length ? frases.map((f) => `<li>${f}</li>`).join("") : `<li class="estado">Sem dados suficientes para gerar leituras neste recorte.</li>`;
}

async function selecionarMunicipio(codigo) {
  estado.municipio = codigo;
  salvarUrl();
  await carregarFicha();
  await carregarSerie();
  desenharRanking();
  desenharDispersao();
  $("ficha").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function carregarFicha() {
  const el = $("ficha");
  if (!estado.municipio) {
    dados.ficha = null;
    return mostrarEstado(el, "Busque um município ou clique em um ponto dos gráficos.");
  }
  mostrarEstado(el, "Carregando…");
  try {
    const f = await buscar(`/municipios/${estado.municipio}`, recorte());
    dados.ficha = f;
    const linhas = [...f.serie].reverse().map((p) => `<tr><td>${p.ano}</td><td>${formatarPct(p.aprovacao)}</td><td>${formatarPct(p.reprovacao)}</td><td>${formatarPct(p.abandono)}</td><td>${formatarPct(p.distorcao)}</td></tr>`).join("");
    const populacao = f.populacao ? `${formatarNum(f.populacao)} habitantes (${f.fonte_populacao === "censo" ? "Censo" : "estimativa"} ${f.ano_populacao})` : "população não disponível";
    el.innerHTML = `
      <div class="ficha-titulo"><h3>${f.nome} (${f.uf})</h3><button type="button" class="fechar" id="fechar-ficha">Fechar</button></div>
      <p class="ficha-meta">${f.regiao}${f.microrregiao ? ` · microrregião ${f.microrregiao}` : ""} · ${populacao}<br>${nomeDe(meta.etapas, estado.etapa)} · rede ${nomeDe(meta.dependencias, estado.dependencia).toLowerCase()} · localização ${nomeDe(meta.localizacoes, estado.localizacao).toLowerCase()}</p>
      ${f.serie.length ? `<table class="tabela"><thead><tr><th>Ano</th><th>Aprovação</th><th>Reprovação</th><th>Abandono</th><th>Distorção</th></tr></thead><tbody>${linhas}</tbody></table>` : `<p class="estado">Sem dados para este recorte no município.</p>`}`;
    $("fechar-ficha").addEventListener("click", () => {
      estado.municipio = null;
      salvarUrl();
      carregarFicha();
      carregarSerie();
      desenharRanking();
      desenharDispersao();
    });
  } catch (erro) {
    dados.ficha = null;
    mostrarEstado(el, `Erro ao carregar o município: ${erro.message}`, "erro");
  }
}

function configurarBusca() {
  const campo = $("busca");
  const lista = $("sugestoes");
  let espera;
  campo.addEventListener("input", () => {
    clearTimeout(espera);
    const texto = campo.value.trim();
    if (texto.length < 2) { lista.innerHTML = ""; return; }
    espera = setTimeout(async () => {
      try {
        const r = await buscar("/municipios", { busca: texto, por_pagina: 8 });
        lista.innerHTML = r.itens.length
          ? r.itens.map((m) => `<li role="option" data-codigo="${m.codigo_ibge}">${m.nome} · ${m.uf}</li>`).join("")
          : `<li class="estado">Nenhum município encontrado</li>`;
      } catch (erro) {
        lista.innerHTML = `<li class="estado erro">${erro.message}</li>`;
      }
    }, 250);
  });
  lista.addEventListener("click", (e) => {
    const item = e.target.closest("li[data-codigo]");
    if (!item) return;
    campo.value = "";
    lista.innerHTML = "";
    selecionarMunicipio(Number(item.dataset.codigo));
  });
  campo.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const primeiro = lista.querySelector("li[data-codigo]");
      if (primeiro) primeiro.click();
    }
    if (e.key === "Escape") { lista.innerHTML = ""; campo.value = ""; }
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".busca")) lista.innerHTML = ""; });
}

async function atualizar() {
  salvarUrl();
  dados = { ficha: dados.ficha };
  await Promise.all([carregarKpis(), carregarPorUf(), carregarRanking(), carregarDispersao()]);
  if (estado.municipio) await carregarFicha();
  await carregarSerie();
  gerarLeituras();
}

function redesenhar() {
  if (dados.serie) desenharSerie();
  if (dados.porUf) desenharPorUf();
  if (dados.ranking) desenharRanking();
  if (dados.dispersao) desenharDispersao();
}

async function iniciar() {
  lerUrl();
  const online = await verificarApi();
  if (!online) {
    ["g-serie", "g-uf", "g-ranking", "g-dispersao"].forEach((id) => mostrarEstado($(id), "Não foi possível conectar à API. Verifique se ela está rodando em localhost:8000.", "erro"));
    mostrarEstado($("kpis"), "API indisponível.", "erro");
    return;
  }
  meta = await buscar("/filtros");
  if (!estado.ano || !meta.anos.includes(estado.ano)) estado.ano = meta.anos[meta.anos.length - 1];
  montarFiltros();
  configurarBusca();
  let espera;
  window.addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(redesenhar, 200); });
  await atualizar();
}

iniciar();
