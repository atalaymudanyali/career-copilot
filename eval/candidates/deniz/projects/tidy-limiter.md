---
id: tidy-limiter
title: Tidy Limiter
tech: ["Go", "Redis"]
---

A small Go library that limits how many requests a client can make per minute, using a token bucket stored in Redis so several servers share one count.
