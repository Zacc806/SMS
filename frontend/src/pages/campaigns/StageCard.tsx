import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { campaignsApi } from "../../api/resources";
import type { Campaign, Stage, UploadReport } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, FileUpload, Modal, useToast } from "../../components/ui";
import { formatDateTime } from "../../lib/dates";
import styles from "./CampaignDetailPage.module.css";
import { ValidationReport } from "./ValidationReport";

const STAGE_TITLES: Record<number, string> = {
  1: "ЭТАП 1 · ПЕРВОЕ НАПОМИНАНИЕ",
  2: "ЭТАП 2 · ПОВТОРНОЕ НАПОМИНАНИЕ",
  3: "ЭТАП 3 · УВЕДОМЛЕНИЕ О ЗАДОЛЖЕННОСТИ",
};

const UPLOADABLE = new Set(["pending", "list_uploaded", "scheduled"]);
const LAUNCHABLE = new Set(["list_uploaded", "scheduled"]);

function toLocalInputValue(iso: string): string {
  const date = new Date(iso);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function StageCard({
  campaign,
  stage,
  onChanged,
}: {
  campaign: Campaign;
  stage: Stage;
  onChanged: (campaign: Campaign) => void;
}) {
  const { allowed } = useAuth();
  const toast = useToast();
  const [pendingReport, setPendingReport] = useState<UploadReport | null>(null);
  const [uploading, setUploading] = useState(false);
  const [confirmLaunch, setConfirmLaunch] = useState(false);
  const [scheduleAt, setScheduleAt] = useState(() =>
    stage.suggested_at ? toLocalInputValue(stage.suggested_at) : "",
  );

  const operator = allowed("manageCampaigns");
  const fail = (err: unknown, fallback: string) =>
    toast.show(err instanceof ApiError ? err.message : fallback, "error");

  const upload = async (file: File) => {
    setUploading(true);
    try {
      setPendingReport(await campaignsApi.upload(campaign.id, stage.stage_no, file));
    } catch (err) {
      fail(err, "Не удалось загрузить файл");
    } finally {
      setUploading(false);
    }
  };

  const confirm = async () => {
    if (!pendingReport) {
      return;
    }
    try {
      onChanged(await campaignsApi.confirm(campaign.id, stage.stage_no, pendingReport.upload_id));
      setPendingReport(null);
      toast.show("Список применён");
    } catch (err) {
      fail(err, "Не удалось применить список");
    }
  };

  const launch = async () => {
    try {
      onChanged(await campaignsApi.launch(campaign.id, stage.stage_no));
      setConfirmLaunch(false);
      toast.show("Этап запущен — отправка начнётся с учётом тихих часов");
    } catch (err) {
      fail(err, "Не удалось запустить этап");
    }
  };

  const schedule = async () => {
    try {
      const iso = new Date(scheduleAt).toISOString();
      onChanged(await campaignsApi.schedule(campaign.id, stage.stage_no, iso));
      toast.show("Этап запланирован");
    } catch (err) {
      fail(err, "Не удалось запланировать");
    }
  };

  const counters = stage.counters;
  const journalLink = `/journal?campaign_id=${campaign.id}&stage_no=${stage.stage_no}`;

  return (
    <section className={styles.stage}>
      <div className={styles.stageHeader}>
        <span className="label" style={{ color: "var(--ink)" }}>
          {STAGE_TITLES[stage.stage_no]}
        </span>
        <Badge status={stage.status} />
        {stage.scheduled_at && (
          <span className={styles.hint}>запуск {formatDateTime(stage.scheduled_at)}</span>
        )}
        {stage.started_at && (
          <span className={styles.hint}>начат {formatDateTime(stage.started_at)}</span>
        )}
        {stage.stage_no > 1 && stage.suggested_at && UPLOADABLE.has(stage.status) && (
          <span className={styles.hint}>рекомендуемая дата: {formatDateTime(stage.suggested_at)}</span>
        )}
      </div>

      {UPLOADABLE.has(stage.status) && operator && !pendingReport && (
        <FileUpload onFile={(file) => void upload(file)} disabled={uploading} />
      )}
      {uploading && <p className={styles.hint}>Загрузка и проверка файла…</p>}

      {pendingReport && (
        <>
          <ValidationReport report={pendingReport} />
          <div className={styles.actions}>
            <Button
              variant="primary"
              disabled={pendingReport.valid === 0}
              onClick={() => void confirm()}
            >
              Подтвердить список ({pendingReport.valid})
            </Button>
            <Button variant="ghost" onClick={() => setPendingReport(null)}>
              Отменить
            </Button>
            {pendingReport.errors.length > 0 && (
              <a href={campaignsApi.uploadErrorsUrl(campaign.id, stage.stage_no)}>
                выгрузить ошибки
              </a>
            )}
          </div>
        </>
      )}

      {!pendingReport && stage.recipients_count > 0 && UPLOADABLE.has(stage.status) && (
        <div className={styles.numerals}>
          <div className={styles.numeralBlock}>
            <span className={styles.numeral}>{stage.recipients_count}</span>
            <span className="label">получателей в списке</span>
          </div>
        </div>
      )}

      {operator && LAUNCHABLE.has(stage.status) && campaign.status === "active" && (
        <div className={styles.actions}>
          <Button variant="primary" onClick={() => setConfirmLaunch(true)}>
            Запустить сейчас
          </Button>
          <input
            type="datetime-local"
            style={{ width: 220 }}
            value={scheduleAt}
            onChange={(event) => setScheduleAt(event.target.value)}
          />
          {stage.status === "scheduled" ? (
            <Button
              variant="ghost"
              onClick={() =>
                void campaignsApi
                  .unschedule(campaign.id, stage.stage_no)
                  .then(onChanged)
                  .catch((err: unknown) => fail(err, "Не удалось отменить план"))
              }
            >
              Отменить план
            </Button>
          ) : (
            <Button disabled={!scheduleAt} onClick={() => void schedule()}>
              Запланировать
            </Button>
          )}
          <Button
            variant="ghost"
            onClick={() =>
              void campaignsApi
                .skip(campaign.id, stage.stage_no)
                .then(onChanged)
                .catch((err: unknown) => fail(err, "Не удалось пропустить"))
            }
          >
            Пропустить этап
          </Button>
        </div>
      )}

      {counters.total > 0 && (
        <div className={styles.numerals}>
          <NumeralLink value={counters.total} label="всего" to={journalLink} />
          <NumeralLink value={counters.queued + counters.sending} label="в очереди" to={journalLink} />
          <NumeralLink value={counters.sent} label="отправлено" to={journalLink} />
          <NumeralLink
            value={counters.delivered}
            label="доставлено"
            to={`${journalLink}&status=delivered`}
            tone="var(--ok)"
          />
          <NumeralLink
            value={counters.failed + counters.undelivered + counters.expired}
            label="ошибки"
            to={journalLink}
            tone={counters.failed + counters.undelivered + counters.expired ? "var(--err)" : undefined}
          />
          {counters.in_doubt > 0 && (
            <NumeralLink value={counters.in_doubt} label="требуют проверки" to={journalLink} tone="var(--warn)" />
          )}
        </div>
      )}

      {confirmLaunch && (
        <Modal title={`Запустить этап ${stage.stage_no}?`} onClose={() => setConfirmLaunch(false)}>
          <p>
            Будет поставлено в очередь <b>{stage.recipients_count}</b> сообщений по списку
            «{stage.last_upload?.filename ?? "—"}». Отправка идёт в окне тихих часов.
          </p>
          <div style={{ display: "flex", gap: "var(--s3)" }}>
            <Button variant="primary" onClick={() => void launch()}>
              Запустить
            </Button>
            <Button variant="ghost" onClick={() => setConfirmLaunch(false)}>
              Отмена
            </Button>
          </div>
        </Modal>
      )}
    </section>
  );
}

function NumeralLink({
  value,
  label,
  to,
  tone,
}: {
  value: number;
  label: string;
  to: string;
  tone?: string;
}) {
  return (
    <div className={styles.numeralBlock}>
      <Link to={to} style={{ textDecoration: "none", color: tone ?? "var(--ink)" }}>
        <span className={styles.numeral}>{value}</span>
      </Link>
      <span className="label">{label}</span>
    </div>
  );
}
