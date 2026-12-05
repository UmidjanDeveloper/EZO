# Database TLS roots

`supabase-root-2021.crt` is Supabase's public root CA ("Supabase Root 2021 CA",
valid until 2031-04-26, SHA-256 `80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA`),
the same certificate the Supabase dashboard offers under Database → SSL Configuration.
The Supabase pooler does not chain to the system trust store, so `sslrootcert=system`
fails with "certificate verify failed". Point libpq at this file instead and keep
`sslmode=verify-full`:

- Vercel (the function root is `/var/task`):
  `...?sslmode=verify-full&sslrootcert=/var/task/certs/supabase-root-2021.crt&connect_timeout=10`
- Docker image (`/app`): `sslrootcert=/app/certs/supabase-root-2021.crt`

It is a public certificate, not a secret. Never disable verification instead.
