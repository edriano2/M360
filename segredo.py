'''Guarda a senha do Oracle protegida pelo Windows (DPAPI): só o mesmo usuário, neste computador, consegue ler.'''

from __future__ import annotations
import base64
import sys

def disponivel() -> 'bool':
    return sys.platform == 'win32'

if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes
    class _Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    _crypt32, _kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    def _entrada(dados: 'bytes'):
        buf = ctypes.create_string_buffer(dados, len(dados))
        return _Blob(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    def _converter(dados: 'bytes', proteger: 'bool') -> 'bytes':
        ent, _manter = _entrada(dados)
        saida = _Blob()
        if proteger:
            ok = _crypt32.CryptProtectData(ctypes.byref(ent), 'RotinaEstoque', None, None, None, 0, ctypes.byref(saida))
        else:
            ok = _crypt32.CryptUnprotectData(ctypes.byref(ent), None, None, None, None, 0, ctypes.byref(saida))
        if not ok:
            raise OSError('DPAPI falhou')
        try:
            return ctypes.string_at(saida.pbData, saida.cbData)
        finally:
            _kernel32.LocalFree(ctypes.cast(saida.pbData, ctypes.c_void_p))

def proteger(texto: 'str') -> 'str':
    return base64.b64encode(_converter(texto.encode('utf-8'), True)).decode()

def revelar(protegido: 'str') -> 'str':
    return _converter(base64.b64decode(protegido), False).decode('utf-8')

