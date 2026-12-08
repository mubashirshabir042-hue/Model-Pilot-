-- Run ONCE as the postgres superuser (you will be asked for the password you chose at install):
--   psql -U postgres -h localhost -f scripts/create_app_role.sql   (copy of this file with your own password)
-- Creates the local, project-only login role and database used by ModelPilot.
CREATE ROLE modelpilot LOGIN PASSWORD 'CHANGE_ME';
CREATE DATABASE modelpilot OWNER modelpilot;
