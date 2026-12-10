-- View de leitura enxuta para o painel de Fluxo de Caixa (DFC gerencial).
-- Baseada diretamente em TAB_FLUXO: evita repetir os joins de loja,
-- categoria e fornecedor em cada agregado do painel. As descricoes de
-- categoria/fornecedor sao consultadas somente nos graficos que as exibem.
-- Granularidade: uma linha por lancamento/parcela de TAB_FLUXO.
-- Nao usar SELECT * nesta view para uso interativo: ela preserva o detalhe
-- historico de TAB_FLUXO e pode retornar milhoes de parcelas. A aplicacao
-- consulta agregados com periodo/loja/status; nao carrega as linhas detalhadas.
-- Nao agrega nem filtra lojas, periodo, inatividade ou situacao: a aplicacao
-- aplica os filtros. TIPO_CONTA 1 = contas a receber; 0 = contas a pagar,
-- conforme regra ja usada e validada no painel financeiro.
-- DTA_PGTO e a data efetiva exclusiva para realizado. Titulos abertos usam
-- DTA_PREVISTA_PGTO e, quando ausente, DTA_VENCIMENTO para projecao.

CREATE OR REPLACE VIEW VW_M360_FIN_FLUXO_CAIXA AS
SELECT
    F.NUM_REGISTRO,
    F.COD_LOJA,
    F.TIPO_CONTA,
    F.TIPO_PARCEIRO,
    F.COD_PARCEIRO,
    F.COD_CATEGORIA,
    F.DTA_EMISSAO,
    F.DTA_VENCIMENTO,
    F.DTA_PGTO,
    F.DTA_QUITADA,
    F.DTA_PREVISTA_PGTO,
    F.FLG_QUITADO,
    F.FLG_PREVISAO,
    F.FLG_INATIVO,
    F.NUM_PARCELA,
    F.QTD_PARCELA,
    F.NUM_DOCTO,
    CAST(NVL(F.VAL_PARCELA, 0) AS NUMBER(18,4)) AS VAL_PARCELA,
    CASE F.TIPO_CONTA
        WHEN 1 THEN 'Entrada'
        WHEN 0 THEN 'Saida'
        ELSE 'Nao classificado'
    END AS DES_NATUREZA_CAIXA,
    CASE
        WHEN F.TIPO_CONTA = 1 THEN CAST(NVL(F.VAL_PARCELA, 0) AS NUMBER(18,4))
        WHEN F.TIPO_CONTA = 0 THEN -CAST(NVL(F.VAL_PARCELA, 0) AS NUMBER(18,4))
        ELSE CAST(0 AS NUMBER(18,4))
    END AS VAL_CAIXA_ASSINADO,
    CASE
        WHEN F.FLG_QUITADO = 'S' THEN F.DTA_PGTO
        ELSE CAST(NULL AS DATE)
    END AS DTA_CAIXA_REALIZADO,
    CASE
        WHEN F.FLG_QUITADO = 'N'
        THEN COALESCE(F.DTA_PREVISTA_PGTO, F.DTA_VENCIMENTO)
        ELSE CAST(NULL AS DATE)
    END AS DTA_CAIXA_PREVISTO,
    CASE
        WHEN F.FLG_QUITADO = 'N'
        THEN CAST(COALESCE(F.DTA_PREVISTA_PGTO, F.DTA_VENCIMENTO) AS DATE)
        ELSE CAST(NULL AS DATE)
    END AS DTA_BASE_PROJECAO
FROM TAB_FLUXO F
WITH READ ONLY;

-- Esta view nao depende mais de VW_M360_FIN_FLUXO_BASE.
-- Validacoes apos instalar (use sempre loja e periodo):
-- SELECT DES_NATUREZA_CAIXA, COUNT(*), SUM(VAL_PARCELA)
--   FROM VW_M360_FIN_FLUXO_CAIXA
--  WHERE COD_LOJA = 1 AND NVL(FLG_INATIVO, 'N') = 'N'
--    AND DTA_PGTO >= DATE '2026-01-01' AND DTA_PGTO < DATE '2026-02-01'
--  GROUP BY DES_NATUREZA_CAIXA;
