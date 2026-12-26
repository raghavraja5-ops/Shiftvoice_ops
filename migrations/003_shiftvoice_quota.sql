CREATE TABLE IF NOT EXISTS shiftvoice_quota (
  id bigserial PRIMARY KEY,
  bucket text NOT NULL,
  hit_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS shiftvoice_quota_bucket_hit
  ON shiftvoice_quota (bucket, hit_at);
