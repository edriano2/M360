'''Leitura dos produtos a partir de uma view no banco Oracle (python-oracledb).'''

from __future__ import annotations
import hashlib
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from datetime import (date, datetime, timedelta)
from pathlib import Path
import segredo
from dados import Produto
CAMPOS = [('plu', 'PLU', True), ('barras', 'Código de barras', False), ('desc', 'Descrição', True), ('emb', 'Embalagem', False), ('qtd_emb_compra', 'Quantidade embalagem compra', False), ('un_compra', 'Unidade compra', False), ('qtd_emb_venda', 'Quantidade embalagem venda', False), ('un_venda', 'Unidade venda', False), ('custo', 'Custo de reposição', True), ('venda', 'Valor de venda ou oferta', True), ('est', 'Estoque atual', True), ('vm', 'Venda média por dia', True), ('qtd_compra', 'Qtde da última compra', False), ('dt_compra', 'Data da última compra', False), ('dt_venda', 'Data da última venda', False), ('entrou_ontem', 'Entrou ontem (S/N)', False), ('secao', 'Seção', False), ('loja', 'Loja', False), ('qtd_pedido_compra', 'Quantidade em pedido', False), ('qtd_romaneio_pend', 'Quantidade pendente em romaneio', False), ('dt_entrega', 'Data prevista de entrega', False), ('status_pedido', 'Status do pedido', False), ('dt_validade_nf', 'Validade última NF', False)]
PADRAO = {'plu': 'COD_PRODUTO', 'barras': 'COD_BARRA_PRINCIPAL', 'desc': 'DES_PRODUTO', 'emb': 'DES_EMBALAGEM', 'qtd_emb_compra': 'QTD_EMBALAGEM_COMPRA', 'un_compra': 'DES_UNIDADE_COMPRA', 'qtd_emb_venda': 'QTD_EMBALAGEM_VENDA', 'un_venda': 'DES_UNIDADE_VENDA', 'custo': 'VAL_CUSTO_REP', 'venda': 'VAL_PRECO_EFETIVO', 'est': 'QTD_EST_ATUAL', 'vm': 'VAL_VENDA_MEDIA', 'qtd_compra': 'QTD_ULT_COMPRA', 'dt_compra': 'DTA_ULT_COMPRA', 'dt_venda': 'DTA_ULT_MOV_VENDA', 'entrou_ontem': '', 'secao': 'DES_SECAO', 'loja': 'COD_LOJA', 'qtd_pedido_compra': 'QTD_PEDIDO_COMPRA', 'qtd_romaneio_pend': 'QTD_ROMANEIO_PEND', 'dt_entrega': 'DTA_ENTREGA', 'status_pedido': 'STATUS_PEDIDO', 'dt_validade_nf': 'DTA_ULT_VALIDADE_NF'}
ALTERNATIVAS = {'plu': ('COD_PRODUTO', 'PLU', 'COD_PLU'), 'barras': ('COD_BARRA_PRINCIPAL', 'COD_BARRAS', 'COD_BARRA', 'COD_EAN', 'EAN'), 'desc': ('DES_PRODUTO', 'DESC_PRODUTO', 'DESCRICAO', 'NOM_PRODUTO'), 'emb': ('DES_EMBALAGEM', 'EMBALAGEM', 'DES_UNIDADE'), 'qtd_emb_compra': ('QTD_EMBALAGEM_COMPRA',), 'un_compra': ('DES_UNIDADE_COMPRA', 'UNIDADE_COMPRA'), 'qtd_emb_venda': ('QTD_EMBALAGEM_VENDA',), 'un_venda': ('DES_UNIDADE_VENDA', 'UNIDADE_VENDA'), 'custo': ('VAL_CUSTO_REP', 'VAL_CUSTO', 'CUSTO_REPOSICAO', 'CUSTO'), 'venda': ('VAL_PRECO_EFETIVO', 'VAL_VENDA_OFERTA', 'VAL_VENDA', 'VAL_PRECO_VENDA', 'PRECO_VENDA'), 'est': ('QTD_EST_ATUAL', 'QTD_ESTOQUE', 'ESTOQUE_ATUAL', 'ESTOQUE'), 'vm': ('QTD_VENDA_MEDIA_DIA', 'QTD_VENDA_MEDIA', 'VAL_VENDA_MEDIA', 'VENDA_MEDIA', 'MEDIA_VENDA'), 'qtd_compra': ('QTD_ULT_COMPRA', 'QTD_ULTIMA_COMPRA', 'QTD_COMPRA'), 'dt_compra': ('DTA_ULT_COMPRA', 'DTA_ULTIMA_COMPRA', 'DATA_ULT_COMPRA'), 'dt_venda': ('DTA_ULT_MOV_VENDA', 'DTA_ULT_VENDA', 'DATA_ULT_VENDA'), 'entrou_ontem': ('ENTROU_ONTEM', 'FL_ENTROU_ONTEM', 'IND_ENTROU_ONTEM'), 'secao': ('DES_SECAO', 'COD_SECAO', 'SECAO'), 'loja': ('COD_LOJA', 'LOJA', 'COD_FILIAL', 'COD_UNIDADE'), 'qtd_pedido_compra': ('QTD_PEDIDO_COMPRA', 'QTD_PEDIDO_PENDENTE'), 'qtd_romaneio_pend': ('QTD_ROMANEIO_PEND', 'QTD_ROMANEIO_PENDENTE'), 'dt_entrega': ('DTA_ENTREGA', 'DTA_ENTREGA_PREVISTA', 'DATA_ENTREGA'), 'status_pedido': ('STATUS_PEDIDO', 'DES_STATUS_PEDIDO'), 'dt_validade_nf': ('DTA_ULT_VALIDADE_NF',)}
_ID = re.compile('^[A-Za-z][A-Za-z0-9_$#]*(\\.[A-Za-z][A-Za-z0-9_$#]*)?$')
VIEW_ESTOQUE = 'VW_TI360_ESTOQUE_OCORRENCIAS'
_client_init_lock = threading.Lock()
_client_init_path: 'Path | None' = None
_client_init_config_dir: 'Path | None' = None

def sugerir_client_dir(preferido: 'str'='') -> 'str':
    '''Localiza Instant Client instalado, incluindo o caminho visto no diagnóstico do cliente.'''

    candidatos = [preferido, 'C:\\oracle\\app\\product\\11.2.0\\client_1\\instantclient']
    for base in tuple(candidatos):
        if base:
            try:
                caminho = Path(base).expanduser()
                pai = caminho.parent if caminho.name.lower().startswith('instantclient') else caminho
                if pai.is_dir():
                    candidatos.extend((str(p) for p in pai.glob('instantclient*') if p.is_dir()))
            except (OSError, ValueError):
                continue
    oracle_home = os.environ.get('ORACLE_HOME', '').strip().strip('"')
    if oracle_home:
        candidatos.extend([oracle_home, str(Path(oracle_home) / 'bin'), str(Path(oracle_home) / 'instantclient')])
    candidatos.extend((p.strip().strip('"') for p in os.environ.get('PATH', '').split(os.pathsep) if p.strip()))
    vistos = set()
    for candidato in candidatos:
        try:
            pasta = Path(candidato).expanduser().resolve()
            chave = str(pasta).casefold()
            if chave not in vistos and (pasta / 'oci.dll').is_file():
                return str(pasta)
        except (OSError, RuntimeError):
            continue
        try:
            vistos.add(chave)
        except (OSError, RuntimeError):
            continue
    return ''

def normalizar_host(host: 'str', porta: 'int') -> 'tuple[str, int]':
    '''Aceita "192.168.0.1", "192.168.0.1:" ou "192.168.0.1:1521" e devolve (servidor, porta).'''

    h = host.strip().replace('http://', '').replace('https://', '').strip('/ ')
    if ':' in h:
        base, _, resto = h.partition(':')
        h = base.strip()
        if resto.strip().isdigit():
            porta = int(resto)
    return h, porta

class ErroFonte(Exception):
    '''Erro com mensagem pronta para mostrar ao usuário.'''

@dataclass
class ConfigOracle:
    host: 'str' = ''
    porta: 'int' = 1521
    servico: 'str' = ''
    usuario: 'str' = ''
    senha: 'str' = ''
    view: 'str' = ''
    instant_client: 'str' = ''
    colunas: 'dict' = field(default_factory=(lambda: dict(PADRAO)))
    tns_alias: 'str' = ''
    tns_config_dir: 'str' = ''
    @property
    def dsn(self) -> 'str':
        if self.tns_alias.strip():
            return self.tns_alias.strip()
        host, porta = normalizar_host(self.host, self.porta)
        return f'{host}:{porta}/{self.servico.strip()}'


def ler(banco) -> 'ConfigOracle':
    """Carrega somente a configuração local deste computador/usuário Windows."""
    t = banco.texto
    colunas = dict(PADRAO)
    senha = ''
    if t('ora_senha'):
        try:
            senha = segredo.revelar(t('ora_senha'))
        except Exception:
            senha = ''
    host = str(t('ora_host') or '')
    porta = int(t('ora_porta') or 1521)
    servico = str(t('ora_servico') or '')
    usuario = str(t('ora_usuario') or '')
    # A view principal é fixa no código. Os demais módulos consultam suas fontes
    # próprias sem depender de um nome informado pelo usuário na configuração.
    view = VIEW_ESTOQUE
    instant_client = str(t('ora_ic') or '')
    tns_alias = str(t('ora_tns_alias') or '')
    tns_config_dir = str(t('ora_tns_config_dir') or '')
    return ConfigOracle(host, porta, servico, usuario, senha, view, instant_client,
                        colunas, tns_alias, tns_config_dir)

def salvar(banco, cfg: 'ConfigOracle', lembrar_senha: 'bool') -> 'bool':
    '''Grava a configuração. Devolve True se a senha também foi guardada (protegida pelo Windows).'''

    s = banco.set_texto
    s('ora_host', cfg.host)
    s('ora_porta', str(cfg.porta))
    s('ora_servico', cfg.servico)
    s('ora_usuario', cfg.usuario)
    s('ora_config_path', '')
    s('ora_view', VIEW_ESTOQUE)
    s('ora_ic', cfg.instant_client)
    s('ora_tns_alias', cfg.tns_alias.strip())
    s('ora_tns_config_dir', cfg.tns_config_dir.strip())
    guardou = False
    s('ora_senha', '')
    if lembrar_senha and cfg.senha and segredo.disponivel():
        try:
            s('ora_senha', segredo.proteger(cfg.senha))
            guardou = True
        except Exception:
            pass
        return guardou
    return guardou

def _ident(nome: 'str', o_que: 'str') -> 'str':
    nome = (nome or '').strip()
    if not _ID.match(nome):
        raise ErroFonte(f'Nome inválido para {o_que}: "{nome}". Use só letras, números, _ $ # (e SCHEMA.NOME para a view).')
    return nome

def montar_sql(cfg: 'ConfigOracle', limite: 'int | None'=None, colunas_disponiveis: 'list[str] | None'=None) -> 'tuple[str, list[str]]':
    view = _ident(VIEW_ESTOQUE, 'a view')
    presentes = {c.strip().upper(): c.strip() for c in colunas_disponiveis} if colunas_disponiveis is not None else None
    col_loja = next((presentes[c] for c in ALTERNATIVAS['loja'] if presentes if c in presentes), 'COD_LOJA')
    col_produto = next((presentes[c] for c in ALTERNATIVAS['plu'] if presentes if c in presentes), 'COD_PRODUTO')
    tem_loja = presentes is None or any((c in presentes for c in ALTERNATIVAS['loja']))
    col_data_venda_view = next((presentes[c] for c in ALTERNATIVAS['dt_venda']
         if presentes and c in presentes), PADRAO['dt_venda'] if presentes is None else '')
    cols, usadas = [], []
    for chave, rotulo, obrig in CAMPOS:
        if chave in {'dt_entrega', 'status_pedido', 'dt_validade_nf', 'qtd_pedido_compra', 'qtd_romaneio_pend'}:
            continue
        if chave == 'dt_venda' and tem_loja:
            continue
        if chave == 'venda':
            if presentes is not None:
                if 'VAL_PRECO_EFETIVO' not in presentes and 'VAL_VENDA_OFERTA' in presentes and 'VAL_VENDA' in presentes:
                    oferta = _ident(presentes['VAL_VENDA_OFERTA'], rotulo)
                    regular = _ident(presentes['VAL_VENDA'], rotulo)
                    cols.append(f'COALESCE(NULLIF(B.{oferta}, 0), B.{regular}) AS C_VENDA')
                    usadas.append(chave)
                    continue
        opcoes = ALTERNATIVAS.get(chave, (PADRAO.get(chave, ''),))
        col = next((presentes[c.upper()] if presentes is not None else c for c in opcoes
             if c
             if presentes is None or c.upper() in presentes), '')
        if not col:
            if obrig:
                disponiveis = ', '.join(sorted(presentes)) if presentes else '(não informado)'
                raise ErroFonte(f'A view {view} não tem uma coluna reconhecida para "{rotulo}". Colunas disponíveis: {disponiveis}')
            continue
        cols.append(f'B.{_ident(col, rotulo)} AS C_{chave.upper()}')
        usadas.append(chave)
        continue
    if tem_loja:
        expr_data_venda = 'PL.DTA_ULT_MOV_VENDA'
        if col_data_venda_view:
            expr_data_venda = f'COALESCE(PL.DTA_ULT_MOV_VENDA, B.{_ident(col_data_venda_view, 'a coluna de última venda')})'
        cols.extend([f'{expr_data_venda} AS C_DT_VENDA', 'NVL(PED.QTD_PENDENTE, 0) AS C_QTD_PEDIDO_COMPRA', '0 AS C_QTD_ROMANEIO_PEND', 'PED.DTA_ENTREGA AS C_DT_ENTREGA', 'PED.STATUS_PEDIDO AS C_STATUS_PEDIDO', 'TO_CHAR(PED.NUM_PEDIDO) AS C_NUMERO_PEDIDO', 'PED.DTA_EMISSAO AS C_DT_EMISSAO_PEDIDO', 'PL.DTA_ULT_VALIDADE_NF AS C_DT_VALIDADE_NF', 'PL.DTA_PROX_VALIDADE_NF AS C_DT_PROX_VALIDADE_NF'])
        usadas.extend(['dt_venda', 'qtd_pedido_compra', 'qtd_romaneio_pend', 'dt_entrega', 'status_pedido', 'numero_pedido', 'dt_emissao_pedido', 'dt_validade_nf'])
        usadas.append('dt_prox_validade_nf')
        produto_loja_join = f'\n        LEFT JOIN TAB_PRODUTO_LOJA PL\n          ON PL.COD_LOJA = B.{_ident(col_loja, 'a coluna de loja')}\n         AND PL.COD_PRODUTO = B.{_ident(col_produto, 'a coluna de produto')}\n        '
        pedido_join = f"\n        LEFT JOIN (\n            SELECT COD_LOJA, COD_PRODUTO, NUM_PEDIDO, QTD_PENDENTE,\n                   DTA_EMISSAO, DTA_ENTREGA, STATUS_PEDIDO\n              FROM (\n                SELECT PEND.*, ROW_NUMBER() OVER (\n                           PARTITION BY PEND.COD_LOJA, PEND.COD_PRODUTO\n                           ORDER BY PEND.DTA_EMISSAO DESC NULLS LAST,\n                                    PEND.NUM_PEDIDO DESC,\n                                    PEND.COD_PARCEIRO DESC,\n                                    PEND.TIPO_PARCEIRO DESC\n                       ) AS ORDEM_ATUAL\n                  FROM (\n                    SELECT PP.COD_LOJA, PP.COD_PRODUTO, P.NUM_PEDIDO,\n                           PP.COD_PARCEIRO, PP.TIPO_PARCEIRO,\n                           SUM(GREATEST(NVL(PP.QTD_PEDIDO, 0) - NVL(PP.QTD_RECEBIDA, 0), 0)) AS QTD_PENDENTE,\n                           P.DTA_EMISSAO, P.DTA_ENTREGA,\n                           CASE WHEN SUM(NVL(PP.QTD_RECEBIDA, 0)) > 0\n                                THEN 'Parcialmente recebido' ELSE 'Pendente' END AS STATUS_PEDIDO\n                      FROM TAB_PEDIDO_PRODUTO PP\n                      JOIN TAB_PEDIDO P\n                        ON P.NUM_PEDIDO = PP.NUM_PEDIDO\n                       AND P.COD_LOJA = PP.COD_LOJA\n                       AND P.TIPO_PARCEIRO = PP.TIPO_PARCEIRO\n                       AND P.COD_PARCEIRO = PP.COD_PARCEIRO\n                     WHERE NVL(P.FLG_CANCELADO, 'N') <> 'S'\n                       AND P.TIPO_RECEBIMENTO IN (0, 1)\n                       AND NVL(PP.QTD_PEDIDO, 0) > NVL(PP.QTD_RECEBIDA, 0)\n                     GROUP BY PP.COD_LOJA, PP.COD_PRODUTO, P.NUM_PEDIDO,\n                              P.DTA_EMISSAO, P.DTA_ENTREGA,\n                              PP.COD_PARCEIRO, PP.TIPO_PARCEIRO\n                  ) PEND\n              )\n             WHERE ORDEM_ATUAL = 1\n        ) PED\n          ON PED.COD_LOJA = B.{_ident(col_loja, 'a coluna de loja')}\n         AND PED.COD_PRODUTO = B.{_ident(col_produto, 'a coluna de produto')}\n        "
    else:
        cols.extend(['0 AS C_QTD_PEDIDO_COMPRA', '0 AS C_QTD_ROMANEIO_PEND', 'CAST(NULL AS DATE) AS C_DT_ENTREGA', 'CAST(NULL AS VARCHAR2(80)) AS C_STATUS_PEDIDO', 'CAST(NULL AS VARCHAR2(30)) AS C_NUMERO_PEDIDO', 'CAST(NULL AS DATE) AS C_DT_EMISSAO_PEDIDO', 'CAST(NULL AS DATE) AS C_DT_VALIDADE_NF', 'CAST(NULL AS DATE) AS C_DT_PROX_VALIDADE_NF'])
        usadas.extend(['qtd_pedido_compra', 'qtd_romaneio_pend', 'dt_entrega', 'status_pedido', 'numero_pedido', 'dt_emissao_pedido', 'dt_validade_nf', 'dt_prox_validade_nf'])
        produto_loja_join = ''
        pedido_join = ''
    sql = f'SELECT {', '.join(cols)} FROM {view} B {produto_loja_join} {pedido_join}'
    if limite:
        sql += f' WHERE ROWNUM <= {int(limite)}'
    return sql, usadas

def _f(v) -> 'float':
    if v is not None:
        return float(v)
    return 0.0

def _data(v) -> 'date | None':
    if v is None:
        return
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    if '-' in s[:10]:
        return date.fromisoformat(s[:10])
    return date(int(s[6:10]), int(s[3:5]), int(s[0:2]))

def _sim(v) -> 'bool':
    return str(v).strip().upper() in ('S', 'SIM', '1', 'Y', 'TRUE')

def converter(linhas, usadas: 'list[str]') -> 'list[Produto]':
    prods = []
    for linha in linhas:
        r = dict(zip(usadas, linha))
        dt_compra = _data(r.get('dt_compra'))
        entrou = _sim(r['entrou_ontem']) if 'entrou_ontem' in r else dt_compra == date.today() - timedelta(days=1)
        prods.append(Produto(int(r['plu']), str(r.get('barras') or ''), str(r['desc'] or '').strip(), str(r.get('emb') or ''), _f(r['custo']), _f(r['venda']), _f(r['est']), _f(r['vm']), _f(r.get('qtd_compra')), dt_compra, _data(r.get('dt_venda')), entrou, str(r.get('secao') or '').strip(), str(r.get('loja') or '').strip(), _f(r.get('qtd_pedido_compra')), _f(r.get('qtd_romaneio_pend')), _data(r.get('dt_entrega')), str(r.get('status_pedido') or ''), str(r.get('numero_pedido') or ''), _data(r.get('dt_emissao_pedido')), _f(r.get('qtd_emb_compra')), str(r.get('un_compra') or '').strip(), _f(r.get('qtd_emb_venda')), str(r.get('un_venda') or '').strip(), _data(r.get('dt_validade_nf')), _data(r.get('dt_prox_validade_nf'))))
        continue
    return prods

def _oci_carregada() -> 'str':
    '''Identifica a biblioteca OCI carregada no próprio processo Windows.'''

    if sys.platform != 'win32':
        return '(diagnóstico disponível no Windows)'
    try:
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        get_handle = kernel.GetModuleHandleW
        get_handle.argtypes = [wintypes.LPCWSTR]
        get_handle.restype = wintypes.HMODULE
        get_filename = kernel.GetModuleFileNameW
        get_filename.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
        get_filename.restype = wintypes.DWORD
        handle = get_handle('oci.dll')
        if not handle:
            return '(oci.dll não carregada)'
        buf = ctypes.create_unicode_buffer(32768)
        if get_filename(handle, buf, len(buf)):
            return buf.value
    except Exception as exc:
        return f'(falha ao identificar: {exc})'
    return '(oci.dll carregada, caminho indisponível)'

def _versao_arquivo_windows(caminho: 'str') -> 'str':
    '''Lê versão de arquivo via API do Windows sem depender de PowerShell.'''

    if sys.platform != 'win32' or not Path(caminho).is_file():
        return 'não disponível'
    try:
        import ctypes
        from ctypes import wintypes
        class VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [('dwSignature', wintypes.DWORD), ('dwStrucVersion', wintypes.DWORD), ('dwFileVersionMS', wintypes.DWORD), ('dwFileVersionLS', wintypes.DWORD), ('dwProductVersionMS', wintypes.DWORD), ('dwProductVersionLS', wintypes.DWORD), ('dwFileFlagsMask', wintypes.DWORD), ('dwFileFlags', wintypes.DWORD), ('dwFileOS', wintypes.DWORD), ('dwFileType', wintypes.DWORD), ('dwFileSubtype', wintypes.DWORD), ('dwFileDateMS', wintypes.DWORD), ('dwFileDateLS', wintypes.DWORD)]

        v = ctypes.WinDLL('version')
        v.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        v.GetFileVersionInfoSizeW.restype = wintypes.DWORD
        v.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        v.GetFileVersionInfoW.restype = wintypes.BOOL
        v.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
        v.VerQueryValueW.restype = wintypes.BOOL
        aux = wintypes.DWORD(0)
        tam = v.GetFileVersionInfoSizeW(caminho, ctypes.byref(aux))
        if not tam:
            return 'sem metadados de versão'
        buf = ctypes.create_string_buffer(tam)
        if not v.GetFileVersionInfoW(caminho, 0, tam, buf):
            return 'sem metadados de versão'
        ptr = ctypes.c_void_p()
        sz = wintypes.UINT()
        if not v.VerQueryValueW(buf, '\\', ctypes.byref(ptr), ctypes.byref(sz)):
            return 'sem metadados de versão'
        f = ctypes.cast(ptr, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
        return f'{f.dwFileVersionMS >> 16}.{f.dwFileVersionMS & 65535}.{f.dwFileVersionLS >> 16}.{f.dwFileVersionLS & 65535}'
    except Exception as exc:
        return f'indisponível ({exc})'

def _init_oracle_client_once(oracledb, client_dir: 'str', config_dir: 'str'='') -> 'None':
    '''Usa a mesma inicialização Thick do app Mercado360, uma vez por processo.'''

    global _client_init_path, _client_init_config_dir
    if not client_dir:
        return
    with _client_init_lock:
        resolved_client = Path(client_dir).expanduser().resolve()
        resolved_config = Path(config_dir).expanduser().resolve() if config_dir else None
        if not (resolved_client / 'oci.dll').is_file():
            raise ErroFonte(f'Pasta do Oracle Client inválida: OCI.DLL não encontrada em {resolved_client}')
        if not oracledb.is_thin_mode():
            carregado = _oci_carregada()
            if _client_init_path is not None:
                carregado = str(_client_init_path / 'oci.dll')
            if carregado and Path(carregado).is_file():
                pasta_carregada = Path(carregado).resolve().parent
                if pasta_carregada != resolved_client:
                    raise ErroFonte(f'O Oracle Client já foi carregado nesta sessão a partir de outra pasta:\nCarregado: {pasta_carregada}\nSolicitado: {resolved_client}\n\nO Oracle não permite trocar a pasta do Client enquanto o aplicativo está aberto. Feche todas as janelas da Rotina de Estoque e abra o aplicativo novamente.')
            if _client_init_config_dir and resolved_config and _client_init_config_dir != resolved_config:
                raise ErroFonte(f'O Oracle Client foi inicializado com outra pasta TNS:\nCarregada: {_client_init_config_dir}\nSolicitada: {resolved_config}\n\nFeche e abra o aplicativo para aplicar a configuração local do TNS.')
            return
        try:
            argumentos = {'lib_dir': str(resolved_client)}
            if resolved_config:
                argumentos['config_dir'] = str(resolved_config)
            oracledb.init_oracle_client(**argumentos)
        except Exception as exc:
            if 'DPY-2017' in str(exc) and not oracledb.is_thin_mode():
                carregado = _oci_carregada()
                if carregado and Path(carregado).is_file() and Path(carregado).resolve().parent != resolved_client:
                    raise ErroFonte(f'O Oracle Client já foi carregado a partir de outra pasta:\nCarregado: {Path(carregado).resolve().parent}\nSolicitado: {resolved_client}\n\nFeche todas as janelas do aplicativo e abra novamente para aplicar a nova pasta.') from exc
                return
            raise
        _client_init_path = resolved_client
        _client_init_config_dir = resolved_config

def _localizar_pasta_tns(cfg: 'ConfigOracle') -> 'str':
    '''Encontra o tnsnames.ora local da estação, priorizando o caminho configurado.'''
    candidatos = [cfg.tns_config_dir, os.environ.get('TNS_ADMIN', '')]
    if cfg.instant_client:
        raiz_ic = Path(cfg.instant_client).expanduser()
        candidatos.extend((str(raiz_ic / 'network' / 'admin'),
                           str(raiz_ic.parent / 'network' / 'admin')))
    oracle_home = os.environ.get('ORACLE_HOME', '').strip().strip('"')
    if oracle_home:
        candidatos.append(str(Path(oracle_home) / 'network' / 'admin'))
    vistos = set()
    for candidato in candidatos:
        if not candidato:
            continue
        try:
            pasta = Path(candidato).expanduser().resolve()
            chave = str(pasta).casefold()
            if chave in vistos:
                continue
            vistos.add(chave)
            if (pasta / 'tnsnames.ora').is_file():
                return str(pasta)
        except (OSError, RuntimeError, ValueError):
            continue
    if cfg.tns_config_dir.strip():
        raise ErroFonte(f'A pasta TNS informada não contém tnsnames.ora:\n{cfg.tns_config_dir}')
    return ''

def conectar(cfg: 'ConfigOracle'):
    try:
        import oracledb
    except ImportError as e:
        raise ErroFonte('A biblioteca oracledb não está instalada neste aplicativo.') from e
    if not cfg.usuario:
        raise ErroFonte('Informe o usuário do Oracle.')
    if not cfg.tns_alias.strip() and (not cfg.host or not cfg.servico):
        raise ErroFonte('Informe um alias TNS ou preencha servidor e service name.')
    pasta_tns = _localizar_pasta_tns(cfg) if cfg.tns_alias.strip() else ''
    client_dir = cfg.instant_client.strip().strip('"')
    if client_dir and not (Path(client_dir).expanduser() / 'oci.dll').is_file():
        raise ErroFonte(f'A pasta do Instant Client não existe ou não contém o arquivo oci.dll:\n{cfg.instant_client}\n\nInforme a pasta onde está o oci.dll, ou deixe o campo em branco para usar o modo padrão (Oracle 12.1 ou mais novo).')
    try:
        _init_oracle_client_once(oracledb, client_dir, pasta_tns)
    except Exception as e:
        msg = str(e)
        if 'DPY-3010' in msg:
            msg += '\n\nEste Oracle é antigo (11g ou anterior). Informe a pasta do Oracle Instant Client em "Modo thick".'
        if 'DPI-1072' in msg or 'DPI-1047' in msg or 'DPI-1050' in msg:
            real = _oci_carregada()
            esperado = str(Path(client_dir) / 'oci.dll') if client_dir else '(não selecionada)'
            versao = _versao_arquivo_windows(real if Path(real).is_file() else esperado)
            msg += f'\n\nDiagnóstico Oracle:\nDriver: python-oracledb {getattr(oracledb, '__version__', 'desconhecido')}\nOCI solicitada: {esperado}\nOCI efetivamente carregada: {real}\nVersão da OCI: {versao}\nCompare o caminho e a versão. Se forem iguais e a versão for 19.x, verifique as outras DLLs do Instant Client e o Visual C++ Redistributable x64.'
        raise ErroFonte(f'Não foi possível conectar ao Oracle:\n{msg}') from e
    argumentos = {'user': cfg.usuario, 'password': cfg.senha, 'dsn': cfg.dsn,
                  'tcp_connect_timeout': 30}
    if pasta_tns and not client_dir:
        argumentos['config_dir'] = pasta_tns
    try:
        return oracledb.connect(**argumentos)
    except Exception as exc:
        mensagem = str(exc)
        if cfg.tns_alias.strip() and ('ORA-12154' in mensagem or 'DPY-4027' in mensagem):
            raise ErroFonte(f'Não foi possível localizar o alias TNS "{cfg.tns_alias}". Confira se ele existe no tnsnames.ora desta máquina e se a pasta TNS correta está configurada.\n\n{mensagem}') from exc
        raise

def _consultar(cfg: 'ConfigOracle', limite: 'int | None'):
    con = conectar(cfg)
    try:
        cur = con.cursor()
        cur.arraysize = 1000
        view = _ident(VIEW_ESTOQUE, 'a view')
        cur.execute(f'SELECT * FROM {view} WHERE 1=0')
        disponiveis = [col[0] for col in cur.description]
        sql, usadas = montar_sql(cfg, limite, disponiveis)
        cur.execute(sql)
        registros = cur.fetchall()
        return converter(registros, usadas)
    except ErroFonte:
        raise
    except Exception as e:
        raise ErroFonte(f'Erro ao ler a view {cfg.view}:\n{e}') from e
    finally:
        try:
            con.close()
        except Exception:
            pass

def carregar(cfg: 'ConfigOracle') -> 'list[Produto]':
    return _consultar(cfg, None)

def carregar_validade(cfg: 'ConfigOracle') -> 'list[dict]':
    '''Lê os lotes correspondentes à próxima validade e conserva o saldo da loja.'''
    con = conectar(cfg)
    sql = "\n        SELECT P.COD_PRODUTO, P.DES_PRODUTO, P.DES_UNIDADE_COMPRA,\n               P.COD_BARRA_PRINCIPAL, S.DES_SECAO, G.DES_GRUPO,\n               SG.DES_SUB_GRUPO, PL.COD_LOJA, PL.QTD_EST_ATUAL,\n               PL.VAL_VENDA_MEDIA, PL.QTD_COBERTURA,\n               PL.DTA_PROX_VALIDADE_NF, PL.DTA_ULT_VALIDADE_NF,\n               PL.NUM_ULT_LOTE_NF, V.TIPO_ORIGEM, V.DTA_VALIDADE,\n               V.NUM_LOTE, V.NUM_NF, V.COD_PARCEIRO, V.DES_PARCEIRO,\n               V.NUM_SERIE_NF, V.QTD_TOTAL AS QTD_TOTAL_ENTRADA,\n               V.DTA_ENTRADA\n          FROM TAB_PRODUTO P\n          JOIN TAB_PRODUTO_LOJA PL\n            ON PL.COD_PRODUTO = P.COD_PRODUTO\n          JOIN TAB_SECAO S ON S.COD_SECAO = P.COD_SECAO\n          JOIN TAB_GRUPO G ON G.COD_SECAO = P.COD_SECAO AND G.COD_GRUPO = P.COD_GRUPO\n          JOIN TAB_SUBGRUPO SG ON SG.COD_SECAO = P.COD_SECAO\n                             AND SG.COD_GRUPO = P.COD_GRUPO\n                             AND SG.COD_SUB_GRUPO = P.COD_SUB_GRUPO\n          LEFT JOIN TAB_VALIDADE_NF V\n            ON V.COD_PRODUTO = P.COD_PRODUTO\n           AND V.COD_LOJA = PL.COD_LOJA\n           AND V.FLG_IMINENTE = 'N'\n           AND V.TIPO_ORIGEM < 2\n           AND V.DTA_VALIDADE <> DATE '1899-12-30'\n           AND PL.DTA_PROX_VALIDADE_NF = V.DTA_VALIDADE\n         WHERE PL.QTD_EST_ATUAL <> 0\n         ORDER BY P.COD_SECAO, P.COD_GRUPO, P.COD_SUB_GRUPO,\n                  V.TIPO_ORIGEM, V.NUM_NF, V.NUM_SERIE_NF,\n                  V.COD_PRODUTO, V.DTA_VALIDADE\n    "
    try:
        cur = con.cursor()
        cur.arraysize = 1000
        cur.execute(sql)
        nomes = [col[0].upper() for col in cur.description]
        registros = cur.fetchall()
        return [dict(zip(nomes, row)) for row in registros]
    except Exception as exc:
        raise ErroFonte(f'Não foi possível consultar os lotes de validade (TAB_VALIDADE_NF):\n{exc}') from exc
    finally:
        try:
            con.close()
        except Exception:
            pass

def testar(cfg: 'ConfigOracle') -> 'str':
    prods = _consultar(cfg, 5)
    if not prods:
        return 'Conexão OK, mas a view não retornou nenhuma linha.'
    p = prods[0]
    return f'Conexão OK. Exemplo lido: PLU {p.plu} – {p.desc} (estoque {p.est:g}, venda R$ {p.venda:.2f}).'

def autenticar_solidus(cfg: 'ConfigOracle', usuario: 'str', senha: 'str') -> 'dict':
    '''Valida usuário Solidus na TAB_USUARIO (senha legado ou DES_SENHA_MD5).'''

    con = conectar(cfg)
    try:
        digests = {hashlib.md5(senha.encode('utf-8')).hexdigest().upper(), hashlib.md5(senha.encode('cp1252', errors='replace')).hexdigest().upper()}
        cursor = con.cursor()
        cursor.execute('SELECT COD_USUARIO, DES_NOME, DES_USUARIO, COD_LOJA, FLG_MULT_LOJA FROM TAB_USUARIO WHERE UPPER(TRIM(DES_USUARIO)) = UPPER(:usuario) AND (UPPER(DES_SENHA_MD5) IN (:hash_utf8, :hash_cp1252) OR SENHA = :senha)', {'usuario': usuario.strip(), 'hash_utf8': sorted(digests)[0], 'hash_cp1252': sorted(digests)[-1], 'senha': senha})
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise ErroFonte('Usuário ou senha Solidus inválidos.')
    except ErroFonte:
        raise
    except Exception as exc:
        raise ErroFonte(f'Não foi possível validar o usuário Solidus na TAB_USUARIO:\n{exc}') from exc
    finally:
        con.close()
    return {'cod_usuario': row[0], 'nome': row[1] or row[2], 'usuario': row[2], 'cod_loja': row[3], 'mult_loja': str(row[4]).upper() in ('S', '1', 'Y')}


