# Одноразовый провижининг VDS 93.115.14.193

> Исторический документ: прод переехал на Yandex-сервер `94.131.95.157` (контрагент).
> `93.115.14.193` выведен из эксплуатации. Ниже — исходная настройка старого VDS.

Все команды — под root на сервере. Предполагается: Caddy и Postgres уже установлены
(их использует tm-calculator / call-analysis).

## 1. Каталоги и venv

```bash
mkdir -p /srv/atamura-sms/{web,api}
python3 -m venv /srv/atamura-sms/api/.venv
```

## 2. База данных

```bash
sudo -u postgres psql -c "CREATE USER atamura_sms WITH PASSWORD '<пароль>';"
sudo -u postgres psql -c "CREATE DATABASE atamura_sms OWNER atamura_sms;"
```

## 3. .env

```bash
cp /srv/atamura-sms/api/.env.example /srv/atamura-sms/api/.env
chmod 600 /srv/atamura-sms/api/.env
# заполнить DATABASE_URL (пароль из шага 2), MOBIZON_API_KEY, MOBIZON_ALPHA_NAME
```

## 4. Первый деплой кода

С рабочей машины: `bash scripts/deploy.sh` (упадёт на restart — юнита ещё нет, это ок),
либо вручную rsync backend/ + frontend/dist/.

```bash
/srv/atamura-sms/api/.venv/bin/pip install -e /srv/atamura-sms/api
cd /srv/atamura-sms/api && .venv/bin/alembic upgrade head
.venv/bin/python -m app.cli create-admin --login admin --password '<пароль>' --name 'Администратор'
```

## 5. systemd

```bash
cp /srv/atamura-sms/api/../deploy/atamura-sms.service /etc/systemd/system/  # или scp из репо
systemctl daemon-reload
systemctl enable --now atamura-sms
curl -fsS http://127.0.0.1:8001/api/healthz
```

## 6. Caddy

Перед reload: добавить A-запись `sms.atamuragroup.kz → 93.115.14.193` на PS.kz
(interim-хост `sms.93-115-14-193.sslip.io` работает без DNS).

```bash
cat deploy/Caddyfile.sms >> /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
```

## 7. Бэкап

```bash
cp deploy/atamura-sms-backup.cron /etc/cron.d/atamura-sms-backup
```

## 8. Чеклист Mobizon (кабинет mobizon.kz)

- [ ] Создать API-ключ, внести в `.env`
- [ ] В настройках ключа разрешить IP `93.115.14.193`
- [ ] Подать alpha-name на модерацию (несколько дней)
- [ ] Пополнить баланс
- [ ] После первой живой отправки сверить строки статусов с маппингом
      `backend/src/app/domain/status_poll.py` (FINAL_STATUS_MAP)

Боевой запуск: в UI Настройки → выключить dry-run ТОЛЬКО после приёмки dry-run-цикла.
