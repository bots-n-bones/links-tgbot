BEGIN;
ALTER TABLE public.workspaces DROP COLUMN plan, DROP COLUMN color, DROP COLUMN saved_views;
ALTER TABLE public.users DROP COLUMN display_name, DROP COLUMN access_status, DROP COLUMN saved_views;
COMMIT;
