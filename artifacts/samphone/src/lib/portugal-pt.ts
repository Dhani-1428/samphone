/** Rewrite Brazilian or mixed machine output into Portugal Portuguese. */

function preserveCase(src: string, dst: string): string {
  if (!src || !dst) return dst;
  if (src === src.toUpperCase()) return dst.toUpperCase();
  if (src[0] === src[0].toUpperCase()) return dst[0].toUpperCase() + dst.slice(1);
  return dst;
}

function replaceWord(text: string, src: string, dst: string): string {
  return text.replace(new RegExp(`\\b${src}\\b`, "gi"), (match) => preserveCase(match, dst));
}

export function toPortugalPortuguese(text: string): string {
  let out = (text || "").trim();
  if (!out) return out;

  const phrases: [RegExp, string][] = [
    [/\bprotetores? de tela\b/gi, "película de ecrã"],
    [/\bprotetores de ecrã\b/gi, "películas de ecrã"],
    [/\bprotetor de ecrã\b/gi, "película de ecrã"],
    [/\bfilmes? de tela\b/gi, "película de ecrã"],
    [/\bpel[ií]culas? de tela\b/gi, "película de ecrã"],
    [/\btela sens[ií]vel ao toque\b/gi, "ecrã tátil"],
    [/\btelefones celulares\b/gi, "telemóveis"],
    [/\btelefone celular\b/gi, "telemóvel"],
    [/\bcapas de celular\b/gi, "capas de telemóvel"],
    [/\bcapa de celular\b/gi, "capa de telemóvel"],
    [/\bcontate-nos\b/gi, "contacte-nos"],
    [/\bcontato conosco\b/gi, "contacto connosco"],
    [/\bvocê pode\b/gi, "pode"],
    [/\bvoce pode\b/gi, "pode"],
    [/\becrã do telefone\b/gi, "ecrã do telemóvel"],
    [/\bdo telefone\b/gi, "do telemóvel"],
    [/\ba tela\b/gi, "o ecrã"],
    [/\bà tela\b/gi, "ao ecrã"],
    [/\bda tela\b/gi, "do ecrã"],
    [/\bna tela\b/gi, "no ecrã"],
    [/\bas telas\b/gi, "os ecrãs"],
    [/\bdas telas\b/gi, "dos ecrãs"],
    [/\bnas telas\b/gi, "nos ecrãs"],
    [/\besta tela\b/gi, "este ecrã"],
    [/\bessa tela\b/gi, "esse ecrã"],
    [/\baquela tela\b/gi, "aquele ecrã"],
    [/\bno telefone\b/gi, "no telemóvel"],
    [/\bpara o telefone\b/gi, "para o telemóvel"],
    [/\bpara telefone\b/gi, "para telemóvel"],
    [/\becrã está quebrada\b/gi, "ecrã está partido"],
    [/\becrã quebrada\b/gi, "ecrã partido"],
    [/\becrãs quebradas\b/gi, "ecrãs partidos"],
    [/\bfilmes de ecrã\b/gi, "películas de ecrã"],
    [/\bfilme de ecrã\b/gi, "película de ecrã"],
    [/\bcondição:\s*new\b/gi, "Condição: Novo"],
    [/\bmodelo exacto\b/gi, "modelo exato"],
    [/\brevise os artigos\b/gi, "reveja os artigos"],
    [/\bconecte-se\b/gi, "inicie sessão"],
    [/\blista de desejos\b/gi, "favoritos"],
    [/\brastrear pedido\b/gi, "acompanhar encomenda"],
    [/\bentre em contato\b/gi, "entre em contacto"],
    [/\bofertas malucas\b/gi, "ofertas especiais"],
    [/\bacabei de chegar\b/gi, "acabaram de chegar"],
  ];
  for (const [pattern, repl] of phrases) out = out.replace(pattern, repl);

  const words: [string, string][] = [
    ["celulares", "telemóveis"],
    ["celular", "telemóvel"],
    ["telas", "ecrãs"],
    ["tela", "ecrã"],
    ["aplicativos", "aplicações"],
    ["aplicativo", "aplicação"],
    ["contatos", "contactos"],
    ["contato", "contacto"],
    ["contate", "contacte"],
    ["conosco", "connosco"],
    ["ônibus", "autocarro"],
    ["usuários", "utilizadores"],
    ["usuário", "utilizador"],
    ["cadastro", "registo"],
    ["deletar", "eliminar"],
    ["geladeira", "frigorífico"],
    ["banheiro", "casa de banho"],
    ["estoques", "stocks"],
    ["estoque", "stock"],
    ["frete", "portes"],
    ["protecções", "proteções"],
    ["protecção", "proteção"],
    ["exactos", "exatos"],
    ["exacto", "exato"],
    ["acções", "ações"],
    ["acção", "ação"],
    ["óptimos", "ótimos"],
    ["óptimo", "ótimo"],
    ["reparo", "reparação"],
    ["arquivos", "ficheiros"],
    ["arquivo", "ficheiro"],
  ];
  for (const [src, dst] of words) out = replaceWord(out, src, dst);

  out = out.replace(/\bvoc[eê]\b/gi, "");
  out = out.replace(/\s{2,}/g, " ").trim();
  out = out.replace(/\s+([,.;:!?])/g, "$1");
  return out;
}
