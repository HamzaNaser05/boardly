# ADR 0007: WebSockets with Redis publish/subscribe for live updates

- Status: Accepted
- Date: 2026-12-14

## Context

Every board change must appear live for everyone viewing the board, and the API may run as more than one container.

## Decision

Each board has a WebSocket channel. After a successful write, the service publishes the event to Redis; every API container forwards it to its connected clients. Clients reload the whole board after reconnecting instead of replaying missed events.

## Consequences

Works across containers without sticky sessions. Needs a ping every 25-30 seconds because proxies and load balancers (including the AWS load balancer, once deployed) close idle connections.
