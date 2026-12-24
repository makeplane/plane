# Plane MCP Server

A [Model Context Protocol](https://modelcontextprotocol.io) server for a self-hosted
[Plane](https://plane.so). It gives an AI agent tools to read and manage projects, work
items, cycles, modules, intake and more, through Plane's public REST API (`/api/v1/`).

Built on [FastMCP](https://github.com/jlowin/fastmcp). It calls the REST API directly, with
no SDK in between, so it depends only on the routes your Plane serves.

- **15 tools**, one per Plane resource, covering 82 operations
- **Local or remote**: stdio, or streamable HTTP
- **API key** authentication, the same key Plane's REST API takes

## Quick start

Create an API key in Plane under **Profile settings → Personal access tokens**, and note
your workspace slug (the first path segment of your workspace URL).

### Remote, alongside Plane (streamable HTTP)

The repository's `docker-compose.yml` includes an `mcp` service in a compose profile of the
same name, so it is neither built nor started until the profile is on. Set
`COMPOSE_PROFILES=mcp` in `.env`, then:

```bash
docker compose up -d --build mcp proxy
```

Leave it set while the server runs: `docker compose down` only stops a service whose profile
is on.

The bundled proxy routes `/mcp/http/*` to it, so the endpoint is:

```
https://<your-plane-host>/mcp/http/api-key/mcp
```

Each request carries its own credentials:

| Header             | Value                   |
| ------------------ | ----------------------- |
| `Authorization`    | `Bearer <your-api-key>` |
| `X-Workspace-Slug` | `<your-workspace-slug>` |

For a client that takes a URL and headers:

```json
{
  "mcpServers": {
    "plane": {
      "type": "http",
      "url": "https://<your-plane-host>/mcp/http/api-key/mcp",
      "headers": {
        "Authorization": "Bearer <your-api-key>",
        "X-Workspace-Slug": "<your-workspace-slug>"
      }
    }
  }
}
```

If you run your own reverse proxy in place of the bundled one, route `/mcp/http/*` to the
`mcp` service on port 8211, and set `FORWARDED_ALLOW_IPS` to that proxy's address so the
server knows the request arrived over HTTPS.

The service has to reach Plane from inside its container. With no `WEB_URL` in `.env` it
calls Plane through the bundled proxy at `http://proxy`, which works as long as the proxy
listens on plain HTTP (`SITE_ADDRESS=:80`, the default). Everything works that way except
`workitem_attachment download_url`: with the bundled MinIO, Plane signs file links for the
host it was called on, so those links point at `http://proxy` and open only from inside
the compose network.

For download links that open anywhere, set `WEB_URL` to the address people open Plane at,
provided the container can reach it (a public hostname usually; `localhost` never). The
`deployments/cli/community` setup always sets `WEB_URL`; there, set
`PLANE_INTERNAL_BASE_URL=http://proxy` when the container cannot reach it.

If a client gets HTTP 503 from the endpoint, the server could not reach Plane to check the
key: the address above is the first thing to look at.

### Local (stdio)

The server runs as a subprocess of your MCP client. From a checkout of this repository,
with [uv](https://docs.astral.sh/uv/) installed:

```json
{
  "mcpServers": {
    "plane": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/plane/apps/mcp", "python", "-m", "plane_mcp", "stdio"],
      "env": {
        "PLANE_BASE_URL": "https://<your-plane-host>",
        "PLANE_API_KEY": "<your-api-key>",
        "PLANE_WORKSPACE_SLUG": "<your-workspace-slug>"
      }
    }
  }
}
```

Or build the image and run that:

```bash
docker build -t plane-ce-mcp-server apps/mcp
docker run -i --rm -e PLANE_BASE_URL -e PLANE_API_KEY -e PLANE_WORKSPACE_SLUG plane-ce-mcp-server stdio
```

Requires Python 3.11+.

## Tools

Each tool covers one kind of record and takes an `action`.

| Tool                  | What it covers                                                  | Actions                                                                                                                                           |
| --------------------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `cycle`               | Cycles (time-boxed iterations) and the work items in them       | `list`, `retrieve`, `create`, `update`, `delete`, `list_workitems`, `manage_workitems`, `transfer_workitems`, `complete`, `archive`, `unarchive`  |
| `intake`              | The intake (triage) queue of a project                          | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `label`               | Labels in a project                                             | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `member`              | The current user, workspace members, project members            | `me`, `list_workspace`, `list_project`, `add_to_project`                                                                                          |
| `module`              | Modules and the work items in them                              | `list`, `retrieve`, `create`, `update`, `delete`, `list_workitems`, `manage_workitems`, `archive`, `unarchive`                                    |
| `project`             | Projects, and a count of what each holds                        | `list`, `retrieve`, `create`, `update`, `delete`, `archive`, `unarchive`, `summary`                                                               |
| `state`               | Workflow states in a project                                    | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `sticky`              | Your personal sticky notes                                      | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `workitem`            | Work items: create, read, update, search                        | `list`, `retrieve`, `retrieve_by_identifier`, `search`, `create`, `update`, `delete`, `manage_assignee`, `manage_label`, `read_description_image` |
| `workitem_activity`   | The change history of a work item                               | `list`, `retrieve`                                                                                                                                |
| `workitem_attachment` | Files attached to a work item                                   | `list`, `read`, `download_url`, `upload_from_url`, `delete`                                                                                       |
| `workitem_comment`    | Comments on a work item                                         | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `workitem_link`       | Links on a work item                                            | `list`, `retrieve`, `create`, `update`, `delete`                                                                                                  |
| `workitem_relation`   | Relations between work items (blocking, duplicate, ...)         | `list`, `create`                                                                                                                                  |
| `workspace`           | Which workspace this connection is bound to, checked with Plane | `retrieve`                                                                                                                                        |

### Finding work items

This server has no query language, and `workitem list` cannot filter by state, assignee or
any other field. To find work items:

- by text, across the workspace or within one project: `workitem search`
- by readable id such as `ENG-42`: `workitem retrieve_by_identifier`
- by the id another system knows it by: `workitem list` with `external_id` and `external_source`
- everything in a project, a page at a time: `workitem list`
- everything in a cycle or module: `cycle list_workitems`, `module list_workitems`

Lists are paginated. Pass the `next_cursor` from one page as `cursor` to get the next.

### What is not here

The tools cover what Plane's public API serves. That API has no routes for pages, work
item types and custom properties, saved views, time tracking, or estimates, so there are
no tools for them. Three smaller gaps:

- A relation between work items can be created but not removed.
- A member can be added to a project, but there is no action to change their role or
  remove them. The API has routes for both, addressed by a membership id that none of its
  list routes returns.
- Workspace invitations are left out on purpose: they send email and need a workspace admin.

## Configuration

| Variable                  | Purpose                                                                                                                                                                                                                                                                  | Default                      |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------- |
| `PLANE_BASE_URL`          | URL of your Plane instance. Required: there is no default.                                                                                                                                                                                                               |                              |
| `PLANE_INTERNAL_BASE_URL` | Address to call Plane on when the server cannot reach `PLANE_BASE_URL` (for example `http://proxy` inside compose). Used in place of `PLANE_BASE_URL` when set. With the bundled MinIO it must be an address that also serves file storage, and download links carry it. |                              |
| `PLANE_API_KEY`           | API key. stdio only; over HTTP each request sends its own.                                                                                                                                                                                                               |                              |
| `PLANE_WORKSPACE_SLUG`    | Workspace to act on. stdio only; over HTTP each request sends its own.                                                                                                                                                                                                   |                              |
| `MCP_PATH_PREFIX`         | Path prefix for the HTTP endpoint. Must match the reverse proxy's route.                                                                                                                                                                                                 | none (`/mcp` in compose)     |
| `LOG_PAYLOADS`            | Log tool arguments and results. These include work item content.                                                                                                                                                                                                         | `false`                      |
| `FORWARDED_ALLOW_IPS`     | HTTP only. Addresses of reverse proxies whose `X-Forwarded-Proto` is believed, comma-separated, or `*`.                                                                                                                                                                  | `127.0.0.1` (`*` in compose) |

The HTTP transport listens on port 8211. When stopped it waits up to 35 seconds for calls
that are running, so give its container a stop grace period longer than that (the compose
files use 40 seconds).

Plane limits each API key to 60 requests a minute by default (`API_KEY_RATE_LIMIT`, set on
the Plane API, not on this server). Most actions make one request and a few make several;
over HTTP the server also spends one a minute confirming the key. An agent working through
a list can pass the limit: raise it if tool calls start failing with HTTP 429.

### Fetching URLs for attachments

`workitem_attachment upload_from_url` downloads a URL the caller supplies and attaches the
file, up to 5 MB. The server refuses addresses on private and loopback networks, so a caller cannot use
it to read services on the server's own network. If `HTTPS_PROXY` or `HTTP_PROXY` is set,
the download goes through that proxy and the proxy becomes the only such control: restrict
what it may reach.

## Development

```bash
cd apps/mcp
uv sync --extra dev
uv run pytest                 # needs no network or credentials
uv run ruff check .
uv run ruff format --check .
```

Run the HTTP transport locally against a Plane API on port 8000:

```bash
PLANE_BASE_URL=http://localhost:8000 uv run python -m plane_mcp http
# endpoint: http://localhost:8211/http/api-key/mcp
```

Layout:

- `plane_mcp/client.py`: the HTTP client every tool calls Plane's API through
- `plane_mcp/tools/`: one module per tool; `registry.py` lists them in advertised order
- `plane_mcp/toolkit/`: what the tool modules share (action declarations, parameter checks, pagination, mentions)
- `plane_mcp/auth/`: API-key verification for the HTTP transport
- `tests/tools/test_routes.py`: checks every request a tool makes against the routes in `apps/api/plane/api/urls`
- `tests/tools/request_contract.json`: the exact request (method, path, query, body) each action sends. When you
  mean to change one, rewrite it with `UPDATE_REQUEST_CONTRACT=1 uv run pytest tests/tools/test_request_contract.py`
  and review the diff

To add a tool for a new public API route, add a module under `plane_mcp/tools/`, list it
in `registry.py`, and add its row to the table above. The tests fail until all three agree.

## License

AGPL-3.0-only, like the rest of this repository. See [LICENSE.txt](../../LICENSE.txt).
Parts of this code were first published under the MIT license; that notice is kept in
[UPSTREAM-LICENSE](UPSTREAM-LICENSE).
