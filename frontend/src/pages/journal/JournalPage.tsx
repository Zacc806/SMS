import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { campaignsApi, messagesApi } from "../../api/resources";
import type { CampaignListItem, Message, Page } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, EmptyState, Pagination, useToast } from "../../components/ui";
import { formatDateTime } from "../../lib/dates";
import { saveBlob } from "../../lib/download";

const STATUS_OPTIONS = [
  "queued",
  "sending",
  "sent",
  "delivered",
  "undelivered",
  "expired",
  "status_unknown",
  "failed",
  "cancelled",
  "in_doubt",
] as const;

const STATUS_FILTER_LABELS: Record<string, string> = {
  queued: "в очереди",
  sending: "отправка",
  sent: "отправлено",
  delivered: "доставлено",
  undelivered: "не доставлено",
  expired: "истёк срок",
  status_unknown: "статус неизвестен",
  failed: "ошибка",
  cancelled: "отменено",
  in_doubt: "требует проверки",
};

export function JournalPage() {
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState<Page<Message> | null>(null);
  const [campaigns, setCampaigns] = useState<CampaignListItem[]>([]);
  const { allowed } = useAuth();
  const toast = useToast();

  const query = useMemo(() => {
    const search = new URLSearchParams(params);
    if (!search.get("page")) {
      search.set("page", "1");
    }
    search.set("page_size", "50");
    return search;
  }, [params]);

  useEffect(() => {
    campaignsApi.list().then(setCampaigns).catch(() => undefined);
  }, []);

  useEffect(() => {
    messagesApi
      .list(query)
      .then(setPage)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки журнала", "error"),
      );
  }, [query, toast]);

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    next.delete("page");
    setParams(next, { replace: true });
  };

  const exportXlsx = async () => {
    try {
      const blob = await messagesApi.exportBlob(query);
      saveBlob(blob, "journal.xlsx");
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось выгрузить", "error");
    }
  };

  const requeue = async (id: number) => {
    try {
      await messagesApi.requeue(id);
      toast.show("Сообщение возвращено в очередь");
      setPage(await messagesApi.list(query));
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось вернуть в очередь", "error");
    }
  };

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: "var(--s5)" }}>
        <h1>Журнал отправок</h1>
        <Button onClick={() => void exportXlsx()}>Экспорт в Excel</Button>
      </div>

      <div style={{ display: "flex", gap: "var(--s3)", flexWrap: "wrap", marginBottom: "var(--s5)" }}>
        <select
          style={{ width: 240 }}
          value={params.get("campaign_id") ?? ""}
          onChange={(event) => setFilter("campaign_id", event.target.value)}
        >
          <option value="">Все кампании</option>
          {campaigns.map((campaign) => (
            <option key={campaign.id} value={campaign.id}>
              {campaign.name}
            </option>
          ))}
        </select>
        <select
          style={{ width: 130 }}
          value={params.get("stage_no") ?? ""}
          onChange={(event) => setFilter("stage_no", event.target.value)}
        >
          <option value="">Все этапы</option>
          {[1, 2, 3].map((stage) => (
            <option key={stage} value={stage}>
              Этап {stage}
            </option>
          ))}
        </select>
        <select
          style={{ width: 190 }}
          value={params.get("status") ?? ""}
          onChange={(event) => setFilter("status", event.target.value)}
        >
          <option value="">Все статусы</option>
          {STATUS_OPTIONS.map((status) => (
            <option key={status} value={status}>
              {STATUS_FILTER_LABELS[status]}
            </option>
          ))}
        </select>
        <input
          type="text"
          style={{ width: 190 }}
          placeholder="Телефон"
          defaultValue={params.get("phone") ?? ""}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              setFilter("phone", event.currentTarget.value.trim());
            }
          }}
        />
        <input
          type="text"
          style={{ width: 190 }}
          placeholder="Объект"
          defaultValue={params.get("object_name") ?? ""}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              setFilter("object_name", event.currentTarget.value.trim());
            }
          }}
        />
      </div>

      {page === null ? (
        <EmptyState>Загрузка…</EmptyState>
      ) : page.items.length === 0 ? (
        <EmptyState>Записей не найдено</EmptyState>
      ) : (
        <>
          <table>
            <thead>
              <tr>
                <th>Дата/время</th>
                <th>Телефон</th>
                <th>Объект</th>
                <th>Кампания</th>
                <th className="num">Этап</th>
                <th>Статус</th>
                <th className="num">SMS</th>
                <th>Ошибка</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {page.items.map((message) => (
                <tr key={message.id}>
                  <td>{formatDateTime(message.created_at)}</td>
                  <td>
                    {message.phone}
                    {message.is_dry_run && (
                      <span className="label" style={{ marginLeft: "var(--s2)", color: "var(--warn)" }}>
                        dry-run
                      </span>
                    )}
                  </td>
                  <td>{message.object_name}</td>
                  <td>{message.campaign_name}</td>
                  <td className="num">{message.stage_no}</td>
                  <td>
                    <Badge status={message.status} />
                  </td>
                  <td className="num">{message.segments ?? "—"}</td>
                  <td style={{ color: "var(--err)", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis" }}>
                    {message.last_error ?? ""}
                  </td>
                  <td>
                    {allowed("requeueMessages") &&
                      ["failed", "in_doubt", "status_unknown"].includes(message.status) && (
                        <Button variant="ghost" onClick={() => void requeue(message.id)}>
                          Повторить
                        </Button>
                      )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination
            page={page.page}
            pageSize={page.page_size}
            total={page.total}
            onPage={(next) => setFilter("page", String(next))}
          />
        </>
      )}
    </>
  );
}
