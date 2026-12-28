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

States, labels and members are referred to by id. Resolve a name to an id
with `state list`, `label list` and `member list_project` before writing.
"""
