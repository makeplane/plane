import { LegalPage } from "@/components/legal/legal-page";
import { TERMS_OF_SERVICE } from "@/components/legal/legal-content";

export default function TermsOfServicePage() {
  return <LegalPage document={TERMS_OF_SERVICE} />;
}
