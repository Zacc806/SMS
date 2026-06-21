import { api, apiBlob, apiUpload } from "./client";
import type {
  AuditEntry,
  Balance,
  Campaign,
  CampaignListItem,
  Message,
  Overview,
  Page,
  PhoneHistory,
  Preview,
  Report,
  Settings,
  StopListAddResult,
  StopListItem,
  Template,
  TestSendResult,
  User,
} from "./types";

export const authApi = {
  login: (login: string, password: string) =>
    api<User>("/v1/auth/login", { method: "POST", json: { login, password } }),
  logout: () => api<{ ok: boolean }>("/v1/auth/logout", { method: "POST" }),
  me: () => api<User>("/v1/auth/me"),
};

export const usersApi = {
  list: () => api<User[]>("/v1/users"),
  create: (body: { login: string; password: string; full_name: string; role: string }) =>
    api<User>("/v1/users", { method: "POST", json: body }),
  patch: (id: number, body: Partial<{ full_name: string; role: string; password: string; is_active: boolean }>) =>
    api<User>(`/v1/users/${id}`, { method: "PATCH", json: body }),
};

export const templatesApi = {
  list: () => api<Template[]>("/v1/templates"),
  update: (stageNo: number, text: string) =>
    api<Template>(`/v1/templates/${stageNo}`, { method: "PUT", json: { text } }),
  preview: (text: string) => api<Preview>("/v1/templates/preview", { method: "POST", json: { text } }),
};

export const settingsApi = {
  get: () => api<Settings>("/v1/settings"),
  update: (patch: Partial<Settings>) => api<Settings>("/v1/settings", { method: "PUT", json: patch }),
  resumeSending: () => api<{ ok: boolean }>("/v1/settings/resume-sending", { method: "POST" }),
  balance: () => api<Balance>("/v1/integration/mobizon/balance"),
  testSend: (phone: string) =>
    api<TestSendResult>("/v1/integration/mobizon/test-send", { method: "POST", json: { phone } }),
};

export const campaignsApi = {
  list: () => api<CampaignListItem[]>("/v1/campaigns"),
  get: (id: number) => api<Campaign>(`/v1/campaigns/${id}`),
  create: (name: string) => api<Campaign>("/v1/campaigns", { method: "POST", json: { name } }),
  rename: (id: number, name: string) =>
    api<Campaign>(`/v1/campaigns/${id}`, { method: "PATCH", json: { name } }),
  action: (id: number, action: "pause" | "resume" | "complete" | "cancel") =>
    api<Campaign>(`/v1/campaigns/${id}/${action}`, { method: "POST" }),
  upload: (id: number, stageNo: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiUpload<import("./types").UploadReport>(`/v1/campaigns/${id}/stages/${stageNo}/upload`, form);
  },
  confirm: (id: number, stageNo: number, uploadId: number) =>
    api<Campaign>(`/v1/campaigns/${id}/stages/${stageNo}/confirm`, {
      method: "POST",
      json: { upload_id: uploadId },
    }),
  schedule: (id: number, stageNo: number, scheduledAt: string) =>
    api<Campaign>(`/v1/campaigns/${id}/stages/${stageNo}/schedule`, {
      method: "POST",
      json: { scheduled_at: scheduledAt },
    }),
  unschedule: (id: number, stageNo: number) =>
    api<Campaign>(`/v1/campaigns/${id}/stages/${stageNo}/schedule`, { method: "DELETE" }),
  launch: (id: number, stageNo: number) =>
    api<Campaign>(`/v1/campaigns/${id}/stages/${stageNo}/launch`, { method: "POST" }),
  skip: (id: number, stageNo: number) =>
    api<Campaign>(`/v1/campaigns/${id}/stages/${stageNo}/skip`, { method: "POST" }),
  uploadErrorsUrl: (id: number, stageNo: number) =>
    `/api/v1/campaigns/${id}/stages/${stageNo}/upload-errors.xlsx`,
};

export const messagesApi = {
  list: (params: URLSearchParams) => api<Page<Message>>(`/v1/messages?${params.toString()}`),
  exportBlob: (params: URLSearchParams) => apiBlob(`/v1/messages/export.xlsx?${params.toString()}`),
  requeue: (id: number) => api<Message>(`/v1/messages/${id}/requeue`, { method: "POST" }),
  phoneHistory: (phone: string) => api<PhoneHistory>(`/v1/phones/${encodeURIComponent(phone)}/history`),
};

export const reportsApi = {
  summary: (campaignId: number) => api<Report>(`/v1/reports/summary?campaign_id=${campaignId}`),
};

export const overviewApi = {
  get: () => api<Overview>("/v1/overview"),
};

export const stopListApi = {
  list: () => api<StopListItem[]>("/v1/stop-list"),
  add: (phones: string[], reason: string) =>
    api<StopListAddResult>("/v1/stop-list", { method: "POST", json: { phones, reason } }),
  remove: (phone: string) =>
    api<{ ok: boolean }>(`/v1/stop-list/${encodeURIComponent(phone)}`, { method: "DELETE" }),
};

export const auditApi = {
  list: (params: URLSearchParams) => api<Page<AuditEntry>>(`/v1/audit-log?${params.toString()}`),
};
