# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The workflow engine: rules of the form trigger, conditions, actions.

``catalog`` says which rules make sense, ``engine`` decides when one runs, ``actions`` does the work.
"""
