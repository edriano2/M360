'''Contas compartilhadas do aplicativo, armazenadas no Oracle Solidus.'''

from __future__ import annotations
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from banco import re_email
from oracle import ErroFonte, conectar
T_USUARIOS = 'TI360_ROTINA_USUARIOS'
T_RECUPERACAO = 'TI360_ROTINA_RECUPERACAO'
S_USUARIOS = 'TI360_ROTINA_USUARIOS_SEQ'

def _validar_senha(senha: str) -> None:
    if not senha.isdigit() or not 6 <= len(senha) <= 12:
        raise ValueError('A senha deve ter de 6 a 12 números.')

def _codigo_erro(exc) -> 'int | None':
    try:
        return int(exc.args[0].code)
    except (AttributeError, IndexError, TypeError, ValueError):
        return

class OracleAccounts:
    '''Implementa a interface de contas de Banco usando tabelas Oracle centrais.'''

    def __init__(self, cfg):
        self.cfg = cfg

    @staticmethod
    def _hash_senha(senha: 'str', salt: 'bytes | None'=None) -> 'tuple[str, str]':
        salt = salt or secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac('sha256', senha.encode('utf-8'), salt, 260000)
        return digest.hex(), salt.hex()

    @staticmethod
    def _ddl(cur, sql: 'str') -> 'None':
        try:
            cur.execute(sql)
            return
        except Exception as exc:
            if _codigo_erro(exc) != 955:
                raise

    def assegurar_estrutura(self) -> 'None':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            self._ddl(cur, f"\n                CREATE TABLE {T_USUARIOS} (\n                    ID NUMBER(12) NOT NULL,\n                    USUARIO VARCHAR2(80) NOT NULL,\n                    EMAIL VARCHAR2(254) NOT NULL,\n                    SENHA_HASH VARCHAR2(64) NOT NULL,\n                    SALT VARCHAR2(32) NOT NULL,\n                    PERFIL VARCHAR2(10) NOT NULL,\n                    ATIVO NUMBER(1) DEFAULT 1 NOT NULL,\n                    CRIADO_EM TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,\n                    ADMIN_PRINCIPAL NUMBER(1) DEFAULT 0 NOT NULL,\n                    CONSTRAINT PK_TI360_ROT_USUARIOS PRIMARY KEY (ID),\n                    CONSTRAINT UK_TI360_ROT_USUARIO UNIQUE (USUARIO),\n                    CONSTRAINT CK_TI360_ROT_PERFIL CHECK (PERFIL IN ('ADMIN','USUARIO')),\n                    CONSTRAINT CK_TI360_ROT_ATIVO CHECK (ATIVO IN (0,1)),\n                    CONSTRAINT CK_TI360_ROT_PRINC CHECK (ADMIN_PRINCIPAL IN (0,1))\n                )\n            ")
            self._ddl(cur, f'CREATE SEQUENCE {S_USUARIOS} START WITH 1 INCREMENT BY 1 NOCACHE')
            self._ddl(cur, f'\n                CREATE TABLE {T_RECUPERACAO} (\n                    USUARIO_ID NUMBER(12) NOT NULL,\n                    CODIGO_HASH VARCHAR2(64) NOT NULL,\n                    SALT VARCHAR2(32) NOT NULL,\n                    EXPIRA_EM TIMESTAMP NOT NULL,\n                    TENTATIVAS NUMBER(2) DEFAULT 0 NOT NULL,\n                    CONSTRAINT PK_TI360_ROT_RECUP PRIMARY KEY (USUARIO_ID),\n                    CONSTRAINT FK_TI360_ROT_RECUP_USR FOREIGN KEY (USUARIO_ID)\n                        REFERENCES {T_USUARIOS}(ID) ON DELETE CASCADE\n                )\n            ')
            cur.execute(f'SELECT ID FROM {T_USUARIOS} WHERE 1=0')
            cur.execute(f'SELECT USUARIO_ID FROM {T_RECUPERACAO} WHERE 1=0')
            cur.close()
        except Exception as exc:
            raise ErroFonte('Não foi possível preparar as tabelas centrais de acesso no Oracle. A conta Oracle precisa de CREATE TABLE, CREATE SEQUENCE e quota no schema. Se não tiver essas permissões, o DBA deve executar sql\\criar_tabelas_acesso_oracle.sql.\n\n' + str(exc)) from exc
        finally:
            conn.close()

    def total_usuarios(self) -> 'int':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT COUNT(*) FROM {T_USUARIOS}')
        finally:
            conn.close()
        return int(cur.fetchone()[0])

    def importar_sqlite(self, usuarios: 'list[tuple]', admin_principal_id: 'str') -> 'int':
        '''Migra hashes existentes sem precisar conhecer nem retransmitir senhas.'''

        if not usuarios:
            return 0
        conn = conectar(self.cfg)
        copiados = 0
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT COUNT(*) FROM {T_USUARIOS}')
            if cur.fetchone()[0]:
                conn.close()
                return 0
        finally:
            conn.close()
        try:
            for uid, usuario, email, senha_hash, salt, perfil, ativo, criado_em in usuarios:
                cur.execute(f'SELECT {S_USUARIOS}.NEXTVAL FROM DUAL')
                novo_id = int(cur.fetchone()[0])
                principal = 1 if str(uid) == str(admin_principal_id) else 0
                try:
                    cur.execute(f'INSERT INTO {T_USUARIOS} (ID,USUARIO,EMAIL,SENHA_HASH,SALT,PERFIL,ATIVO,CRIADO_EM,ADMIN_PRINCIPAL) VALUES (:id,:usuario,:email,:p_digest,:salt,:perfil,:ativo,:criado,:principal)', {'id': novo_id, 'usuario': usuario.strip().upper(), 'email': email.strip().lower(), 'p_digest': senha_hash, 'salt': salt, 'perfil': perfil, 'ativo': int(ativo), 'criado': datetime.fromisoformat(criado_em), 'principal': principal})
                    copiados += 1
                except Exception as exc:
                    if _codigo_erro(exc) != 1:
                        raise
                    continue
            conn.commit()
            cur.execute(f'SELECT COUNT(*) FROM {T_USUARIOS} WHERE ADMIN_PRINCIPAL=1')
            if not cur.fetchone()[0]:
                cur.execute(f"UPDATE {T_USUARIOS} SET ADMIN_PRINCIPAL=1\n                               WHERE ID=(SELECT ID FROM (SELECT ID FROM {T_USUARIOS}\n                               WHERE PERFIL='ADMIN' ORDER BY ID) WHERE ROWNUM=1)")
                conn.commit()
            cur.close()
        finally:
            conn.close()
        return copiados

    def criar_usuario(self, usuario: 'str', email: 'str', senha: 'str', perfil: 'str'='USUARIO') -> 'None':
        usuario, email, perfil = usuario.strip().upper(), email.strip().lower(), perfil.upper()
        if not usuario or len(usuario) > 80 or not re_email(email):
            raise ValueError('Informe um usuário (até 80 caracteres) e um e-mail válido.')
        _validar_senha(senha)
        if perfil not in ('ADMIN', 'USUARIO'):
            raise ValueError('Perfil inválido.')
        senha_hash, salt = self._hash_senha(senha)
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT {S_USUARIOS}.NEXTVAL FROM DUAL')
            uid = int(cur.fetchone()[0])
            cur.execute(f'SELECT COUNT(*) FROM {T_USUARIOS}')
            principal = int(cur.fetchone()[0] == 0 and perfil == 'ADMIN')
            cur.execute(f'INSERT INTO {T_USUARIOS} (ID,USUARIO,EMAIL,SENHA_HASH,SALT,PERFIL,ATIVO,CRIADO_EM,ADMIN_PRINCIPAL) VALUES (:id,:usuario,:email,:p_digest,:salt,:perfil,1,SYSTIMESTAMP,:principal)', {'id': uid, 'usuario': usuario, 'email': email, 'p_digest': senha_hash, 'salt': salt, 'perfil': perfil, 'principal': principal})
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if _codigo_erro(exc) == 1:
                raise ValueError('Já existe uma conta com esse usuário.') from exc
            raise
        finally:
            conn.close()

    def autenticar_local(self, usuario: 'str', senha: 'str'):
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT ID,USUARIO,EMAIL,SENHA_HASH,SALT,PERFIL,ATIVO FROM {T_USUARIOS} WHERE USUARIO=:usuario', {'usuario': usuario.strip().upper()})
            row = cur.fetchone()
        finally:
            conn.close()
        if not row or not row[6]:
            return
        atual, _ = self._hash_senha(senha, bytes.fromhex(row[4]))
        if hmac.compare_digest(atual, row[3]):
            return {'id': int(row[0]), 'usuario': row[1], 'email': row[2], 'perfil': row[5]}

    def usuarios(self):
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT ID,USUARIO,EMAIL,PERFIL,ATIVO,CRIADO_EM FROM {T_USUARIOS} ORDER BY USUARIO')
        finally:
            conn.close()
        return cur.fetchall()

    def atualizar_usuario(self, uid: 'int', *, email: 'str | None'=None, perfil: 'str | None'=None, ativo: 'int | None'=None, senha: 'str | None'=None) -> 'None':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT PERFIL,ATIVO,ADMIN_PRINCIPAL FROM {T_USUARIOS} WHERE ID=:id', {'id': uid})
            row = cur.fetchone()
            if not row:
                raise ValueError('Usuário não encontrado.')
            if row[2] and perfil is not None and perfil != 'ADMIN':
                raise ValueError('O administrador principal não pode perder o perfil Administrador.')
            if row[2] and ativo == 0:
                raise ValueError('O administrador principal não pode ser inativado.')
            remove_admin = row[0] == 'ADMIN' and (perfil and perfil != 'ADMIN' or ativo == 0)
            if remove_admin:
                cur.execute(f"SELECT COUNT(*) FROM {T_USUARIOS} WHERE PERFIL='ADMIN' AND ATIVO=1")
                if cur.fetchone()[0] <= 1:
                    raise ValueError('Não é possível remover ou desativar o último administrador.')
            sets, params = [], {'id': uid}
            if email is not None:
                if not re_email(email.strip()):
                    raise ValueError('Informe um e-mail válido.')
                sets.append('EMAIL=:email')
                params['email'] = email.strip().lower()
            if perfil is not None:
                if perfil not in ('ADMIN', 'USUARIO'):
                    raise ValueError('Perfil inválido.')
                sets.append('PERFIL=:perfil')
                params['perfil'] = perfil
            if ativo is not None:
                sets.append('ATIVO=:ativo')
                params['ativo'] = int(ativo)
            if senha is not None:
                _validar_senha(senha)
                digest, salt = self._hash_senha(senha)
                sets.extend(('SENHA_HASH=:p_digest', 'SALT=:salt'))
                params.update(p_digest=digest, salt=salt)
            if sets:
                cur.execute(f'UPDATE {T_USUARIOS} SET {','.join(sets)} WHERE ID=:id', params)
                conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def excluir_usuario(self, uid: 'int') -> 'None':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT PERFIL,ADMIN_PRINCIPAL FROM {T_USUARIOS} WHERE ID=:id', {'id': uid})
            row = cur.fetchone()
            if not row:
                conn.close()
                return
            if row[1]:
                raise ValueError('O administrador principal não pode ser excluído.')
            if row[0] == 'ADMIN':
                raise ValueError('Contas Administrador não podem ser excluídas.')
            cur.execute(f'DELETE FROM {T_USUARIOS} WHERE ID=:id', {'id': uid})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def criar_codigo_recuperacao(self, usuario: 'str', email: 'str', codigo: 'str') -> 'bool':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT ID,EMAIL FROM {T_USUARIOS} WHERE USUARIO=:usuario AND ATIVO=1', {'usuario': usuario.strip().upper()})
            row = cur.fetchone()
            if not row or not hmac.compare_digest(row[1].strip().lower(), email.strip().lower()):
                conn.close()
                return False
        finally:
            conn.close()
        salt = secrets.token_bytes(16)
        digest, _ = self._hash_senha(codigo, salt)
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f"MERGE INTO {T_RECUPERACAO} R USING (SELECT :p_user_id USUARIO_ID FROM DUAL) S ON (R.USUARIO_ID=S.USUARIO_ID) WHEN MATCHED THEN UPDATE SET R.CODIGO_HASH=:p_digest,R.SALT=:salt, R.EXPIRA_EM=SYSTIMESTAMP + INTERVAL '10' MINUTE,R.TENTATIVAS=0 WHEN NOT MATCHED THEN INSERT (USUARIO_ID,CODIGO_HASH,SALT,EXPIRA_EM,TENTATIVAS) VALUES (:p_user_id,:p_digest,:salt,SYSTIMESTAMP + INTERVAL '10' MINUTE,0)", {'p_user_id': int(row[0]), 'p_digest': digest, 'salt': salt.hex()})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return True

    def trocar_senha_autenticada(self, usuario: str, senha_atual: str, senha_nova: str) -> bool:
        account = self.autenticar_local(usuario, senha_atual)
        if not account:
            return False
        _validar_senha(senha_nova)
        digest, salt = self._hash_senha(senha_nova)
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'UPDATE {T_USUARIOS} SET SENHA_HASH=:digest,SALT=:salt WHERE ID=:id AND ATIVO=1', {'digest': digest, 'salt': salt, 'id': account['id']})
            conn.commit()
            return cur.rowcount == 1
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def trocar_senha_com_codigo(self, usuario: 'str', codigo: 'str', senha: 'str') -> 'bool':
        conn = conectar(self.cfg)
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT U.ID,R.CODIGO_HASH,R.SALT,R.TENTATIVAS, CASE WHEN R.EXPIRA_EM < SYSTIMESTAMP THEN 1 ELSE 0 END FROM {T_USUARIOS} U JOIN {T_RECUPERACAO} R ON R.USUARIO_ID=U.ID WHERE U.USUARIO=:usuario AND U.ATIVO=1', {'usuario': usuario.strip().upper()})
            row = cur.fetchone()
            if not row:
                return False
            if row[3] >= 5:
                cur.execute(f'DELETE FROM {T_RECUPERACAO} WHERE USUARIO_ID=:id', {'id': int(row[0])})
                conn.commit()
                return False
            atual, _ = self._hash_senha(codigo, bytes.fromhex(row[2]))
            if row[4] or not hmac.compare_digest(atual, row[1]):
                cur.execute(f'UPDATE {T_RECUPERACAO} SET TENTATIVAS=TENTATIVAS+1 WHERE USUARIO_ID=:id', {'id': int(row[0])})
                conn.commit()
                return False
            _validar_senha(senha)
            digest, salt = self._hash_senha(senha)
            cur.execute(f'UPDATE {T_USUARIOS} SET SENHA_HASH=:p_digest,SALT=:salt WHERE ID=:id', {'p_digest': digest, 'salt': salt, 'id': int(row[0])})
            cur.execute(f'DELETE FROM {T_RECUPERACAO} WHERE USUARIO_ID=:id', {'id': int(row[0])})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return True


