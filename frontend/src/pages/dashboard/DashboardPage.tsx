import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { overviewApi, settingsApi } from "../../api/resources";
import type { Overview, OverviewCampaign } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, EmptyState, useToast } from "../../components/ui";

const REFRESH_MS = 30_000;

export function DashboardPage() {
  const [data, setData] = useState<Overview | null>(null);
  const { allowed } = useAuth();
  const toast = useToast();

  const load = useCallback(() => {
    overviewApi
      .get()
      .then(setData)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки обзора", "error"),
      );
  }, [toast]);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  const resume = async () => {
    try {
      await settingsApi.resumeSending();
      toast.show("Отправка возобновлена");
      load();
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось возобновить", "error");
    }
  };

  if (data === null) {
    return (
      <>
        <h1 style={{ marginBottom: "var(--s5)" }}>Обзор</h1>
        <EmptyState>Загрузка…</EmptyState>
      </>
    );
  }

  const totals = data.campaigns.reduce(
    (acc, c) => ({
      delivered: acc.delivered + c.delivered,
      pending: acc.pending + c.pending,
      failed: acc.failed + c.failed,
      total: acc.total + c.total,
    }),
    { delivered: 0, pending: 0, failed: 0, total: 0 },
  );

  return (
    <>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
        <h1 style={{ marginBottom: "var(--s5)" }}>Обзор</h1>
        <span className="label">обновляется каждые 30 с</span>
      </div>

      <div
        style={{
          display: "flex",
          gap: "var(--s5)",
          flexWrap: "wrap",
          alignItems: "center",
          paddingBottom: "var(--s4)",
          borderBottom: "1px solid var(--line)",
          marginBottom: "var(--s5)",
        }}
      >
        <Chip
          text={data.dry_run ? "ТЕСТОВЫЙ РЕЖИМ" : "БОЕВОЙ РЕЖИМ"}
          color={data.dry_run ? "var(--warn)" : "var(--ok)"}
        />
        <Meta label="воркер" value={data.worker_ok ? "активен" : "нет сигнала"} color={data.worker_ok ? "var(--ok)" : "var(--err)"} />
        <Meta
          label="баланс Mobizon"
          value={data.balance ? `${data.balance} ${data.balance_currency ?? ""}`.trim() : "—"}
        />
        <Meta label="подпись" value={data.sender_name || "общая (без Beeline)"} color={data.sender_name ? undefined : "var(--warn)"} />
        <Meta label="скорость" value={`${data.send_rate_per_minute}/мин`} />
        <Meta label="окно отправки" value={`${data.quiet_start}–${data.quiet_end}`} />
      </div>

      {data.sending_halted && (
        <div
          style={{
            border: "1px solid var(--err)",
            color: "var(--err)",
            padding: "var(--s3) var(--s4)",
            marginBottom: "var(--s5)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "var(--s4)",
          }}
        >
          <span>
            <strong>Отправка остановлена.</strong> {data.sending_halted.reason}
          </span>
          {allowed("manageSettings") && (
            <Button variant="danger" onClick={() => void resume()}>
              Возобновить
            </Button>
          )}
        </div>
      )}

      <div style={{ display: "flex", gap: "var(--s7)", flexWrap: "wrap", margin: "0 0 var(--s6)" }}>
        <Big value={totals.delivered} label="доставлено" color="var(--ok)" />
        <Big value={totals.pending} label="в работе" />
        <Big value={totals.failed} label="ошибки / отложено" color={totals.failed ? "var(--err)" : undefined} />
        <Big value={totals.total} label="всего сообщений" />
      </div>

      {data.campaigns.length === 0 ? (
        <EmptyState>Кампаний пока нет</EmptyState>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
            gap: "var(--s4)",
          }}
        >
          {data.campaigns.map((c) => (
            <CampaignCard key={c.id} c={c} senderName={data.sender_name} />
          ))}
        </div>
      )}
    </>
  );
}

function CampaignCard({ c, senderName }: { c: OverviewCampaign; senderName: string }) {
  // Without a registered alpha-name the общая подпись can't reach Beeline, so failures here are
  // Beeline numbers awaiting the signature — not bugs.
  const beelinePending = !senderName && c.failed > 0;
  const segs = [
    { value: c.delivered, color: "var(--ok)", label: "доставлено" },
    { value: c.pending, color: "var(--warn)", label: "в работе" },
    { value: c.undelivered, color: "var(--ink-soft)", label: "не дошло" },
    { value: c.failed, color: "var(--err)", label: beelinePending ? "Beeline — ждут подписи" : "ошибки" },
  ];
  return (
    <Link
      to={`/campaigns/${c.id}`}
      style={{
        display: "block",
        textDecoration: "none",
        color: "inherit",
        border: "1px solid var(--line)",
        background: "var(--paper-2)",
        padding: "var(--s4)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "var(--s3)" }}>
        <strong style={{ fontFamily: "var(--font-display)" }}>{c.name}</strong>
        <Badge status={c.status} />
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: "var(--s3)", margin: "var(--s4) 0 var(--s2)" }}>
        <div style={{ flex: 1 }}>
          <StackedBar segs={segs} />
        </div>
        <span className="num numeral">{c.delivered_pct}%</span>
      </div>

      <div style={{ display: "flex", gap: "var(--s4)", flexWrap: "wrap", marginBottom: "var(--s3)" }}>
        {segs
          .filter((s) => s.value > 0)
          .map((s) => (
            <span key={s.label} className="label" style={{ display: "inline-flex", alignItems: "center", gap: "var(--s1)" }}>
              <span style={{ width: 8, height: 8, background: s.color, display: "inline-block" }} />
              {s.value} {s.label}
            </span>
          ))}
        {c.total === 0 && <span className="label">нет сообщений</span>}
      </div>

      {beelinePending && (
        <div className="label" style={{ color: "var(--warn)", marginBottom: "var(--s3)" }}>
          {c.failed} Beeline-номеров ждут регистрации подписи ATAMURA — уйдут автоматически после одобрения
        </div>
      )}

      {c.stages.length > 0 && (
        <div style={{ borderTop: "1px dotted var(--line)", paddingTop: "var(--s2)", display: "grid", gap: "var(--s1)" }}>
          {c.stages.map((s) => (
            <div key={s.stage_no} style={{ display: "flex", alignItems: "baseline", gap: "var(--s2)" }}>
              <span className="label" style={{ minWidth: 52 }}>этап {s.stage_no}</span>
              <Badge status={s.status} />
              {s.total > 0 && (
                <span className="num" style={{ color: "var(--ink-soft)", fontSize: 12 }}>
                  {s.delivered}✓ · {s.failed}✗ · {s.pending}…
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </Link>
  );
}

function StackedBar({ segs }: { segs: { value: number; color: string }[] }) {
  const total = segs.reduce((a, s) => a + s.value, 0) || 1;
  return (
    <div
      style={{
        display: "flex",
        height: 10,
        width: "100%",
        overflow: "hidden",
        border: "1px solid var(--line)",
        background: "var(--paper)",
      }}
    >
      {segs
        .filter((s) => s.value > 0)
        .map((s, i) => (
          <div key={i} style={{ width: `${(s.value / total) * 100}%`, background: s.color }} />
        ))}
    </div>
  );
}

function Big({ value, label, color }: { value: number | string; label: string; color?: string }) {
  return (
    <div>
      <div className="numeral" style={{ fontSize: 40, color }}>
        {value}
      </div>
      <div className="label">{label}</div>
    </div>
  );
}

function Meta({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div>
      <div className="label">{label}</div>
      <div className="num" style={{ color }}>{value}</div>
    </div>
  );
}

function Chip({ text, color }: { text: string; color: string }) {
  return (
    <span
      className="label"
      style={{ border: `1px solid ${color}`, color, padding: "var(--s1) var(--s3)", letterSpacing: "var(--track-caps)" }}
    >
      {text}
    </span>
  );
}
