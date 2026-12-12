/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DialogActions, DialogInfo } from "@makeplane/propel/components/dialog";
import { SourceCodeLink } from "@/components/common/source-code-link";

export function ProductUpdatesFooter() {
  return (
    <DialogActions>
      <DialogInfo>
        <SourceCodeLink />
      </DialogInfo>
    </DialogActions>
  );
}
