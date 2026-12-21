# Taskika

<p>
  <img src="apps/web/Taskika-Logo-Pack/02-PNG-Transparent/Taskika-Logo-Primary.png" alt="Taskika" width="360" />
</p>

**Taskika** is a modern, self-hosted project and office management platform for teams that need more than a simple task board. It combines work items, cycles, modules, views, pages and analytics with organization-wide governance: customizable roles and permissions, recurring todo workflows, and a full Monitoring & Evaluation (M&E) module.

Taskika is built for organizations that need to know who owns what, track recurring responsibilities across weeks, months and quarters, and measure performance with structured evaluations and reports.

## Highlights

- **Work Items** — Create, assign and track rich work items with sub-properties, attachments, related items and activity history.
- **Cycles & Modules** — Plan sprints and break large projects into manageable deliverables with progress and burn-down insights.
- **Views & Pages** — Save filtered views, build a shared knowledge base and organize documentation with a rich text editor.
- **Analytics** — Visualize project and workspace activity with configurable date ranges, comparisons and reports.
- **Governance & RBAC** — Parameterized roles, permission groups and organization-defined access control. Sensible default roles are seeded for research and office teams and can be adapted without code changes.
- **Recurring Todo Engine** — Define recurring responsibilities and automatically generate due todo periods and checklist items for individuals, teams or roles.
- **Monitoring & Evaluation (M&E)** — Manage frameworks, indicators, periods, targets, evaluations and reports with role-based visibility.
- **Team Management** — Invite members, assign roles and types, and manage workspace access from a unified settings area.
- **East Africa Time** — Dates and time-based workflows default to `Africa/Dar_es_Salaam` (UTC+3) so office days and recurring periods follow local time. Set `TASKIKA_TIME_ZONE` to use another region.
- **Taskika Branding** — A full logo pack lives in [`apps/web/Taskika-Logo-Pack`](apps/web/Taskika-Logo-Pack) and is used across the web, admin and space apps.

## Default governance roles

Taskika seeds templates for common office roles so a new organization can start quickly and customize everything from there:

1. Office Administrator and Finance
2. Project Coordinator and Office Coordinator
3. Researchers
4. Researchers Associates
5. Projects Specialists
6. IT Admin
7. Senior Management
8. Research Assistance

Roles, permission groups and individual permissions are fully editable by the organization admin. Additional company templates provide starter workflows for other organization types.

## 🚀 Quick start (native)

Taskika runs natively without Docker.

### Prerequisites

- Node.js `>= 22.22.0` and `pnpm` `11.10.0`
- Python `3.12`
- PostgreSQL and Redis running locally

### Start the project

```bash
./start.sh
```

`start.sh` prepares the environment, installs missing dependencies, runs database migrations, and starts:

| Service       | URL                           |
| ------------- | ----------------------------- |
| API (Django)  | http://localhost:8050         |
| Web app       | http://localhost:8051         |
| Taskika Admin | http://localhost:3001/sultan/ |

Logs are written to `logs/` and process IDs to `.run/`. On first run, `start.sh` creates `apps/api/.env` with a generated `SECRET_KEY` if it does not already exist.

### Stop the project

```bash
./stop.sh
```

### Ports and timezone

You can override the defaults with environment variables:

```bash
API_PORT=8050 WEB_PORT=8051 ADMIN_PORT=3001 TASKIKA_TIME_ZONE=Africa/Dar_es_Salaam ./start.sh
```

## 🛠️ Development

Install frontend dependencies from the repository root:

```bash
pnpm install
```

Common commands:

```bash
pnpm dev                 # Start frontend dev servers through Turborepo
pnpm build               # Build all packages and apps
pnpm check               # Run format, lint and type checks
pnpm check:types         # TypeScript type checking
pnpm check:lint          # OxLint across packages
pnpm fix                 # Auto-fix formatting and lint issues
```

Backend commands run from `apps/api` using the project virtual environment:

```bash
cd apps/api
.venv/bin/python manage.py migrate
.venv/bin/pytest
.venv/bin/pytest -m unit
```

Backend linting uses Ruff (configured in `apps/api/ruff.toml`), and Python dependencies are declared in `apps/api/pyproject.toml` with a root `requirements.txt` export used by `start.sh`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines and the [AGENTS.md](AGENTS.md) file for repository conventions.

## 📁 Project structure

| Path                   | Description                                                               |
| ---------------------- | ------------------------------------------------------------------------- |
| `apps/api`             | Django REST API, background tasks, RBAC, recurring engine and M&E modules |
| `apps/web`             | Main Taskika web application                                              |
| `apps/admin`           | Instance administration (Taskika Admin)                                   |
| `apps/space`           | Public space application                                                  |
| `apps/live`            | Realtime collaboration service                                            |
| `apps/proxy`           | HTTP proxy configuration                                                  |
| `packages/*`           | Shared UI blocks, editor, types, utilities, i18n, hooks and configuration |
| `start.sh` / `stop.sh` | Native project start and stop scripts                                     |
| `requirements.txt`     | Python requirements used by the native setup                              |

## ⚙️ Built with

- [React Router](https://reactrouter.com/) and TypeScript
- [Django](https://www.djangoproject.com/) and Django REST Framework
- [MobX](https://mobx.js.org/) for frontend state management
- [PostgreSQL](https://www.postgresql.org/) and [Redis](https://redis.io/)

## 🛡️ Security

If you discover a security vulnerability, please report it responsibly instead of opening a public issue. See [SECURITY.md](SECURITY.md) for details.

## 🤝 Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and follow the [Code of Conduct](CODE_OF_CONDUCT.md) in all project spaces.

## 💬 Support & contact

- **Help number:** [+255 778 769 590](tel:+255778769590)
- **Developer email:** [coderxsultan@gmail.com](mailto:coderxsultan@gmail.com)
- **Developer portfolio:** [mohamadkamardin.space](https://mohamadkamardin.space)
- **Repository:** [github.com/MohamadKamardin1/task](https://github.com/MohamadKamardin1/task)

## License

This project is licensed under the [GNU Affero General Public License v3.0](LICENSE.txt).
