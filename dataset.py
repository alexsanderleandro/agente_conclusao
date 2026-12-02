"""Passo 2 do ajuste fino: monta o conjunto de treino (JSONL no formato de chat da OpenAI) com as decisões reais.

Fontes (verdade = o que o revisor decidiu):
  - painel: avaliações revisadas pelo gerente (análise e CQS); a resposta-alvo segue a decisão dele;
  - ERP: devoluções do historico_revisoes que não passaram pelo painel (a pendência é o texto do revisor).
Entrada = a mesma mensagem que o agente manda à IA (agente.montar_entrada): da tabela entradas quando gravada
(com fichas e áudios da pasta) ou remontada do ERP como o testar.py faz (sem fichas/áudios da pasta do cliente).
Tudo mascarado e pseudonimizado, inclusive os textos da resposta-alvo (motivo do gerente, resumo).
Fica FORA do treino todo atendimento que já entrou numa rodada do testar.py (o painel continua sendo a prova).

  python dataset.py --listar                  só conta (sem OCR, rápido)
  python dataset.py                           gera dados_treino/treino_AAAAMMDD.jsonl e validacao_AAAAMMDD.jsonl
  python dataset.py --desde 2026-11-12        outro início (padrão 2026-10-20: a 26 passou a trazer a conclusão)
  python dataset.py --system curto            prompt do sistema curto (treino mais barato; ver o resumo)
  python dataset.py --proporcao 3 --validacao 0.1 --max 20
  python dataset.py --holdout todas           tira do treino os casos de TODAS as rodadas do testar.py (bem menos "Não")
"""
import argparse
import csv
import json
import random
import re
import sqlite3
import sys
from datetime import datetime

import pyodbc

import agente
import rdm
import testar

SAIDA = agente.BASE / "dados_treino"
CHARS_POR_TOKEN = 3.6     # estimativa para português

SYSTEM_CURTO = agente.SYSTEM_CURTO   # o mesmo que o agente manda ao modelo ajustado

_PREFIXOS = re.compile(r'^\s*\[(?:Confirmação no registro: ".*?"|Bloqueado:[^\]]*|Devolvido na 2ª revisão)\]\s*', re.S)
_ROTULO_ERP = re.compile(r"(?i)^\s*(justificativa|pend[eê]ncias)\s*:\s*")


def _utf8(t):
    """Tira caracteres inválidos (surrogates do OCR/RTF) que não podem ser gravados em UTF-8."""
    return t.encode("utf-8", "replace").decode("utf-8") if isinstance(t, str) else t


def _limpo(t):
    t = str(t or "").strip()
    while True:
        n = _PREFIXOS.sub("", t)
        if n == t:
            return t
        t = n


def _cqs_principal(txt):
    """'55,65' -> '55' (o principal vem primeiro no histórico do ERP)."""
    return (re.findall(r"\d+", str(txt or "")) or [None])[0]


RODADA_PROVA = "2026-12-01T16:44:22"   # painel de 90 com o gpt-4.1 (base de comparação do ajuste fino)


def excluidos_teste(lite, holdout=RODADA_PROVA, n_painel=90):
    """Atendimentos que ficam fora do treino: os da rodada de prova (ou de TODAS as rodadas, holdout='todas') +
    a amostra atual do painel do testar.py."""
    if holdout == "todas":
        out = {r[0] for r in lite.execute("SELECT DISTINCT atendimento_id FROM teste_resultados")}
    else:
        out = {r[0] for r in lite.execute("SELECT DISTINCT atendimento_id FROM teste_resultados WHERE rodada=?",
                                          (holdout,))}
        if not out:
            raise SystemExit(f"Rodada de prova {holdout} não encontrada em teste_resultados")
    for _, ref in testar.amostra_painel(lite, n_painel):
        r = lite.execute("SELECT atendimento_id FROM avaliacoes WHERE id=?", (ref,)).fetchone()
        if r:
            out.add(r[0])
    return out


def casos_painel(lite, desde, excluir):
    """A última avaliação revisada de cada (atendimento, nº de interações), decidida desde 'desde'."""
    rows = lite.execute(
        "SELECT MAX(id), atendimento_id, qtd_interacoes FROM avaliacoes WHERE status IN ('aceita','rejeitada') "
        "AND COALESCE(decidido_em, avaliado_em) >= ? GROUP BY atendimento_id, qtd_interacoes ORDER BY 1",
        (desde,)).fetchall()
    return [(ref, aid, qtd) for ref, aid, qtd in rows if aid not in excluir]


def casos_erp_devolvidos(lite, desde, excluir, ja):
    """Devoluções do ERP que não estão no painel (mesmo atendimento e mesma iteração)."""
    rows = lite.execute(
        "SELECT id, atendimento_id, num_iter FROM historico_revisoes WHERE desfecho='devolvido' AND data_desfecho >= ? "
        "AND length(COALESCE(motivo,'')) > 5 ORDER BY id", (desde,)).fetchall()
    return [(ref, aid, ni) for ref, aid, ni in rows if aid not in excluir and (aid, ni) not in ja]


def alvo(concluir, pend, just, resumo, cqs, atual_cqs, continuidade):
    return json.dumps({
        "pode_concluir": bool(concluir), "confianca": 0.9,
        "justificativa": just or "", "pendencias": "" if concluir else (pend or ""),
        "resumo": resumo or "", "cqs": int(cqs) if concluir and cqs else None,
        "cqs_atualizacoes": atual_cqs if concluir else [],
        "atendimento_continuidade": int(continuidade) if str(continuidade or "").isdigit() else None,
    }, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default="2026-10-20")
    ap.add_argument("--system", choices=("completo", "curto"), default="completo",
                    help="completo = as regras de hoje (sem os exemplos); curto = só a tarefa e o formato")
    ap.add_argument("--proporcao", type=float, default=3.0, help="no máximo N 'Sim' para cada 'Não' (0 = todos)")
    ap.add_argument("--validacao", type=float, default=0.1)
    ap.add_argument("--max", type=int, default=0, help="só os N primeiros casos (teste rápido)")
    ap.add_argument("--sem-erp", action="store_true", help="só as decisões do painel")
    ap.add_argument("--listar", action="store_true", help="só conta, sem gerar")
    ap.add_argument("--holdout", default=RODADA_PROVA,
                    help="rodada do testar.py cujos casos ficam fora (padrão: painel gpt-4.1 de 01/12); 'todas' = todas")
    a = ap.parse_args()

    cfg = agente.ler_cfg()
    lite = agente.init_sqlite(agente.BASE / cfg.get("saida", "sqlite", fallback="avaliacoes.db"))
    excluir = excluidos_teste(lite, a.holdout)
    painel = casos_painel(lite, a.desde, excluir)
    ja = {(aid, qtd) for _, aid, qtd in painel}
    erp = [] if a.sem_erp else casos_erp_devolvidos(lite, a.desde, excluir, ja)
    print(f"desde {a.desde}: painel {len(painel)} casos, ERP devolvidos {len(erp)}, "
          f"atendimentos de teste fora: {len(excluir)}")
    if a.listar:
        return

    conn = pyodbc.connect(cfg["banco"]["conn_string"], readonly=True, timeout=30)
    usuarios = agente.consultar(conn, cfg["queries"]["usuarios"]) if cfg.has_option("queries", "usuarios") else []
    catalogo = agente.consultar(conn, cfg["queries"]["cqs_tipos"]) if cfg.has_option("queries", "cqs_tipos") else []
    vigentes = agente.codigos_vigentes(cfg, catalogo) if catalogo else set()
    ocr = None
    if cfg.getboolean("privacidade", "ler_imagens", fallback=False):
        ocr = agente.LeitorOCR(cfg.get("privacidade", "tesseract_cmd", fallback=""),
                               cfg.get("privacidade", "ocr_idioma", fallback="por+eng"))
    prot_ocr, prot_sem = agente.Protecao(cfg, usuarios, ocr), agente.Protecao(cfg, usuarios, None)
    cfg["agente"]["_postura_texto"] = agente.postura_texto(cfg, lite)
    cfg["agente"]["_regras_revisao"] = agente.regras_revisao(cfg, None)
    system = agente.montar_system(cfg, catalogo, "") if a.system == "completo" else SYSTEM_CURTO
    versao = agente.versao_prompt(cfg, catalogo)
    max_chars = cfg.getint("agente", "max_chars_historico", fallback=12000)
    internos = {agente._norm(u.get("nomeusuario")) for u in usuarios if u.get("nomeusuario")}
    cont_on = cfg.getboolean("agente", "continuidade_outro_atendimento", fallback=True)
    rdm_fin = rdm.finalizadas(cfg)
    sql_at = testar._sql_um_atendimento(cfg)

    fila = [("painel", ref) for ref, _, _ in painel] + [("erp", ref) for ref, _, _ in erp]
    if a.max:
        fila = fila[:a.max]
    exemplos, pulados = [], {}
    for k, (fonte, ref) in enumerate(fila, 1):
        try:
            c = testar.carregar_caso(lite, conn, cfg, fonte, ref, sql_at)
            at, inter, aid = c["at"], c["inter"], c["aid"]
            exclusivo = agente.classificar_so_atualizacao(inter)
            if exclusivo == "puro":     # decidido sem IA em produção
                pulados["só atualização"] = pulados.get("só atualização", 0) + 1
                continue
            gravada = (lite.execute("SELECT entrada FROM entradas WHERE avaliacao_id=?", (ref,)).fetchone()
                       if fonte == "painel" else None)
            prot = (prot_sem if gravada else prot_ocr).para_atendimento(at.get("cliente"))
            historico = agente.montar_historico(inter, max_chars, prot, at.get("analista"), internos)
            atual = agente.extrair_atualizacoes(inter)
            if gravada:
                entrada = gravada[0]
            else:
                entrada = agente.montar_entrada(
                    cfg, at, historico, prot, "", "", atual, rdm.texto_ia(c["rdms"], rdm_fin),
                    agente.texto_citados(conn, cfg, at, inter) if cont_on else "",
                    agente.SO_ATUALIZACAO_IA.get(exclusivo, ""))
            p = prot.proteger
            texto_26 = p(agente.limpar(inter[-1].get("texto")))[:600] if inter else ""
            local = agente.local_cliente(cfg, at)
            atual_cqs = [{"id": u["id"], "cqs": int(cod)} for u in atual
                         if (cod := agente.cqs_so_atualizacao(cfg, u.get("modalidade"), local))]
            concluir = c["real"] == "concluido"
            if fonte == "painel":
                st, pode_ia, cod, just, pend, resumo, motivo, cat, cont = lite.execute(
                    "SELECT status, pode_concluir, cqs_cod, justificativa, pendencias, resumo, motivo, motivo_cat, "
                    "continuidade FROM avaliacoes WHERE id=?", (ref,)).fetchone()
                ia_certa = st == "aceita"
                motivo_g = p(" ".join(x for x in (cat, motivo) if x)).strip()
                cqs = (c["cqs_real"] or (cod if pode_ia else None)
                       or _cqs_principal((lite.execute("SELECT cqs FROM historico_revisoes WHERE atendimento_id=? "
                                                       "AND num_iter=?", (aid, len(inter))).fetchone() or [None])[0]))
                if ia_certa:
                    j, pd, rs = p(_limpo(just)), p(pend), p(resumo)
                elif concluir:      # IA disse Não, gerente concluiria
                    j = motivo_g or "O histórico registra o que foi feito e o resultado; pode concluir."
                    pd, rs = "", texto_26
                else:               # IA disse Sim, gerente devolveria
                    j = motivo_g or "O registro não permite concluir."
                    pd, rs = "Revisão: " + (motivo_g or "o gerente devolveria este atendimento"), texto_26
            else:
                motivo_r = p(_ROTULO_ERP.sub("", c["motivo"] or "")).strip()
                j, pd, rs, cqs, cont = motivo_r, "Revisão: " + motivo_r, texto_26, None, None
            if concluir and (not cqs or (vigentes and str(cqs) not in vigentes)):
                pulados["Sim sem CQS válido"] = pulados.get("Sim sem CQS válido", 0) + 1
                continue
            exemplos.append({"fonte": fonte, "ref": ref, "aid": aid, "concluir": concluir,
                             "cqs": str(cqs) if concluir else "", "entrada_gravada": bool(gravada),
                             "msgs": [{"role": "system", "content": system},
                                      {"role": "user", "content": _utf8(entrada)},
                                      {"role": "assistant",
                                       "content": _utf8(alvo(concluir, pd, j, rs, cqs, atual_cqs, cont))}]})
            print(f"[{k}/{len(fila)}] {fonte} {aid}: {'Sim ' + str(cqs) if concluir else 'Não'}", flush=True)
        except Exception as e:
            pulados["erro"] = pulados.get("erro", 0) + 1
            print(f"[{k}/{len(fila)}] {fonte} {ref}: erro {e}", flush=True)

    rnd = random.Random(42)
    sim = [e for e in exemplos if e["concluir"]]
    nao = [e for e in exemplos if not e["concluir"]]
    if a.proporcao and nao and len(sim) > a.proporcao * len(nao):
        sim = rnd.sample(sim, int(a.proporcao * len(nao)))
    val, tre = [], []
    for grupo in (sim, nao):        # validação estratificada
        g = grupo[:]
        rnd.shuffle(g)
        n_val = round(len(g) * a.validacao)
        val += g[:n_val]
        tre += g[n_val:]
    rnd.shuffle(tre)

    SAIDA.mkdir(exist_ok=True)
    dia = datetime.now().strftime("%Y%m%d")
    for nome, lista in (("treino", tre), ("validacao", val)):
        with open(SAIDA / f"{nome}_{dia}.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for e in lista:
                f.write(json.dumps({"messages": e["msgs"]}, ensure_ascii=False) + "\n")
    with open(SAIDA / f"casos_{dia}.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["conjunto", "fonte", "ref", "atendimento", "concluir", "cqs", "entrada_gravada"])
        for nome, lista in (("treino", tre), ("validacao", val)):
            for e in lista:
                w.writerow([nome, e["fonte"], e["ref"], e["aid"], int(e["concluir"]), e["cqs"], int(e["entrada_gravada"])])

    tok = lambda lista: sum(len(m["content"]) for e in lista for m in e["msgs"]) / CHARS_POR_TOKEN
    tok_sys = len(system) / CHARS_POR_TOKEN
    cqs_dist = {}
    for e in tre + val:
        if e["concluir"]:
            cqs_dist[e["cqs"]] = cqs_dist.get(e["cqs"], 0) + 1
    linhas = [
        f"Conjunto de treino gerado em {datetime.now():%d/%m/%Y %H:%M} (desde {a.desde}, system {a.system}, "
        f"versão do prompt {versao})",
        f"treino: {len(tre)} ({sum(e['concluir'] for e in tre)} Sim / {sum(not e['concluir'] for e in tre)} Não) | "
        f"validação: {len(val)} ({sum(e['concluir'] for e in val)} Sim / {sum(not e['concluir'] for e in val)} Não)",
        f"fontes: painel {sum(e['fonte'] == 'painel' for e in tre + val)}, ERP {sum(e['fonte'] == 'erp' for e in tre + val)};"
        f" entrada gravada pelo agente {sum(e['entrada_gravada'] for e in tre + val)}, remontada do ERP no resto",
        f"CQS dos Sim: {', '.join(f'{k}: {v}' for k, v in sorted(cqs_dist.items()))}",
        f"pulados: {', '.join(f'{k}: {v}' for k, v in pulados.items()) or 'nenhum'}",
        f"tokens (estimativa): treino ~{tok(tre) / 1e6:.2f} M por época, dos quais o system ~{tok_sys * len(tre) / 1e6:.2f} M "
        f"({tok_sys:,.0f} por exemplo); validação ~{tok(val) / 1e6:.2f} M",
    ]
    (SAIDA / f"resumo_{dia}.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n" + "\n".join(linhas))
    print(f"\nArquivos em {SAIDA}")


if __name__ == "__main__":
    sys.exit(main())
