GRANT USAGE ON SCHEMA public TO bnb_links_app;

DO $$
DECLARE
    app_table text;
    app_sequence regclass;
BEGIN
    FOREACH app_table IN ARRAY ARRAY[
        'channel_parse_jobs', 'channel_voice_reports', 'channel_watches',
        'collections', 'posts', 'qa_logs', 'research_reports', 'users', 'workspaces'
    ] LOOP
        EXECUTE format(
            'REVOKE ALL ON TABLE public.%I FROM PUBLIC, anon, authenticated, service_role',
            app_table
        );
        EXECUTE format(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO bnb_links_app',
            app_table
        );
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', app_table);
        EXECUTE format(
            'CREATE POLICY bnb_links_backend ON public.%I TO bnb_links_app USING (true) WITH CHECK (true)',
            app_table
        );

        app_sequence := pg_get_serial_sequence(format('public.%I', app_table), 'id')::regclass;
        EXECUTE format(
            'REVOKE ALL ON SEQUENCE %s FROM PUBLIC, anon, authenticated, service_role',
            app_sequence
        );
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %s TO bnb_links_app', app_sequence);
    END LOOP;
END
$$;
