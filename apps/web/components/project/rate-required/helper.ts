/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TEstimateCurrency } from "@plane/types";

/** The server's refusal to add people who have no hourly rate in the project's currency. */
export type TRateRefusal = {
  code: "MEMBER_RATE_REQUIRED";
  currency: TEstimateCurrency;
  member_ids: string[];
  can_set_rate: boolean;
};

/** What the person adding them said about each of those members. */
export type TRateAnswers = Record<string, { amount?: string; exempt?: boolean } | undefined>;

export const isRateRefusal = (error: unknown): error is TRateRefusal =>
  (error as { code?: string } | undefined)?.code === "MEMBER_RATE_REQUIRED";

export const withRateAnswers = <T extends { member_id: string }>(members: T[], answers: TRateAnswers) =>
  members.map((member) => {
    const answer = answers[member.member_id];
    if (answer?.exempt) return Object.assign({ rate_exempt: true }, member);
    if (answer?.amount) return Object.assign({ rate_amount: answer.amount }, member);
    return member;
  });
