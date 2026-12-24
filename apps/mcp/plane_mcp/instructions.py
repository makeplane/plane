# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Server instructions, sent to a client before it lists the tools.

Every backticked `tool action` pair here names a real one, so
`tests/tools/test_references.py` follows each and fails if a name stops
resolving.
"""

from __future__ import annotations

SERVER_INSTRUCTIONS = """
## Working with Plane

Every connection is bound to one workspace: `workspace retrieve` says which.
Each tool covers one kind of record and takes an action.

Work items always belong to a project; ask which if one is not named. Find a
project's id with `project list`.

## Finding work items

There is no query language on this server. To find work items:
1. By text, in any project: `workitem search` with query=...
2. By their readable id (e.g. "PROJ-12"): `workitem retrieve_by_identifier`.
3. Everything in a project: `workitem list` with project_id, paging with the
   next_cursor it returns. Narrow the page by reading its fields: state,
   priority, assignees, labels, dates.
4. Everything in a cycle or module: `cycle list_workitems` /
   `module list_workitems`.

States, labels and members are referred to by id. Resolve a name to an id
with `state list`, `label list` and `member list_project` before writing.
"""
