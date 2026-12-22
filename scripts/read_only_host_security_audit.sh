#!/usr/bin/env bash
# Read-only production host audit. Does not modify SSH, firewall, Docker, or files.
set -uo pipefail

section() { printf '\n========== %s ==========\n' "$1"; }

section "HOST"
date -Is
uname -a
uptime
free -h
df -h /

section "SSH CONFIGURATION"
if command -v sshd >/dev/null 2>&1; then
  if sshd -t; then
    echo "sshd_config_syntax=valid"
  else
    echo "sshd_config_syntax=INVALID"
  fi
  sshd -T 2>/dev/null | awk '
    $1=="port" ||
    $1=="permitrootlogin" ||
    $1=="passwordauthentication" ||
    $1=="pubkeyauthentication" ||
    $1=="kbdinteractiveauthentication" ||
    $1=="allowusers" ||
    $1=="allowgroups" {print}
  '
else
  echo "sshd binary not found"
fi

section "FAIL2BAN"
if command -v fail2ban-client >/dev/null 2>&1; then
  fail2ban-client status || true
  fail2ban-client status sshd 2>/dev/null || true
else
  echo "fail2ban-client not installed"
fi

section "FIREWALL"
if command -v ufw >/dev/null 2>&1; then
  ufw status verbose || true
else
  echo "ufw not installed; checking nftables/iptables rules"
  command -v nft >/dev/null 2>&1 && nft list ruleset || true
  command -v iptables >/dev/null 2>&1 && iptables -S || true
fi

section "LISTENING SOCKETS"
ss -lntup || true

section "DOCKER SERVICES AND PUBLISHED PORTS"
if command -v docker >/dev/null 2>&1; then
  docker compose ps || true
  docker stats --no-stream trademun-api trademun-scheduler trademun-postgres trademun-caddy trademun-frontend 2>/dev/null || true
  echo "-- API process tree --"
  docker compose top api || true
  echo "-- Scheduler process tree --"
  docker compose top scheduler || true
  for service in api scheduler; do
    echo "-- $service PID 1 RSS/thread count --"
    docker compose exec -T "$service" sh -lc 'grep -E "^(Name|Pid|PPid|Threads|VmRSS|VmSwap):" /proc/1/status' 2>/dev/null || true
  done
  echo "-- PostgreSQL connection/long-query summary (no SQL text) --"
  docker compose exec -T postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -P pager=off -c "SELECT state, count(*) FROM pg_stat_activity WHERE datname = current_database() GROUP BY state ORDER BY state;" -c "SELECT pid, application_name, state, wait_event_type, wait_event, round(extract(epoch FROM now() - query_start))::int AS query_age_seconds FROM pg_stat_activity WHERE datname = current_database() AND state = '\''active'\'' AND query_start < now() - interval '\''5 seconds'\'' ORDER BY query_start LIMIT 20;"' || true
  for service_port in "api 8000" "frontend 3000" "postgres 5432"; do
    set -- $service_port
    printf '%s: ' "$1"
    docker compose port "$1" "$2" 2>/dev/null || echo "not published"
  done
else
  echo "docker not installed"
fi

section "RECENT CONTAINER RESTART/OOM STATE"
if command -v docker >/dev/null 2>&1; then
  docker ps -a --format 'table {{.Names}}\t{{.Status}}'
  for container in trademun-api trademun-scheduler trademun-postgres trademun-caddy trademun-frontend; do
    docker inspect --format '{{.Name}} restart={{.RestartCount}} oom={{.State.OOMKilled}} status={{.State.Status}}' "$container" 2>/dev/null || true
  done
fi

section "END"
echo "Audit completed. No configuration was changed."
