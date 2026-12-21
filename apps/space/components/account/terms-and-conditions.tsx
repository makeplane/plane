type Props = {
  isSignUp?: boolean;
};

const WEB_BASE_URL = process.env.VITE_WEB_BASE_URL || "";
const TERMS_OF_SERVICE_URL = `${WEB_BASE_URL}/terms/`;
const PRIVACY_POLICY_URL = `${WEB_BASE_URL}/privacy/`;

export function TermsAndConditions(props: Props) {
  const { isSignUp = false } = props;
  return (
    <span className="flex items-center justify-center py-6">
      <p className="text-center text-body-xs-regular whitespace-pre-line text-secondary">
        {isSignUp ? "By creating an account" : "By signing in"}, you agree to our{" \n"}
        <a href={TERMS_OF_SERVICE_URL} target="_blank" rel="noopener noreferrer">
          <span className="text-body-xs-medium underline hover:cursor-pointer">Terms of Service</span>
        </a>{" "}
        and{" "}
        <a href={PRIVACY_POLICY_URL} target="_blank" rel="noopener noreferrer">
          <span className="text-body-xs-medium underline hover:cursor-pointer">Privacy Policy</span>
        </a>
        {"."}
      </p>
    </span>
  );
}
