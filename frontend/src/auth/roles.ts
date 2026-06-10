import type { Role } from "../api/types";

export const PERMISSIONS = {
  manageCampaigns: ["admin", "operator"],
  manageStopList: ["admin", "operator"],
  requeueMessages: ["admin", "operator"],
  editTemplates: ["admin"],
  manageSettings: ["admin"],
  manageUsers: ["admin"],
  viewAudit: ["admin"],
} as const satisfies Record<string, readonly Role[]>;

export type Action = keyof typeof PERMISSIONS;

export function can(role: Role, action: Action): boolean {
  return (PERMISSIONS[action] as readonly Role[]).includes(role);
}
