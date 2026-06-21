import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import styles from "./AppLayout.module.css";
import { Button } from "./ui";

const ROLE_LABELS: Record<string, string> = {
  admin: "Администратор",
  operator: "Оператор",
  viewer: "Наблюдатель",
};

export function AppLayout() {
  const { user, logout, allowed } = useAuth();
  const navigate = useNavigate();

  const links = [
    { to: "/", label: "Обзор", show: true, end: true },
    { to: "/campaigns", label: "Кампании", show: true, end: false },
    { to: "/templates", label: "Шаблоны", show: true, end: false },
    { to: "/journal", label: "Журнал", show: true, end: false },
    { to: "/reports", label: "Отчёты", show: true, end: false },
    { to: "/phone", label: "Номер", show: true, end: false },
    { to: "/settings", label: "Настройки", show: allowed("manageSettings"), end: false },
  ];

  return (
    <>
      <header className={styles.masthead}>
        <span className={styles.wordmark}>АТАМУРА · SMS-УВЕДОМЛЕНИЯ</span>
        <nav className={styles.nav}>
          {links
            .filter((link) => link.show)
            .map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.end}
                className={({ isActive }) =>
                  `${styles.navLink} ${isActive ? styles.navActive : ""}`
                }
              >
                {link.label}
              </NavLink>
            ))}
        </nav>
        <span className={styles.userBox}>
          <span>{user?.full_name}</span>
          <span className="label">{user ? ROLE_LABELS[user.role] : ""}</span>
          <Button
            variant="ghost"
            onClick={() => {
              void logout().then(() => navigate("/login"));
            }}
          >
            Выйти
          </Button>
        </span>
      </header>
      <main className={styles.content}>
        <Outlet />
      </main>
    </>
  );
}
