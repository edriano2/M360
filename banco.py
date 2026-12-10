'''Persistência em SQLite: conferências, conclusões e parâmetros.'''

from __future__ import annotations
import os
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

def pasta_dados() -> 'Path':
    '''Pasta do usuário (não precisa de permissão de administrador).'''

    base = os.environ.get('ROTINA_DADOS')
    if base:
        p = Path(base)
    else:
        p = Path(os.environ.get('APPDATA') or Path.home()) / 'RotinaEstoque'
    p.mkdir(parents=True, exist_ok=True)
    return p

SCHEMA = "\nCREATE TABLE IF NOT EXISTS config (\n    chave TEXT PRIMARY KEY,\n    valor TEXT NOT NULL\n);\nCREATE TABLE IF NOT EXISTS conclusoes (\n    data TEXT NOT NULL,            -- AAAA-MM-DD\n    regra TEXT NOT NULL,\n    total INTEGER NOT NULL,        -- itens na lista quando concluiu\n    conferidos INTEGER NOT NULL,\n    concluida_em TEXT NOT NULL,\n    PRIMARY KEY (data, regra)\n);\nCREATE TABLE IF NOT EXISTS conferencias (\n    data TEXT NOT NULL,\n    regra TEXT NOT NULL,\n    plu INTEGER NOT NULL,\n    conferido_em TEXT NOT NULL,\n    PRIMARY KEY (data, regra, plu)\n);\nCREATE TABLE IF NOT EXISTS usuarios_acesso (\n    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    usuario TEXT NOT NULL COLLATE NOCASE UNIQUE,\n    email TEXT NOT NULL COLLATE NOCASE,\n    senha_hash TEXT NOT NULL,\n    salt TEXT NOT NULL,\n    perfil TEXT NOT NULL CHECK(perfil IN ('ADMIN','USUARIO')),\n    ativo INTEGER NOT NULL DEFAULT 1,\n    criado_em TEXT NOT NULL\n);\nCREATE TABLE IF NOT EXISTS recuperacao_senha (\n    usuario_id INTEGER PRIMARY KEY REFERENCES usuarios_acesso(id) ON DELETE CASCADE,\n    codigo_hash TEXT NOT NULL,\n    salt TEXT NOT NULL,\n    expira_em TEXT NOT NULL,\n    tentativas INTEGER NOT NULL DEFAULT 0\n);\nCREATE TABLE IF NOT EXISTS admin_offline_cache (\n    usuario TEXT PRIMARY KEY COLLATE NOCASE,\n    usuario_id TEXT NOT NULL,\n    email TEXT NOT NULL,\n    senha_hash TEXT NOT NULL,\n    salt TEXT NOT NULL,\n    validado_em TEXT NOT NULL\n);\n"

def _agora() -> 'str':
    return datetime.now().isoformat(timespec='seconds')

def re_email(valor: 'str') -> 'bool':
    import re
    return bool(re.fullmatch('[^\\s@]+@[^\\s@]+\\.[^\\s@]+', valor))

class Banco:
    def __init__(self, caminho: 'Path | str | None'=None) -> 'None':
        self.caminho = Path(caminho) if caminho else pasta_dados() / 'rotina.db'
        self.auth_store = None
        self.con = sqlite3.connect(self.caminho)
        self.con.executescript(SCHEMA)
        colunas_usuarios = {r[1] for r in self.con.execute('PRAGMA table_info(usuarios_acesso)')}
        if 'mod_financeiro' not in colunas_usuarios:
            self.con.execute('ALTER TABLE usuarios_acesso ADD COLUMN mod_financeiro INTEGER NOT NULL DEFAULT 1')
        self.con.execute('PRAGMA foreign_keys=ON')
        self.con.commit()
        self._garantir_admin_principal()

    def _garantir_admin_principal(self) -> 'None':
        '''Marca o primeiro administrador como conta protegida contra exclusão acidental.'''

        if self.texto('admin_principal_id'):
            return
        row = self.con.execute("SELECT id FROM usuarios_acesso WHERE perfil='ADMIN' ORDER BY id LIMIT 1").fetchone()
        if row:
            self.set_texto('admin_principal_id', str(row[0]))

    @staticmethod
    def _hash_senha(senha: 'str', salt: 'bytes | None'=None) -> 'tuple[str, str]':
        salt = salt or secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac('sha256', senha.encode(), salt, 260000)
        return digest.hex(), salt.hex()

    def total_usuarios(self) -> 'int':
        if self.auth_store:
            return self.auth_store.total_usuarios()
        return self.con.execute('SELECT COUNT(*) FROM usuarios_acesso').fetchone()[0]

    def usuarios_para_migracao(self):
        '''Entrega hashes locais para migração inicial; senhas em texto nunca são lidas.'''

        rows = self.con.execute('SELECT id,usuario,email,senha_hash,salt,perfil,ativo,criado_em FROM usuarios_acesso ORDER BY id').fetchall()
        return rows, self.texto('admin_principal_id')

    def criar_usuario(self, usuario: 'str', email: 'str', senha: 'str', perfil: 'str'='USUARIO', mod_financeiro: 'bool'=True, permissoes=None) -> 'None':
        if self.auth_store:
            return self.auth_store.criar_usuario(usuario, email, senha, perfil, mod_financeiro, permissoes=permissoes)
        usuario, email = usuario.strip(), email.strip().lower()
        if not usuario or not re_email(email):
            raise ValueError('Informe um usuário e um e-mail válido.')
        if not senha.isdigit() or not 6 <= len(senha) <= 12:
            raise ValueError('A senha deve ter de 6 a 12 números.')
        senha_hash, salt = self._hash_senha(senha)
        with self.con:
            self.con.execute('INSERT INTO usuarios_acesso(usuario,email,senha_hash,salt,perfil,mod_financeiro,criado_em) VALUES(?,?,?,?,?,?,?)', (usuario, email, senha_hash, salt, perfil, int(mod_financeiro or perfil == 'ADMIN'), _agora()))
            uid = self.con.execute('SELECT last_insert_rowid()').fetchone()[0]
        if perfil == 'ADMIN':
            if not self.texto('admin_principal_id'):
                self.set_texto('admin_principal_id', str(uid))

    def autenticar_local(self, usuario: 'str', senha: 'str'):
        if self.auth_store:
            return self.auth_store.autenticar_local(usuario, senha)
        row = self.con.execute('SELECT id,usuario,email,senha_hash,salt,perfil,ativo,mod_financeiro FROM usuarios_acesso WHERE usuario=?', (usuario.strip(),)).fetchone()
        if not row or not row[6]:
            return
        atual, _ = self._hash_senha(senha, bytes.fromhex(row[4]))
        if hmac.compare_digest(atual, row[3]):
            return {'id': row[0], 'usuario': row[1], 'email': row[2], 'perfil': row[5], 'mod_financeiro': bool(row[7])}

    def cachear_admin_offline(self, dados: 'dict', senha: 'str') -> 'None':
        '''Guarda um verificador local de Admin por 7 dias, sem armazenar a senha.'''

        if dados.get('perfil') != 'ADMIN' or not senha or not dados.get('usuario') or dados.get('offline'):
            return
        digest, salt = self._hash_senha(senha)
        with self.con:
            self.con.execute('INSERT INTO admin_offline_cache(usuario,usuario_id,email,senha_hash,salt,validado_em) VALUES(?,?,?,?,?,?) ON CONFLICT(usuario) DO UPDATE SET usuario_id=excluded.usuario_id,email=excluded.email,senha_hash=excluded.senha_hash,salt=excluded.salt,validado_em=excluded.validado_em', (dados['usuario'].strip().upper(), str(dados.get('id', '')), str(dados.get('email', '')), digest, salt, _agora()))

    def autenticar_admin_offline(self, usuario: 'str', senha: 'str'):
        registro = self.con.execute('SELECT usuario,usuario_id,email,senha_hash,salt,validado_em FROM admin_offline_cache WHERE usuario=?', (usuario.strip().upper(),)).fetchone()
        if not registro:
            return
        atualizado = datetime.fromisoformat(registro[5])
        idade = datetime.now() - atualizado
        if not idade < timedelta(minutes=-5):
            if idade > timedelta(days=7):
                with self.con:
                    self.con.execute('DELETE FROM admin_offline_cache WHERE usuario=?', (registro[0],))
                return
        atual, _ = self._hash_senha(senha, bytes.fromhex(registro[4]))
        if not hmac.compare_digest(atual, registro[3]):
            return
        try:
            uid = int(registro[1])
        except (TypeError, ValueError):
            uid = registro[1]
        return {'id': uid, 'usuario': registro[0], 'email': registro[2], 'perfil': 'ADMIN', 'offline': True}

    def limpar_cache_admin_offline(self, usuario: 'str') -> 'None':
        with self.con:
            self.con.execute('DELETE FROM admin_offline_cache WHERE usuario=?', (usuario.strip().upper(),))

    def usuarios(self):
        if self.auth_store:
            return self.auth_store.usuarios()
        return self.con.execute('SELECT id,usuario,email,perfil,ativo,criado_em,mod_financeiro FROM usuarios_acesso ORDER BY usuario COLLATE NOCASE').fetchall()

    def atualizar_usuario(self, uid: 'int', *, email: 'str | None'=None, perfil: 'str | None'=None, ativo: 'int | None'=None, senha: 'str | None'=None, mod_financeiro: 'bool | None'=None, permissoes=None) -> 'None':
        if self.auth_store:
            row = next((r for r in self.auth_store.usuarios() if r[0] == uid), None)
            result = self.auth_store.atualizar_usuario(uid, email=email, perfil=perfil, ativo=ativo, senha=senha, mod_financeiro=mod_financeiro, permissoes=permissoes)
            if row and row[3] == 'ADMIN' and (senha is not None or ativo == 0 or perfil not in (None, 'ADMIN')):
                self.limpar_cache_admin_offline(row[1])
            return result
        row = self.con.execute('SELECT perfil,ativo FROM usuarios_acesso WHERE id=?', (uid,)).fetchone()
        if not row:
            raise ValueError('Usuário não encontrado.')
        principal = str(uid) == self.texto('admin_principal_id')
        if principal and perfil is not None and perfil != 'ADMIN':
            raise ValueError('O administrador principal não pode perder o perfil Administrador.')
        if principal and ativo == 0:
            raise ValueError('O administrador principal não pode ser inativado.')
        virara_admin = row[0] == 'ADMIN' and (perfil and perfil != 'ADMIN' or ativo == 0)
        if virara_admin and self.con.execute("SELECT COUNT(*) FROM usuarios_acesso WHERE perfil='ADMIN' AND ativo=1").fetchone()[0] <= 1:
            raise ValueError('Não é possível remover ou desativar o último administrador.')
        campos, valores = [], []
        for campo, valor in ('email', email), ('perfil', perfil), ('ativo', ativo), ('mod_financeiro', None if mod_financeiro is None else int(mod_financeiro or perfil == 'ADMIN')):
            if valor is not None:
                campos.append(f'{campo}=?')
                valores.append(valor)
        if senha is not None:
            if not senha.isdigit() or not 6 <= len(senha) <= 12:
                raise ValueError('A senha deve ter de 6 a 12 números.')
            digest, salt = self._hash_senha(senha)
            campos.extend(('senha_hash=?', 'salt=?'))
            valores.extend((digest, salt))
        if campos:
            with self.con:
                self.con.execute(f'UPDATE usuarios_acesso SET {','.join(campos)} WHERE id=?', (*valores, uid))
            if row[0] == 'ADMIN':
                if senha is not None or ativo == 0 or perfil not in (None, 'ADMIN'):
                    nome = self.con.execute('SELECT usuario FROM usuarios_acesso WHERE id=?', (uid,)).fetchone()
                    if nome:
                        self.limpar_cache_admin_offline(nome[0])

    def excluir_usuario(self, uid: 'int') -> 'None':
        if self.auth_store:
            return self.auth_store.excluir_usuario(uid)
        row = self.con.execute('SELECT perfil FROM usuarios_acesso WHERE id=?', (uid,)).fetchone()
        if str(uid) == self.texto('admin_principal_id'):
            raise ValueError('O administrador principal não pode ser excluído.')
        if row and row[0] == 'ADMIN':
            raise ValueError('Contas Administrador não podem ser excluídas.')
        with self.con:
            self.con.execute('DELETE FROM usuarios_acesso WHERE id=?', (uid,))

    def criar_codigo_recuperacao(self, usuario: 'str', email: 'str', codigo: 'str') -> 'bool':
        if self.auth_store:
            return self.auth_store.criar_codigo_recuperacao(usuario, email, codigo)
        row = self.con.execute('SELECT id,email FROM usuarios_acesso WHERE usuario=? AND ativo=1', (usuario.strip(),)).fetchone()
        if not row or not hmac.compare_digest(row[1].lower(), email.strip().lower()):
            return False
        salt = secrets.token_bytes(16)
        digest, _ = self._hash_senha(codigo, salt)
        from datetime import timedelta
        expira = (datetime.now() + timedelta(minutes=10)).isoformat(timespec='seconds')
        with self.con:
            self.con.execute('INSERT OR REPLACE INTO recuperacao_senha VALUES(?,?,?,?,0)', (row[0], digest, salt.hex(), expira))
        return True

    def trocar_senha_com_codigo(self, usuario: 'str', codigo: 'str', senha: 'str') -> 'bool':
        if self.auth_store:
            atualizada = self.auth_store.trocar_senha_com_codigo(usuario, codigo, senha)
            if atualizada:
                self.limpar_cache_admin_offline(usuario)
            return atualizada
        row = self.con.execute('SELECT u.id,r.codigo_hash,r.salt,r.expira_em,r.tentativas FROM usuarios_acesso u JOIN recuperacao_senha r ON r.usuario_id=u.id WHERE u.usuario=? AND u.ativo=1', (usuario.strip(),)).fetchone()
        if not row:
            return False
        if row[4] >= 5:
            with self.con:
                self.con.execute('DELETE FROM recuperacao_senha WHERE usuario_id=?', (row[0],))
            return False
        atual, _ = self._hash_senha(codigo, bytes.fromhex(row[2]))
        if not hmac.compare_digest(atual, row[1]) or datetime.fromisoformat(row[3]) < datetime.now():
            with self.con:
                self.con.execute('UPDATE recuperacao_senha SET tentativas=tentativas+1 WHERE usuario_id=?', (row[0],))
            return False
        if senha.isdigit():
            if 6 <= len(senha):
                if not len(senha) <= 12:
                    raise ValueError('A senha deve ter de 6 a 12 números.')
        raise ValueError('A senha deve ter de 6 a 12 números.')
        digest, salt = self._hash_senha(senha)
        with self.con:
            self.con.execute('UPDATE usuarios_acesso SET senha_hash=?,salt=? WHERE id=?', (digest, salt, row[0]))
            self.con.execute('DELETE FROM recuperacao_senha WHERE usuario_id=?', (row[0],))
        nome = self.con.execute('SELECT usuario FROM usuarios_acesso WHERE id=?', (row[0],)).fetchone()
        if nome:
            self.limpar_cache_admin_offline(nome[0])
        return True

    def texto(self, chave: 'str', padrao: 'str'='') -> 'str':
        r = self.con.execute('SELECT valor FROM config WHERE chave=?', (chave,)).fetchone()
        if r:
            return r[0]
        return padrao

    def set_texto(self, chave: 'str', valor: 'str') -> 'None':
        with self.con:
            self.con.execute('INSERT INTO config(chave, valor) VALUES(?, ?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor', (chave, str(valor)))

    def param(self, chave: 'str', padrao: 'float') -> 'float':
        return float(self.texto(chave, str(padrao)))

    def set_param(self, chave: 'str', valor: 'float') -> 'None':
        self.set_texto(chave, str(valor))

    def conferidos(self, data, regra: 'str') -> 'set[int]':
        rows = self.con.execute('SELECT plu FROM conferencias WHERE data=? AND regra=?', (str(data), regra)).fetchall()
        return {r[0] for r in rows}

    def alternar_conferido(self, data, regra: 'str', plu: 'int') -> 'None':
        with self.con:
            apagou = self.con.execute('DELETE FROM conferencias WHERE data=? AND regra=? AND plu=?', (str(data), regra, plu)).rowcount
            if not apagou:
                self.con.execute('INSERT INTO conferencias VALUES(?, ?, ?, ?)', (str(data), regra, plu, _agora()))

    def concluida(self, data, regra: 'str') -> 'bool':
        return self.con.execute('SELECT 1 FROM conclusoes WHERE data=? AND regra=?', (str(data), regra)).fetchone() is not None

    def concluir(self, data, regra: 'str', total: 'int', conferidos: 'int') -> 'None':
        with self.con:
            self.con.execute('INSERT OR REPLACE INTO conclusoes VALUES(?, ?, ?, ?, ?)', (str(data), regra, total, conferidos, _agora()))

    def desfazer(self, data, regra: 'str') -> 'None':
        with self.con:
            self.con.execute('DELETE FROM conclusoes WHERE data=? AND regra=?', (str(data), regra))

    def historico(self, limite: 'int'=200) -> 'list[tuple]':
        return self.con.execute('SELECT data, regra, total, conferidos, concluida_em FROM conclusoes ORDER BY concluida_em DESC LIMIT ?', (limite,)).fetchall()


