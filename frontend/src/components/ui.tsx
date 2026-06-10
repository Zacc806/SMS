import type { ButtonHTMLAttributes, ReactNode } from "react";
import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import styles from "./ui.module.css";

type Variant = "default" | "primary" | "danger" | "ghost";

export function Button({
  variant = "default",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const variantClass =
    variant === "primary" ? styles.primary : variant === "danger" ? styles.danger : variant === "ghost" ? styles.ghost : "";
  return <button type="button" {...props} className={`${styles.button} ${variantClass}`} />;
}

const BADGE_COLORS: Record<string, string> = {
  delivered: "var(--ok)",
  done: "var(--ok)",
  active: "var(--ok)",
  sent: "var(--ink-soft)",
  sending: "var(--accent-deep)",
  scheduled: "var(--accent-deep)",
  queued: "var(--warn)",
  list_uploaded: "var(--warn)",
  paused: "var(--warn)",
  in_doubt: "var(--warn)",
  status_unknown: "var(--warn)",
  failed: "var(--err)",
  undelivered: "var(--err)",
  expired: "var(--err)",
  cancelled: "var(--err)",
  skipped: "var(--ink-soft)",
  pending: "var(--ink-soft)",
  completed: "var(--ink-soft)",
  draft: "var(--ink-soft)",
};

export const STATUS_LABELS: Record<string, string> = {
  pending: "нет списка",
  list_uploaded: "список загружен",
  scheduled: "запланирован",
  sending: "отправка",
  done: "завершён",
  skipped: "пропущен",
  queued: "в очереди",
  sent: "отправлено",
  delivered: "доставлено",
  undelivered: "не доставлено",
  expired: "истёк срок",
  status_unknown: "статус неизвестен",
  failed: "ошибка",
  cancelled: "отменено",
  in_doubt: "требует проверки",
  active: "активна",
  paused: "пауза",
  completed: "завершена",
  draft: "черновик",
};

export function Badge({ status }: { status: string }) {
  return (
    <span className={styles.badge} style={{ color: BADGE_COLORS[status] ?? "var(--ink-soft)" }}>
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className={styles.field}>
      <span className="label">{label}</span>
      {children}
    </label>
  );
}

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div
      className={styles.modalOverlay}
      onClick={(event) => event.target === event.currentTarget && onClose()}
    >
      <div className={styles.modal} role="dialog" aria-label={title}>
        <h2 style={{ marginBottom: "var(--s4)" }}>{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: readonly string[];
  active: string;
  onChange: (tab: string) => void;
}) {
  return (
    <div className={styles.tabs}>
      {tabs.map((tab) => (
        <button
          key={tab}
          type="button"
          className={`${styles.tab} ${tab === active ? styles.tabActive : ""}`}
          onClick={() => onChange(tab)}
        >
          {tab}
        </button>
      ))}
    </div>
  );
}

export function FileUpload({
  onFile,
  disabled,
}: {
  onFile: (file: File) => void;
  disabled?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  return (
    <div
      className={styles.fileZone}
      style={dragging ? { borderColor: "var(--accent)" } : undefined}
      onClick={() => !disabled && inputRef.current?.click()}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        const file = event.dataTransfer.files[0];
        if (file && !disabled) {
          onFile(file);
        }
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".xlsx,.xls"
        style={{ display: "none" }}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) {
            onFile(file);
          }
          event.target.value = "";
        }}
      />
      <div className="label">Excel-список должников</div>
      <div style={{ marginTop: "var(--s2)" }}>
        Перетащите файл .xlsx или нажмите для выбора. Колонка A — телефон, B — объект.
      </div>
    </div>
  );
}

export function StatBar({ percent }: { percent: number }) {
  return (
    <div className={styles.statTrack}>
      <div className={styles.statFill} style={{ width: `${Math.min(100, Math.max(0, percent))}%` }} />
    </div>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className={styles.pagination}>
      <Button variant="ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        ← Назад
      </Button>
      <span className="label">
        стр. {page} / {pages} · всего {total}
      </span>
      <Button variant="ghost" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Вперёд →
      </Button>
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className={styles.empty}>{children}</div>;
}

interface ToastState {
  show: (message: string, kind?: "info" | "error") => void;
}

const ToastContext = createContext<ToastState>({ show: () => undefined });

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ message: string; kind: "info" | "error" } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((message: string, kind: "info" | "error" = "info") => {
    setToast({ message, kind });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), 5000);
  }, []);
  const value = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      {toast && (
        <div className={`${styles.toast} ${toast.kind === "error" ? styles.toastError : ""}`}>
          {toast.message}
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastState {
  return useContext(ToastContext);
}
