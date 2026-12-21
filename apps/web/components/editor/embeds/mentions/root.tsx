// local imports
import { EditorUserMention } from "./user";
import type { TCallbackMentionComponentProps } from "@plane/editor";

export function EditorMentionsRoot(props: TCallbackMentionComponentProps) {
  const { entity_identifier, entity_name } = props;

  switch (entity_name) {
    case "user_mention":
      return <EditorUserMention id={entity_identifier} />;
    default:
      return null;
  }
}
