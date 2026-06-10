import type { UploadReport } from "../../api/types";
import styles from "./CampaignDetailPage.module.css";

const ERROR_LABELS: Record<string, string> = {
  invalid_phone: "не распознан номер",
  duplicate_in_file: "дубль в файле",
  stop_listed: "в стоп-листе",
  empty_object: "пустой объект",
};

const SHOWN_ERRORS_CAP = 200;

export function ValidationReport({ report }: { report: UploadReport }) {
  const shown = report.errors.slice(0, SHOWN_ERRORS_CAP);
  return (
    <div>
      <div className={styles.numerals}>
        <Numeral value={report.total_rows} label="всего строк" />
        <Numeral value={report.valid} label="корректных" />
        <Numeral value={report.invalid} label="ошибок" tone={report.invalid ? "var(--err)" : undefined} />
        <Numeral value={report.duplicates} label="дублей" />
        <Numeral value={report.stoplisted} label="в стоп-листе" />
        {report.new_vs_previous_stage > 0 && (
          <Numeral
            value={report.new_vs_previous_stage}
            label="новых vs пред. этап"
            tone="var(--warn)"
          />
        )}
      </div>
      {shown.length > 0 && (
        <div className={styles.errorsBox}>
          <table>
            <thead>
              <tr>
                <th className="num">Строка</th>
                <th>Телефон</th>
                <th>Объект</th>
                <th>Причина</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((error, index) => (
                <tr key={index}>
                  <td className="num">{error.row}</td>
                  <td>{error.raw_phone}</td>
                  <td>{error.raw_object}</td>
                  <td>{ERROR_LABELS[error.code] ?? error.code}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {report.errors.length > SHOWN_ERRORS_CAP && (
            <p style={{ padding: "var(--s3)" }} className={styles.hint}>
              …и ещё {report.errors.length - SHOWN_ERRORS_CAP}. Полный список — в выгрузке ошибок.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function Numeral({ value, label, tone }: { value: number; label: string; tone?: string }) {
  return (
    <div className={styles.numeralBlock}>
      <span className={styles.numeral} style={tone ? { color: tone } : undefined}>
        {value}
      </span>
      <span className="label">{label}</span>
    </div>
  );
}
