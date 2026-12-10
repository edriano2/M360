'''Envio SMTP para códigos de recuperação de acesso.'''

from __future__ import annotations
import smtplib
import ssl
from email.message import EmailMessage
from segredo import proteger, revelar
KEYS = ('smtp_host', 'smtp_port', 'smtp_usuario', 'smtp_senha_dpapi', 'smtp_remetente', 'smtp_tls')

def carregar(db):
    protegido = db.texto('smtp_senha_dpapi', '')
    senha = revelar(protegido) if protegido else ''
    port = int(db.texto('smtp_port', '587') or '587')
    mode = db.texto('smtp_modo', 'ssl' if port == 465 else 'starttls' if db.texto('smtp_tls', '1') == '1' else 'none')
    return {'host': db.texto('smtp_host', ''), 'port': port, 'usuario': db.texto('smtp_usuario', ''), 'senha': senha, 'remetente': db.texto('smtp_remetente', ''), 'tls': mode == 'starttls', 'mode': mode}

def salvar(db, cfg):
    for key, value in ('smtp_host', cfg['host']), ('smtp_port', cfg['port']), ('smtp_usuario', cfg['usuario']), ('smtp_remetente', cfg['remetente']), ('smtp_modo', cfg.get('mode', 'starttls' if cfg.get('tls') else 'none')), ('smtp_tls', '1' if cfg.get('mode', 'starttls' if cfg.get('tls') else 'none') == 'starttls' else '0'):
        db.set_texto(key, str(value))
    if cfg['senha']:
        db.set_texto('smtp_senha_dpapi', proteger(cfg['senha']))

def enviar(db, destinatario: 'str', assunto: 'str', corpo: 'str'):
    cfg = carregar(db)
    if not cfg['host'] or not cfg['remetente']:
        raise ValueError('Configure o servidor SMTP e o e-mail remetente na Administração.')
    msg = EmailMessage()
    msg['Subject'], msg['From'], msg['To'] = assunto, cfg['remetente'], destinatario
    msg.set_content(corpo)
    context = ssl.create_default_context()
    try:
        if cfg['mode'] == 'ssl':
            with smtplib.SMTP_SSL(cfg['host'], cfg['port'], context=context, timeout=30) as smtp:
                if cfg['usuario']:
                    smtp.login(cfg['usuario'], cfg['senha'])
                smtp.send_message(msg)
            return
        if cfg['mode'] == 'starttls':
            with smtplib.SMTP(cfg['host'], cfg['port'], timeout=30) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                if cfg['usuario']:
                    smtp.login(cfg['usuario'], cfg['senha'])
                smtp.send_message(msg)
            return
        raise ValueError('Escolha STARTTLS (porta 587) ou SSL/TLS (porta 465) para enviar e-mail com segurança.')
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError('O servidor recusou as credenciais. Para Gmail, ative a verificação em duas etapas e use uma Senha de app de 16 caracteres, não a senha normal da conta.') from exc
    except (smtplib.SMTPServerDisconnected, ConnectionResetError, ConnectionAbortedError, ConnectionRefusedError, TimeoutError) as exc:
        raise RuntimeError(f'O servidor encerrou a conexão SMTP ({cfg['host']}:{cfg['port']}). Se a porta 587 falhar, tente SSL/TLS na porta 465. Se persistir, verifique se o firewall/rede permite saída SMTP.') from exc
    except ssl.SSLError as exc:
        raise RuntimeError('Falha ao negociar TLS com o servidor. Confira se a segurança selecionada corresponde à porta: STARTTLS/587 ou SSL/TLS/465.') from exc
    except OSError as exc:
        raise RuntimeError(f'Não foi possível alcançar o servidor SMTP {cfg['host']}:{cfg['port']}. Verifique internet, DNS e bloqueio de SMTP pela rede/firewall.') from exc

