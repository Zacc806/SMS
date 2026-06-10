import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { settingsApi, stopListApi, usersApi } from "../../api/resources";
import type { Settings, StopListItem, User } from "../../api/types";
import { Badge, Button, EmptyState, Field, Modal, Tabs, useToast } from "../../components/ui";
import { formatDate } from "../../lib/dates";
import { formatPhone } from "../../lib/phone";

const TABS = ["Параметры", "Стоп-лист", "Пользователи"] as const;

export function SettingsPage() {
  const [tab, setTab] = useState<string>(TABS[0]);
  return (
    <>
      <h1 style={{ marginBottom: "var(--s5)" }}>Настройки</h1>
      <Tabs tabs={TABS} active={tab} onChange={setTab} />
      {tab === "Параметры" && <GeneralTab />}
      {tab === "Стоп-лист" && <StopListTab />}
      {tab === "Пользователи" && <UsersTab />}
    </>
  );
}

function GeneralTab() {
  const toast = useToast();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [balance, setBalance] = useState<string | null>(null);
  const [testPhone, setTestPhone] = useState("");

  useEffect(() => {
    settingsApi
      .get()
      .then(setSettings)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки", "error"),
      );
  }, [toast]);

  if (!settings) {
    return <EmptyState>Загрузка…</EmptyState>;
  }

  const patch = (key: keyof Settings, value: unknown) =>
    setSettings({ ...settings, [key]: value } as Settings);

  const save = async () => {
    try {
      const { sending_halted: _halted, ...editable } = settings;
      setSettings(await settingsApi.update(editable));
      toast.show("Настройки сохранены");
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось сохранить", "error");
    }
  };

  return (
    <div style={{ maxWidth: 520 }}>
      {settings.sending_halted && (
        <div
          style={{
            background: "var(--err)",
            color: "#fff7ea",
            padding: "var(--s3) var(--s4)",
            marginBottom: "var(--s5)",
          }}
        >
          <b>Отправка остановлена:</b> {settings.sending_halted.reason}
          <div style={{ marginTop: "var(--s3)" }}>
            <Button
              onClick={() =>
                void settingsApi
                  .resumeSending()
                  .then(() => settingsApi.get())
                  .then(setSettings)
                  .then(() => toast.show("Отправка возобновлена"))
              }
            >
              Возобновить отправку
            </Button>
          </div>
        </div>
      )}
      {settings.dry_run && (
        <p style={{ color: "var(--warn)" }}>
          Включён режим dry-run: сообщения проходят весь цикл, но реально не отправляются.
        </p>
      )}
      <Field label="Дней до этапа 2">
        <input
          type="number"
          min={1}
          value={settings.stage2_delay_days}
          onChange={(event) => patch("stage2_delay_days", Number(event.target.value))}
        />
      </Field>
      <Field label="Дней до этапа 3">
        <input
          type="number"
          min={1}
          value={settings.stage3_delay_days}
          onChange={(event) => patch("stage3_delay_days", Number(event.target.value))}
        />
      </Field>
      <div style={{ display: "flex", gap: "var(--s4)" }}>
        <Field label="Тихие часы — с">
          <input
            type="time"
            value={settings.quiet_start}
            onChange={(event) => patch("quiet_start", event.target.value)}
          />
        </Field>
        <Field label="Тихие часы — до">
          <input
            type="time"
            value={settings.quiet_end}
            onChange={(event) => patch("quiet_end", event.target.value)}
          />
        </Field>
      </div>
      <Field label="Имя отправителя (alpha-name)">
        <input
          type="text"
          maxLength={11}
          value={settings.sender_name}
          onChange={(event) => patch("sender_name", event.target.value)}
        />
      </Field>
      <Field label="Скорость отправки, SMS/мин">
        <input
          type="number"
          min={1}
          value={settings.send_rate_per_minute}
          onChange={(event) => patch("send_rate_per_minute", Number(event.target.value))}
        />
      </Field>
      <Field label="Режим dry-run (без реальной отправки)">
        <select
          value={settings.dry_run ? "1" : "0"}
          onChange={(event) => patch("dry_run", event.target.value === "1")}
        >
          <option value="1">Включён — тестирование</option>
          <option value="0">Выключен — боевая отправка</option>
        </select>
      </Field>
      <div style={{ display: "flex", gap: "var(--s3)", marginBottom: "var(--s6)" }}>
        <Button variant="primary" onClick={() => void save()}>
          Сохранить
        </Button>
      </div>

      <div className="label" style={{ marginBottom: "var(--s3)" }}>
        Mobizon
      </div>
      <div style={{ display: "flex", gap: "var(--s3)", alignItems: "center", flexWrap: "wrap" }}>
        <Button
          onClick={() =>
            void settingsApi
              .balance()
              .then((b) => setBalance(`${b.balance} ${b.currency}`.trim()))
              .catch((err: unknown) =>
                toast.show(err instanceof ApiError ? err.message : "Ошибка запроса баланса", "error"),
              )
          }
        >
          Проверить баланс
        </Button>
        {balance && <span className="numeral">{balance}</span>}
      </div>
      <div style={{ display: "flex", gap: "var(--s3)", marginTop: "var(--s4)", maxWidth: 420 }}>
        <input
          type="text"
          placeholder="Тестовый номер"
          value={testPhone}
          onChange={(event) => setTestPhone(event.target.value)}
        />
        <Button
          disabled={!testPhone.trim()}
          onClick={() =>
            void settingsApi
              .testSend(testPhone)
              .then((result) =>
                toast.show(
                  result.dry_run
                    ? `Dry-run: сообщение «отправлено» на ${result.phone}`
                    : `Отправлено на ${result.phone}`,
                ),
              )
              .catch((err: unknown) =>
                toast.show(err instanceof ApiError ? err.message : "Ошибка отправки", "error"),
              )
          }
        >
          Тест-SMS
        </Button>
      </div>
      <p className="label" style={{ marginTop: "var(--s4)" }}>
        API-ключ Mobizon задаётся в .env на сервере и через интерфейс не редактируется.
      </p>
    </div>
  );
}

function StopListTab() {
  const toast = useToast();
  const [items, setItems] = useState<StopListItem[] | null>(null);
  const [bulk, setBulk] = useState("");
  const [reason, setReason] = useState("");

  const reload = () =>
    stopListApi
      .list()
      .then(setItems)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки", "error"),
      );

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const add = async () => {
    const phones = bulk
      .split(/[\n,;]+/)
      .map((value) => value.trim())
      .filter(Boolean);
    try {
      const result = await stopListApi.add(phones, reason);
      toast.show(
        result.invalid.length
          ? `Добавлено: ${result.added}; не распознано: ${result.invalid.join(", ")}`
          : `Добавлено: ${result.added}`,
      );
      setBulk("");
      await reload();
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось добавить", "error");
    }
  };

  return (
    <div style={{ maxWidth: 620 }}>
      <Field label="Номера (по одному на строку)">
        <textarea rows={4} value={bulk} onChange={(event) => setBulk(event.target.value)} />
      </Field>
      <Field label="Причина">
        <input type="text" value={reason} onChange={(event) => setReason(event.target.value)} />
      </Field>
      <Button variant="primary" disabled={!bulk.trim()} onClick={() => void add()}>
        Добавить в стоп-лист
      </Button>

      {items === null ? (
        <EmptyState>Загрузка…</EmptyState>
      ) : items.length === 0 ? (
        <EmptyState>Стоп-лист пуст</EmptyState>
      ) : (
        <table style={{ marginTop: "var(--s5)" }}>
          <thead>
            <tr>
              <th>Телефон</th>
              <th>Причина</th>
              <th>Добавлен</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.phone}>
                <td>{formatPhone(item.phone)}</td>
                <td>{item.reason}</td>
                <td>{formatDate(item.added_at)}</td>
                <td>
                  <Button
                    variant="danger"
                    onClick={() =>
                      void stopListApi
                        .remove(item.phone)
                        .then(reload)
                        .catch((err: unknown) =>
                          toast.show(err instanceof ApiError ? err.message : "Ошибка", "error"),
                        )
                    }
                  >
                    Удалить
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

const ROLE_OPTIONS = [
  { value: "admin", label: "Администратор" },
  { value: "operator", label: "Оператор" },
  { value: "viewer", label: "Наблюдатель" },
];

function UsersTab() {
  const toast = useToast();
  const [users, setUsers] = useState<User[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ login: "", password: "", full_name: "", role: "operator" });

  const reload = () =>
    usersApi
      .list()
      .then(setUsers)
      .catch((err: unknown) =>
        toast.show(err instanceof ApiError ? err.message : "Ошибка загрузки", "error"),
      );

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const create = async () => {
    try {
      await usersApi.create(form);
      toast.show(`Пользователь ${form.login} создан`);
      setCreating(false);
      setForm({ login: "", password: "", full_name: "", role: "operator" });
      await reload();
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось создать", "error");
    }
  };

  const toggleActive = async (user: User) => {
    try {
      await usersApi.patch(user.id, { is_active: !user.is_active });
      await reload();
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось изменить", "error");
    }
  };

  const resetPassword = async (user: User) => {
    const password = window.prompt(`Новый пароль для ${user.login} (мин. 8 символов):`);
    if (!password) {
      return;
    }
    try {
      await usersApi.patch(user.id, { password });
      toast.show("Пароль изменён");
    } catch (err) {
      toast.show(err instanceof ApiError ? err.message : "Не удалось изменить пароль", "error");
    }
  };

  return (
    <div style={{ maxWidth: 760 }}>
      <Button variant="primary" onClick={() => setCreating(true)}>
        Создать пользователя
      </Button>
      {users === null ? (
        <EmptyState>Загрузка…</EmptyState>
      ) : (
        <table style={{ marginTop: "var(--s5)" }}>
          <thead>
            <tr>
              <th>Логин</th>
              <th>Имя</th>
              <th>Роль</th>
              <th>Статус</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td>{user.login}</td>
                <td>{user.full_name}</td>
                <td>{ROLE_OPTIONS.find((role) => role.value === user.role)?.label}</td>
                <td>
                  <Badge status={user.is_active ? "active" : "cancelled"} />
                </td>
                <td style={{ display: "flex", gap: "var(--s2)" }}>
                  <Button variant="ghost" onClick={() => void resetPassword(user)}>
                    Сбросить пароль
                  </Button>
                  <Button variant="ghost" onClick={() => void toggleActive(user)}>
                    {user.is_active ? "Деактивировать" : "Активировать"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {creating && (
        <Modal title="Новый пользователь" onClose={() => setCreating(false)}>
          <Field label="Логин">
            <input
              type="text"
              value={form.login}
              onChange={(event) => setForm({ ...form, login: event.target.value })}
            />
          </Field>
          <Field label="Имя">
            <input
              type="text"
              value={form.full_name}
              onChange={(event) => setForm({ ...form, full_name: event.target.value })}
            />
          </Field>
          <Field label="Пароль (мин. 8 символов)">
            <input
              type="password"
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
            />
          </Field>
          <Field label="Роль">
            <select
              value={form.role}
              onChange={(event) => setForm({ ...form, role: event.target.value })}
            >
              {ROLE_OPTIONS.map((role) => (
                <option key={role.value} value={role.value}>
                  {role.label}
                </option>
              ))}
            </select>
          </Field>
          <div style={{ display: "flex", gap: "var(--s3)" }}>
            <Button
              variant="primary"
              disabled={!form.login || form.password.length < 8 || !form.full_name}
              onClick={() => void create()}
            >
              Создать
            </Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>
              Отмена
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}
