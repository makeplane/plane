import { EAuthModes } from "@plane/constants";
// components
import { ChangeTemporaryPasswordForm } from "@/components/account/auth-forms/change-temporary-password";
import { AuthHeader } from "@/components/auth-screens/header";
// layouts
import DefaultLayout from "@/layouts/default-layout";

function ChangeTemporaryPasswordPage() {
  return (
    <DefaultLayout>
      <div className="relative z-10 flex h-screen w-screen flex-col items-center overflow-hidden overflow-y-auto px-8 pt-6 pb-10">
        <AuthHeader type={EAuthModes.SIGN_IN} />
        <ChangeTemporaryPasswordForm />
      </div>
    </DefaultLayout>
  );
}

export default ChangeTemporaryPasswordPage;
