# Infrastructure Engineering Lab

A hands-on Ubuntu Server 24.04 lab for practicing infrastructure automation,
Linux service management, reverse proxying and operational verification. Ansible
manages a static website, a small Python API, Nginx configuration, and systemd
application and monitoring units.

The project documents iterative work, controlled existing-VM testing and debugging,
including a systemd timestamp-format issue discovered during scheduled verification.
It is a learning portfolio built with assistance and review, not a claim of wholly
independent implementation or a production-hardened platform.

## Architecture Overview

```mermaid
%% Infrastructure Engineering Lab — current implementation, not a production design.
%% Source: app/app.py; app/check-health.sh; roles/nginx/templates/infra-lab.conf.j2;
%% systemd/infra-lab-app.service.j2; systemd/infra-lab-health.service.j2;
%% systemd/infra-lab-health.timer; roles/nginx/defaults/main.yml.
%% Deployment: dashed arrows. HTTP: solid arrows. Systemd execution: thick arrows.
%% State queries: dotted lines without arrowheads; not HTTP requests.
flowchart TB
    controller["Ansible controller<br/>Local Mac"]
    client["HTTP client<br/>Browser or curl"]

    subgraph vm["Ubuntu Server 24.04 VM"]
        ssh["VM SSH entry point<br/>Deployment access; sudo for privileged tasks"]
        managed["Ansible-managed packages, files and units<br/>Application, website, Nginx and monitoring"]
        nginx["Nginx<br/>HTTP port 80; IPv4 / IPv6<br/>Explicit default server"]
        web["Static website<br/>/var/www/infra-lab/index.html"]
        python["Python standard-library HTTPServer<br/>127.0.0.1:8000<br/>GET /health returns healthy JSON"]
        appunit["infra-lab-app.service<br/>Starts Python; Restart=on-failure"]
        timer["infra-lab-health.timer<br/>Every minute<br/>OnCalendar=*-*-* *:*:00; AccuracySec=1s"]
        healthunit["infra-lab-health.service<br/>Type=oneshot"]
        script["check-health.sh<br/>Reports failures with nonzero exit status"]
        states["Read-only service-state queries<br/>systemctl is-active --quiet<br/>nginx and infra-lab-app"]
    end

    controller -. "Deployment: SSH to the VM, not Nginx" .-> ssh
    ssh -. "Ansible configuration / deployment" .-> managed
    client -->|"HTTP GET / or /api/health"| nginx
    nginx -->|"GET /: serves static content"| web
    nginx -->|"/api/health proxies to /health over loopback HTTP"| python
    appunit ==>|"ExecStart: /usr/bin/python3 app.py"| python
    timer ==>|"Triggers health-check service"| healthunit
    healthunit ==>|"ExecStart"| script
    script -.- states
    script -->|"curl http://127.0.0.1/api/health; expects HTTP 200"| nginx

    subgraph legend["Flow legend"]
        deployment["Dashed arrows: SSH deployment / configuration"]
        http["Solid arrows: HTTP request or static-content handling"]
        execution["Thick arrows: systemd execution"]
        query["Dotted line: service-state queries; no direct backend HTTP check"]
    end

    classDef deploymentNode fill:#e8f1ff,stroke:#245ca6,color:#102a43;
    classDef httpNode fill:#e8f7ee,stroke:#237a45,color:#143d25;
    classDef executionNode fill:#f2ebff,stroke:#7540a0,color:#35204a;
    class controller,ssh,managed deploymentNode;
    class client,nginx,web,python httpNode;
    class appunit,timer,healthunit,script,states executionNode;

%% Scope notes:
%% Port 80 and the website path reflect current role defaults, not immutable settings.
%% Python also implements GET / returning application JSON; Nginx / serves the website.
%% The checker checks service activity and proxied HTTP status, not JSON payload contents.
%% Separate Ansible readiness checks verify the API JSON. The script does not repair services.
%% SSH port/firewall provisioning is outside this automation's scope.
%% Arrows show logical relationships, not a guarantee of exact runtime timing or recovery.
```

[Standalone editable Mermaid source](docs/images/architecture-overview.mmd).
Keep this block and the source file synchronized when updating the architecture.

**Endpoint distinction:** Nginx receives `/api/health` and proxies it to the Python
application's `/health` endpoint at `http://127.0.0.1:8000/health`. The `/api/` prefix
is removed by the proxy configuration. `/` on Nginx serves the website; `/` on the
Python API returns application JSON. The backend listens only on loopback.

## Technologies

| Technology | Role in the lab |
|---|---|
| Ubuntu Server 24.04 | Target Linux environment |
| Ansible / Jinja2 | Package, file, configuration and service automation |
| Nginx | Static website, reverse proxy and configuration validation |
| Python standard library | Small HTTP API and health response |
| systemd | Application lifecycle, oneshot health service and minute-based timer |
| Bash / curl | Service and proxied HTTP health checks |
| Git | Versioned infrastructure source and operational documentation |

## What the lab automates

- Application source, health-check script and systemd service deployment.
- Root-owned website content, Nginx site configuration and enabled-site symlink.
- Candidate and installed Nginx configuration checks before explicit service actions.
- Ordered daemon-reload/restart handlers and readiness-gated monitoring startup.
- Immediate infrastructure checks and optional observation of a new scheduled check.

### Repository and deployment order

`site.yml` imports these playbooks in order:

1. `deploy-infra-lab.yml`: Python/curl, app/checker, service units, daemon reload,
   application handler execution and startup.
2. `configure-nginx.yml`: Nginx role, packages, website, candidate preflight,
   config/link, installed validation, service start and conditional reload.
3. `enable-monitoring.yml`: website/API readiness, required service-file checks,
   timer deployment, ordered daemon-reload/restart handlers, and startup.
4. `verify-lab.yml`: immediate, read-only acceptance.

`verify-monitoring.yml` is optional, separate bounded scheduled acceptance.
`tasks-readiness.yml` shares HTTP checks. `manage-nginx.yml` aliases configure;
`test-nginx-role.yml` and the nested role test are deployment entry points, not
unit tests. `validate-nginx.yml` stages a candidate and installs the helper remotely;
it is NOT read-only. `roles/nginx/` contains the shared validator and canonical
template. `systemd/*.j2` and the timer are deployed. Historical examples and unused
scaffolding are not deployment inputs.
`app/` and `web/` are source; `lab-vars.yml` contains application defaults.

## Deployment and verification

Before running any commands, complete [prerequisites, setup and routing review](#prerequisites-setup-and-recovery-instructions).

### Manual deployment and acceptance (approval required)

These commands are provided for deliberate operator use. The existing-VM acceptance
reported below was performed by the operator; documentation updates do not run them:

```bash
source .venv/bin/activate
ansible-playbook -i inventory.ini site.yml --ask-become-pass
ansible-playbook -i inventory.ini verify-lab.yml
ansible-playbook -i inventory.ini verify-monitoring.yml
```

Individual playbooks follow the same order. Monitoring requires managed app and
health-service files; readiness alone is not sufficient. Immediate verification
checks services via the unchanged checker, website 200/content, API 200/JSON,
and active/enabled timer. It does not require a historical timer execution.

Scheduled verification captures the timer's monotonic trigger baseline, then polls
up to about 120 seconds (24 five-second retry delays, plus command time). It requires
a newer trigger, service start at/after that trigger, inactive completion, success
result and zero exit code. No service is started by verification. A timeout means
scheduled success remains UNVERIFIED: inspect timer/service journals rather than
assuming the deployment failed or accepting an old successful result. Individual
D-Bus/systemctl property queries are not an atomic snapshot. Do not manually start
the health service during this check: timing correlation cannot prove trigger provenance
against concurrent manual activation. Reboots during observation invalidate it.

### Verified hands-on work

Controlled runtime acceptance on the existing Ubuntu VM was reported by the
operator (not independently rerun during this documentation update):

- Application deployment: `changed=0`, `failed=0`.
- Nginx deployment: candidate validation, installed-configuration validation and
  reload succeeded; Nginx and the Python application remained active.
- Website and API: HTTP 200 with a healthy backend JSON response.
- Monitoring deployment: `changed=0`; immediate verification passed.
- Scheduled monitoring verification passed after correcting a systemd timestamp-
  format defect by querying numeric D-Bus microseconds.
- Full `site.yml`: `ok=34 changed=3 failed=0`. All three changes were temporary
  Nginx candidate-workspace creation, rendering and cleanup. No unnecessary
  application/timer restart or Nginx reload occurred during that final unchanged run.

## Troubleshooting and Engineering Lessons

For troubleshooting, inspect nginx -t, systemctl status, list-timers, application
and health-service journals. 502 suggests backend failure; wrong website suggests
routing/root issues; timer active alone does not prove healthy scheduled checks.

The scheduled observer originally compared a human-readable systemd duration with
numeric microseconds. Successful health checks were therefore rejected. Querying
numeric D-Bus properties corrected that defect, and the operator successfully
retested the observer. The lesson is to verify output formats before using CLI
values in arithmetic, and to distinguish a verifier failure from a service failure.

The final unchanged run also showed why Ansible's total changed count needs context:
creating, rendering and removing a temporary validation workspace reports changes
without requiring an application restart, timer restart or Nginx reload.

## Prerequisites, Setup, and Recovery Instructions

### Prerequisites and configuration

Controller: Python, Git, ansible-core in a virtual environment. Local syntax checks
used ansible-core 2.22.0/Python 3.13.18. No non-builtin collections or external Python
app libraries are required. A tested version pin is future work.
Target: Ubuntu 24.04, systemd, Python 3 bootstrap, SSH, apt connectivity, existing
non-root user/group and sudo privileges. Deployment does not create accounts or
change firewall, networking or SSH. IPv6 listening is assumed.
The optional scheduled verifier additionally requires target-side `busctl`, accessible
systemd system-bus D-Bus properties, and compatible uint64 monotonic microsecond
values (`t <integer>` output). It reads timer `LastTriggerUSecMonotonic` and service
`ExecMainStartTimestampMonotonic` directly rather than parsing formatted durations.

Use a private ignored inventory based on inventory.example.ini. Never publish
inventory, SSH keys, passwords, raw logs or configuration dumps.
`lab_app_user` defaults to ansible_user; group to that user; app directory to
/home/<user>/infra-lab-app. Override for other layouts; paths with whitespace are
unsupported by current unit command lines. `nginx_port=80` and
`nginx_web_root=/var/www/infra-lab` are role defaults. Health/verification assume
port 80; backend binding/port remain fixed. Do not override ports independently.

### Controller bootstrap and private inventory

Run these commands locally from the repository root, using Python 3 with venv/pip
support. They are setup instructions, not commands executed by this documentation
update. If `.venv` already exists, reuse it after checking its Python/Ansible versions
rather than recreating it. The version below matches the recorded local syntax checks;
it is not a claim of support for every controller Python version.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'ansible-core==2.22.0'
ansible-playbook --version
# Create a local inventory only if one does not already exist:
cp -n inventory.example.ini inventory.ini
```

Edit `inventory.ini` privately to replace the documentation address, username and
example SSH-key path with your target's connection settings. Keep the example
sanitized and never commit the real inventory or keys. `cp -n` preserves an existing
inventory; it does not update or sanitize it. Confirm exclusion with:

```bash
git check-ignore inventory.ini .venv/
```

Ansible requires working SSH access and target Python before deploying. Review the
routing decision below before the first Nginx run. Use `--ask-become-pass` where
sudo requires a password; do not place passwords in inventory or command lines.

### Routing decision: explicit lab default

The lab claims IPv4 and IPv6 default_server listeners, appropriate ONLY when this
VM is approved as a single-purpose lab. No other sites are disabled/deleted.
Other named virtual hosts can still route by Host; a default is not universal
ownership of all hostnames/address-specific listeners.

The shared helper substitutes the candidate into a private temporary main-config
copy, preserving other enabled sites. Nginx's own `nginx -t` detects duplicate
defaults. A preflight runs even when the destination template is unchanged, before
config/link installation. The template also validates before replacement. Installed
configuration is checked before service startup/reload. The helper requires exactly
one conventional enabled-sites include; nonstandard includes/layouts need review.

Before deployment, an operator should privately inspect `sudo nginx -T` and
`ls -l /etc/nginx/sites-enabled/`, including conf.d and address-specific defaults.
If an existing site owns the default, decide explicitly whether to retain it.
Do not automatically remove sites. After backup/approval, an operator may disable
an unused stock default symlink or adjust its listener designation. Validate with
`sudo nginx -t` before an approved reload. If unrelated defaults must remain,
revise this lab to non-default listeners with an explicit hostname and matching
Host-aware checks instead. That routing choice requires operator approval.

### Handlers and interrupted-deployment recovery

Source changes notify application restart; app unit changes notify daemon reload
then restart. Health-service unit changes notify daemon reload only. Handlers are
flushed before ensuring application startup. Timer changes notify daemon reload
then timer restart, after readiness and service-definition checks. An unchanged run
ensures services are started/enabled without restarting them.

Nginx candidate preflight runs every time, before config/link changes; installed
validation runs before startup. Config/link changes notify ordered validation and
reload handlers. Website content changes need no reload. See the verified run and engineering lessons above for why temporary workspace
changes do not imply service restarts.

An interrupted deployment can install files without executing their handlers.
A retry may see unchanged files and NOT repeat the missed restart/reload. Service
active state does not prove current source/unit/config was loaded. There is no
automatic interrupted-run recovery or rollback. Existing monitoring continues during
updates and can observe transient failures. Concurrent controllers are unsupported.

After a failure, inspect errors, installed files, journals and current service state.
Correct the cause or restore reviewed known-good files with approval. Re-run the
relevant deployment playbook to finish installation. If handler execution was missed
or uncertain, an operator can then explicitly apply the affected component on the VM:

```bash
# Only after reviewing installed units/source; brief interruption is expected.
sudo systemctl daemon-reload
sudo systemctl restart infra-lab-app.service  # if app source/unit apply was missed
# Only if timer definition application was missed AND readiness now succeeds:
sudo systemctl restart infra-lab-health.timer
# Only after confirming intended routing/configuration:
sudo nginx -t && sudo systemctl reload nginx
```

These are manual recovery actions, not commands run by this task. Perform only the
affected actions, then run immediate and optional scheduled acceptance. Do not restart
the oneshot health service as a substitute for observing scheduled execution.
Configuration backups cover Nginx only, with no retention policy. Packages can start
Nginx during installation; disk and running state can differ after partial failure.

## Known Limitations and Security Considerations

Fresh-server reproduction and interrupted-deployment recovery remain untested.
These results establish acceptance only for the existing lab environment, not
production readiness or cross-platform compatibility. Check mode cannot prove
runtime behavior. See [the audit](docs/KAN-17-audit.md) for remaining limitations.

HTTP only, no production authentication/TLS/rate limiting; existing lab user owns
application code. Review source, screenshots,
staged contents and history for sensitive data before publication. Gitignore is not
secret detection and does not remove already staged files.

The health checker reports failures but does not repair services. An active timer
alone does not establish successful execution. Scheduled observation is optional,
uses non-atomic property reads, and cannot conclusively establish timer provenance
under concurrent manual operations. Its acceptance window is bounded by retries,
not a hard wall-clock timeout.

## Learning Journey

Follow the broader [Learning Journey](https://github.com/CodingMancer/learning-journey)
for ongoing infrastructure learning. This project's
[implementation, troubleshooting and acceptance notes](docs/KAN-17-audit.md)
record its engineering decisions and verified results.

## MIT-0 license

The project's original code, examples and documentation are licensed under
[MIT No Attribution (MIT-0)](LICENSE). It permits broad reuse, modification and
redistribution, including commercial use, without requiring attribution. The software
is provided without warranty; see the license for the full terms.

License text follows the [SPDX MIT-0 reference](https://spdx.org/licenses/MIT-0.html).
No personal copyright holder or authorship claim has been invented. Existing MIT-0
SPDX identifiers are consistent with this choice.

Local review found no conflicting third-party notices in project source. Generated
Ansible scaffolding already marked MIT-0 retains that identifier. This is a review
of available files/history, not proof of every snippet's external provenance.
Installed dependencies in the ignored virtual environment, Python, Ansible, Nginx,
and systemd retain their respective licenses; this repository does not relicense
them. Any externally sourced material added later needs its own provenance review.
