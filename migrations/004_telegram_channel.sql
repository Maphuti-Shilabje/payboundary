-- Allow 'telegram' alongside 'whatsapp' and 'simulator' as an intake channel.

ALTER TABLE disputes DROP CONSTRAINT IF EXISTS disputes_channel_check;
ALTER TABLE disputes
    ADD CONSTRAINT disputes_channel_check
    CHECK (channel IN ('whatsapp', 'simulator', 'telegram'));

ALTER TABLE webhook_dedup DROP CONSTRAINT IF EXISTS webhook_dedup_channel_check;
ALTER TABLE webhook_dedup
    ADD CONSTRAINT webhook_dedup_channel_check
    CHECK (channel IN ('whatsapp', 'simulator', 'telegram'));
