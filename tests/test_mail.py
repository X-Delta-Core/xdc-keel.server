"""E-mail automático: MIME, injeção de cabeçalhos, DKIM, fila (idempotência, limites, tentativas, supressão), API pública, verificador de DNS
e um teste de ponta a ponta contra um servidor SMTP local."""
import base64
import os
import re
import time
import unittest
from unittest.mock import patch

os.environ['XDC_DISABLE_MAIL_WORKER'] = '1'      # os testes chamam mailqueue.process_due() à mão, sem um trabalhador a concorrer

try:
    from test_panel import shared_session  # unittest discover -s tests
    from mailsink import Sink
except ImportError:  # python -m unittest tests.test_mail
    from tests.test_panel import shared_session
    from tests.mailsink import Sink
from fastapi.testclient import TestClient

from server import app as module, cfmanage, mail, mailcheck, mailcore, mailqueue, store, vault
from server.mailcore import MailError

try:
    import dkim
except ImportError:  # pip install -r requirements-dev.txt
    dkim = None

PASSWORD = 'demo-password-9f3a'


def reset_mail():
    mailqueue.ensure_schema()
    for table in ('mail_messages', 'mail_keys', 'mail_suppressions'):
        store.execute(f'DELETE FROM {table}')
    store.execute("DELETE FROM settings WHERE key LIKE 'mail:%'")
    mailqueue._windows.clear()
    mailqueue._failures.clear()
    mailqueue._remote['at'] = 0


def request(**changes):
    return {'to': ['ana@example.org'], 'subject': 'Confirma o teu e-mail', 'text': 'Olá Ana', 'html': '<p>Olá <b>Ana</b></p>', **changes}


KEY = {'id': 'mk_test', 'name': 'teste', 'from_addresses': [], 'rate_per_min': 30, 'ips': [], 'manage_suppressions': False}


class MimeTests(unittest.TestCase):
    def build(self, **changes):
        payload = {**mailcore.normalize_request(request(**changes), 512 * 1024), 'message_id': None}
        return mailcore.build_message(payload, 'operations@xdeltacore.com', 'X Delta Core')

    def test_message_is_multipart_alternative_utf8_with_required_headers(self):
        msg = self.build(subject='Verificação da conta — Olá ção', text='Olá, João! ✓', html='<p>Olá, João! ✓</p>')
        self.assertEqual(msg.get_content_type(), 'multipart/alternative')
        self.assertEqual([p.get_content_type() for p in msg.iter_parts()], ['text/plain', 'text/html'])
        self.assertEqual(msg['Auto-Submitted'], 'auto-generated')
        self.assertRegex(msg['Message-ID'], r'^<[0-9a-f]+\.[0-9a-f]{20}@xdeltacore\.com>$')
        self.assertTrue(msg['Date'])
        self.assertEqual(msg['Subject'], 'Verificação da conta — Olá ção')
        raw = msg.as_bytes()
        raw.decode('ascii')                                         # 7 bits: assunto codificado e corpos em quoted-printable
        parsed = mailcore.parse_raw(raw)
        self.assertEqual(parsed.get_body(('plain',)).get_content().strip(), 'Olá, João! ✓')
        self.assertIn('✓', parsed.get_body(('html',)).get_content())
        self.assertEqual(parsed['From'], 'X Delta Core <operations@xdeltacore.com>')

    def test_reply_to_and_notification_headers(self):
        msg = self.build(category='notification', reply_to='suporte@xdeltacore.com', headers={'List-Unsubscribe': '<https://xdeltacore.com/u/abc>'})
        self.assertEqual(msg['Reply-To'], 'suporte@xdeltacore.com')
        self.assertEqual(msg['List-Unsubscribe'], '<https://xdeltacore.com/u/abc>')
        self.assertEqual(msg['List-Unsubscribe-Post'], 'List-Unsubscribe=One-Click')
        mailto = self.build(category='notification', headers={'List-Unsubscribe': '<mailto:stop@xdeltacore.com>'})
        self.assertIsNone(mailto['List-Unsubscribe-Post'])           # o clique único exige https

    def test_notification_requires_list_unsubscribe(self):
        with self.assertRaises(MailError) as caught:
            mailcore.normalize_request(request(category='notification'), 10 ** 6)
        self.assertEqual((caught.exception.code, caught.exception.field), ('invalid_message', 'headers.List-Unsubscribe'))

    def test_header_injection_is_rejected_everywhere(self):
        evil = 'x\r\nBcc: vitima@example.org'
        cases = [request(subject=evil), request(to=['ana@example.org\r\nBcc: v@example.org']), request(to=[evil]), request(reply_to=evil),
                 request(subject='a\nb'), request(headers={'List-Unsubscribe': '<https://a.pt/u>\r\nBcc: v@example.org'}),
                 request(headers={'X-Evil': 'x'}), request(headers={'Bcc': 'v@example.org'}), request(from_='x'), request(subject='a\x00b'),
                 request(idempotency_key='a\r\nb'), request(tags=['ok', 'a b'])]
        cases[-4] = request(**{'from': 'operations@xdeltacore.com\r\nBcc: v@example.org'})
        for body in cases:
            with self.assertRaises(MailError, msg=str(body)) as caught:
                mailcore.normalize_request(body, 10 ** 6)
            self.assertEqual(caught.exception.code, 'invalid_message')
        with self.assertRaises(MailError):                           # defesa em profundidade: mesmo sem passar pela validação
            mailcore.clean_text('a\r\nBcc: x', 'f', 50)

    def test_recipient_limits_and_address_grammar(self):
        ok = [f'u{i}@example.org' for i in range(5)]
        self.assertEqual(len(mailcore.normalize_request(request(to=ok), 10 ** 6)['to']), 5)
        with self.assertRaises(MailError):
            mailcore.normalize_request(request(to=ok + ['x@example.org']), 10 ** 6)
        for bad in ('sem-arroba', 'a@b', '"Nome" <a@example.org>', 'a b@example.org', 'a@@example.org', '<a@example.org>', 'ç@example.org', 'a@example..org', '@example.org'):
            with self.assertRaises(MailError, msg=bad):
                mailcore.normalize_address(bad)
        self.assertEqual(mailcore.normalize_address('Ana.Silva@Exemplo.PT'), 'Ana.Silva@exemplo.pt')
        self.assertEqual(mailcore.normalize_request(request(to=['A@x.pt', 'a@x.pt']), 10 ** 6)['to'], ['A@x.pt', 'a@x.pt'])

    def test_text_and_html_are_generated_when_one_is_missing(self):
        only_html = mailcore.normalize_request({'to': ['a@example.org'], 'subject': 's', 'html': '<h1>Olá</h1><p>Vê <a href="https://xdeltacore.com/x">o painel</a></p>'}, 10 ** 6)
        self.assertEqual(only_html['generated'], 'text')
        self.assertIn('o painel (https://xdeltacore.com/x)', only_html['text'])
        only_text = mailcore.normalize_request({'to': ['a@example.org'], 'subject': 's', 'text': 'Linha 1 <b>\n\nhttps://xdeltacore.com/ok'}, 10 ** 6)
        self.assertEqual(only_text['generated'], 'html')
        self.assertIn('&lt;b&gt;', only_text['html'])
        self.assertIn('<a href="https://xdeltacore.com/ok">', only_text['html'])
        with self.assertRaises(MailError):
            mailcore.normalize_request({'to': ['a@example.org'], 'subject': 's'}, 10 ** 6)

    def test_shorteners_and_size_limit(self):
        with self.assertRaises(MailError) as caught:
            mailcore.normalize_request(request(html='<a href="https://bit.ly/abc">clica</a>'), 10 ** 6)
        self.assertIn('bit.ly', caught.exception.message)
        with self.assertRaises(MailError) as caught:
            mailcore.normalize_request(request(text='x' * 3000), 2048)
        self.assertEqual((caught.exception.code, caught.exception.status), ('message_too_large', 413))


@unittest.skipUnless(dkim, 'dkimpy não está instalado (pip install -r requirements-dev.txt)')
class DkimTests(unittest.TestCase):
    def signed(self):
        pem, public = mailcore.generate_dkim_key(2048)
        payload = {**mailcore.normalize_request(request(category='notification', headers={'List-Unsubscribe': '<https://xdeltacore.com/u/1>'}, text='Olá ✓\n\n  linha com espaços   \n'), 10 ** 6)}
        raw = mailcore.build_message(payload, 'operations@xdeltacore.com', 'X Delta Core').as_bytes()
        return mailcore.dkim_sign(raw, 'xdeltacore.com', 'keel', pem), public

    def test_signature_verifies_with_dkimpy_and_breaks_when_tampered(self):
        raw, public = self.signed()
        record = mailcore.dkim_txt(public).encode()
        lookup = lambda name, timeout=5: record
        self.assertTrue(dkim.verify(raw, dnsfunc=lookup))
        self.assertIn(b's=keel', raw.split(b'\r\n\r\n')[0])
        self.assertIn(b'h=from:to:subject:date:message-id:mime-version:content-type:reply-to', raw.replace(b'\r\n\t', b'').split(b'\r\n\r\n')[0]) if b'reply-to' in raw.lower() else None
        self.assertFalse(dkim.verify(raw.replace(b'Ol=C3=A1', b'Adeus', 1), dnsfunc=lookup))
        self.assertFalse(dkim.verify(raw.replace(b'Subject: ', b'Subject: X', 1), dnsfunc=lookup))
        other = mailcore.dkim_txt(mailcore.generate_dkim_key(2048)[1]).encode()
        self.assertFalse(dkim.verify(raw, dnsfunc=lambda name, timeout=5: other))

    def test_key_helpers(self):
        pem, public = mailcore.generate_dkim_key(2048)
        self.assertEqual(mailcore.public_from_private(pem), public)
        self.assertGreater(len(base64.b64decode(public)), 290)       # RSA 2048 em DER


class QueueBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        reset_mail()
        self.sink = Sink((('demo', PASSWORD)))
        self.sink.__enter__()
        self.addCleanup(self.sink.__exit__)
        # o painel já não traz remetente de fábrica: o teste define o seu
        mailqueue.save_config({'enabled': True, 'transport': 'relay', 'smtp_password': PASSWORD, 'max_attempts': 3,
                               'default_from': 'operations@xdeltacore.com', 'identities': [{'address': 'operations@xdeltacore.com', 'name': 'X Delta Core'}],
                               'relay': {'host': '127.0.0.1', 'port': self.sink.port, 'security': 'none', 'user': 'demo'}})
        self.key, self.secret = mailqueue.create_key('site de teste', [], 30, [], True)

    def status(self, message_id):
        return store.query('SELECT * FROM mail_messages WHERE id=?', (message_id,))[0]


class QueueTests(QueueBase):
    def test_send_delivers_through_relay_with_auth(self):
        out = mailqueue.submit(self.key, request())
        self.assertEqual(out['status'], 'queued')
        self.assertEqual(mailqueue.process_due(), 1)
        row = self.status(out['id'])
        self.assertEqual((row['status'], row['attempts']), ('sent', 1))
        self.assertEqual(self.sink.messages[0]['to'], ['ana@example.org'])
        self.assertEqual(self.sink.messages[0]['from'], '<operations@xdeltacore.com>')
        self.assertEqual(row['rcpt'], 'an***@example.org')           # só o destinatário mascarado fica no registo

    def test_idempotency_key_returns_same_message_and_detects_conflicts(self):
        first = mailqueue.submit(self.key, request(idempotency_key='verify-42'))
        again = mailqueue.submit(self.key, request(idempotency_key='verify-42'))
        self.assertEqual((again['id'], again.get('replay')), (first['id'], True))
        self.assertEqual(store.query('SELECT COUNT(*) n FROM mail_messages')[0]['n'], 1)
        with self.assertRaises(MailError) as caught:
            mailqueue.submit(self.key, request(idempotency_key='verify-42', subject='Outro assunto'))
        self.assertEqual((caught.exception.code, caught.exception.status), ('idempotency_conflict', 409))
        other, _ = mailqueue.create_key('outro site', [], 30, [], False)
        self.assertNotEqual(mailqueue.submit(other, request(idempotency_key='verify-42'))['id'], first['id'])    # a chave de idempotência é por chave de API

    def test_rate_limits_per_key_and_global(self):
        slow, _ = mailqueue.create_key('lento', [], 2, [], False)
        now = time.time()
        mailqueue.submit(slow, request(), now)
        mailqueue.submit(slow, request(), now + 1)
        with self.assertRaises(MailError) as caught:
            mailqueue.submit(slow, request(), now + 2)
        self.assertEqual((caught.exception.code, caught.exception.status), ('rate_limited', 429))
        mailqueue.submit(slow, request(), now + 62)                  # a janela anda
        mailqueue.save_config({'rate_global_per_min': 3})
        mailqueue._windows.clear()
        for i in range(3):
            mailqueue.submit(self.key, request(), now + 100 + i)
        with self.assertRaises(MailError):
            mailqueue.submit(self.key, request(), now + 104)
        mailqueue._windows.clear()
        mailqueue.save_config({'daily_limit': 1})
        with self.assertRaises(MailError) as caught:
            mailqueue.submit(self.key, request())
        self.assertIn('diário', caught.exception.message)

    def test_backoff_schedule(self):
        self.assertEqual([mailqueue.backoff(n, jitter=False) for n in (1, 2, 3, 4, 5, 6, 7, 8, 20)], [60, 300, 900, 3600, 10800, 21600, 43200, 43200, 43200])
        self.assertTrue(54 <= mailqueue.backoff(1) <= 66)

    def test_transient_failure_retries_with_backoff_then_gives_up(self):
        out = mailqueue.submit(self.key, request(to=['defer@example.org']))
        now = time.time()
        mailqueue.process_due(now=now)
        row = self.status(out['id'])
        self.assertEqual((row['status'], row['attempts']), ('queued', 1))
        self.assertTrue(now + 50 <= row['next_attempt'] <= now + 70)
        self.assertIn('greylisted', row['last_error'])
        self.assertEqual(mailqueue.process_due(now=now + 10), 0)     # ainda não é a hora
        mailqueue.process_due(now=now + 100)
        self.assertEqual(self.status(out['id'])['attempts'], 2)
        mailqueue.process_due(now=now + 100 + 400)                   # 3.ª tentativa = máximo configurado
        row = self.status(out['id'])
        self.assertEqual((row['status'], row['attempts']), ('failed', 3))
        self.assertIn('tentativas esgotadas', row['last_error'])
        self.assertFalse(mailqueue.suppression_reason('defer@example.org'))

    def test_connection_failure_is_transient_and_retry_succeeds_later(self):
        mailqueue.save_config({'relay': {'port': 1}})
        out = mailqueue.submit(self.key, request())
        mailqueue.process_due()
        self.assertEqual(self.status(out['id'])['status'], 'queued')
        mailqueue.save_config({'relay': {'port': self.sink.port}})
        mailqueue.process_due(now=time.time() + 120)
        self.assertEqual(self.status(out['id'])['status'], 'sent')

    def test_bad_credentials_never_fail_the_message_permanently(self):
        mailqueue.save_config({'smtp_password': 'errada'})
        out = mailqueue.submit(self.key, request())
        mailqueue.process_due()
        row = self.status(out['id'])
        self.assertEqual(row['status'], 'queued')
        self.assertIn('Autenticação SMTP recusada', row['last_error'])
        self.assertNotIn('errada', row['last_error'])

    def test_permanent_failure_marks_bounced_and_suppresses_only_missing_mailboxes(self):
        gone = mailqueue.submit(self.key, request(to=['bounce@example.org']))
        policy = mailqueue.submit(self.key, request(to=['reject@example.org']))
        mailqueue.process_due()
        self.assertEqual(self.status(gone['id'])['status'], 'bounced')
        self.assertEqual(self.status(policy['id'])['status'], 'bounced')
        self.assertEqual(mailqueue.suppression_reason('bounce@example.org'), 'hard_bounce')
        self.assertIsNone(mailqueue.suppression_reason('reject@example.org'))            # 5.7.1 é política, não caixa inexistente
        with self.assertRaises(MailError) as caught:
            mailqueue.submit(self.key, request(to=['bounce@example.org']))
        self.assertEqual((caught.exception.code, caught.exception.status), ('recipient_suppressed', 422))
        self.assertEqual(self.status(caught.exception.extra['id'])['status'], 'suppressed')

    def test_partial_delivery_with_several_recipients(self):
        out = mailqueue.submit(self.key, request(to=['ana@example.org', 'unknown@example.org']))
        mailqueue.process_due()
        row = self.status(out['id'])
        self.assertEqual(row['status'], 'sent')
        self.assertIn('recusado', row['last_error'])
        self.assertEqual(mailqueue.suppression_reason('unknown@example.org'), 'hard_bounce')
        self.assertEqual(self.sink.messages[0]['to'], ['ana@example.org'])

    def test_suppressed_recipients_are_dropped_and_override_policy(self):
        mailqueue.add_suppression('Manual@Example.org', 'manual')
        out = mailqueue.submit(self.key, request(to=['manual@example.org', 'ana@example.org']))
        self.assertEqual(out['suppressed'], ['ma***@example.org'])
        mailqueue.process_due()
        self.assertEqual(self.sink.messages[0]['to'], ['ana@example.org'])
        with self.assertRaises(MailError):
            mailqueue.submit(self.key, request(to=['manual@example.org'], tags=['security']))        # política desligada
        mailqueue.save_config({'transactional_override': True})
        self.assertEqual(mailqueue.submit(self.key, request(to=['manual@example.org'], tags=['security']))['status'], 'queued')
        with self.assertRaises(MailError):
            mailqueue.submit(self.key, request(to=['manual@example.org']))                           # sem a etiqueta «security»
        with self.assertRaises(MailError):
            mailqueue.submit(self.key, request(to=['manual@example.org'], category='notification', tags=['security'], headers={'List-Unsubscribe': '<https://xdeltacore.com/u>'}))
        mailqueue.add_suppression('gone@example.org', 'hard_bounce')
        with self.assertRaises(MailError):
            mailqueue.submit(self.key, request(to=['gone@example.org'], tags=['security']))          # caixa inexistente nunca se ultrapassa

    def test_sender_identities_and_scopes(self):
        mailqueue.save_config({'identities': [{'address': 'operations@xdeltacore.com', 'name': 'X Delta Core'}, {'address': 'suporte@xdeltacore.com', 'name': 'Suporte'}]})
        scoped, _ = mailqueue.create_key('só suporte', ['suporte@xdeltacore.com'], 30, [], False)
        out = mailqueue.submit(scoped, request())                                       # sem from: usa o único permitido
        mailqueue.process_due()
        self.assertEqual(mailcore.parse_raw(self.sink.messages[0]['data'])['From'], 'Suporte <suporte@xdeltacore.com>')
        for sender in ('operations@xdeltacore.com', 'ceo@xdeltacore.com', 'x@evil.example'):
            with self.assertRaises(MailError) as caught:
                mailqueue.submit(scoped, request(**{'from': sender}))
            self.assertEqual((caught.exception.code, caught.exception.status), ('from_not_allowed', 403))
        with self.assertRaises(ValueError):
            mailqueue.create_key('x', ['x@evil.example'], 30, [], False)
        self.assertTrue(out['id'])

    def test_retention_wipes_content_then_log(self):
        out = mailqueue.submit(self.key, request())
        mailqueue.process_due()
        self.assertIsNotNone(self.status(out['id'])['payload'])
        mailqueue.purge(now=time.time() + 6 * 86400)
        self.assertIsNotNone(self.status(out['id'])['payload'])
        mailqueue.purge(now=time.time() + 8 * 86400)
        row = self.status(out['id'])
        self.assertIsNone(row['payload'])
        self.assertEqual(row['status'], 'sent')
        mailqueue.purge(now=time.time() + 91 * 86400)
        self.assertEqual(store.query('SELECT COUNT(*) n FROM mail_messages')[0]['n'], 0)

    def test_stored_content_is_encrypted_and_secrets_sealed(self):
        out = mailqueue.submit(self.key, request(text='segredo-no-corpo-123'))
        raw = self.status(out['id'])['payload']
        self.assertTrue(vault.sealed(raw))
        self.assertNotIn('segredo-no-corpo-123', raw)
        stored = store.query("SELECT value FROM settings WHERE key='mail:smtp_password'")[0]['value']
        self.assertNotIn(PASSWORD, stored)
        mailqueue.dkim_generate()
        self.assertIn('enc:v1:', store.query("SELECT value FROM settings WHERE key='mail:dkim_private'")[0]['value'])


class ApiTests(QueueBase):
    def setUp(self):
        super().setUp()
        mailqueue.save_config({'api_remote': True})
        self.api = TestClient(module.app)

    def auth(self, secret=None):
        return {'Authorization': 'Bearer ' + (secret or self.secret)}

    def test_contract_send_get_health(self):
        r = self.api.post('/api/mail/v1/send', json=request(idempotency_key='k1', tags=['verify']), headers=self.auth())
        self.assertEqual(r.status_code, 202, r.text)
        body = r.json()
        self.assertEqual((set(body), body['status']), ({'id', 'status'}, 'queued'))
        again = self.api.post('/api/mail/v1/send', json=request(idempotency_key='k1', tags=['verify']), headers=self.auth())
        self.assertEqual((again.status_code, again.json()['id'], again.headers.get('idempotent-replay')), (202, body['id'], 'true'))
        mailqueue.process_due()
        got = self.api.get('/api/mail/v1/messages/' + body['id'], headers=self.auth())
        self.assertEqual(got.status_code, 200)
        info = got.json()
        self.assertEqual(set(info), {'id', 'status', 'attempts', 'last_error', 'created_at', 'sent_at'})
        self.assertEqual((info['status'], info['attempts']), ('sent', 1))
        self.assertRegex(info['created_at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        health = self.api.get('/api/mail/v1/health', headers=self.auth()).json()
        self.assertEqual(health, {'ok': True, 'transport': 'relay', 'queue_depth': 0})

    def test_authentication_failures_have_stable_codes(self):
        def code(response):
            return response.status_code, response.json()['error']['code']
        self.assertEqual(code(self.api.post('/api/mail/v1/send', json=request())), (401, 'invalid_key'))
        self.assertEqual(code(self.api.post('/api/mail/v1/send', json=request(), headers=self.auth('xdcm_errada'))), (401, 'invalid_key'))
        self.assertEqual(code(self.api.post('/api/mail/v1/send', json=request(), headers={'Authorization': 'Basic ' + self.secret})), (401, 'invalid_key'))
        mailqueue.revoke_key(self.key['id'])
        self.assertEqual(code(self.api.post('/api/mail/v1/send', json=request(), headers=self.auth())), (401, 'invalid_key'))
        self.assertEqual(code(self.api.get('/api/mail/v1/health')), (401, 'invalid_key'))

    def test_repeated_bad_keys_are_rate_limited_per_address(self):
        for _ in range(10):
            self.api.get('/api/mail/v1/health', headers=self.auth('xdcm_x'))
        r = self.api.get('/api/mail/v1/health', headers=self.auth('xdcm_x'))
        self.assertEqual((r.status_code, r.json()['error']['code']), (429, 'rate_limited'))
        self.assertEqual(self.api.get('/api/mail/v1/health', headers=self.auth()).status_code, 429)     # mesmo a boa, vinda da mesma origem, espera

    def test_error_codes_for_messages(self):
        post = lambda body, **kw: self.api.post('/api/mail/v1/send', json=body, headers=self.auth(), **kw)
        r = post(request(subject='a\r\nBcc: x@example.org'))
        self.assertEqual((r.status_code, r.json()['error']['code'], r.json()['error']['field']), (422, 'invalid_message', 'subject'))
        self.assertEqual(self.api.post('/api/mail/v1/send', content='{nope', headers=self.auth()).json()['error']['code'], 'invalid_message')
        self.assertEqual(post(request(**{'from': 'ceo@evil.example'})).json()['error']['code'], 'from_not_allowed')
        mailqueue.add_suppression('ana@example.org', 'complaint')
        r = post(request())
        self.assertEqual((r.status_code, r.json()['error']['code']), (422, 'recipient_suppressed'))
        self.assertTrue(r.json()['error']['id'].startswith('msg_'))
        big = self.api.post('/api/mail/v1/send', content=b'x' * (600 * 1024), headers=self.auth())
        self.assertEqual((big.status_code, big.json()['error']['code']), (413, 'message_too_large'))
        mailqueue.save_config({'enabled': False})
        self.assertEqual((post(request()).status_code, post(request()).json()['error']['code']), (503, 'mail_disabled'))
        self.assertNotIn(self.secret, post(request()).text)

    def test_keys_are_isolated_ip_scoped_and_remote_gate(self):
        other, other_secret = mailqueue.create_key('outro', [], 30, [], False)
        sent = self.api.post('/api/mail/v1/send', json=request(), headers=self.auth()).json()
        r = self.api.get('/api/mail/v1/messages/' + sent['id'], headers=self.auth(other_secret))
        self.assertEqual((r.status_code, r.json()['error']['code']), (404, 'message_not_found'))
        locked, locked_secret = mailqueue.create_key('com ips', [], 30, ['203.0.113.0/24'], False)
        with patch.object(mail, '_client_ip', return_value='198.51.100.9'):
            r = self.api.get('/api/mail/v1/health', headers=self.auth(locked_secret))
        self.assertEqual((r.status_code, r.json()['error']['code']), (403, 'ip_not_allowed'))
        with patch.object(mail, '_client_ip', return_value='203.0.113.77'):
            self.assertEqual(self.api.get('/api/mail/v1/health', headers=self.auth(locked_secret)).status_code, 200)
        mailqueue.save_config({'api_remote': False})
        mailqueue._remote['at'] = 0
        r = self.api.get('/api/mail/v1/health', headers=self.auth())
        self.assertEqual((r.status_code, r.json()['error']['code']), (403, 'remote_disabled'))

    def test_suppression_api_needs_the_scope(self):
        plain, plain_secret = mailqueue.create_key('sem permissão', [], 30, [], False)
        self.assertEqual(self.api.get('/api/mail/v1/suppressions', headers=self.auth(plain_secret)).json()['error']['code'], 'forbidden')
        r = self.api.post('/api/mail/v1/suppressions', json={'address': 'Queixa@Example.org', 'reason': 'complaint'}, headers=self.auth())
        self.assertEqual(r.status_code, 201)
        listing = self.api.get('/api/mail/v1/suppressions', headers=self.auth()).json()['suppressions']
        self.assertEqual([(s['address'], s['reason']) for s in listing], [('queixa@example.org', 'complaint')])
        self.assertEqual(self.api.delete('/api/mail/v1/suppressions/Queixa@example.org', headers=self.auth()).json(), {'removed': True})
        self.assertEqual(self.api.delete('/api/mail/v1/suppressions/Queixa@example.org', headers=self.auth()).status_code, 404)

    def test_panel_routes_need_a_session_and_never_leak_secrets(self):
        for path in ('/api/mail/overview', '/api/mail/config', '/api/mail/keys', '/api/mail/messages', '/api/mail/suppressions'):
            self.assertEqual(self.api.get(path).status_code, 401, path)
        self.assertEqual(self.api.get('/api/mail/overview', headers=self.auth()).status_code, 401)      # a chave de site não abre o painel
        config = self.client.get('/api/mail/config').json()
        self.assertTrue(config['smtp_password_set'])
        self.assertNotIn(PASSWORD, str(config))
        created = self.client.post('/api/mail/keys', json={'name': 'novo site', 'rate_per_min': 5}, headers=self.headers).json()
        self.assertTrue(created['secret'].startswith('xdcm_'))
        listing = self.client.get('/api/mail/keys').json()
        self.assertNotIn(created['secret'], str(listing))
        self.assertNotIn('hash', str(listing['keys'][0]).lower())
        self.assertEqual(store.query('SELECT hash FROM mail_keys WHERE id=?', (created['key']['id'],))[0]['hash'], __import__('hashlib').sha256(created['secret'].encode()).hexdigest())
        self.assertEqual(self.client.put('/api/mail/config', json={'dkim': {'selector': 'Mau Seletor'}}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.put('/api/mail/config', json={'relay': {'host': 'smtp.exemplo.pt', 'security': 'none'}}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/mail/keys', json={'name': 'x', 'from_addresses': ['x@evil.example']}, headers=self.headers).status_code, 400)

    def test_panel_retry_cancel_and_log_filters(self):
        failed = mailqueue.submit(self.key, request(to=['reject@example.org'], subject='Falha pedida'))
        mailqueue.submit(self.key, request(subject='Outra'))
        mailqueue.process_due()
        listing = self.client.get('/api/mail/messages', params={'status': 'bounced'}).json()
        self.assertEqual([m['id'] for m in listing['messages']], [failed['id']])
        self.assertEqual(self.client.get('/api/mail/messages', params={'q': 'Outra'}).json()['total'], 1)
        self.assertEqual(self.client.get('/api/mail/messages', params={'q': 're***@'}).json()['total'], 1)
        self.assertEqual(self.client.post(f"/api/mail/messages/{failed['id']}/retry", headers=self.headers).status_code, 200)
        self.assertEqual(self.status(failed['id'])['status'], 'queued')
        self.assertEqual(self.client.post(f"/api/mail/messages/{failed['id']}/cancel", headers=self.headers).status_code, 200)
        self.assertEqual(self.status(failed['id'])['status'], 'failed')

    def test_test_send_returns_transcript_without_credentials_or_body(self):
        r = self.client.post('/api/mail/test', json={'to': 'dono@example.org'}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertEqual(out['message']['status'], 'sent')
        text = '\n'.join(out['transcript'])
        self.assertIn('AUTH (credenciais omitidas)', text)
        self.assertIn('DATA', text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn(base64.b64encode(f'\x00demo\x00{PASSWORD}'.encode()).decode(), text)
        self.assertNotIn('Este é um e-mail de teste', text)

    def test_dns_plan_preview_then_apply_needs_matching_plan(self):
        pem, public = mailcore.generate_dkim_key(2048)
        store.set_setting('mail:dkim_private', pem)
        mailqueue.save_config({'relay': {'spf_include': 'spf.brevo.com'}})
        store.set_setting('cf:token:xdeltacore.com', 'token-de-teste')
        existing = [{'id': 'r1', 'type': 'TXT', 'name': 'xdeltacore.com', 'content': '"v=spf1 include:_spf.google.com ~all"'}]
        calls = []
        with patch.object(mail, '_zone_for', return_value={'name': 'xdeltacore.com', 'mode': 'cloudflare'}), \
                patch.object(cfmanage, '_zone', return_value=({'zone_id': 'z1'}, 'tok')), \
                patch.object(cfmanage, '_try', side_effect=lambda key, method, path, token, **kw: existing if method == 'GET' else calls.append((method, path, kw.get('json'))) or {}):
            plan = self.client.post('/api/mail/dns/plan', json={'domain': 'xdeltacore.com'}, headers=self.headers).json()
            actions = {e['id']: e['action'] for e in plan['entries']}
            self.assertEqual(actions, {'spf': 'update', 'dkim': 'create', 'dmarc': 'create'})
            spf = next(e for e in plan['entries'] if e['id'] == 'spf')
            self.assertEqual(spf['value'], 'v=spf1 include:_spf.google.com include:spf.brevo.com ~all')      # junta, não substitui
            self.assertEqual(calls, [])                                                                       # a pré-visualização não escreve
            bad = self.client.post('/api/mail/dns/apply', json={'domain': 'xdeltacore.com', 'plan_id': 'x' * 16}, headers=self.headers)
            self.assertEqual((bad.status_code, calls), (409, []))
            done = self.client.post('/api/mail/dns/apply', json={'domain': 'xdeltacore.com', 'plan_id': plan['plan_id']}, headers=self.headers)
            self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual([(m, p.rsplit('/', 1)[-1] if m == 'PUT' else 'new') for m, p, _ in calls], [('PUT', 'r1'), ('POST', 'new'), ('POST', 'new')])
        self.assertTrue(all(b['type'] == 'TXT' and b['comment'].startswith('XDC Keel') for _, _, b in calls))

    def test_presets_are_served_and_sane(self):
        data = self.client.get('/api/mail/presets', headers=self.headers).json()['presets']
        ids = [p['id'] for p in data]
        for wanted in ('brevo', 'resend', 'mailjet', 'gmail', 'custom'):
            self.assertIn(wanted, ids)
        brevo = next(p for p in data if p['id'] == 'brevo')
        self.assertEqual((brevo['host'], brevo['port'], brevo['security'], brevo['daily_limit']), ('smtp-relay.brevo.com', 587, 'starttls', 300))
        resend = next(p for p in data if p['id'] == 'resend')
        self.assertEqual((resend['host'], resend['user_hint']), ('smtp.resend.com', 'O utilizador é sempre «resend».'))
        for p in data:
            self.assertIn(p['security'], ('starttls', 'tls'))                                # nenhum preset aceita SMTP sem TLS
        saved = self.client.put('/api/mail/config', json={'preset': 'brevo', 'relay': {'host': brevo['host'], 'port': 587, 'security': 'starttls', 'spf_include': brevo['spf_include']},
                                                          'daily_limit': 300}, headers=self.headers)
        self.assertEqual((saved.status_code, saved.json()['preset'], saved.json()['daily_limit']), (200, 'brevo', 300))
        self.assertEqual(self.client.put('/api/mail/config', json={'preset': 'nope'}, headers=self.headers).status_code, 400)

    def test_provider_records_are_validated_checked_and_planned_as_cname(self):
        pem, public = mailcore.generate_dkim_key(2048)
        store.set_setting('mail:dkim_private', pem)
        saved = self.client.put('/api/mail/config', json={'relay': {'spf_include': 'spf.brevo.com'}, 'provider_records': [
            {'type': 'cname', 'name': 'brevo1._domainkey', 'value': 'b1.xdeltacore-com.dkim.brevo.com.'},
            {'type': 'TXT', 'name': 'brevo-code', 'value': 'brevo-code:abc123'}]}, headers=self.headers)
        self.assertEqual(saved.status_code, 200, saved.text)
        records = saved.json()['provider_records']
        self.assertEqual(records[0], {'type': 'CNAME', 'name': 'brevo1._domainkey.xdeltacore.com', 'value': 'b1.xdeltacore-com.dkim.brevo.com'})
        self.assertEqual(records[1]['name'], 'brevo-code.xdeltacore.com')
        for bad in ([{'type': 'A', 'name': 'x', 'value': '1.2.3.4'}], [{'type': 'CNAME', 'name': 'x', 'value': 'não é um nome'}], [{'type': 'TXT', 'name': 'a b', 'value': 'x'}]):
            self.assertEqual(self.client.put('/api/mail/config', json={'provider_records': bad}, headers=self.headers).status_code, 400, bad)
        self.assertTrue(mailqueue.clean_provider_records([{'type': 'TXT', 'name': 'x.evil.org', 'value': 'y'}], 'xdeltacore.com')[0]['name'].endswith('.evil.org.xdeltacore.com'))   # nunca fora do domínio
        self.client.put('/api/mail/config', json={'provider_records': records}, headers=self.headers)
        store.set_setting('cf:token:xdeltacore.com', 'token-de-teste')
        existing = [{'id': 'c1', 'type': 'CNAME', 'name': 'brevo1._domainkey.xdeltacore.com', 'content': 'old.example.org'}]
        calls = []
        with patch.object(mail, '_zone_for', return_value={'name': 'xdeltacore.com', 'mode': 'cloudflare'}), \
                patch.object(cfmanage, '_zone', return_value=({'zone_id': 'z1'}, 'tok')), \
                patch.object(cfmanage, '_try', side_effect=lambda key, method, path, token, **kw: existing if method == 'GET' else calls.append((method, path, kw.get('json'))) or {}):
            plan = self.client.post('/api/mail/dns/plan', json={'domain': 'xdeltacore.com'}, headers=self.headers).json()
            actions = {e['id']: (e['type'], e['action']) for e in plan['entries']}
            self.assertEqual(actions['provider1'], ('CNAME', 'update'))
            self.assertEqual(actions['provider2'], ('TXT', 'create'))
            done = self.client.post('/api/mail/dns/apply', json={'domain': 'xdeltacore.com', 'plan_id': plan['plan_id']}, headers=self.headers)
            self.assertEqual(done.status_code, 200, done.text)
        cname = next(b for _, _, b in calls if b['type'] == 'CNAME')
        self.assertEqual((cname['content'], cname['proxied']), ('b1.xdeltacore-com.dkim.brevo.com', False))

    def test_tunnel_only_lets_the_mail_api_through_only_when_enabled(self):
        with patch.object(module, 'tunnel_only', return_value=True), patch.dict(os.environ, {'XDC_ALLOW_REMOTE': ''}):
            on = self.api.get('/api/mail/v1/health', headers=self.auth())
            self.assertEqual(on.status_code, 200)
            self.assertEqual(self.api.get('/api/overview').status_code, 403)                               # o resto continua fechado
            mailqueue.save_config({'api_remote': False})
            mailqueue._remote['at'] = 0
            off = self.api.get('/api/mail/v1/health', headers=self.auth())
            self.assertEqual((off.status_code, off.json().get('tunnel_required')), (403, True))


class EndToEndTests(QueueBase):
    @unittest.skipUnless(dkim, 'dkimpy não está instalado')
    def test_api_to_smtp_sink_with_dkim_and_no_leaks(self):
        mailqueue.save_config({'api_remote': True, 'relay': {'spf_include': 'spf.exemplo.pt'}})
        info = self.client.post('/api/mail/dkim/generate', json={'selector': 'keel'}, headers=self.headers).json()
        self.assertEqual((info['present'], info['record_name']), (True, 'keel._domainkey.xdeltacore.com'))
        self.assertNotIn('PRIVATE', str(info))
        api = TestClient(module.app)
        body = request(category='notification', subject='Novo ticket #42 — Olá', html='<h1>Ticket</h1><p>Vê <a href="https://xdeltacore.com/t/42">o ticket</a></p>', text=None,
                       headers={'List-Unsubscribe': '<https://xdeltacore.com/u/xyz>'}, reply_to='suporte@xdeltacore.com', tags=['ticket'], idempotency_key='t42')
        body.pop('text')
        sent = api.post('/api/mail/v1/send', json=body, headers={'Authorization': 'Bearer ' + self.secret})
        self.assertEqual(sent.status_code, 202, sent.text)
        mailqueue.process_due()
        self.assertEqual(len(self.sink.messages), 1)
        raw = self.sink.messages[0]['data']
        msg = mailcore.parse_raw(raw)
        self.assertEqual(msg.get_content_type(), 'multipart/alternative')
        self.assertIn('o ticket (https://xdeltacore.com/t/42)', msg.get_body(('plain',)).get_content())          # texto gerado a partir do HTML
        self.assertRegex(msg['Message-ID'], r'^<[0-9a-f]+\.[0-9a-f]{20}@xdeltacore\.com>$')
        self.assertEqual((msg['List-Unsubscribe'], msg['List-Unsubscribe-Post'], msg['Auto-Submitted']), ('<https://xdeltacore.com/u/xyz>', 'List-Unsubscribe=One-Click', 'auto-generated'))
        self.assertEqual((msg['Reply-To'], msg['Subject']), ('suporte@xdeltacore.com', 'Novo ticket #42 — Olá'))
        record = mailcore.dkim_txt(info['public']).encode()
        self.assertTrue(dkim.verify(raw, dnsfunc=lambda name, timeout=5: record))
        self.assertIn(b'd=xdeltacore.com', raw)
        for secret in (PASSWORD.encode(), self.secret.encode(), base64.b64encode(f'\x00demo\x00{PASSWORD}'.encode()), b'BEGIN PRIVATE KEY'):
            self.assertNotIn(secret, raw)
        self.assertNotIn(PASSWORD, '\n'.join(self.sink.log).replace('AUTH ***', ''))                          # o servidor só viu o AUTH ocultado no registo dele
        self.assertEqual(api.get('/api/mail/v1/messages/' + sent.json()['id'], headers={'Authorization': 'Bearer ' + self.secret}).json()['status'], 'sent')
        overview = self.client.get('/api/mail/overview').json()
        self.assertEqual((overview['counts']['sent_today'], overview['keys']), (1, 1))


class BounceClassificationTests(unittest.TestCase):
    def test_only_missing_mailboxes_count_as_hard_bounce(self):
        self.assertTrue(mailcore.bad_mailbox(550, '5.1.1 The email account that you tried to reach does not exist'))
        self.assertTrue(mailcore.bad_mailbox(550, 'user unknown'))
        self.assertTrue(mailcore.bad_mailbox(553, '5.1.3 bad destination'))
        self.assertFalse(mailcore.bad_mailbox(550, '5.7.1 blocked by spamhaus'))
        self.assertFalse(mailcore.bad_mailbox(552, '5.2.2 mailbox full'))
        self.assertFalse(mailcore.bad_mailbox(554, 'transaction failed'))
        self.assertEqual(mailcore.short_error('550 5.1.1 <ana.silva@example.org>: user unknown'), '550 5.1.1 <an***@example.org>: user unknown')


class DnsCheckerTests(unittest.TestCase):
    PUBLIC = 'QUJD' * 100

    def resolver(self, zone):
        def lookup(name, rtype):
            return zone.get((name.lower(), rtype), [])
        return lookup

    def good(self):
        return {('xdeltacore.com', 'TXT'): ['v=spf1 include:spf.brevo.com ~all'], ('spf.brevo.com', 'TXT'): ['v=spf1 ip4:203.0.113.0/24 ~all'],
                ('keel._domainkey.xdeltacore.com', 'TXT'): [f'v=DKIM1; k=rsa; p={self.PUBLIC}'], ('_dmarc.xdeltacore.com', 'TXT'): ['v=DMARC1; p=quarantine; rua=mailto:o@xdeltacore.com'],
                ('xdeltacore.com', 'MX'): ['10 mx.xdeltacore.com'], ('_mta-sts.xdeltacore.com', 'TXT'): ['v=STSv1; id=1'], ('_smtp._tls.xdeltacore.com', 'TXT'): ['v=TLSRPTv1; rua=mailto:o@xdeltacore.com']}

    def run_checks(self, zone, transport='relay', ip='', include='spf.brevo.com'):
        cfg = mailqueue._merge(mailqueue.DEFAULTS, {'transport': transport, 'default_from': 'operations@xdeltacore.com', 'relay': {'host': 'smtp.brevo.com', 'security': 'starttls', 'spf_include': include}})
        result = mailcheck.run_checks('xdeltacore.com', 'keel', self.PUBLIC, transport, include, ip, 'mail.xdeltacore.com', 'operations@xdeltacore.com', cfg, {'sent_14d': 0}, self.resolver(zone))
        return {c['id']: c for c in result['checks']}, result

    def test_everything_correct_scores_high(self):
        checks, result = self.run_checks(self.good())
        self.assertEqual({k: checks[k]['status'] for k in ('spf', 'dkim', 'dmarc', 'mx', 'ptr', 'transport', 'from', 'mta_sts', 'tls_rpt')},
                         {'spf': 'pass', 'dkim': 'pass', 'dmarc': 'pass', 'mx': 'pass', 'ptr': 'skip', 'transport': 'pass', 'from': 'pass', 'mta_sts': 'pass', 'tls_rpt': 'pass'})
        self.assertEqual((result['score'], result['grade']), (100, 'A'))

    def test_provider_records_and_optional_spf_include(self):
        records = [{'type': 'CNAME', 'name': 'brevo1._domainkey.xdeltacore.com', 'value': 'b1.dkim.brevo.com'}]
        zone = self.good()
        cfg = mailqueue._merge(mailqueue.DEFAULTS, {'default_from': 'operations@xdeltacore.com', 'relay': {'host': 'smtp.resend.com', 'security': 'tls', 'spf_optional': True}, 'provider_records': records})
        args = ('xdeltacore.com', 'keel', self.PUBLIC, 'relay', '', '', '', 'operations@xdeltacore.com', cfg, {'sent_14d': 0})
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 ~all']
        missing = {c['id']: c for c in mailcheck.run_checks(*args, self.resolver(zone))['checks']}
        self.assertEqual((missing['provider']['status'], missing['spf']['status']), ('fail', 'pass'))           # sem include, mas o serviço não o exige
        zone[('brevo1._domainkey.xdeltacore.com', 'CNAME')] = ['B1.dkim.brevo.com.']
        found = {c['id']: c for c in mailcheck.run_checks(*args, self.resolver(zone))['checks']}
        self.assertEqual(found['provider']['status'], 'pass')
        zone[('brevo1._domainkey.xdeltacore.com', 'CNAME')] = ['outro.example.org']
        self.assertEqual({c['id']: c for c in mailcheck.run_checks(*args, self.resolver(zone))['checks']}['provider']['status'], 'fail')
        self.assertNotIn('provider', {c['id'] for c in mailcheck.run_checks(*args[:8], mailqueue._merge(mailqueue.DEFAULTS, {}), args[9], self.resolver(zone))['checks']})

    def test_missing_records_fail_with_the_exact_record_to_publish(self):
        checks, result = self.run_checks({})
        self.assertEqual([checks[k]['status'] for k in ('spf', 'dkim', 'dmarc', 'mx')], ['fail'] * 4)
        self.assertEqual(checks['spf']['expected'], {'type': 'TXT', 'name': 'xdeltacore.com', 'value': 'v=spf1 include:spf.brevo.com ~all'})
        self.assertEqual(checks['dkim']['expected'], {'type': 'TXT', 'name': 'keel._domainkey.xdeltacore.com', 'value': f'v=DKIM1; k=rsa; p={self.PUBLIC}'})
        self.assertEqual(checks['dmarc']['expected']['name'], '_dmarc.xdeltacore.com')
        self.assertLess(result['score'], 40)
        self.assertEqual(checks['mta_sts']['status'], 'info')            # opcional: não conta

    def test_spf_problems(self):
        zone = self.good()
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 include:spf.brevo.com ~all', 'v=spf1 a ~all']
        self.assertIn('mais de um', self.run_checks(zone)[0]['spf']['summary'])
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 include:spf.brevo.com +all']
        self.assertEqual(self.run_checks(zone)[0]['spf']['status'], 'fail')
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 include:_spf.google.com ~all']
        warn = self.run_checks(zone)[0]['spf']
        self.assertEqual(warn['status'], 'warn')
        self.assertEqual(warn['expected']['value'], 'v=spf1 include:_spf.google.com include:spf.brevo.com ~all')
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 ' + ' '.join(f'include:i{n}.example.org' for n in range(11)) + ' ~all']
        self.assertIn('11 consultas', self.run_checks(zone, include='i1.example.org')[0]['spf']['summary'])

    def test_dkim_mismatch_dmarc_none_and_missing_mx(self):
        zone = self.good()
        zone[('keel._domainkey.xdeltacore.com', 'TXT')] = ['v=DKIM1; k=rsa; p=OUTRACHAVE']
        zone[('_dmarc.xdeltacore.com', 'TXT')] = ['v=DMARC1; p=none; rua=mailto:o@xdeltacore.com']
        zone[('xdeltacore.com', 'MX')] = []
        checks, _ = self.run_checks(zone)
        self.assertIn('diferente', checks['dkim']['summary'])
        self.assertEqual((checks['dkim']['status'], checks['dmarc']['status'], checks['mx']['status']), ('fail', 'warn', 'fail'))
        zone[('keel._domainkey.xdeltacore.com', 'TXT')] = ['v=DKIM1; k=rsa; p=' + self.PUBLIC[:100] + ' ' + self.PUBLIC[100:]]
        self.assertEqual(self.run_checks(zone)[0]['dkim']['status'], 'pass')                       # partes em várias cadeias contam

    def test_ptr_checks_only_matter_for_direct_delivery(self):
        zone = self.good()
        zone[('xdeltacore.com', 'TXT')] = ['v=spf1 ip4:93.184.216.34 ~all']
        reverse = '34.216.184.93.in-addr.arpa'
        self.assertEqual(self.run_checks(zone, 'direct', '93.184.216.34')[0]['ptr']['status'], 'fail')
        zone[(reverse, 'PTR')] = ['mail.xdeltacore.com']
        self.assertIn('confirmado', self.run_checks(zone, 'direct', '93.184.216.34')[0]['ptr']['summary'])
        self.assertEqual(self.run_checks(zone, 'direct', '93.184.216.34')[0]['ptr']['status'], 'fail')
        zone[('mail.xdeltacore.com', 'A')] = ['93.184.216.34']
        self.assertEqual(self.run_checks(zone, 'direct', '93.184.216.34')[0]['ptr']['status'], 'pass')
        self.assertEqual(self.run_checks(zone, 'direct', '192.168.1.5')[0]['ptr']['status'], 'fail')   # IP privado
        self.assertEqual(self.run_checks(zone, 'direct', '')[0]['ptr']['status'], 'warn')

    def test_txt_parsing_and_spf_merge(self):
        self.assertEqual(mailcheck._txt('"v=spf1 " "include:a.com ~all"'), 'v=spf1 include:a.com ~all')
        self.assertEqual(mailcheck.merge_spf(None, ['include:a.com']), 'v=spf1 include:a.com ~all')
        self.assertEqual(mailcheck.merge_spf('v=spf1 mx -all', ['ip4:1.2.3.4']), 'v=spf1 mx ip4:1.2.3.4 -all')
        self.assertEqual(mailcheck.merge_spf('v=spf1 include:a.com -all', ['include:a.com']), 'v=spf1 include:a.com -all')

    def test_checklist_reports_warm_up(self):
        cfg = mailqueue.DEFAULTS
        self.assertEqual({c['id']: c['status'] for c in mailcheck.checklist(cfg, True, {'sent_14d': 0})}['warmup'], 'info')
        self.assertEqual({c['id']: c['status'] for c in mailcheck.checklist(cfg, True, {'sent_14d': 20})}['warmup'], 'warn')
        self.assertEqual({c['id']: c['status'] for c in mailcheck.checklist(cfg, False, {'sent_14d': 500})}['from_domain'], 'warn')


if __name__ == '__main__':
    unittest.main()
