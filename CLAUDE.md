# Agente de revisão de conclusão de atendimentos (CEOSoftware)

Contexto para o Claude Code. Responder em português, tom informal, direto ao ponto.

## O que é
Agente que lê o banco `BDCEOSoftware` (SQL Server) e **sugere** se cada atendimento enviado para
revisão pode ser concluído, com resumo, justificativa e CQS. **Nunca altera o ERP**: só leitura.
Painel Streamlit para os gerentes revisarem as sugestões (a IA aprende com essas revisões).

## Ambiente
- Windows, Python 3.14: `C:\Users\alex\AppData\Local\Python\pythoncore-3.14-64\python.exe`
- Pasta: `C:\Users\alex\Documents\Python\agente_conclusao` (PowerShell: `& "caminho" ...`, `$env:VAR=...`)
- Painel: `python -m streamlit run dashboard.py --server.port 8502`
- Agente contínuo (agenda do ini): `python agente.py` · um ciclo: `--uma-vez [--max N] [--usuario X] [--manual]`
- Serviço (NSSM) só depois do período de testes; rodar com usuário do domínio e trocar `M:\` por UNC no ini.

## Regras de negócio
- **Fila**: `Atendimento.Situacao = 0` e a **última** iteração (maior `NumIteracao` por
  `CodEmpresa + NumAtendimento + Desdobramento`) tem `CodTipoIteracao = 26`. Sempre respeitar o desdobramento.
- **Pendência em qualquer fonte impede concluir**: texto, imagens (OCR), áudios (transcrição) e fichas de visita.
  Salvaguarda no código: "Sim" com pendências listadas vira "Não".
- **Contato da interação** (`AtendimentoIteracao.NomeContato`): cada linha do histórico vai para a IA com
  "(contato: cliente | o próprio analista | usuário interno | não informado)", nunca com o nome (LGPD).
  Analista = autor da interação ou analista do atendimento, pelo login ("Vinicius.Souza", "Vinicius S"); só o 1º nome
  ("Vinicius" com login "Vinicius.Souza") = CLIENTE (regra do gerente, caso 550 de 27/10; antes contava como analista;
  simulação nas 437 decisões desde 01/10: libera 13 travas, 6 "Sim" que o gerente concluiu e 7 sem efeito).
  Exceção: nota interna de OUTRO usuário com o 1º nome dele como contato continua interna (`primeiro_nome=True` em
  `_indice_conclusao`). Interno = login exato de outro usuário, só se tiver ponto ou nome completo (30 logins de uma
  palavra, ex. "ramon", coincidem com nomes de clientes). Com `[agente] exigir_contato_cliente = sim`, a interação de
  conclusão com contato que não é o cliente = "Não" forçado no código + pendência "Contato: ...". Conclusão com o
  cliente = a própria 26 quando traz o resumo da conclusão (texto além do fecho "Atendimento enviado para
  revisão/finalizado", `resumo_no_pedido`) com contato do cliente, OU a última antes da 26 que não seja vazia, nem só
  "enviado para revisão", nem nota interna de OUTRO usuário (ex.: devolução do revisor). A 26 entrou em 20/10: os
  analistas escrevem a conclusão nela; simulação nas 281 decisões do painel liberou 31 travas, 28 certas.
  Obs.: o revisor humano concluía 95% desses casos (regra nova), então o "acerto real" cai nesses.
  Testado e NÃO aplicado (28/10): o contato da 26 com resumo decidir sozinho (o gerente barrou 506, 545, 558, mas
  travaria 23 "Sim" desde 01/10 e ele tinha concluído 20; desde 23/10, 3 a 3); 26 só com o fecho e contato do cliente
  liberar a trava (490; 5 de 5 certos) e pós-venda encerrado "conforme alinhamento com o supervisor" concluir com 54
  (517, 522; no ERP os 3 de 23/10 foram concluídos com 54): o gerente não quis (mudou em 28/12: ver "Encerramento sem o cliente").
  Testado e NÃO aplicado (05 e 09/11): reforço da confirmação "se o registro diz que o cliente conseguiu
  fazer/emitir/sincronizar/acessar, isso JÁ É a confirmação" (`_CONF_ONDE`). Os "Não" só por texto (sem trava de
  contato) acertam 72% (18 de 25 desde 28/10) e os erros são desse tipo (611, 621, 622, 674, 723, 726; 658 e 659 são
  PEDIDO NEGADO e o gerente não quis ajustar). Teste de 09/11, 26 "Não" desde 28/10 (8 erros + 18 acertos): base 69%
  (18 de 18 devolvidos mantidos); com o reforço 65% nas 2 rodadas (14 e 15 de 18): ganha 674, 726 e 621, mas cria
  3-4 "Sim" indevidos (1-9316878-0, 1-1591428-0, 1-5910664-0, 1-1591271-0) e o 723 não vira. Na 1ª vez (05/11, 30
  casos) também foi 2 ganhos x 2 perdas. NÃO tentar de novo sem mudar a abordagem.
  Estado do acerto (09/11): versão 030f56cb6b análise 38 de 40, CQS 30 de 31; desde 28/10, "Sim" da IA concluído no
  ERP em 97% (112/115) e "Não" devolvido em 84% (43/51). Pendência por contato acerta 91% (20/22). CQS 55 em vez de
  56 é o erro de CQS mais comum (IA usa 56 em 1,6% dos "Sim", o ERP lança ~4,5%): o catálogo já cobre migração de
  servidor e API de boleto e os exemplos do painel corrigem (738 saiu 56 depois do 700), então sem regra no ini.
  Contato da 26 com resumo DECIDE a trava (12/11, regra do gerente de 27/10 reaplicada; `contato_conclusao`): se a 26
  traz o resumo da conclusão, o contato dela precisa ser o cliente, mesmo que a interação anterior (abertura/queixa)
  tenha sido com o cliente; só com o fecho segue valendo a última antes dela. Simulação 28/10 a 12/11: trava 586, 754,
  776 e 806 (os que o gerente barrou) e perde 590 e 679 (4 x 2). Continuidade, dispensa e print do cliente continuam
  liberando.
  Fecho do pedido de revisão (27/11, caso 994): "Enviado para revisão de conclusão sem pendências." também é só o fecho
  (`_FECHO_PEDIDO`), não resumo; antes travava pelo contato da 26 com a interação anterior do cliente trazendo o
  resultado. Simulação nas 204 decisões desde 12/11: só o 994 muda (certo).
  **Verificação da confirmação** (12/11, `[agente] verificar_confirmacao = sim`, `modelo_verificacao` vazio = `modelo`;
  `verificar_confirmacao`/`aplicar_verificacao` em `agente.py`): 2ª chamada curta SÓ para "Não" cujas pendências são
  todas falta de confirmação (`hist.so_confirmacao`), sem trava de contato/RDM/continuidade. A IA copia a frase do
  histórico que prova o resultado e o código confere (normalizada, >= 15 caracteres, contida no histórico/fichas/
  áudios); sem a frase no registro, ignora. Se confirma: vira "Sim", justificativa com prefixo
  `[Confirmação no registro: "..."]` e CQS refeito por `reclassificar_cqs` se faltar. Entra na `versao_prompt`.
  Teste de 12/11 (42 casos, `testar.py --verificar`): base 60% (25/42); gpt-4.1-mini 71% e 74% nas 2 rodadas (8
  viraram Sim, 4 "Sim" indevidos, 1 novo: 1-1559787-0); gpt-4.1 69% (11 viraram Sim, 6 indevidos, 2 novos) e a 2ª
  rodada ficou inválida (OpenAI sem crédito, erro 429). Ficou o mini. O 723 segue "Não". Vigiar "Sim" indevido novo.
- **Cliente dispensou o suporte** (regra do gerente, 22/10): registro de que o cliente não precisa ou não quer mais o
  suporte ("cliente informou que não precisa mais de suporte", "desistiu") = pode concluir com **CQS 54**, mesmo que o
  analista tenha analisado/orientado antes (`[cqs] regras`) e mesmo sem o cliente como contato da conclusão:
  `cliente_dispensou()` (regex `_DISPENSA` na interação de conclusão ou no pedido de revisão) libera a trava de
  contato, e no print a fala do cliente "não precisamos mais"/"desisti"/"pode encerrar" conta em `confirma_resultado`.
  Teste com os 8 casos do painel que citam isso: todos com "não precisa mais de suporte" saíram Sim 54 (antes 344, 412
  e 466 davam Não); 464 e 470 têm o mesmo registro e tinham sido devolvidos (rótulo antigo, antes da regra).
- **Pedido de revisão (26)**: o prompt manda ler o texto dela como RESUMO DA CONCLUSÃO (o que foi feito e o resultado);
  antes mandava ignorá-la ("avalie o que veio antes"), o que causou 5 dos 6 erros de 19/10.
- **Registro sem os passos** (16/11, pedido do gerente; `criterio_registro` no ini e `CRITERIO_REGISTRO`): "passei os
  passos ao cliente"/"o cliente fez o que indiquei e funcionou"/"conforme orientado" sem dizer QUAIS passos = "Não" com
  pendência "Registro: não informa quais passos...", mesmo com o cliente confirmando. Vale se o detalhe está em outra
  interação, no resumo da 26 ou em print/áudio. `historico.so_confirmacao` devolve False para pendência "Registro:",
  então a verificação da confirmação não anula essa trava. Teste de 16/11 (painel, 90 casos, gpt-4.1-mini, sem x com a regra): 78% e 78%; a pendência "Registro:" saiu em só 1 caso
  (1-1579149-0); o resto da diferença é ruído (7 casos mudaram nos dois sentidos). A regra no prompt sozinha quase não pega;
  nos "Sim" desde 20/10 com "passos/conforme orientado" no resumo, os 7 foram aceitos pelo gerente (cuidado com falso "Não").
- **Confirmação** (`_CONF_VALE`): vale (a) o OK do cliente em texto/áudio/print; (b) o analista registrar que o CLIENTE
  obteve o resultado, fez/testou/conseguiu ("o cliente realizou um teste e o sistema iniciou normalmente", "seguindo
  essa sequência a nota fechou"), ou resultado conferido no sistema dele ("nota transmitida com sucesso"); (c) o cliente
  dizer que resolveu sozinho/não precisa mais; (d) DÚVIDA pura respondida de forma clara ("a dúvida do cliente foi
  esclarecida"); (e) monitoramento encerrado porque o erro não voltou ("não foi mais apresentado erro após a
  atualização", 537); (f) (g) CAUSA EXTERNA identificada e informada (01/12, caso 1-1591508: destinatário com pendência na SEFAZ; só o cliente/terceiro resolve e o registro diz qual foi a causa); ficha de visita/OS assinada pelo cliente (554; ficha da rede com "Assinada" no nome do
  arquivo vai com "(arquivo marcado como assinada)" no cabeçalho, sem o nome). Ressalva leve do cliente também vale
  ("aparentemente resolveu sim", "a princípio deu tudo certo": 485, 28/10). Exceção: PEDIDO NEGADO (`_CONF_PEDIDO_NEGADO`, item próprio no prompt + 1º critério do
  `[agente] criterio_conclusao`): pedido do cliente cuja resposta foi "não é possível"/"terá de ser manual"/RDM de
  orçamento só conclui com o aceite dele depois da resposta (fala dele, ou o analista registrar que aceitou/confirmou,
  inclusive em ligação ou reunião). Motivo do gerente no caso 437 (22/10); escondida dentro do (d) a IA ignorava,
  precisou de item próprio com exemplo. Não vale: só a ação do analista, mesmo "com êxito" ("cadastro realizado com êxito"), nem resultado sem
  dizer quem verificou ("passou a ser exibido corretamente") em PROBLEMA do cliente (critério tirado das revisões de
  19/10, confirmadas no ERP). Em QUALQUER interação, inclusive no resumo da 26; sem exigir frase "explícita" do cliente
  (idem em `[agente] criterio_conclusao`). OCR lê as ÚLTIMAS `max_imagens_por_atendimento` imagens (a confirmação
  costuma estar nos últimos prints).
- **Print de conversa do WhatsApp** (`privacidade.LeitorOCR.ler_print`, 21/10): o analista anexa o print com o aceite
  do cliente. Detectado pelas cores (fundo `#F5F1EB`/`#EFEAE2`..., balão enviado `#D9FDD3`..., modo escuro também);
  `image_to_data` dá a caixa de cada linha e a cor do balão decide quem falou: verde = ANALISTA (direita); branco com o
  fundo da conversa ao lado e começando à ESQUERDA da área da conversa = CLIENTE. Sai na ordem da conversa:
  `[Imagem N (conversa de WhatsApp lida por OCR): CLIENTE: "..." | ANALISTA: "..."]` (hora, marca de leitura, "Hoje",
  "Digite uma mensagem" removidos; passou de `max_chars` fica o FIM; texto que não é balão, ex. tela do sistema no
  mesmo print, vai em "outros textos"; print só com falas do analista sai com "(nenhuma fala do CLIENTE foi lida neste
  print)", senão a IA "via" aceite que não existe). Outras imagens: OCR comum. Vale como confirmação (mesmo com o analista como
  contato) a fala do CLIENTE que RESPONDE à solução: resultado ("deu certo", "consegui") ou "ok/obrigado/entendi"
  logo depois da solução COMPLETA; não vale "ok" a aviso, a informação parcial ou a pedido de teste sem resultado,
  nem "aguardando" (critério do gerente, 22/10). Print na interação de conclusão (ou no pedido de revisão) com fala do
  cliente que confirma o resultado ou agradece (`privacidade.confirma_resultado`; "ok" solto não basta) libera a trava
  de contato (`print_do_cliente_na_conclusao`, depois do `montar_historico`). Teste de 22/10 (71 casos do painel com
  print, OCR comum × falas separadas): concordância 77% → 83% nas 3 rodadas com o leitor novo, "Não" indevido
  11 → 5-6, "Sim" indevido 5 → 6-7 (1-5910473 e 1-1566122 erram sempre). RUÍDO: mesmo com temperatura 0, 12 dos 71
  casos mudaram de decisão entre rodadas com prompts quase iguais (casos limítrofes do gpt-4.1-mini): diferença de
  1-2 casos entre rodadas não prova nada; olhar o que se repete em várias rodadas. Liga/desliga:
  `[privacidade] separar_falas_whatsapp` (entra na `versao_prompt`); teste: `testar.py --com-print [--ocr-simples]`
  (casos do painel com print de WhatsApp, escolhidos só pelas cores; `--ocr-simples` = como era). Antes o OCR lia por
  colunas e misturava as falas (casos 287, 291, 293, 353: aceite no print e IA disse Não; 437: print só do analista
  e IA disse Sim).
- **Continuidade em outro atendimento** (`[agente] continuidade_outro_atendimento = sim`): se o assunto que falta
  segue em OUTRO atendimento com o número informado, este pode ser concluído e o CQS sai do que foi feito até a
  transferência. A IA devolve `atendimento_continuidade`; o código confere (outro número, escrito no histórico, existe
  no ERP) senão "Não". Dispensa confirmação/contato do cliente; RDM pendente vinculada a ESTE continua travando.
  Fica em `avaliacoes.continuidade` ("" = conferido sem continuidade; NULL = avaliado antes da regra → "Não" pendente
  que cita outro atendimento é reavaliado uma vez). O revisor humano já concluía esses casos (8 de 9 desde 04/2026).
- **RDM vinculada** (`RDM.CodEmpresa + NumAtendimento + DesdobramentoAtendimento`, query `[queries] rdms`): só
  conclui se TODAS estiverem em `[rdm] finalizadas` (3 = concluída, 4 = cancelada). Outra situação = "Não" forçado
  no código + pendência "RDM: ...". RDM citada no texto e vinculada a outro atendimento não conta.
  A situação vai para a IA (seção "RDMs VINCULADAS") e fica em `avaliacoes.rdms`; mudou → reavalia.
- **Limite do sistema não validado** (19/11, gerente, caso 906: CSMensageiro aceita até 2 e-mails e o cliente tinha 3; o analista só
  ajustou a configuração): sistema que deixa o usuário informar além do que suporta = falha do sistema, só conclui com RDM
  aberta. Regra 8b em `regras_aprovadas.txt` + item no `criterio_conclusao`. O gpt-4.1-mini continua dizendo "Sim" no 906
  (3 redações); o gpt-4.1 devolve. Painel (90 casos) 78% → 80%, dentro do ruído. Limite do modelo, não da regra.
- **Registro de atualização** (definição da empresa): texto com os 4 dados obrigatórios, em qualquer ordem/formato:
  atualização (completa ou parcial), data, analista que fez e tipo (remota ou presencial). Ex.: "Ticket N -
  Atualização: Completa - Data: dd/mm/aaaa - Analista: X [/ Y] - Remoto" ou "Atualização Completa - Remota - Data ..
  - Analista Angela". Faltou um dado = não é registro (`registros_atualizacao()`).
- **Só registro de atualização** (`[agente] concluir_so_atualizacao = sim`, `classificar_so_atualizacao()`): todas as
  interações antes da 26 têm registro. 'puro' (nada além dos dados + "Ticket N", "Controle de atualização", "do
  sistema", "Atendimento finalizado") → "Sim" SEM chamar a IA: CQS por `[cqs] so_atualizacao` (remoto 65; presencial
  60 dentro de JF / 59 fora, pela cidade; sem cidade = 60 com aviso na justificativa, 30/11) e resumo do próprio registro. 'extra' (OBS,
  motivo, imagem) → IA, "Sim" salvo pendência real no texto a mais (falta de confirmação nunca conta). Contato,
  confirmação e 2ª revisão não se aplicam; RDM pendente continua travando. CQS da atualização vira o principal (sem
  secundário repetido) e precisa bater com a modalidade (`cqs_combina_modalidade`). `avaliacoes.so_atualizacao`
  1 = puro, 2 = extra, 0 = não (NULL = antes da regra → "Não" pendente é refeito uma vez). Histórico: 44 puro + 5 extra.
- **CQS obrigatório no "Sim", proibido no "Não"** (regra do gerente, 30/11; caso 1027: "Não" virado "Sim" pela
  verificação da confirmação saiu sem CQS): no fim do `decidir`, "Sim" sem CQS válido (vazio ou fora do catálogo; o
  `escolher_cqs` agora loga o código descartado) tem 2ª tentativa com `reclassificar_cqs`; ainda sem CQS = "Não" com
  pendência "CQS: a IA não definiu um CQS válido" (`[Bloqueado: aprovado sem CQS]`). "Não" sai sempre sem CQS e sem
  secundários. Catálogo não configurado = sem trava. O prompt e o `SYSTEM_CQS` dizem que o CQS é obrigatório.
- **CQS**: principal só quando "Sim"; secundário por registro de atualização (analista do registro; repetido no texto
  do pedido de revisão conta uma vez). Registro com 2+ analistas ("Analista: Alexandre - Heberty", "A / B", "A e B"; 19/11, reprovação do gerente):
  CADA analista recebe o seu CQS secundário (`nomes_analistas`, um item U por nome em `extrair_atualizacoes`; o hífen
  também separa nomes). Só registro de atualização: o 1º é o principal e os demais viram secundários. Avaliações já
  gravadas com um secundário só não são refeitas sozinhas. Listas em `[cqs] principal/secundario` (63 excluído do catálogo em 16/10;
  59 = Visita fora de JF, 60 = Visita dentro de JF, 65 = Atualização remota completa ou parcial). `[cqs] regras` só
  com o que é da empresa (54 só sem auxílio ou cliente que já resolveu sozinho, ex. "ao retornar a ligação, informou
  que já resolveu" (526), e conseguir DEPOIS da orientação não é resolver sozinho (546); analisou/orientou/mostrou/
  testou = 55+; atualização de módulo = 55+ (560); 65 como principal só se o atendimento foi apenas a atualização, com
  suporte + atualização o principal é o do suporte e o 65 fica no secundário (486); 60/59 só com visita presencial,
  remoto nunca é visita; 54 também quando o registro NÃO descreve ação do analista no sistema: o cliente resolveu
  depois de um simples retorno/"ainda persiste?", causa externa como internet/rede/energia, ou o analista só
  repassou serial/liberação de versão — 05/11: 663 e 667 passaram a 54, 583 e 661 seguem 55; 721 saiu 54 e o
  gerente mudou para 55 porque o analista exportou o certificado e validou, vigiar excesso; 27/11: configuração do SQL Server/servidor (protocolos, instância, acesso ao banco após formatar) = 56 (976); 12/11: criar link ou atalho de módulo = 54 (782) e demanda já resolvida quando o analista retornou continua 54 mesmo explicando a causa depois (801), ainda NÃO testado com IA por falta de crédito) — sem repetir o catálogo.
  Cidade do cliente (`Clientes.Cidade/Estado` na query candidatos) vai para a IA só como "Local do cliente: dentro/fora
  de Juiz de Fora" (`[cqs] cidade_local`). Catálogo mudou → só o CQS dos "Sim" pendentes é refeito com prompt curto
  (`reclassificar_cqs`/`refazer_so_cqs`, análise mantida). Exemplos de CQS valem enquanto os códigos existirem
  (`codigos_vigentes`), não pela assinatura do catálogo.
- **CQS 54 da DLL e 57 restrito** (01/12, reprovações de 1042, 1069 e 1073; `[cqs] regras`): REGISTRAR DLL (regsvr32,
  "registro no CMD") = 54 pelo catálogo (atualizar/trocar DLL = 55); 57 só com análise técnica detalhada de incidente de
  impacto, implantação, treinamento, análise fiscal/contábil, TEF; simular erro + abrir RDM, aplicar SQL do desenvolvimento
  ou entregar RDM na atualização = 55. O mini acerta 1042/1073 (oscila) e erra o 1069; o gpt-4.1 acerta os três.
  Painel 90 casos: 81% = 81%, Sim indevido 10 → 7, CQS 26/29 → 27/29.
- **gpt-4.1 (01/12)**: base no painel 79% (Sim indevido 11, Não indevido 8, CQS 25/29). Ajustes do dia → 81%, Sim
  indevido 10, CQS 27/29: (1) verificação da confirmação NÃO roda quando a 1ª avaliação cita pedido negado/aceite da
  resposta/monitoramento (`_NAO_VERIFICAR`; 1-1565914 e 1-5910060 viravam Sim com a frase da resposta negada);
  (2) OCR de cada imagem vai no PONTO do texto em que ela está no RichText (`intercalar_imagens`,
  `privacidade.posicoes_pngs_rtf`; antes ia no fim da interação e o print do erro parecia vir depois da correção,
  1-1579166; 165 de 165 imagens com o ponto achado); (3) item (g) da confirmação exige a causa apurada: só orientar
  a procurar a TI/terceiro não vale (1-1591352). Erros que sobram no painel: trava de contato em casos que o gerente
  avaliou em outubro, antes da regra (1584523, 360463, 9316615), e rótulos de outubro que o ERP depois concluiu.
- **Revisões de 02/12** (gerente): (1) contato com o cliente PELO NOME na conclusão libera a trava de contato:
  "Em contato com a Aline ela confirmou que..." (`cliente_confirmou_na_conclusao`: nome de quem foi contato do cliente
  em alguma interação + confirmou/validou/testou, no pedido de revisão ou na interação de conclusão; caso 992). "O
  cliente confirmou" sem dizer com quem NÃO libera (534, 1007 mantidos "Não"); simulação nos 94 "Não" por contato
  revisados: só o 992 muda. (2) `[cqs] regras`: cliente desistiu DEPOIS que o analista abriu RDM = 55, não 54 (1093).
  (3) `criterio_conclusao`: MENSAGEM DE ERRO do sistema resolvida por outro caminho (contorno) sem RDM = "Não" com
  pendência "RDM: ...", com o exemplo do 1136 (erro "Referência de objeto" ao cancelar NFS, nota cancelada pela
  consulta da situação); sem o exemplo concreto o gpt-4.1 continuava "Sim". Erro de dado/cadastro/serviço externo não.
- **Revisões de 04 a 09/12** (gerente, só CQS, `[cqs] regras`, NÃO testado com IA): desistência com ação do analista no
  sistema (excluir nota e inutilizar numeração) = 55, não 54 (1209); acessar só para tentar de novo e o problema não
  se repetir, sem ajuste, = 54 (1268, vigiar excesso de 54); reinstalar/instalar o sistema = 55 mesmo com causa no
  Windows/TI do cliente (1315). Caso 1097 (rejeitado em 03/12: "a cliente realizou os testes e confirmou" com a 26 do
  analista como contato) NÃO virou regra: o 1036, com o mesmo texto, o gerente tinha mantido "Não" em 01/12.
- **Encerramento sem o cliente** (28/12, gerente; `encerramento_sem_cliente` + `ENCERRAMENTO_IA`): o analista pode concluir
  sozinho, com CQS 54, em 2 casos, pelo texto da conclusão: (1) PÓS-VENDA encerrado conforme alinhamento/reunião com o
  supervisor (1767; 163, 516, 517, 522 e 1775 iguais, todos concluídos no ERP; substitui o "o gerente não quis" de
  28/10); (2) aberto há mais de `[agente] dias_sem_retorno` (365) dias e encerrado por falta de retorno do cliente
  (1766). Libera a trava de contato e manda à IA um aviso no fim da entrada (só nesses casos, o resto do prompt não
  muda); RDM vinculada pendente continua travando. "Não" pendente nessa situação é refeito uma vez por versão. Teste com gpt-4.1: 1766, 1767, 517, 522 e 1775 = Sim 54. O 285
  (369 dias sem retorno, devolvido em 13/10, antes da regra) também vira Sim. No mesmo dia: `gravar_entrada` troca
  caractere inválido do OCR (a entrada do 1767 não tinha sido gravada).
- **Reprovações de 10 a 23/12** (tratadas em 28/12): (1) imagens do RichText com o grupo `{\*\dximageuri ...}` antes dos
  bytes eram ignoradas sem aviso (80 imagens em 36 decisões desde outubro; 1358 e 1491 tinham a confirmação no print);
  `privacidade._PNG_RTF` aceita o grupo e JPEG. (2) `tirar_contato_falso`: contato da conclusão É o cliente e a IA alega
  que não → a alegação sai das pendências (1709; se só sobrar falta de confirmação, a verificação roda). Print da tela do
  sistema com a operação pedida concluída ("Gravada nota ...") conta como confirmação (`_CONF_VALE` b).
  (3) `criterio_conclusao`: E-MAIL em formato inválido que causou erro na transmissão = contorno, exige RDM (1399). Só
  e-mail: caractere especial/espaço em outro campo do cadastro foi aceito 6 vezes (1061, 1194, 1195, 1615, 1737, 1743).
  (4) `[cqs] regras`: INSTALAR/REINSTALAR TEF = 57 (gerente; os antigos 55/56 estão errados), erro em TEF já instalado ou
  instalado por terceiro = 55. A redação que separava pela intenção do cliente fez a IA dar 55: vale o que o registro
  diz que foi FEITO. (5) continuidade com só abertura/triagem/espera = 54 (1278, 1711); com instalação, ajuste,
  orientação ou RDM antes = no mínimo 55 (1176; o 1174 ainda sai 54).
  Teste (gpt-4.1, versão final, 92 casos, após recarga de crédito): análise 87 de 92 (antes 85), CQS 50 de 55 (antes 50;
  um dos 5 é o 1059, TEF agora 57 pela regra nova, com 55 aceito antes). "Sim" indevido: 307, 1440, 1523, 1592, 1594
  ("Não" aceitos; os 4 últimos também saem "Sim" sem as mudanças de 28/12). O 1757 oscila. Investigado: casos limítrofes,
  que mudam com os exemplos (1440 volta a "Não" com os exemplos da época, 1594 sem exemplos), e o painel só dá "Sim" como
  exemplo parecido (1.393 "Sim" x 114 "Não"). Testado e NÃO aplicado: 2 "Não" + 2 "Sim" nos exemplos = 86 de 92 (contra
  87): conserta 1440 e 1594, cria 1484 e 1603. Decisões do gerente com texto parecido divergem: ajuste no banco sem RDM
  (concluiu 1331, 1581, 1621, 1634, 1637; barrou 1235, 1594) e instalação "testes ok" (concluiu 1253, 1401, 1555, 1677;
  barrou 1343, 1440). Definido no item seguinte.
- **Definições do gerente de 28/12** (casos limítrofes): (1) AJUSTE DIRETO NO BANCO do cliente, ou instrução SQL executada
  nele, exige SEMPRE RDM: trava no código (`ajuste_banco_sem_rdm`), "Não" com pendência "RDM: ..." se não há RDM vinculada
  nem citada com o número; vale mesmo com continuidade; índices, backup e restauração não contam. Substitui o "aplicar SQL
  do desenvolvimento pode concluir". Simulação em 1.609 decisões: 14 casos, 9 que ele tinha concluído (226, 227, 695,
  1045, 1144, 1507, 1621, 1634, 1637). (2) INSTALAÇÃO "testes ok" sem dizer que o cliente testou/confirmou não conta
  (`_CONF_VALE`; 1440). (3) Print de conversa só com o analista e texto "dúvida sanada/agradeceu" no pedido de revisão =
  "Não" no código (`print_sem_fala_do_cliente`; só o 1592 no histórico). (4) PEDIDO NEGADO: "a cliente compreendeu/entendeu/
  ficou ciente" VALE como aceite (1523 passa a "Sim"). Teste: nos 92 casos, pelas regras novas, só 307 e 1757 erram;
  o 1610 (nota emitida "com êxito", print só do
  analista) virou "Não" e o gerente confirmou: fica "Não" (antes tinha concluído; não tratar como erro). O 1711 voltou a sair CQS 55 (certo 54) em 4 de 4 rodadas.
- **Erro do sistema sem correção registrada** (28/12, caso 1757; `erro_sistema_sem_correcao`): "Referência de objeto não
  definida..." digitado no registro, sem RDM vinculada/citada, sem dizer o que foi corrigido (`_CORRECAO`) e sem registrar que
  o erro parou (`_ERRO_PAROU`) = "Não" no código, mesmo com o cliente dizendo "já foi resolvido"; continuidade dispensa.
  Simulação em 1.609 decisões: só o 1757 muda. O 1136 continua pelo prompt; 33, 58, 1069 e 1273 seguem concluindo.
- **Teste só da versão** (28/12, caso 307; `teste_so_da_versao`): conclusão apoiada em teste que o analista fez da versão/no
  escritório/em base de teste, sem ninguém do cliente testando ou confirmando = "Não" no código. Teste no sistema do
  cliente continua valendo (463, 1627, 1640). Simulação em 1.609 decisões: só o 307 muda.
- **CQS 54 na continuidade sem ação do analista** (28/12, caso 1711; `so_triagem_na_continuidade`): a conclusão diz que o
  assunto já é tratado em outro atendimento/duplicidade, nenhuma interação anterior registra ação do analista (verbos em
  `_ACAO_ANALISTA`) e não há RDM nem registro de atualização → o código troca o CQS para 54 (a IA oscilava 54/55). Na
  simulação pega 568, 1147, 1278, 1383 e 1711 (todos 54) e nenhum dos 55 (926, 1176, 1284, 1326, 1549).
- **Base para ajuste fino** (02/12, passo 1): tabela `entradas` (avaliacao_id, atendimento_id, entrada, versao_prompt,
  gravado_em) guarda a mensagem do usuário que foi à IA (histórico, OCR, áudios, fichas, RDMs, citados), já mascarada
  e pseudonimizada; o mapa dos pseudônimos NÃO é gravado. Regras e exemplos (system) ficam de fora: a `versao_prompt`
  identifica. `avaliar` põe `res["_entrada"]`, `decidir` devolve `entrada`, `gravar_entrada` grava no ciclo e o
  `refazer_so_cqs` copia para a linha nova. Só registro de atualização 'puro' (sem IA) não gera entrada.
  `[aprendizado] gravar_entrada = nao` desliga. Próximos passos: conjunto de treino desde 12/11 + devoluções do ERP,
  ajuste fino do gpt-4.1-mini comparado no `testar.py --painel`; depois, se valer, modelo aberto local.
- **Conjunto de treino** (02/12, passo 2; `dataset.py`, saída em `dados_treino/`, fora do git): JSONL de chat da OpenAI
  (system + entrada do caso + JSON-alvo) com as decisões do gerente no painel e as devoluções do ERP fora do painel,
  desde `--desde` (padrão 20/10: só 26 "Não" do gerente desde 12/11). Entrada da tabela `entradas` ou remontada do
  ERP com `agente.montar_entrada` (extraída do `avaliar`; sem fichas/áudios da pasta, como o testar.py). Alvo: IA
  aceita = resposta dela; rejeitada = motivo do gerente na justificativa/pendência e o texto da 26 no resumo; CQS =
  o certo do gerente (ou o do ERP); secundários pela regra `cqs_so_atualizacao`. Tudo passa por `prot.proteger`.
  Fora do treino (`--holdout`): os casos da rodada de prova `2026-12-01T16:44:22` (painel de 90, gpt-4.1) + amostra
  atual do painel; `--holdout todas` tira todas as rodadas (437 atendimentos, só 42 "Não" sobram, contra 115).
  `--proporcao 3` (máx. 3 Sim por Não), `--validacao 0.1` estratificada, `--system curto` (o completo tem ~7.300
  tokens por exemplo, >80% do custo), `--listar`, `--max N`. Gera também `casos_*.csv` e `resumo_*.txt`.
  Cuidado: rótulos de outubro seguem regras antigas (ex.: "Não" por contato/confirmação que hoje concluiria) e o
  OCR leva razões sociais de terceiros sem máscara (já acontece em produção).
- **Ajuste fino** (02/12, passo 3; `ajuste_fino.py`): treino com `dataset.py --system curto` (decisão do usuário: ~0,3 M
  tokens por época contra ~2,9 M do completo). Modelo `ft:...` (`agente.modelo_ajustado`) recebe o `SYSTEM_CURTO`
  (agora em `agente.py`, o `dataset.py` importa) sem regras, catálogo nem exemplos; as chamadas auxiliares (CQS,
  verificação, 2ª revisão) usam o modelo base dele (`modelo_auxiliar`). Travas do código (contato, RDM, CQS etc.)
  continuam valendo. `ajuste_fino.py --usuario alex` sobe o treino/validação mais recentes e cria o job
  (`dados_treino/jobs.jsonl`); `--status` acompanha. Comparar: `testar.py --repetir 2026-12-01T16:44:22 --modelo ft:...`.
  **02/12: a OpenAI recusou o job (403 `training_not_available`: está encerrando o ajuste fino self-service).**
  Caminho que sobra: modelo aberto local (passo 4) com o mesmo conjunto, ou outro provedor que aceite ajuste fino.
- **2ª revisão desligada** (`[agente] segunda_revisao = nao`, 16/10): em produção mudou 1 em ~256 "Sim", nos testes
  errou 12 de 17 mudanças e custava ~40% dos tokens (gpt-4.1). Comparar: `testar.py --com-revisao`.
- **Temperatura** (`[agente] temperatura = 0`, 16/10): respostas estáveis (com o padrão 1,0, 21 de 90 casos mudavam
  de decisão entre rodadas iguais). Vazio = padrão do provedor. Modelo que recusa o parâmetro (os de raciocínio) é
  chamado sem ele (`llm._SEM_TEMPERATURA`). Entra na `versao_prompt`.
- **Decisão única** `agente.decidir()` (IA + travas + CQS), usada pelo ciclo e pelo `testar.py`: o teste mede
  exatamente o que o agente faz.
- **Medição**: `execucoes.tokens_cache` (tokens lidos do cache do provedor, ~60% da entrada), `avaliacoes.versao_prompt`
  (hash do prompt fixo + modelo); acerto real no log e em `historico.py --acerto` por total, 7/30 dias e versão; painel
  mostra o acerto da versão atual (total na ajuda).
- **Revisão separada**: o gerente avalia a **análise** (concluir sim/não → `status`) e o **CQS**
  (`status_cqs`, `cqs_correto`, `motivo_cqs`) separadamente; grava `decidido_por`.
  Exemplos de aprendizado também separados (análise × CQS) em `montar_exemplos`.
- **Aprendizado**: `historico.py` importa do ERP cada iteração 26 já decidida (próxima iteração
  "Conclusão revisada." = concluído + CQS de `CQSRegistros`/`CQSRegistrosAtendimento`; senão devolvido, com o texto
  do revisor como motivo) para a tabela `historico_revisoes`. `similares.py` (TF-IDF local) escolhe, por atendimento,
  os exemplos mais parecidos (revisões do painel + histórico). `python historico.py --acerto` = concordância com o ERP (o revisor às vezes erra; IA está conservadora de propósito).
  `python testar.py` = roda a decisão do agente num conjunto FIXO de casos reais para comparar antes x depois:
  `--painel` (casos revisados pelo gerente, verdade = decisão dele; 90 = 30 Não rejeitados + 30 Não aceitos + 30 Sim),
  `--repetir RODADA` (mesmos casos), `--regras ARQUIVO` (proposta sem gravar), `--listar` (sem IA),
  `--comparar A B` (antes x depois, sem IA), `--modelo X`, `--sem-regras`, `--com-revisao`, `--com-print`
  (casos com print de WhatsApp), `--ocr-simples` (prints sem separar as falas), `--ids 437,386` (só essas avaliações).
  `python regras.py` = IA sintetiza as devoluções reais ("Não concluir quando...") e os "Não" do agente que o gerente
  rejeitou ("PODE CONCLUIR: ...") em regras_sugeridas.txt; na tela de regras as "PODE CONCLUIR" vão para a seção
  QUANDO PODE CONCLUIR (o agente apresenta com instrução própria) e "≈ parecida com" avisa regra já aprovada.
  Só regras_aprovadas.txt entra no prompt. Em 13/10 entraram 28 regras quase repetidas (o "Sim" caiu de ~90% para ~30%);
  em 16/10 foram mescladas (41 → 13 regras, 9 KB → 2,7 KB; a versão de 41 está em regras_bkp/). No teste pelo painel
  (90 casos) a concordância foi de 48% para 57%, o CQS de 4/10 para 9/11 e os tokens caíram 21%.
  Histórico ignora não-decisões (reenvio p/ revisão, ticket novo, auditoria do gerente: `[aprendizado] nao_decisao`).
  Regras de CQS da empresa em `[cqs] regras` (ex.: 54 = sem auxílio do analista ao cliente).
- **Motivo estruturado**: na revisão da análise o gerente marca categorias com um clique (`motivos.py`, listas
  diferentes para IA disse Sim/Não, trocáveis em `[painel] motivos_sim/motivos_nao`); grava `avaliacoes.motivo_cat`
  e entra nos exemplos junto com o texto livre. Painel mostra a contagem por motivo.
- **Regras no painel**: `tela_regras.py` edita `regras_aprovadas.txt` (backup em `regras_bkp/` + log de quem alterou),
  marca sugestões de `regras_sugeridas.txt` para adicionar e roda o `regras.py` com a chave do usuário.
- **Indicador "concluídos sem confirmação"** (PDF e e-mail): IA barrou só por falta de confirmação
  (`historico.so_confirmacao`) e o revisor concluiu no ERP mesmo assim. Novos desde o ciclo anterior + total
  dos últimos `[relatorio] dias_sem_confirmacao` dias.
- Migrações do SQLite em `migracoes.py` (PRAGMA user_version). v2: rejeitadas antigas cujo motivo cita
  "CQS" viraram análise correta + CQS errado.

## LGPD
- Só texto mascarado vai para a IA (CPF, CNPJ, chave NF-e, e-mail, telefone, cartão, IP, senha).
- Nomes de usuários/cliente pseudonimizados (`[USUARIO_cod]`, `[CLIENTE]`) e reidentificados localmente.
- Pessoa do cliente registrada como contato (NomeContato classificado como cliente) vira `[CONTATO_CLIENTE_n]` no
  texto, OCR, áudio e fichas (`Pseudonimizador.adicionar_contato`, chamado no `montar_historico`; 28/10). Antes o
  1º nome ia em claro (81 de 193 decisões de 19 a 27/10) ou virava `[USUARIO_n]` quando coincidia com um login (12;
  no 497 a IA leu "[USUARIO_119] informou que a nota foi importada" como usuário interno e negou). Prioridade: nome
  composto de usuário e nome do cliente > 1º nome do contato > 1º nome/login de uma palavra dos usuários. Fica de
  fora: palavra genérica ("Financeiro", `_NAO_E_NOME`), até 2 letras, minúsculo (não troca "clara") e contato com o
  mesmo 1º nome do autor/analista (ambíguo).
- Imagens (PNG do RichText), áudios (.ogg) e fichas (PDF/foto) são lidos **localmente** (Tesseract,
  faster-whisper, pypdfium2); nunca saem do servidor.

## Arquivos
- `agente.py` ciclo, prompt, avaliação, CQS, relatório e e-mail no fim do ciclo; `agendamento.py` dias/horários.
- `dashboard.py` painel (login ERP com `csspValidaSenha` + `PDVGerenteSN=1`, chave de IA por usuário,
  revisão análise/CQS, métricas de acerto separadas, buscar próximos, PDF, e-mail, formulário de agenda/e-mail
  que grava no ini).
- `llm.py` OpenAI/Anthropic/Google · `cripto.py` Fernet (chaves de IA e senha SMTP cifradas no ini;
  `chave_mestra.key` ou env `AGENTE_CHAVE_MESTRA`) · `privacidade.py` máscara/pseudônimo/OCR ·
  `fichas.py` · `audios.py` · `historico.py` · `similares.py` · `relatorio.py` PDF Modelo B · `email_relatorio.py` SMTP · `migracoes.py`
- `tela_regras.py` tela de regras no painel · `motivos.py` categorias de motivo da revisão ·
  `rdm.py` situação das RDMs vinculadas (assinatura, pendências, texto para IA e painel)
- `tema_login.py` tema da tela de login (Modelo C claro) + `assets/login_fundo.(svg|png|jpg|webp)`
  (o primeiro que existir, nesta ordem).
- `config.ini` (fora do git) · `config.ini.example` modelo.

## Config (ini)
`[banco]` `[agente]` (max_por_ciclo, exemplos_por_tipo, usuario_servico...) `[queries]` `[cqs]`
`[privacidade]` `[fichas]` `[audios]` `[agendamento]` (modo horario/intervalo, dias seg-sab, horarios 19:00)
`[email]` (Locaweb, suporte@ceosoftware.com.br, porta 587, destinatarios, não envia ciclo vazio)
`[relatorio]` (dias_sem_confirmacao) `[rdm]` (verificar, finalizadas) `[painel]` (motivos) `[pastas_clientes]` `[saida]` `[chaves_api]`.

## Nunca
- Commitar `config.ini`, `chave_mestra.key`, `avaliacoes.db`, `relatorios/`.
- Colar senhas/chaves no chat.
- Usar imagens de banco de imagens sem licença (ex.: Depositphotos) no painel.

## Pendências / ideias
- Trava para não rodar dois ciclos ao mesmo tempo (painel + agenda).
- Tirar o preenchimento do último usuário no login (arquivo comum a todos) quando for multiusuário.
- Futuro: automação em etapas (sugerir → devolver ao analista → concluir com filtro), via procedure do ERP,
  usuário "Agente IA", chave `modo` no ini; medir acerto comparando com o que aconteceu no ERP.
