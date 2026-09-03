# Adding a connector

Implement `Connector` in `packages/engineering_copilot/connectors/`:

- `connect`, `authenticate`, `discover`, `fetch`, `map`, `disconnect`

Register the class in `CONNECTORS`.

Working today: `filesystem`, `s3`, `rest` (https/localhost only), `postgres` (architecture + DSN).

Ready but not faked: `sharepoint`, `jira`, `email` — they raise a configuration error until credentials exist.
