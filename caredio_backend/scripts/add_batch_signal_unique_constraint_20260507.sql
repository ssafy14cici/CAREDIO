BEGIN;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM (
            SELECT batch_id, seq_no, COUNT(*) AS row_count
            FROM public.batch_signal
            GROUP BY batch_id, seq_no
            HAVING COUNT(*) > 1
        ) duplicates
    ) THEN
        RAISE EXCEPTION 'Cannot add uq_batch_signal_batch_seq: duplicate (batch_id, seq_no) rows exist.';
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_batch_signal_batch_seq'
          AND conrelid = 'public.batch_signal'::regclass
    ) THEN
        ALTER TABLE public.batch_signal
            ADD CONSTRAINT uq_batch_signal_batch_seq
            UNIQUE (batch_id, seq_no);
    END IF;
END $$;

COMMIT;
