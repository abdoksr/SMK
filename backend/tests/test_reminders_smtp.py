"""Exercise the production SMTP client against one TLS sink on loopback only."""
import asyncio
import base64
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from ipaddress import ip_address
import os
from pathlib import Path
import secrets
import ssl
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from mongomock_motor import AsyncMongoMockClient

import reminders

HOST = "127.0.0.1"


def temporary_tls(directory):
    now = datetime.now(timezone.utc)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    cert = (x509.CertificateBuilder().issuer_name(name).subject_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(minutes=10))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(HOST))]), critical=False)
            .sign(key, hashes.SHA256()))
    key_file, cert_file = directory / "key.pem", directory / "cert.pem"
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_file, key_file)
    return ctx, str(cert_file)


class LocalSMTP(IsolatedAsyncioTestCase):
    async def test_delivery_to_local_tls_sink(self):
        received = asyncio.get_running_loop().create_future()
        password = secrets.token_urlsafe(20)

        async def sink(reader, writer):
            async def reply(text):
                writer.write((text + "\r\n").encode("ascii"))
                await writer.drain()

            try:
                self.assertEqual(writer.get_extra_info("peername")[0], HOST)
                self.assertIsNotNone(writer.get_extra_info("ssl_object"))
                await reply("220 localhost")
                self.assertTrue((await reader.readline()).startswith(b"ehlo "))
                await reply("250-localhost\r\n250 AUTH PLAIN")
                auth = (await reader.readline()).strip().split()
                self.assertEqual(auth[:2], [b"AUTH", b"PLAIN"])
                self.assertTrue(base64.b64decode(auth[2]) == b"\0local\0" + password.encode())
                await reply("235 Authenticated")
                for line in (b"mail from:<studio@example.org>", b"rcpt to:<team@example.org>"):
                    self.assertEqual((await reader.readline()).strip().lower(), line)
                    await reply("250 OK")
                self.assertEqual((await reader.readline()).strip().lower(), b"data")
                await reply("354 Send message")
                payload = await reader.readuntil(b"\r\n.\r\n")
                await reply("250 Accepted")
                self.assertEqual((await reader.readline()).strip().lower(), b"quit")
                await reply("221 Bye")
                received.set_result(BytesParser(policy=policy.default).parsebytes(payload[:-3]))
            except Exception as exc:
                received.set_exception(exc)
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except ConnectionResetError:
                    # smtplib may reset TLS after the final SMTP 221 acknowledgement.
                    pass

        now = datetime.now(reminders.ZONE).replace(hour=12, minute=0)
        mongo = AsyncMongoMockClient()
        self.addCleanup(mongo.close)
        await mongo.org.users.insert_one(dict(id="team", email="team@example.org", role="collaborator"))
        await mongo.org.tasks.insert_one(dict(id="t", owner_id="team", due_date=now.date().isoformat(),
                                             title="Contenu privé"))
        with TemporaryDirectory() as tmp:
            ctx, cert_file = temporary_tls(Path(tmp))
            async with await asyncio.start_server(sink, host=HOST, port=0, ssl=ctx) as server:
                port = server.sockets[0].getsockname()[1]
                with patch.dict(os.environ, SSL_CERT_FILE=cert_file, SMK_SMTP_HOST=HOST, SMK_SMTP_PORT=str(port),
                                SMK_SMTP_LOGIN="local", SMK_SMTP_PASSWORD=password,
                                SMK_MAIL_FROM="studio@example.org", SMK_MAIL_RECIPIENTS="team@example.org",
                                FOUNDER_EMAIL="owner@example.org", FRONTEND_URL="https://studio.example.org",
                                SMK_MAIL_TIME="08:00"), patch("socket.getfqdn", return_value="localhost"):
                    report = await reminders.dispatch(mongo.org, mongo.fin, now, deliver=True)
                    msg = await asyncio.wait_for(received, timeout=3)
        self.assertEqual(report, {"sent": 1, "due": 1})
        self.assertEqual(str(msg["To"]), "team@example.org")
        self.assertIn("1 × Tâche", msg.get_content())
        self.assertNotIn("Contenu privé", msg.get_content())
        self.assertEqual(await mongo.org.mail_sent.count_documents({}), 1)
