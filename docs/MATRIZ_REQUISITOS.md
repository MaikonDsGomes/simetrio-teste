# Matriz de requisitos e aceites

Plano aprovado em 14/12/2026. A implementação inclui revisão assistida para dados que não podem ser confirmados automaticamente em fonte pública. A existência do mecanismo não certifica o preenchimento jurídico de todos os processos.

| ID | Requisito/entrega | Implementação | Verificação e limite |
|---|---|---|---|
| A1 | Rastrear seleção e checklist | Esta matriz; CAMPOS em qualificacao.py; filtros.py | Campos do checklist fornecido preservados; ausência não significa inexistência |
| A2 | Ambiente reproduzível | requirements.lock; scripts/preparar.ps1; diagnostico.py | pip check; suíte em .venv; sem aviso requests |
| A3 | Evidência por campo | evidencias.py; Lote.evidencias/documentos/atos | Valor/fonte/URL/página/método/estado/data/ato/revisor; histórico preservado |
| B1 | Acesso público seguro e resiliente | http.py | Testes 404, 403 e 5xx; captcha/login não contornados; HTTP cache diário |
| B2 | Orçamento e métricas | geckoapi.py; main.py; aba Execução | Teto inclui tentativas PLP/PDP; cache separado; resultados parciais preservados |
| B3 | PDF e OCR | documentos.py; scripts/instalar_ocr.py | PDF digital real e imagem escaneada; OCR nunca decide elegibilidade sem conferência |
| C1 | Detalhes Grupo Lance e editais | grupolance.py; documentos.py | Capturas reais; etapas numeradas e iniciativa particular; formatos ambíguos/múltiplos bens ficam pendentes |
| C2 | Consulta processual | fontes/tjsp.py | Capa e partes reais e-SAJ; formulário público unificado; layouts eproc não reconhecidos exigem revisão; segundo grau segue links públicos identificados |
| D1 | Checklist compartilhado por CNJ | qualificacao.py; revisao.py | Fichas por processo, bens relacionados; valor da causa não vira débito; trechos jurídicos candidatos são sinalizados |
| D2 | Associar atos e conflitos ao imóvel | atos.py; djen.py; evidencias.py | CNJ isolado não altera bem; matrícula/CRI ou lote explícito; atos conflitantes requerem revisão |
| D3 | Conferência persistente por campo | revisao_campos.csv; revisao.py | URL/data/responsável/justificativa obrigatórios; resolução não apaga evidências nem limpa conflitos de outros campos |
| E1 | Revalidação e identidade | evidencias.py; dedupe.py | Corte inclusivo; horário São Paulo; provas atuais dos critérios; dedupe por registro ou identidade alternativa documentada |
| E1 | Exportação auditável | planilha.py; qualificacao.py | XLSX, JSON, manifesto, CSVs por CNJ e fila; fórmulas externas são impedidas; recálculo depende de Excel/LibreOffice |
| F1 | Integração e piloto | tests/; fixtures reais; output/ | Suíte sem API paga; piloto real com fontes públicas; zero chamadas novas Gecko |
| F2 | Execução e manutenção | README.md; docs/REVISAO.md; docs/IMPLEMENTACAO.md | Instruções de instalação, orçamento, limites, revisão e validação |

## Regras com regressão

- R$ 2 milhões inclusive, praça única, última praça sem data/valor e objeto fracionado.
- Execução de título extrajudicial com natureza judicial.
- Fazenda Pública no polo ativo, interessada e menção sem papel claro.
- Um imóvel em dois canais; dois bens no mesmo CNJ; preservação de evidências ao consolidar.
- Cancelamento, retificação, suspensão e atos de outro imóvel no mesmo processo.
- Cache histórico não renova data da evidência; divergência de preço não é apagada.
- Falha após página válida, fonte bloqueada, falha PDP e orçamento zero.
- PDF digital/escaneado, OCR local, vários bens e cálculo percentual referenciado.
- Revisão sem fonte rejeitada e conflito de outro campo preservado.
- Execução completa controlada produz 1 elegível no corte, 1 descarte abaixo dele e mantém erro da outra fonte.

## Aceite de dados ainda não atingido

A meta de 25 depende de concluir as conferências reais dos candidatos e eventualmente ampliar a cobertura. A entrega gerada é parcial e não conta os sete exemplos históricos automaticamente. O código permite continuar por novas fontes, documentos, consultas e revisão, preservando rastreabilidade.
