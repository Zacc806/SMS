import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { campaignsApi } from "../../api/resources";
import type { CampaignListItem } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, EmptyState, Field, Modal, useToast } from "../../components/ui";
import { formatDate } from "../../lib/dates";

export function CampaignsListPage() {
  const { allowed } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [items, setItems] = useState<CampaignListItem[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");

  useEffect(() => {
    campaignsApi
      .list()
      .then(setItems)
      .catch((err: unknown) => toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки", "error"));
  }, [toast]);

  const create = async () => {
    try {
      const campaign = await campaignsApi.create(name.trim());
      navigate(`/campaigns/${campaign.id}`);
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось создать", "error");
    }
  };

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: "var(--s5)" }}>
        <h1>Кампании</h1>
        {allowed("manageCampaigns") && (
          <Button variant="primary" onClick={() => setCreating(true)}>
            Новая кампания
          </Button>
        )}
      </div>
      {items === null ? (
        <EmptyState>Загрузка…</EmptyState>
      ) : items.length === 0 ? (
        <EmptyState>Кампаний пока нет. Создайте первую — месячный цикл уведомлений по объекту.</EmptyState>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Кампания</th>
              <th>Статус</th>
              <th>Этап 1</th>
              <th>Этап 2</th>
              <th>Этап 3</th>
              <th className="num">Получателей</th>
              <th>Создана</th>
            </tr>
          </thead>
          <tbody>
            {items.map((campaign) => (
              <tr
                key={campaign.id}
                style={{ cursor: "pointer" }}
                onClick={() => navigate(`/campaigns/${campaign.id}`)}
              >
                <td>{campaign.name}</td>
                <td>
                  <Badge status={campaign.status} />
                </td>
                {campaign.stage_statuses.map((status, index) => (
                  <td key={index}>
                    <Badge status={status} />
                  </td>
                ))}
                <td className="num numeral">{campaign.recipients_total}</td>
                <td>{formatDate(campaign.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {creating && (
        <Modal title="Новая кампания" onClose={() => setCreating(false)}>
          <Field label="Название (объект и период)">
            <input
              type="text"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="ЖК Атмосфера — июнь 2026"
              autoFocus
            />
          </Field>
          <div style={{ display: "flex", gap: "var(--s3)" }}>
            <Button variant="primary" disabled={!name.trim()} onClick={() => void create()}>
              Создать
            </Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>
              Отмена
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
