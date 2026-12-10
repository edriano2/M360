-- Auditoria de divergencias entre a data efetiva do pagamento e a data de quitacao.
-- Dependencia: executar VW_M360_FIN_FLUXO_BASE.sql antes deste script.
--
-- Regra acordada para o painel:
--   * DTA_PGTO e a unica data usada nos calculos do caixa realizado e nos filtros
--     de periodo desta auditoria.
--   * DTA_QUITADA e mantida apenas como referencia para identificar e explicar
--     divergencias; nao substitui DTA_PGTO em indicadores financeiros.
--   * VALOR_TITULO e o valor do lancamento; nao representa perda financeira.

CREATE OR REPLACE VIEW VW_M360_FIN_INCONSISTENCIAS AS
SELECT
    F.NUM_REGISTRO,
    F.COD_LOJA,
    F.DES_LOJA,
    F.NUM_DOCTO,
    F.TIPO_CONTA,
    F.COD_CATEGORIA,
    F.DES_CATEGORIA,
    F.DTA_EMISSAO,
    F.DTA_VENCIMENTO,
    F.DTA_PGTO,
    F.DTA_QUITADA,
    TRUNC(F.DTA_PGTO) - TRUNC(F.DTA_QUITADA) AS DIF_DIAS,
    CASE
        WHEN F.DTA_PGTO > TRUNC(SYSDATE)
            THEN 'PAGAMENTO FUTURO E DATA DIVERGENTE'
        ELSE 'DATAS DIVERGENTES'
    END AS DES_INCONSISTENCIA,
    CAST(NVL(F.VAL_PARCELA, 0) AS NUMBER(18,4)) AS VALOR_TITULO
FROM VW_M360_FIN_FLUXO_BASE F
WHERE F.FLG_QUITADO = 'S'
  AND F.DTA_PGTO IS NOT NULL
  AND F.DTA_QUITADA IS NOT NULL
  AND TRUNC(F.DTA_PGTO) <> TRUNC(F.DTA_QUITADA)
WITH READ ONLY;
