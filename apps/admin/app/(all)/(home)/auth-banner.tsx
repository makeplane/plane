import type { TAdminAuthErrorInfo } from "@plane/constants";
import { Banner } from "@makeplane/propel/components/banner";

type TAuthBanner = {
  bannerData: TAdminAuthErrorInfo | undefined;
  handleBannerData?: (bannerData: TAdminAuthErrorInfo | undefined) => void;
};

export function AuthBanner(props: TAuthBanner) {
  const { bannerData, handleBannerData } = props;

  if (!bannerData) return <></>;
  return (
    <Banner
      placement="inline"
      variant="info"
      description={<>{bannerData.message}</>}
      dismissLabel="Dismiss banner"
      onDismiss={() => handleBannerData && handleBannerData(undefined)}
    />
  );
}
