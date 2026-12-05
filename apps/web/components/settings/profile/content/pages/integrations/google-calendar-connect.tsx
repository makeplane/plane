/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import googleCalendarService from "@/services/google_calendar.service";

export function GoogleCalendarConnect() {
  const [isLoading, setIsLoading] = useState(false);

  const { data, mutate } = useSWR("google-calendar-status", () => googleCalendarService.getStatus());

  const handleConnect = async () => {
    setIsLoading(true);
    try {
      const { auth_url } = await googleCalendarService.getAuthUrl();
      window.location.href = auth_url;
    } catch {
      setIsLoading(false);
    }
  };

  const handleDisconnect = async () => {
    setIsLoading(true);
    try {
      await googleCalendarService.disconnect();
      mutate({ connected: false });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex items-center justify-between gap-4 rounded-md border border-subtle p-4">
      <div className="flex items-center gap-3">
        <img
          src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAJQAAACUCAMAAABC4vDmAAAAw1BMVEVChfT///80qFP7vAQZZ9IYgDgac+jqQzVGh/Ty9v77vSjy+fQ4qlYOcOg9guv/+vAAaOcqaNDttig/hegZgDypwfT6tAtLoVEAbOcAZOboGQA8gvT5+/7B0/cAYObpNyb2t7T2vrvj6/vb5fx8pvY0c9Vpkd1yn/YufPMFYtEAXNFgi96du/YAWdOWseVYjezN2/iHqvDpKhQxiUpnoXUAey2qx68Adh/X5doAcg6Wu57ttzZnk+ySsvG1y/UAWeUATeNEVJaKAAAEXUlEQVR4nO3c/XOTMBgHcNAORU0XRTSMl7nAxjarFJ1uKmX+/3+VQEh5b7YTknjm+WG3td3xuW/S5Gnaq6aTCu3I0rjUaqLOL+ywxmjVTxy7ly4f0yRqdXV99RE3qA030SFU6fr0maI2l/xIh1GrVaXSeJsYqEql6ZiviYVafcIFKuY4nx6CuvqoayFnExO1ugo1m/PosVHXthbJl9SFxmkdfwRqdc6b9BDUSqEUSqEUSqEUSqEUSqEUSqEUSj6UOxfq+Zz1ml0PMWFzxnr56w2zHpKTqc9Yxy+eMkuhFEqhFEqhFEqh/m1U2YhIhfL8NEusdZLF9iNhi6HCNAgQIAUDy/emBGYGDMOweKBsAxqtAijB46btuqKvOaAix+gVgPYIydsFoLp3eZSXwr6pVOUDE07qB3JAtU2g9eu2P8aQ3rs8yqdjh4Dhrov5VF8auB2SGe1Ny6PMNajHa1d93AJvDEQu7bQHcOu281wataEX24+WmRAVyJqFYYNaA7s8KoLVsDitGeTV4Rn0kyo46z4VFkd5ZrpGCKbty+QkKlhDt3RA6fOAxzrl2THsLJYm6EwqTBNyUjLYXBbPIq7uvkJQ+6XKJxSQF8sCP1S/yHA5Pv07Km5wyq1HIAqDzpwqbnAB2pVhCkTZJCm3mWg5JKmJQ4Uu2Xbj1m31fwhDYYsEdR8O7xOD8jBdvLtLlyCUF6VpGmW03UPJWPfJHXVfNcO0ZUhGg+SOClq7m7Mb79JFolA68cpBaFLI8kceIhhlgCCSYqL/dooquqt6rsNMAhSRYT+ljS+MJEGVhSOqGs4rgRtyTlQAyYTSd7DXUMmAql93gcGsEonS06pRAIP9TyiKtHlg3T984Yfy8sHumwtGhbtLJ+j3cxuhqG1SHmyAXkPnxWSiW4PTNR4orz43QN1zn5CeJvRMnJKi66TbyaQ+TIAbMSiddr9WM31wHZ9xP3iWckLZ9MgQ2LhclTxs0z4BxXq/OKG8hLbl0IjTXRo3B8Vg+BqL15KAm/MwgFDrcMwZOSDmtnjmsH1K15hG2imOK3q4PxRrCsDdiInn3oezoBcWGj3c57wh+wlELdF68iXWfdnIBwYXVPkmFgwCBxZXDDJ74p2ZIlO/qs76v2zrYm793N8++h2///GdUYVSKIVSKIVSqL9HuQJQFrMS8+WMdfziHbO0t+x6NWe9f8aq0zPtiF1P5iwm6uRMlw51+kGXDlXkJB2qzEk21Ellkgt1eqZLh6pzkgpFc5IJtc9JIlSTkzyoVk7SoNo5yYL60s5JElQ3JzlQvZykQH3p5SQDapCTBKhhTuJRp8OchKPGchKNGs1JMOpkNCexqImcCtRXYaipnArUzTdBqMmcCtT3WzGo6ZwK1J2Y4TuQU/k9eezxWwB1KKcSdfeDP+pgTtXXHP5kzarZUSeHTdUXQrJUc6P6Pd0oSv/54+C8mhnFyol+yejdzdHttGteFDMniipY328m1/Z5UWyT/gcnQwiSE71QUAAAAABJRU5ErkJggg=="
          alt="Google Calendar"
          className="h-6 w-6"
        />
        <div>
          <p className="text-sm text-custom-text-100 font-medium">Google Calendar</p>
          <p className="text-xs text-custom-text-300">
            {data?.connected
              ? "Your work items with due dates will sync to Google Calendar."
              : "Sync work items assigned to you with due dates to Google Calendar."}
          </p>
        </div>
      </div>

      {data?.connected ? (
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          onClick={handleDisconnect}
          loading={isLoading}
          label="Disconnect"
        />
      ) : (
        <Button
          variant="primary"
          size="sm"
          stretch="auto"
          onClick={handleConnect}
          loading={isLoading}
          label="Connect"
        />
      )}
    </div>
  );
}
