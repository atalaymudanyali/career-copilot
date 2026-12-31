---
id: quickbytes
title: QuickBytes
tech: [Go, PostgreSQL, PostGIS, Redis, Kafka/Redpanda, Docker, OpenAPI, WebSocket, UDP]
date: 2026-10
---

Food delivery backend, still being built. Checkout is safe to retry: 10 simultaneous retries of the same order create 1 order and 1 card authorization. Nearby-restaurant search over 100k restaurants went from 51 ms to 3.6 ms with a PostGIS index, and menu throughput rose 4x (8.5k to 34.8k requests/s) with Redis and HTTP caching.

Order events use a transactional outbox: each event is saved with its order in one PostgreSQL transaction, then published to Redpanda, so orders keep working while the broker is down. Card payments never charge twice: 84 checkouts, each sent 10 times at once, gave 84 payments. A provider timeout is treated as unknown and checked later, not charged again.

A live driver location service works over UDP and WebSocket and keeps the latest positions in Redis. It was measured with 10,000 simulated couriers at 2,000 pings a second.
