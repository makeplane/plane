/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TUserPermissions } from "./enums";
import type { IIssueActivity, TIssuePriorities, TStateGroups } from ".";
import type { TLoginMediums } from "./instance";

/**
 * @description The start of the week for the user
 * @enum {number}
 */
export enum EStartOfTheWeek {
  SUNDAY = 0,
  MONDAY = 1,
  TUESDAY = 2,
  WEDNESDAY = 3,
  THURSDAY = 4,
  FRIDAY = 5,
  SATURDAY = 6,
}

/**
 * @description The calendar system the user sees dates in. Storage stays Gregorian
 * regardless of this value — it only selects which calendar is rendered.
 * @enum {string}
 */
export enum ECalendarSystem {
  GREGORIAN = "gregorian",
  PERSIAN = "persian",
  HIJRI = "hijri",
}

/**
 * @description Direction used when rendering this user's markdown / rich-text content.
 * Applies to content only — the surrounding app chrome keeps its own direction. RTL is the
 * default so Persian and English text sit side by side correctly.
 * @enum {string}
 */
export enum ETextDirection {
  RTL = "rtl",
  LTR = "ltr",
}

export interface IUserLite {
  avatar_url: string;
  display_name: string;
  email?: string;
  first_name: string;
  id: string;
  is_bot: boolean;
  last_name: string;
  joining_date?: string;
}
export interface IUser extends IUserLite {
  // only for uploading the cover image
  cover_image_asset?: string | null;
  cover_image?: string | null;
  // only for rendering the cover image
  cover_image_url: string | null;
  date_joined: string;
  email: string;
  is_active: boolean;
  is_email_verified: boolean;
  is_password_autoset: boolean;
  is_tour_completed: boolean;
  mobile_number: string | null;
  last_workspace_id: string;
  user_timezone: string;
  username: string;
  last_login_medium: TLoginMediums;
  theme: IUserTheme;
}

export interface IUserAccount {
  provider_account_id: string;
  provider: string;
  created_at: Date;
  updated_at: Date;
}

export type TUserProfile = {
  id: string | undefined;
  user: string | undefined;
  role: string | undefined;
  last_workspace_id: string | undefined;
  theme: {
    theme: string | undefined;
    primary: string | undefined;
    background: string | undefined;
    darkPalette: boolean | undefined;
  };
  onboarding_step: TOnboardingSteps;
  is_onboarded: boolean;
  is_tour_completed: boolean;
  use_case: string | undefined;
  billing_address_country: string | undefined;
  billing_address: string | undefined;
  has_billing_address: boolean;
  has_marketing_email_consent: boolean;
  language: string;
  created_at: Date | string;
  updated_at: Date | string;
  start_of_the_week: EStartOfTheWeek;
  calendar_system: ECalendarSystem;
  text_direction: ETextDirection;
};

export interface IInstanceAdminStatus {
  is_instance_admin: boolean;
}

export interface IUserSettings {
  id: string | undefined;
  email: string | undefined;
  workspace: {
    last_workspace_id: string | undefined;
    last_workspace_slug: string | undefined;
    last_workspace_name: string | undefined;
    last_workspace_logo: string | undefined;
    fallback_workspace_id: string | undefined;
    fallback_workspace_slug: string | undefined;
    invites: number | undefined;
  };
}

export interface IUserTheme {
  theme: string | undefined; // 'light', 'dark', 'custom', etc.
  primary?: string | undefined;
  background?: string | undefined;
  darkPalette?: boolean | undefined;
}

export interface IUserMemberLite extends IUserLite {
  email?: string;
}

export interface IUserActivity {
  created_date: string;
  activity_count: number;
}

export interface IUserPriorityDistribution {
  priority: TIssuePriorities;
  priority_count: number;
}

export interface IUserStateDistribution {
  state_group: TStateGroups;
  state_count: number;
}

export interface IUserActivityResponse {
  count: number;
  extra_stats: null;
  next_cursor: string;
  next_page_results: boolean;
  prev_cursor: string;
  prev_page_results: boolean;
  results: IIssueActivity[];
  total_pages: number;
  total_results: number;
}

export type UserAuth = {
  isMember: boolean;
  isOwner: boolean;
  isGuest: boolean;
};

export type TOnboardingSteps = {
  profile_complete: boolean;
  workspace_create: boolean;
  workspace_invite: boolean;
  workspace_join: boolean;
};

export interface IUserProfileData {
  assigned_issues: number;
  completed_issues: number;
  created_issues: number;
  pending_issues: number;
  priority_distribution: IUserPriorityDistribution[];
  state_distribution: IUserStateDistribution[];
  subscribed_issues: number;
}

export interface IUserProfileProjectSegregation {
  project_data: {
    assigned_issues: number;
    completed_issues: number;
    created_issues: number;
    id: string;
    pending_issues: number;
  }[];
  user_data: Pick<IUser, "avatar_url" | "cover_image_url" | "display_name" | "first_name" | "last_name"> & {
    date_joined: Date;
    user_timezone: string;
  };
}

export interface IUserProjectsRole {
  [projectId: string]: TUserPermissions;
}

export interface IUserEmailNotificationSettings {
  property_change: boolean;
  state_change: boolean;
  comment: boolean;
  mention: boolean;
  issue_completed: boolean;
}

/**
 * @description Delivery channels handled by the backend notification providers. EMAIL is served by
 * the dedicated email notification endpoints and therefore has no channel settings record.
 */
export type TNotificationChannel = "SMS" | "BALE";

/**
 * @description Field on the user payload that carries the channel specific delivery address. The
 * backend echoes it back on every channel so the client can send it as-is in the update payload.
 */
export type TNotificationChannelAddressField = "mobile_number" | "bale_chat_id";

export type TNotificationEvent = "property_change" | "state_change" | "comment" | "mention" | "issue_completed";

export type TNotificationEventPreferences = Record<TNotificationEvent, boolean>;

export interface IUserNotificationChannel {
  channel: TNotificationChannel;
  provider_configured: boolean;
  is_enabled: boolean;
  is_verified: boolean;
  last_status: string | null;
  last_delivered_at: string | null;
  last_error: string;
  address: string;
  address_field: TNotificationChannelAddressField;
  preferences: TNotificationEventPreferences;
}

/**
 * @description Aggregate returned by GET/PATCH /api/users/me/notification-channels/
 */
export interface IUserNotificationChannels {
  channels: IUserNotificationChannel[];
  events: TNotificationEvent[];
}

/**
 * @description Body of PATCH /api/users/me/notification-channels/. Exactly one of the address keys
 * matching the channel `address_field`, or `is_enabled`, is sent at a time.
 */
export interface INotificationChannelUpdatePayload {
  channel: TNotificationChannel;
  is_enabled?: boolean;
  mobile_number?: string;
  bale_chat_id?: string;
}

/**
 * @description Body of PATCH /api/users/me/notification-channel-preferences/
 */
export interface INotificationChannelPreferencePayload {
  channel: TNotificationChannel;
  event: TNotificationEvent;
  is_enabled: boolean;
}

export interface INotificationChannelPreference {
  channel: TNotificationChannel;
  event: TNotificationEvent;
  is_enabled: boolean;
}

export interface INotificationChannelPreferences {
  preferences: INotificationChannelPreference[];
  events: TNotificationEvent[];
}

/**
 * @description Body of POST /api/users/me/notification-channels/test/
 */
export interface INotificationChannelTestPayload {
  channel: TNotificationChannel;
}

/**
 * @description Error envelope returned by the test endpoint with HTTP 400. The message is already
 * user facing, so it is surfaced as-is in the toast.
 */
export interface INotificationChannelTestErrorResponse {
  error?: string;
  code?: string;
}

export type TProfileViews = "assigned" | "created" | "subscribed";

export type TPublicMember = {
  id: string;
  member: string;
  member__display_name: string;
  member__avatar: string;
};

// export interface ICurrentUser {
//   id: readonly string;
//   avatar: string;
//   first_name: string;
//   last_name: string;
//   username: string;
//   email: string;
//   mobile_number: string;
//   is_email_verified: boolean;
//   is_tour_completed: boolean;
//   onboarding_step: TOnboardingSteps;
//   is_onboarded: boolean;
//   role: string;
// }

// export interface ICustomTheme {
//   background: string;
//   text: string;
//   primary: string;
//   sidebarBackground: string;
//   sidebarText: string;
//   darkPalette: boolean;
//   palette: string;
//   theme: string;
// }

// export interface ICurrentUserSettings {
//   theme: ICustomTheme;
// }
