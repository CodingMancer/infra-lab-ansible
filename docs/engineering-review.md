# Infrastructure Lab: Engineering Review and Technical FAQs

This reference explains the lab’s components, dependencies and engineering trade-offs.
[README](../README.md) maintains setup, deployment and recovery instructions;
[the audit](KAN-17-audit.md) records acceptance evidence. The
[editable architecture](images/architecture-overview.mmd) shows the relationships.

## 1. Project overview

### Summary

This Ubuntu infrastructure learning lab uses Ansible to deploy a static website,
a small Python API behind Nginx, and systemd application and monitoring units.
It demonstrates configuration validation, service ordering, health checks and
troubleshooting. The existing VM passed controlled acceptance, including an unchanged
run without unnecessary restarts. The project was developed with assistance and
review; it is not a production platform or a claim of independent implementation.

### Implementation overview

Ansible runs on a local Mac and connects to an Ubuntu Server 24.04 VM over SSH.
It installs application dependencies, deploys Python and Bash source, and renders
systemd units. Nginx serves the website on port 80 and proxies `/api/health` to the
Python standard-library HTTP server's `/health` endpoint on `127.0.0.1:8000`.
The backend is not directly bound to the VM's external interfaces.

Systemd manages the application. A minute-based timer triggers a oneshot health
service that runs a Bash script. That script checks Nginx and application service
states, then requests the health endpoint through Nginx. Ansible separately checks
website content and API JSON. Monitoring startup waits for those readiness checks.

The Nginx role validates a proposed configuration against the existing enabled
sites before installing it, and validates the installed configuration before explicit
service operations. Handlers reload systemd before restarting changed units.
A documented verifier defect involved comparing a formatted duration with an integer;
querying numeric D-Bus timestamps corrected the comparison.

The operator-reported final run was `ok=34 changed=3 failed=0`; the changes were
only temporary Nginx validation files. Fresh-VM reproduction and interrupted-run
recovery remain untested. Existing-VM acceptance does not establish production readiness.

### Evidence boundary

The audit reports application deployment `changed=0 failed=0`, monitoring deployment
`changed=0`, successful Nginx candidate/installed validation and reload, HTTP 200
website/API responses with healthy JSON, and passing immediate/scheduled checks.
No unnecessary application/timer restart or Nginx reload occurred on the final
unchanged orchestration run. These are existing-VM results supplied by the operator,
not proof of clean-host reproducibility, all failure paths, or cross-platform support.

## 2. Architecture walkthrough

**Deployment traffic:** the controller sends Ansible operations over SSH to the VM,
not to Nginx. Privileged tasks use sudo through `become`. The VM hosts packages,
website/app files, Nginx and systemd units. Deployment does not configure SSH,
networking, firewall rules or accounts.

**Client traffic:** an HTTP client reaches Nginx on port 80. `/` serves
`/var/www/infra-lab/index.html` by default. Nginx's `/api/` location uses a trailing-
slash proxy target, replacing that prefix: `/api/health` becomes backend `/health`.
Python uses `http.server.HTTPServer`, not Flask. Its `/` returns application JSON,
`/health` returns healthy JSON, and unknown paths return 404. Nginx `/` and Python
`/` are different handlers. Explicit IPv4/IPv6 default listeners require an operator
routing decision; existing conflicting defaults are not automatically disabled.

**Application lifecycle:** `infra-lab-app.service` runs Python as the configured
non-root lab user, uses the configured working directory, and restarts on failure.
It is enabled for boot. Service active state alone does not demonstrate API health.

**Scheduled monitoring:** `infra-lab-health.timer` uses
`OnCalendar=*-*-* *:*:00` with `AccuracySec=1s`: a minute-based schedule, not an exact
real-time execution guarantee. It triggers `infra-lab-health.service` (oneshot),
which executes `check-health.sh`. A successful oneshot becomes inactive normally.
The script checks `nginx` and `infra-lab-app` activity and HTTP 200 from
`http://127.0.0.1/api/health`. It does not make an additional direct-backend HTTP
request or validate JSON. Output is available through the service journal. The
script reports failures; it does not repair them.

**Verification:** immediate verification invokes the checker, checks timer active/
enabled state, and verifies website content and API JSON. Optional scheduled
verification observes a newer timer trigger and correlated successful completed
service execution. It does not start the service. Neither verifier changes
configuration; requests may naturally produce access logs.

## 3. Repository file reference

Paths below are relative to the repository root.

| File or group | Purpose and interaction |
|---|---|
| `site.yml` | Imports application, Nginx, monitoring, then immediate verification in dependency order. |
| `deploy-infra-lab.yml` | Installs Python/curl, app/checker and service units; flushes ordered systemd handlers before ensuring app startup. |
| `configure-nginx.yml` | Runs the Nginx role for website/proxy deployment. |
| `manage-nginx.yml` | Compatibility entry point importing configure; does not provide a separate implementation. |
| `enable-monitoring.yml` | Requires HTTP readiness and managed service files before installing/enabling the timer. |
| `verify-lab.yml` | Immediate read-only acceptance of checker, timer state and shared HTTP checks. |
| `tasks-readiness.yml` | Shared website 200/content and API 200/healthy-JSON checks, with bounded retries. |
| `verify-monitoring.yml` | Optional observer using numeric D-Bus monotonic timestamps and systemctl result/state queries. |
| `validate-nginx.yml` | Installs the helper and stages a candidate; despite its name it writes remote files, so is not read-only. |
| `test-nginx-role.yml`, `roles/nginx/tests/test.yml` | Deployment entry points, not unit tests or proof that tests passed. |
| `lab-vars.yml` | App account/group/directory defaults; assumes existing account and `/home` layout unless overridden. |
| `inventory.example.ini` | Sanitized connection placeholders; actual inventory stays private/ignored. |
| `roles/nginx/tasks/main.yml` | Packages, root-owned website/helper, candidate preflight, config/link, installed validation, startup and handler flush. |
| `roles/nginx/defaults/main.yml` | Port 80 and website-root defaults; checker/verification assume port 80. |
| `roles/nginx/templates/infra-lab.conf.j2` | Renders listeners, web root and loopback proxy configuration. |
| `roles/nginx/files/validate-infra-lab-nginx` | Private temporary main-config copy substitutes the candidate while retaining other sites; nginx -t decides validity; cleanup uses an EXIT trap. |
| `roles/nginx/handlers/main.yml` | Validates active configuration before the notified Nginx reload. |
| `roles/nginx/meta/main.yml`, role README | Declares no role dependencies; documents role scope and assumptions. |
| `app/app.py` | Standard-library HTTP API managed by the application unit. |
| `app/check-health.sh` | Service-state and proxied-HTTP checks; nonzero exit signals failure. |
| `systemd/infra-lab-app.service.j2` | User/group, working directory, Python command and restart policy. |
| `systemd/infra-lab-health.service.j2` | Non-root oneshot invocation of the checker. |
| `systemd/infra-lab-health.timer` | Minute schedule targeting the health service. |
| `web/index.html` | Static website deployed by the Nginx role; no reload needed for content changes. |
| `.gitignore`, `LICENSE` | Exclude local sensitive/generated files; MIT-0 covers original project material. |

Historical unit examples and unused scaffolding are not active deployment inputs.

## 4. Key engineering concepts

**Idempotency** means repeating a desired-state operation does not repeatedly change
already-correct resources. `state: started` does not restart an active app. The final
run still reports three changes because temporary candidate files are created,
rendered and removed. Evaluate service effects and task purpose, not just totals.

**Roles** group related tasks/defaults/templates/handlers. This Nginx role reduces
duplication, but depends on repository website source; it is not a standalone Galaxy
package. **Handlers** run when notified by changed tasks and are normally coalesced.
Their definition order matters: daemon reload before restart, Nginx validation
before reload. `flush_handlers` applies pending changes before subsequent startup.

**Jinja2 templates** turn variables into concrete files. For example,
`lab_app_user` becomes systemd's `User=` and `nginx_web_root` becomes Nginx's root.
Variables improve portability but do not create users or remove OS assumptions.

A **reverse proxy** receives a client request and forwards it to a backend.
Here it gives the client one HTTP entry point while Python stays on loopback.
This is not TLS or authentication, and does not by itself secure an exposed VM.

A **systemd service** describes how to run a process; a **timer** schedules another
unit. `daemon-reload` makes systemd reread definitions; restarting an application
makes its process load new code. Neither action substitutes for the other.

A **health check** tests selected behavior, not everything. Process activity,
HTTP status, expected JSON and scheduled completion answer different questions.
This script's HTTP request exercises Nginx plus the backend but cannot prove
performance, security or overall reliability.

**Ordering and validation** prevent avoidable failures: deploy backend before
proxy readiness; start monitoring after readiness; validate Nginx before service
operations. The candidate helper expects exactly one conventional enabled-sites
include. Validation failure does not undo earlier package/content changes or
provide transactional rollback.

## 5. Troubleshooting lessons grounded in evidence

**Verified timestamp defect:** scheduled checks succeeded in the journal while the
observer retried. It compared formatted `LastTriggerUSecMonotonic` duration text
with numeric microseconds using shell integer operators. The current observer gets
uint64 timestamps through `busctl`, validates `t <integer>` output and compares
consistent units. Operator retesting passed. Lesson: inspect raw inputs and exit
conditions before concluding the monitored service is broken.

**Verified Nginx validation:** candidate validation, installed validation and reload
succeeded during acceptance. The helper preserves other enabled sites, and nginx -t
can reject duplicate default listeners. An actual duplicate-default incident or
recovery test is not documented; conflict rejection is an implemented safeguard,
not a documented failure-path test. Privately inspect config before changing
routing; do not disable unrelated sites automatically.

**Observed unchanged-run behavior:** temporary validation-workspace changes did not
require application/timer restart or proxy reload. This connects Ansible's reporting
to actual operational impact.

**Documented recovery gap:** interruption after file installation but before handlers
can leave old running state. A repeat run may not notify those handlers again. Use
the README's reviewed manual recovery procedure; this recovery remains untested.

## 6. Engineering Design Decisions & FAQs

These decisions explain the current implementation and its evidence boundaries.

| Question | Technical explanation |
|---|---|
| What does the lab automate? | Packages, application/checker deployment, website/proxy configuration, systemd units and readiness-gated monitoring, with separate verification. |
| Why place Nginx in front of Python? | It serves static content and routes API requests to a loopback backend through one entry point. The backend uses Python's standard-library HTTP server. |
| How do /api/health and /health differ? | The first is the Nginx-facing URL; the proxy replaces /api/ with /, reaching Python /health. |
| How are unnecessary restarts avoided? | Changed source/units notify handlers; unchanged resources use started/enabled states. Website content needs no reload. |
| Does changed=3 indicate repeated service changes? | Not in the documented final run: all three changes were temporary validation-workspace operations, with no unnecessary restarts/reload observed by the operator. |
| How is scheduled monitoring verified? | Timer active state is insufficient. The optional observer requires a newer trigger and correlated completed successful service, with concurrency limitations. |
| Why did verification reject successful health checks? | A formatted duration was being used as an integer. Numeric D-Bus timestamps corrected the observer, and operator retesting passed. |
| What happens if deployment stops halfway? | Files may be installed while handlers are missed. No automatic rollback/recovery is claimed; inspect and explicitly apply affected actions after approval. |
| What improvements remain? | Demonstrate fresh-host reproduction and interrupted recovery; then assess a dedicated service account, HTTPS and dependency pinning according to deployment needs. |
| What does the acceptance evidence establish? | Operator-reported success on the existing VM, including unchanged-run behavior. It does not establish every failure path, independent authorship, or fresh-host reproducibility. |
| Is the project production-ready? | No. Existing-VM acceptance is documented, but production hardening, fresh-host reproduction and interrupted-deployment recovery are not established. |

## 7. Five-minute refresher

**Architecture:** Mac Ansible → SSH → Ubuntu VM. Client → Nginx :80 → static website
or loopback Python API. Systemd app service runs Python; minute timer → oneshot
health service → Bash checker → service activity plus proxied HTTP status.

**Important files:** `site.yml` (order), `deploy-infra-lab.yml` (app/units),
`roles/nginx/tasks/main.yml` and validator (safe configuration),
`enable-monitoring.yml` (readiness gate), `app/check-health.sh` (actual checks),
`verify-lab.yml` (immediate), `verify-monitoring.yml` (scheduled).

| Endpoint | Handler / purpose |
|---|---|
| Nginx `/` on port 80 | Static website |
| Nginx `/api/health` | Proxy to Python `/health` |
| Python `127.0.0.1:8000/health` | Healthy JSON |
| Python `127.0.0.1:8000/` | Application JSON, not the static website |

**Diagnostic commands:** examples for deliberate operator use on the VM; none were
run while writing this guide. They query/check rather than restart services. Requests
can generate access logs; keep config/journal output private and sanitize before sharing.

| Command | Purpose |
|---|---|
| `sudo nginx -t` | Validate installed configuration; does not reload it |
| `sudo nginx -T` | Inspect configuration/includes and listener conflicts; output may be sensitive |
| `systemctl status nginx infra-lab-app.service infra-lab-health.timer` | Inspect current process/timer state |
| `systemctl list-timers infra-lab-health.timer` | Inspect scheduling information |
| `journalctl -u infra-lab-app.service -u infra-lab-health.service --since today --no-pager` | Inspect application and health-check execution history |
| `curl --fail http://127.0.0.1/` | Check the Nginx website response |
| `curl --fail http://127.0.0.1/api/health` | Exercise proxy and backend; inspect JSON separately |
| `curl --fail http://127.0.0.1:8000/health` | Optional direct-backend diagnosis; NOT a check made by the Bash script |

**Known limitations:** existing-VM acceptance only; fresh reproduction and interrupted
recovery untested; HTTP only; no authentication/rate limiting; app owned by existing
lab user; fixed port/layout assumptions; no automatic rollback or checker-driven
repair; no backup retention; existing timers continue during updates. Scheduled
observation retries for about 120 seconds plus command time, is not an atomic snapshot
or hard timeout, and cannot prove provenance against manual activation/reboots.
Use the [README](../README.md) for deployment and approved recovery steps.
