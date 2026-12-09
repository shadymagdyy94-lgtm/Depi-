@echo off
REM Phase 8 - the real Airflow DAG on this PC (Docker Desktop must be running). FINTECH_ENV=local: dbt builds the
REM DuckDB warehouse; ADLS upload and the Synapse pool are skipped. Close the dashboard first (DuckDB allows one writer).
REM
REM   RUN_AIRFLOW.bat                    start the Airflow UI  -> http://localhost:8080  (user admin, password printed below)
REM   RUN_AIRFLOW.bat test 2026-12-10    run the whole DAG for one day (today), no UI. Source = Snowflake (snowflake.env):
REM                                      the first task extracts landing\<as-of>\ + _SUCCESS; FINTECH_SOURCE=files uses landing\<day>\
REM   RUN_AIRFLOW.bat stop               stop Airflow
REM The container rebuilds the bronze views with /opt/fintech paths: :winviews points them back at this PC afterwards
REM (the dashboard and the Windows dbt / pytest read them).
set "PROJECT=%~dp0.."
cd /d "%~dp0docker"
if /i "%1"=="stop" goto :stop
if /i "%1"=="test" goto :test
docker compose up -d --build
echo Waiting for the Airflow UI ...
powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8080/health -TimeoutSec 3 | Out-Null; break}catch{Start-Sleep 5}}"
for /f "delims=" %%p in ('docker compose exec -T airflow cat /opt/airflow/standalone_admin_password.txt 2^>nul') do echo Airflow UI: http://localhost:8080   user: admin   password: %%p
start "" http://localhost:8080
goto :eof

:stop
docker compose down
call :winviews
goto :eof

:test
if "%2"=="" ( echo usage: RUN_AIRFLOW.bat test YYYY-MM-DD & exit /b 2 )
docker compose run --rm airflow bash -c "airflow db migrate >/dev/null && airflow dags test fintech_customer360 %2"
set rc=%errorlevel%
call :winviews
exit /b %rc%

:winviews
pushd "%PROJECT%"
".venv\Scripts\python.exe" bronze\ingest_bronze.py --views-only
popd
goto :eof
