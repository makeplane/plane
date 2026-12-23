/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane constants
import type { TAdminAuthErrorInfo } from "@plane/constants";
import { Banner } from "@makeplane/propel/components/banner";
import { useAdminLanguage } from "@/hooks/use-admin-language";

type TAuthBanner = {
  bannerData: TAdminAuthErrorInfo | undefined;
  handleBannerData?: (bannerData: TAdminAuthErrorInfo | undefined) => void;
};

export function AuthBanner(props: TAuthBanner) {
  const { bannerData, handleBannerData } = props;
  const { t } = useAdminLanguage();

  if (!bannerData) return <></>;
  return (
    <Banner
      placement="inline"
      variant="info"
      description={<>{bannerData.message}</>}
      dismissLabel={t("signin.dismiss")}
      onDismiss={() => handleBannerData && handleBannerData(undefined)}
    />
  );
}
