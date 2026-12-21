import { CORE_EXTENSIONS } from "@plane/utils";
import type { ExtensionFileSetStorageKey } from "@/types/storage";

export type NodeFileMapType = Partial<
  Record<
    CORE_EXTENSIONS.IMAGE | CORE_EXTENSIONS.CUSTOM_IMAGE,
    {
      fileSetName: ExtensionFileSetStorageKey;
    }
  >
>;

export const NODE_FILE_MAP: NodeFileMapType = {
  [CORE_EXTENSIONS.IMAGE]: {
    fileSetName: "deletedImageSet",
  },
  [CORE_EXTENSIONS.CUSTOM_IMAGE]: {
    fileSetName: "deletedImageSet",
  },
};
