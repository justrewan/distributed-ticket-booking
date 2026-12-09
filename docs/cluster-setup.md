# CockroachDB Cluster Setup

This document explains how the distributed database layer of the project is set up, how to start it, how to verify it, and how we tested a node failure.

## 1. Overview

| Item | Value |
|---|---|
| Database | CockroachDB **v23.1.28** |
| Nodes | **3** (`roach1`, `roach2`, `roach3`) |
| Load balancer | HAProxy 3.4 (TCP mode, round robin, health checks) |
| Runtime | Docker Compose |
| Security mode | `--insecure` (development only, no TLS or passwords) |

Why 3 nodes: CockroachDB keeps 3 replicas of every range by default and uses Raft consensus, which needs a majority of replicas to agree. With 3 nodes the cluster keeps working when 1 node is down (2 of 3 is still a majority). With only 2 nodes, losing one would lose the majority and block writes.

## 2. Architecture

```
            Application (REST API / CLI)
                       |
                 localhost:26257
                       |
                +-------------+
                |   HAProxy   |  health check: GET /health?ready=1 on port 8080
                +-------------+
                 /     |      \
          roach1    roach2    roach3     (one Raft-replicated cluster)
```

- The application connects **only to HAProxy** (`localhost:26257`), never to one node directly.
- HAProxy checks every node's health endpoint and stops sending connections to a node that is down.
- A one-shot `init` container runs `cockroach init` once to create the cluster, then exits.

## 3. Ports

| Port on host | What it is |
|---|---|
| `26257` | SQL entry point through HAProxy (**applications use this**) |
| `26258` / `26259` / `26260` | Direct SQL access to roach1 / roach2 / roach3 (debugging) |
| `8080` / `8081` / `8082` | Admin UI of roach1 / roach2 / roach3 |
| `8404` | HAProxy statistics page |

## 4. Requirements

- Docker Desktop (with Docker Compose v2)
- Free ports from the table above

## 5. Start the cluster

From the project root:

```bash
docker compose up -d
```

Check the containers:

```bash
docker ps -a
```

Expected: `roach1`, `roach2`, `roach3` and `haproxy` are **Up**. The `init` container is **Exited (0)**, which is normal because it only runs once.

## 6. Verify the cluster

1. Admin UI: open <http://localhost:8080>. The node list must show **3 nodes, all LIVE**.
2. HAProxy: open <http://localhost:8404>. The three servers must be green and the backend must show **3/3**.
3. SQL through HAProxy:

```bash
docker exec -it distributed-ticket-booking-roach1-1 ./cockroach sql --insecure --host=haproxy:26257
```

```sql
SELECT 1;
SHOW node_id;
```

`SHOW node_id;` returns the node that handled the connection. Opening several new connections returned node 3, then 1, then 2, which shows HAProxy distributes new connections between nodes.

Connection string for the application:

```
postgresql://root@localhost:26257/ticket_booking?sslmode=disable
```

The `ticket_booking` database must be created first (see section 10).

Keep it in a config or `.env` file, not hard-coded in the source.

## 7. Node failure test (manual)

Goal: show that the cluster keeps serving reads and writes while one node is down, and that the node rejoins afterwards.

Container names come from `docker ps -a` (column `NAMES`).

1. Open a SQL shell through HAProxy (section 6) and create a test table:

   ```sql
   CREATE TABLE failover_test (id INT PRIMARY KEY, note STRING);
   INSERT INTO failover_test VALUES (1, 'before stop');
   SELECT * FROM failover_test;
   ```

2. In another terminal, stop node 3:

   ```bash
   docker stop distributed-ticket-booking-roach3-1
   ```

3. In the SQL shell, write and read again:

   ```sql
   INSERT INTO failover_test VALUES (2, 'while node 3 is down');
   SELECT * FROM failover_test;
   ```

4. Look at the Admin UI (8080) and HAProxy (8404).
5. Start the node again:

   ```bash
   docker start distributed-ticket-booking-roach3-1
   ```

6. Check the Admin UI and HAProxy again, then verify the data:

   ```sql
   SELECT * FROM failover_test;
   DROP TABLE failover_test;
   ```

### Observed results

Test run on 2026-12-06 on a local Docker Desktop (Windows) setup, 3 nodes.

| Step | Observation |
|---|---|
| Before stopping | 3 nodes LIVE, 63 replicas on each node, HAProxy backend 3/3 |
| Node 3 stopped (~17:52) | The `INSERT` of row 2 succeeded (11 ms) and `SELECT` returned both rows |
| Shortly after the stop | Admin UI: node 3 = **SUSPECT**. HAProxy: `roach3` = MAINT (name not resolvable while the container is stopped), backend 2/2 |
| About 6 minutes after the stop | Admin UI: node 3 = **DEAD**, its replica count shown as stale |
| Node 3 started again (~18:00) | Admin UI: node 3 = **LIVE** again within seconds, 63 replicas. HAProxy: `roach3` green, backend 3/3, recorded downtime about 7m49s |
| After the node returned | `SELECT * FROM failover_test;` returned both rows, so no data was lost |

Screenshots are in `docs/screenshots/`:

- `01-admin-ui-3-nodes-live.png`: all 3 nodes LIVE
- `02-haproxy-3-servers-up.png`: HAProxy backend 3/3
- `03-sql-insert-while-node3-down.png`: INSERT succeeds while node 3 is stopped
- `04-admin-ui-node3-suspect.png`: node 3 SUSPECT
- `05-haproxy-node3-maint.png`: HAProxy removed node 3 from rotation
- `06-admin-ui-node3-dead.png`: node 3 DEAD
- `07-admin-ui-node3-live-again.png`: node 3 LIVE again
- `08-haproxy-node3-up-again.png`: HAProxy backend 3/3 again
- `09-node-status-recovered.png`: `cockroach node status` shows all 3 nodes available and live

## 8. Stop and clean up

Stop the containers but keep the data:

```bash
docker compose down
```

Stop and **delete all database data** (volumes):

```bash
docker compose down -v
```

## 9. Notes and limitations

- The cluster runs in `--insecure` mode. This is acceptable for local development and the course project, but must not be used in production.
- All 3 nodes run on one machine, so this demonstrates database-level fault tolerance, not machine-level fault tolerance.
- `depends_on` in Compose only waits for containers to start, not for the nodes to be ready. If the `init` container fails on a slow machine, run `docker compose up -d` again.

## 10. Application database

Run these from the project root (PowerShell) after the cluster is up. `db/schema.sql` and `db/seed.sql` must exist in your branch.

```powershell
docker compose exec roach1 ./cockroach sql --insecure -e "CREATE DATABASE IF NOT EXISTS ticket_booking;"
Get-Content db/schema.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking
Get-Content db/seed.sql | docker compose exec -T roach1 ./cockroach sql --insecure --database=ticket_booking
```