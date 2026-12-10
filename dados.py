'''Origem dos dados dos produtos.

Para ligar ao sistema real, basta fornecer o arquivo `produtos.csv` (veja o LEIA-ME)
na pasta de dados do aplicativo, ou reescrever `carregar_produtos()`.
'''

from __future__ import annotations
import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable
from banco import pasta_dados

@dataclass
class Produto:
    plu: 'int'
    barras: 'str'
    desc: 'str'
    emb: 'str'
    custo: 'float'
    venda: 'float'
    est: 'float'
    vm: 'float'
    qtd_compra: 'float'
    dt_compra: 'date | None'
    dt_venda: 'date | None'
    entrou_ontem: 'bool' = False
    secao: 'str' = ''
    loja: 'str' = ''
    qtd_pedido_compra: 'float' = 0.0
    qtd_romaneio_pend: 'float' = 0.0
    dt_entrega: 'date | None' = None
    status_pedido: 'str' = ''
    numero_pedido: 'str' = ''
    dt_emissao_pedido: 'date | None' = None
    qtd_emb_compra: 'float' = 0.0
    un_compra: 'str' = ''
    qtd_emb_venda: 'float' = 0.0
    un_venda: 'str' = ''
    dt_validade_nf: 'date | None' = None
    dt_prox_validade_nf: 'date | None' = None
    @property
    def dc(self) -> 'int':
        if self.dt_compra:
            return (date.today() - self.dt_compra).days
        return 9999

    @property
    def dv(self) -> 'int':
        if self.dt_venda:
            return (date.today() - self.dt_venda).days
        return 9999

    @property
    def margem(self) -> 'float':
        if self.custo:
            return (self.venda - self.custo) / self.custo * 100
        return 0.0

    @property
    def margem_venda(self) -> 'float':
        if self.venda:
            return (self.venda - self.custo) / self.venda * 100
        return 0.0

    @property
    def cobertura(self) -> 'float':
        if self.vm > 0:
            return self.est / self.vm
        return float('inf')

    @property
    def status_recebimento(self) -> 'str':
        if self.qtd_pedido_compra <= 0:
            return '—'
        if self.status_pedido:
            return self.status_pedido
        return 'Pendente'


def _num(s: 'str') -> 'float':
    s = (s or '').strip().replace('.', '').replace(',', '.') if ',' in (s or '') else (s or '0').strip()
    return float(s or 0)

def _data(s: 'str') -> 'date | None':
    s = (s or '').strip()
    if not s:
        return
    if '-' in s[:10]:
        return date.fromisoformat(s[:10])
    return date(int(s[6:10]), int(s[3:5]), int(s[0:2]))

def carregar_csv(caminho: 'Path') -> 'list[Produto]':
    """Lê tanto a exportação real da VW_M360_MARGEM_ESTOQUE quanto o CSV legado.

    Exportação Oracle: cabeçalho em maiúsculas, separador ';', decimal ',' e data DD/MM/AAAA.
    """

    with open(caminho, encoding='cp1252', newline='') as f:
        leitor = csv.DictReader(f, delimiter=';')
    campos = {x.strip().upper() for x in leitor.fieldnames or [] if x}
    if 'COD_PRODUTO' in campos and 'DES_PRODUTO' in campos:
        obrigatorios = {'COD_PRODUTO', 'DES_PRODUTO', 'QTD_EST_ATUAL', 'VAL_CUSTO_REP', 'VAL_VENDA_MEDIA'}
        faltando = obrigatorios - campos
        if faltando:
            raise ValueError('CSV da view sem colunas: ' + ', '.join(sorted(faltando)))
        if not {'VAL_VENDA', 'VAL_VENDA_OFERTA', 'VAL_PRECO_EFETIVO'} & campos:
            raise ValueError('CSV da view sem coluna de preço: informe VAL_PRECO_EFETIVO, VAL_VENDA ou VAL_VENDA_OFERTA.')
        prods = []
        for linha in leitor:
            r = {str(k).strip().upper(): v or '' for k, v in linha.items() if k is not None}
            if not r.get('COD_PRODUTO', '').strip():
                continue
            dt_compra = _data(r.get('DTA_ULT_COMPRA'))
            entrou = dt_compra == date.today() - timedelta(days=1)
            venda = _num(r['VAL_PRECO_EFETIVO']) if r.get('VAL_PRECO_EFETIVO', '').strip() else _num(r.get('VAL_VENDA_OFERTA', '')) or _num(r.get('VAL_VENDA', ''))
            prods.append(Produto(int(r['COD_PRODUTO']), r.get('COD_BARRA_PRINCIPAL', ''), r['DES_PRODUTO'].strip(), r.get('DES_EMBALAGEM', ''), _num(r['VAL_CUSTO_REP']), venda, _num(r['QTD_EST_ATUAL']), _num(r['VAL_VENDA_MEDIA']), _num(r.get('QTD_ULT_COMPRA', '')), dt_compra, _data(r.get('DTA_ULT_MOV_VENDA')), entrou, r.get('DES_SECAO', '').strip() or r.get('COD_SECAO', '').strip(), r.get('COD_LOJA', '').strip(), _num(r.get('QTD_PEDIDO_COMPRA', '')), _num(r.get('QTD_ROMANEIO_PEND', '')), _data(r.get('DTA_ENTREGA', '')), str(r.get('STATUS_PEDIDO', '') or ''), str(r.get('NUM_PEDIDO', '') or ''), _data(r.get('DTA_EMISSAO_PEDIDO', '')), _num(r.get('QTD_EMBALAGEM_COMPRA', '')), r.get('DES_UNIDADE_COMPRA', '').strip(), _num(r.get('QTD_EMBALAGEM_VENDA', '')), r.get('DES_UNIDADE_VENDA', '').strip(), _data(r.get('DTA_ULT_VALIDADE_NF', '')), _data(r.get('DTA_PROX_VALIDADE_NF', ''))))
            continue
        return prods
    obrig = {'plu', 'custo', 'venda', 'barras', 'estoque', 'descricao', 'embalagem', 'venda_media', 'data_ultima_venda', 'qtd_ultima_compra', 'data_ultima_compra'}
    if not obrig.issubset(set(leitor.fieldnames or [])):
        raise ValueError('Cabeçalho CSV não reconhecido. Use a exportação da VW_M360_MARGEM_ESTOQUE ou o produtos.csv legado.')
    return [Produto(int(r['plu']), r['barras'], r['descricao'], r['embalagem'], _num(r['custo']), _num(r['venda']), _num(r['estoque']), _num(r['venda_media']), _num(r['qtd_ultima_compra']), _data(r['data_ultima_compra']), _data(r['data_ultima_venda']), r.get('entrou_ontem', '').strip().upper() in ('1', 'S', 'SIM'), r.get('secao', '').strip(), r.get('cod_loja', r.get('loja', '')).strip()) for r in leitor]

def fonte_atual(banco) -> 'str':
    '''Permite apenas Oracle ou CSV; migra configuracoes antigas de exemplo para Oracle.'''

    f = banco.texto('fonte') if banco else ''
    if f in ('oracle', 'csv'):
        return f
    return 'csv' if (pasta_dados() / 'produtos.csv').exists() else 'oracle'

def precisa_senha(banco) -> 'bool':
    if fonte_atual(banco) != 'oracle':
        return False
    from oracle import ler
    return not ler(banco).senha

def fonte_carregador(banco, senha: 'str'='') -> 'Callable[[], list[Produto]]':
    '''Lê a configuração (na thread da tela) e devolve a função que busca os dados (pode rodar em segundo plano).'''

    fonte = fonte_atual(banco)
    if fonte == 'oracle':
        from oracle import carregar, ler
        cfg = ler(banco)
        cfg.senha = cfg.senha or senha
        return lambda: carregar(cfg)
    if fonte == 'csv':
        return lambda: carregar_csv(pasta_dados() / 'produtos.csv')
    raise ValueError(f'Fonte de dados não suportada: {fonte}')

def fonte_carregador_com_validade(banco, senha: 'str'=''):
    '''Devolve (produtos, lotes de validade, aviso); falha no detalhe não bloqueia o estoque.'''

    fonte = fonte_atual(banco)
    if fonte != 'oracle':
        trabalho = fonte_carregador(banco, senha)
        return lambda: (trabalho(), [], 'Detalhe de lotes de validade disponível somente no Oracle.')
    from oracle import (carregar, carregar_validade, ler)
    cfg = ler(banco)
    cfg.senha = cfg.senha or senha
    def executar():
        produtos = carregar(cfg)
        try:
            lotes = carregar_validade(cfg)
            return produtos, lotes, ''
        except Exception as exc:
            return produtos, [], str(exc)

    return executar

def carregar_produtos(banco=None, senha: 'str'='') -> 'list[Produto]':
    return fonte_carregador(banco, senha)()

