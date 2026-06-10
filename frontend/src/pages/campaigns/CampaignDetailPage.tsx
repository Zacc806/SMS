import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { campaignsApi } from "../../api/resources";
import type { Campaign } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, EmptyState, useToast } from "../../components/ui";
import { StageCard } from "./StageCard";

export function CampaignDetailPage() {
  const { id } = useParams();
  const campaignId = Number(id);
  const { allowed } = useAuth();
  const toast = useToast();
  const [campaign, setCampaign] = useState<Campaign | null>(null);

  const refresh = useCallback(() => {
    campaignsApi
      .get(campaignId)
      .then(setCampaign)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Кампания не найдена", "error"),
      );
  }, [campaignId, toast]);

  useEffect(refresh, [refresh]);

  const anySending = campaign?.stages.some((stage) => stage.status === "sending") ?? false;
  useEffect(() => {
    if (!anySending) {
      return;
    }
    const interval = window.setInterval(refresh, 5000);
    return () => window.clearInterval(interval);
  }, [anySending, refresh]);

  if (!campaign) {
    return <EmptyState>Загрузка…</EmptyState>;
  }

  const action = (name: "pause" | "resume" | "complete" | "cancel") =>
    void campaignsApi
      .action(campaign.id, name)
      .then(setCampaign)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Действие не выполнено", "error"),
      );

  const operator = allowed("manageCampaigns");

  return (
    <>
      <p style={{ marginTop: 0 }}>
        <Link to="/campaigns">← Все кампании</Link>
      </p>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s4)", flexWrap: "wrap", marginBottom: "var(--s5)" }}>
        <h1>{campaign.name}</h1>
        <Badge status={campaign.status} />
        {operator && (
          <span style={{ display: "flex", gap: "var(--s2)", marginLeft: "auto" }}>
            {campaign.status === "active" && (
              <Button variant="ghost" onClick={() => action("pause")}>
                Пауза
              </Button>
            )}
            {campaign.status === "paused" && (
              <Button variant="primary" onClick={() => action("resume")}>
                Продолжить
              </Button>
            )}
            {campaign.status === "active" && (
              <Button variant="ghost" onClick={() => action("complete")}>
                Завершить
              </Button>
            )}
            {(campaign.status === "active" || campaign.status === "paused") && (
              <Button
                variant="danger"
                onClick={() => {
                  if (window.confirm("Отменить кампанию? Очередь сообщений будет остановлена.")) {
                    action("cancel");
                  }
                }}
              >
                Отменить
              </Button>
            )}
          </span>
        )}
      </div>
      {campaign.stages.map((stage) => (
        <StageCard key={stage.id} campaign={campaign} stage={stage} onChanged={setCampaign} />
      ))}
    </>
  );
}
