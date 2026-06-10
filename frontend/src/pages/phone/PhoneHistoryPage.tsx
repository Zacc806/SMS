import { useState } from "react";
import { ApiError } from "../../api/client";
import { messagesApi } from "../../api/resources";
import type { PhoneHistory } from "../../api/types";
import { Badge, Button, EmptyState, useToast } from "../../components/ui";
import { formatDateTime } from "../../lib/dates";
import { formatPhone, normalizeKz } from "../../lib/phone";

export function PhoneHistoryPage() {
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<PhoneHistory | null>(null);
  const [searched, setSearched] = useState(false);
  const toast = useToast();

  const search = async () => {
    const normalized = normalizeKz(input);
    if (!normalized) {
      toast.show("Введите корректный мобильный номер РК", "error");
      return;
    }
    try {
      setHistory(await messagesApi.phoneHistory(normalized));
      setSearched(true);
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Ошибка поиска", "error");
    }
  };

  return (
    <>
      <h1 style={{ marginBottom: "var(--s5)" }}>История по номеру</h1>
      <div style={{ display: "flex", gap: "var(--s3)", maxWidth: 420, marginBottom: "var(--s5)" }}>
        <input
          type="text"
          placeholder="+7 707 123 45 67"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && void search()}
        />
        <Button variant="primary" onClick={() => void search()}>
          Найти
        </Button>
      </div>

      {history && (
        <>
          <div style={{ display: "flex", gap: "var(--s5)", alignItems: "baseline", marginBottom: "var(--s4)" }}>
            <span className="numeral" style={{ fontSize: 24 }}>
              {formatPhone(history.phone)}
            </span>
            <span className="label">{history.total_messages} сообщений</span>
            {history.in_stop_list && <Badge status="cancelled" />}
            {history.in_stop_list && <span className="label" style={{ color: "var(--err)" }}>в стоп-листе</span>}
          </div>
          {history.messages.length === 0 ? (
            <EmptyState>Сообщений на этот номер не отправлялось</EmptyState>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Дата/время</th>
                  <th>Кампания</th>
                  <th className="num">Этап</th>
                  <th>Текст</th>
                  <th>Статус</th>
                </tr>
              </thead>
              <tbody>
                {history.messages.map((message) => (
                  <tr key={message.id}>
                    <td>{formatDateTime(message.created_at)}</td>
                    <td>{message.campaign_name}</td>
                    <td className="num">{message.stage_no}</td>
                    <td style={{ maxWidth: 420 }}>{message.text ?? "—"}</td>
                    <td>
                      <Badge status={message.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      {!history && searched && <EmptyState>Ничего не найдено</EmptyState>}
    </>
  );
}
