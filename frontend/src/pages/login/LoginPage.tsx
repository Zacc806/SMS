import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { Button, Field } from "../../components/ui";

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [loginValue, setLoginValue] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) {
    return <Navigate to="/campaigns" replace />;
  }

  const from = (location.state as { from?: string } | null)?.from ?? "/campaigns";

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(loginValue, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось войти");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 360, margin: "14vh auto 0", padding: "var(--s5)" }}>
      <h1 style={{ textAlign: "center", marginBottom: "var(--s2)" }}>АТАМУРА</h1>
      <div className="label" style={{ textAlign: "center", marginBottom: "var(--s6)" }}>
        SMS-уведомления · служба эксплуатации
      </div>
      <form onSubmit={(event) => void submit(event)}>
        <Field label="Логин">
          <input
            type="text"
            value={loginValue}
            onChange={(event) => setLoginValue(event.target.value)}
            autoComplete="username"
            autoFocus
          />
        </Field>
        <Field label="Пароль">
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </Field>
        {error && (
          <p style={{ color: "var(--err)", marginTop: 0 }} role="alert">
            {error}
          </p>
        )}
        <Button variant="primary" disabled={busy || !loginValue || !password} {...{ type: "submit" }}>
          {busy ? "Вход…" : "Войти"}
        </Button>
      </form>
    </div>
  );
}
