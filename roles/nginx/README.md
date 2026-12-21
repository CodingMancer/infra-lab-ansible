# Nginx role

Ubuntu 24.04/systemd role requiring become, Python and apt access. Installs Nginx,
gawk/coreutils, root-owned website, shared validation helper, config and enabled link.
Requires repository web/index.html; not a standalone Galaxy role.
Defaults: nginx_port=80, nginx_web_root=/var/www/infra-lab. Backend stays at
127.0.0.1:8000. Health checks assume port 80.

Unconditional candidate preflight precedes config/link changes; installed nginx -t
precedes startup/reload. Explicit default_server conflicts stop deployment; unrelated
sites are preserved. Operator routing decision and recovery are in root README.
Config/link changes notify validation then reload handlers. Interrupted runs may
require explicit manual service recovery; see root README. No automatic rollback.
No Galaxy dependencies. Tests are deployment entry points, not unit-test evidence.
License: MIT-0; see the root LICENSE and README for terms and provenance scope.
