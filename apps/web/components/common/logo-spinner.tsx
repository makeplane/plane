/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// assets
import KippsLogo from "@/app/assets/images/kipps-logo-spinner.png?url";

export function LogoSpinner() {
  return (
    <div className="relative flex h-16 w-16 items-center justify-center sm:h-24 sm:w-24">
      <div
        className="absolute h-full w-full animate-[kipps-spin_1.6s_linear_infinite] rounded-full"
        style={{
          background: "conic-gradient(from 0deg, transparent 0%, #c084fc 20%, transparent 40%)",
          maskImage: "radial-gradient(circle, transparent 62%, black 64%, black 100%)",
          WebkitMaskImage: "radial-gradient(circle, transparent 62%, black 64%, black 100%)",
        }}
      />
      <img
        src={KippsLogo}
        alt="logo"
        className="relative z-10 h-9 w-auto object-contain animate-[kipps-breathe_1.6s_ease-in-out_infinite] sm:h-14"
      />
      <style>{`
        @keyframes kipps-spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
        @keyframes kipps-breathe {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.65; transform: scale(0.9); }
        }
      `}</style>
    </div>
  );
}
