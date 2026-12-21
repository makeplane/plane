import { LegalPage } from "@/components/legal/legal-page";
import { PRIVACY_POLICY } from "@/components/legal/legal-content";

export default function PrivacyPolicyPage() {
  return <LegalPage document={PRIVACY_POLICY} />;
}
