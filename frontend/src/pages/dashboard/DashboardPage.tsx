import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { overviewApi } from "../../api/resources";
import type { Overview } from "../../api/types";
import { Badge, EmptyState, StatBar, useToast } from "../../components/ui";

const REFRESH_MS = 30_000;

export function DashboardPage() {
  const [data, setData] = useState<Overview | null>(null);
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
        <Meta label="подпись" value={data.sender_name || "общая"} />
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
          }}
        >
          <strong>Отправка остановлена.</strong> {data.sending_halted.reason}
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
            gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
            gap: "var(--s4)",
          }}
        >
          {data.campaigns.map((c) => (
            <Link
              key={c.id}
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
              <div style={{ display: "flex", alignItems: "center", gap: "var(--s3)", margin: "var(--s4) 0 var(--s3)" }}>
                <div style={{ flex: 1 }}>
                  <StatBar percent={c.delivered_pct} />
                </div>
                <span className="num numeral">{c.delivered_pct}%</span>
              </div>
              <div className="label">
                доставлено {c.delivered} · в работе {c.pending} · ошибки {c.failed} · всего {c.total}
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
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
