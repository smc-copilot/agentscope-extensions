# Deploy facts (SSH read-only, 2026-12-12)

Host `litellm-k3s-01` / `192.168.99.69`. Nothing was modified on the server.

| Item | Fact |
| --- | --- |
| Version | v2.0.13 @ `2a736ad65c8be91f59717bb6093af0d8f7633a98` |
| API | `127.0.0.1:18080` (container `agentscope-api`) |
| Web UI | `127.0.0.1:18081` SPA |
| Public | nginx `https://192.168.99.69:18081`, ACL `192.168.0.0/16` |
| Auth | HTTP Basic; htpasswd user `admin` only |
| Identity | `X-User-ID $remote_user`; client header overwritten |
| Writes | require `Origin: https://192.168.99.69:18081` |
| Routing | `Accept: text/html` → SPA; else → API |
| TLS | self-signed, SAN IP `192.168.99.69` |
| Casdoor | absent |
| Agent id | list record `id` |
