import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { campaignsApi, reportsApi } from "../../api/resources";
import type { CampaignListItem, Report } from "../../api/types";
import { EmptyState, StatBar, useToast } from "../../components/ui";

export function ReportsPage() {
  const [campaigns, setCampaigns] = useState<CampaignListItem[]>([]);
  const [campaignId, setCampaignId] = useState<number | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const toast = useToast();

  useEffect(() => {
    campaignsApi
      .list()
      .then((items) => {
        setCampaigns(items);
        if (items.length > 0 && items[0]) {
          setCampaignId(items[0].id);
        }
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (campaignId === null) {
      return;
    }
    reportsApi
      .summary(campaignId)
      .then(setReport)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки отчёта", "error"),
      );
  }, [campaignId, toast]);

  return (
    <>
      <h1 style={{ marginBottom: "var(--s5)" }}>Отчёты</h1>
      <select
        style={{ width: 320, marginBottom: "var(--s5)" }}
        value={campaignId ?? ""}
        onChange={(event) => setCampaignId(Number(event.target.value))}
      >
        {campaigns.map((campaign) => (
          <option key={campaign.id} value={campaign.id}>
            {campaign.name}
          </option>
        ))}
      </select>

      {campaigns.length === 0 ? (
        <EmptyState>Кампаний пока нет</EmptyState>
      ) : report === null ? (
        <EmptyState>Загрузка…</EmptyState>
      ) : (
        <>
          <div style={{ display: "flex", gap: "var(--s7)", margin: "var(--s5) 0" }}>
            <Big value={report.total_sent} label="отправлено" />
            <Big value={report.total_delivered} label="доставлено" />
            <Big value={`${report.delivered_pct}%`} label="доставляемость" />
          </div>
          <table>
            <thead>
              <tr>
                <th className="num">Этап</th>
                <th className="num">Всего</th>
                <th className="num">Доставлено</th>
                <th className="num">Не доставлено</th>
                <th className="num">Ошибки</th>
                <th className="num">В работе</th>
                <th style={{ width: "30%" }}>Доставляемость</th>
              </tr>
            </thead>
            <tbody>
              {report.rows.map((row) => (
                <tr key={row.stage_no}>
                  <td className="num">{row.stage_no}</td>
                  <td className="num numeral">{row.total}</td>
                  <td className="num" style={{ color: "var(--ok)" }}>
                    {row.delivered}
                  </td>
                  <td className="num" style={{ color: row.undelivered ? "var(--err)" : undefined }}>
                    {row.undelivered}
                  </td>
                  <td className="num" style={{ color: row.failed ? "var(--err)" : undefined }}>
                    {row.failed}
                  </td>
                  <td className="num">{row.pending}</td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: "var(--s3)" }}>
                      <div style={{ flex: 1 }}>
                        <StatBar percent={row.delivered_pct} />
                      </div>
                      <span className="num">{row.delivered_pct}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  );
}

function Big({ value, label }: { value: number | string; label: string }) {
  return (
    <div>
      <div className="numeral" style={{ fontSize: 40 }}>
        {value}
      </div>
      <div className="label">{label}</div>
    </div>
  );
}
