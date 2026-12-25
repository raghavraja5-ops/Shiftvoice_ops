CREATE TABLE IF NOT EXISTS shiftvoice_state (
  id integer PRIMARY KEY,
  version bigint NOT NULL,
  payload jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
