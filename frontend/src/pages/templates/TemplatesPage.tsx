import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { templatesApi } from "../../api/resources";
import type { Template } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button, EmptyState, useToast } from "../../components/ui";
import { renderTemplate, smsSegments } from "../../lib/sms";

const STAGE_TITLES: Record<number, string> = {
  1: "Этап 1 · первое напоминание",
  2: "Этап 2 · повторное напоминание",
  3: "Этап 3 · уведомление о задолженности",
};

export function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[] | null>(null);
  const toast = useToast();

  useEffect(() => {
    templatesApi
      .list()
      .then(setTemplates)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки", "error"),
      );
  }, [toast]);

  if (!templates) {
    return <EmptyState>Загрузка…</EmptyState>;
  }

  return (
    <>
      <h1 style={{ marginBottom: "var(--s5)" }}>Шаблоны сообщений</h1>
      {templates.map((template) => (
        <TemplateEditor key={template.stage_no} template={template} />
      ))}
    </>
  );
}

function TemplateEditor({ template }: { template: Template }) {
  const { allowed } = useAuth();
  const toast = useToast();
  const [text, setText] = useState(template.text);
  const [saving, setSaving] = useState(false);

  const rendered = renderTemplate(text, new Date());
  const info = smsSegments(rendered);
  const editable = allowed("editTemplates");

  const save = async () => {
    setSaving(true);
    try {
      await templatesApi.update(template.stage_no, text);
      toast.show("Шаблон сохранён");
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось сохранить", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section style={{ borderTop: "1px solid var(--ink)", padding: "var(--s5) 0" }}>
      <div className="label" style={{ color: "var(--ink)", marginBottom: "var(--s3)" }}>
        {STAGE_TITLES[template.stage_no]}
      </div>
      <textarea
        rows={4}
        value={text}
        onChange={(event) => setText(event.target.value)}
        readOnly={!editable}
        style={{ resize: "vertical" }}
      />
      <p className="label" style={{ margin: "var(--s2) 0 var(--s3)" }}>
        {info.chars} символов · {info.segments} SMS · {info.encoding}
        {template.stage_no === 3 && " · {дата} подставляется автоматически"}
      </p>
      <div
        style={{
          background: "var(--paper-2)",
          border: "1px solid var(--line)",
          padding: "var(--s3) var(--s4)",
          marginBottom: "var(--s3)",
          fontSize: "var(--fs-table)",
        }}
      >
        {rendered}
      </div>
      {editable && (
        <Button variant="primary" disabled={saving || !text.trim() || text === template.text} onClick={() => void save()}>
          Сохранить
        </Button>
      )}
    </section>
  );
}
