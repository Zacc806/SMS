export type Role = "admin" | "operator" | "viewer";

export type CampaignStatus = "draft" | "active" | "paused" | "completed" | "cancelled";

export type StageStatus =
  | "pending"
  | "list_uploaded"
  | "scheduled"
  | "sending"
  | "done"
  | "skipped";

export type MessageStatus =
  | "queued"
  | "sending"
  | "sent"
  | "delivered"
  | "undelivered"
  | "expired"
  | "status_unknown"
  | "failed"
  | "cancelled"
  | "in_doubt";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface User {
  id: number;
  login: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface SegmentsInfo {
  encoding: "GSM-7" | "UCS-2";
  chars: number;
  segments: number;
}

export interface Template {
  stage_no: number;
  text: string;
  rendered_example: string;
  segments_info: SegmentsInfo;
  updated_at: string;
}

export interface Preview {
  rendered_example: string;
  segments_info: SegmentsInfo;
}

export interface Settings {
  stage2_delay_days: number;
  stage3_delay_days: number;
  quiet_start: string;
  quiet_end: string;
  sender_name: string;
  send_rate_per_minute: number;
  dry_run: boolean;
  sending_halted: { reason: string; at: string } | null;
  status_poll_minutes: number;
}

export type UploadErrorCode = "invalid_phone" | "duplicate_in_file" | "stop_listed" | "empty_object";

export interface UploadErrorRow {
  row: number;
  raw_phone: string;
  raw_object: string;
  code: UploadErrorCode;
  message: string;
}

export interface UploadReport {
  upload_id: number;
  filename: string;
  total_rows: number;
  valid: number;
  invalid: number;
  duplicates: number;
  stoplisted: number;
  new_vs_previous_stage: number;
  applied: boolean;
  errors: UploadErrorRow[];
}

export interface StageCounters {
  total: number;
  queued: number;
  sending: number;
  sent: number;
  delivered: number;
  undelivered: number;
  expired: number;
  status_unknown: number;
  failed: number;
  cancelled: number;
  in_doubt: number;
}

export interface Stage {
  id: number;
  stage_no: number;
  status: StageStatus;
  scheduled_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  recipients_count: number;
  suggested_at: string | null;
  last_upload: UploadReport | null;
  counters: StageCounters;
}

export interface Campaign {
  id: number;
  name: string;
  status: CampaignStatus;
  created_at: string;
  completed_at: string | null;
  stages: Stage[];
}

export interface CampaignListItem {
  id: number;
  name: string;
  status: CampaignStatus;
  created_at: string;
  stage_statuses: StageStatus[];
  recipients_total: number;
}

export interface Message {
  id: number;
  campaign_id: number;
  campaign_name: string;
  stage_no: number;
  phone: string;
  object_name: string;
  text: string | null;
  status: MessageStatus;
  attempts: number;
  sent_at: string | null;
  final_status_at: string | null;
  provider_message_id: string | null;
  provider_status: string | null;
  segments: number | null;
  last_error: string | null;
  is_dry_run: boolean;
  created_at: string;
}

export interface PhoneHistory {
  phone: string;
  in_stop_list: boolean;
  total_messages: number;
  messages: Message[];
}

export interface ReportRow {
  stage_no: number;
  total: number;
  delivered: number;
  undelivered: number;
  failed: number;
  pending: number;
  delivered_pct: number;
}

export interface Report {
  campaign_id: number;
  campaign_name: string;
  rows: ReportRow[];
  total_sent: number;
  total_delivered: number;
  delivered_pct: number;
}

export interface StopListItem {
  phone: string;
  reason: string;
  added_at: string;
}

export interface StopListAddResult {
  added: number;
  invalid: string[];
}

export interface AuditEntry {
  id: number;
  user_id: number | null;
  user_login: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  ip: string | null;
  created_at: string;
}

export interface Balance {
  balance: string;
  currency: string;
}

export interface TestSendResult {
  phone: string;
  provider_message_id: string;
  dry_run: boolean;
}

export interface OverviewStage {
  stage_no: number;
  status: StageStatus;
  total: number;
  delivered: number;
  undelivered: number;
  failed: number;
  pending: number;
}

export interface OverviewCampaign {
  id: number;
  name: string;
  status: CampaignStatus;
  total: number;
  delivered: number;
  undelivered: number;
  failed: number;
  pending: number;
  cancelled: number;
  delivered_pct: number;
  stages: OverviewStage[];
}

export interface Overview {
  campaigns: OverviewCampaign[];
  dry_run: boolean;
  sending_halted: { reason: string; at: string } | null;
  sender_name: string;
  send_rate_per_minute: number;
  quiet_start: string;
  quiet_end: string;
  balance: string | null;
  balance_currency: string | null;
  worker_ok: boolean;
  worker_heartbeat_age_seconds: number | null;
}
