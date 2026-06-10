import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import type { Action } from "./roles";
import { useAuth } from "./AuthContext";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { loading, user } = useAuth();
  const location = useLocation();
  if (loading) {
    return <div style={{ padding: "var(--s6)" }}>Загрузка…</div>;
  }
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return <>{children}</>;
}

export function RequireAction({ action, children }: { action: Action; children: ReactNode }) {
  const { allowed } = useAuth();
  if (!allowed(action)) {
    return <Navigate to="/campaigns" replace />;
  }
  return <>{children}</>;
}
